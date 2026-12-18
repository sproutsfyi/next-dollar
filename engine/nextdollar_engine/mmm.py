"""Pro module: Bayesian marketing mix model fitted on this computer.

Runs in a separate process (``python -m nextdollar_engine.mmm in.json out.json``)
inside the engine's optional ``pro`` environment, so Starter users never need
PyMC. Uses the open-source PyMC-Marketing library with its default priors and
returns only posterior summaries: draws of each channel's average and
next-dollar return and of its weekly revenue at nearby spend levels.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from .errors import NextDollarError

MULTIPLIERS = (0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.3)
N_DRAWS_OUT = 400
FIT_TIMEOUT = 20 * 60


def available() -> bool:
    try:
        import pymc_marketing  # noqa: F401
        return True
    except ImportError:
        return shutil.which("uv") is not None


def run(payload: dict) -> dict:
    """Fit in a child process; install the pro extra with uv on first use."""
    engine_dir = Path(__file__).resolve().parent.parent
    with tempfile.TemporaryDirectory(prefix="nextdollar-") as tmp:
        src, dst = Path(tmp) / "in.json", Path(tmp) / "out.json"
        src.write_text(json.dumps(payload))
        try:
            import pymc_marketing  # noqa: F401
            cmd = [sys.executable, "-m", "nextdollar_engine.mmm", str(src), str(dst)]
        except ImportError:
            if not shutil.which("uv"):
                raise NextDollarError("pro_missing", "Pro needs uv to install its modeling libraries (about 1 GB, once).")
            cmd = ["uv", "run", "--frozen", "--quiet", "--python-preference", "only-managed", "--project", str(engine_dir), "--extra", "pro",
                   "python", "-m", "nextdollar_engine.mmm", str(src), str(dst)]
        keep = {"PATH", "HOME", "USERPROFILE", "TMPDIR", "TEMP", "TMP", "SYSTEMROOT", "LANG", "LOCALAPPDATA",
                "APPDATA", "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "http_proxy", "https_proxy", "no_proxy",
                "SSL_CERT_FILE", "SSL_CERT_DIR", "REQUESTS_CA_BUNDLE"}
        env = {k: v for k, v in os.environ.items() if k in keep or k.startswith("UV_")}
        env["PYTHONPATH"] = str(engine_dir)
        try:
            proc = subprocess.run(cmd, cwd=tmp, env=env, capture_output=True, text=True, timeout=FIT_TIMEOUT)
        except subprocess.TimeoutExpired:
            raise NextDollarError("pro_timeout", "The Pro model took too long. Try fewer channels or weekly data.") from None
        if proc.returncode != 0 or not dst.is_file():
            tail = (proc.stderr or "")[-400:]
            raise NextDollarError("pro_failed", "The Pro model could not be fitted on this data." +
                                  (f" Details: {tail}" if os.getenv("NEXT_DOLLAR_DEBUG") else ""))
        return json.loads(dst.read_text())


# ---------------------------------------------------------------------------
# Child process
# ---------------------------------------------------------------------------
def _fit(payload: dict) -> dict:
    import warnings
    import logging
    import numpy as np
    import pandas as pd
    warnings.filterwarnings("ignore")
    logging.getLogger("pymc").setLevel(logging.ERROR)
    from pymc_marketing.mmm import MMM, GeometricAdstock, LogisticSaturation

    cw = pd.DataFrame(payload["channel_weeks"])
    wide = cw.pivot_table(index="week", columns="channel", values="spend", aggfunc="sum").fillna(0.0).sort_index()
    chans = [c for c in wide.columns if wide[c].sum() > 0]
    wide = wide[chans]
    if payload.get("outcome_weeks"):
        y = pd.DataFrame(payload["outcome_weeks"]).set_index("week")["revenue"].reindex(wide.index)
    else:
        conv = cw.pivot_table(index="week", values="conversions", aggfunc="sum").reindex(wide.index)["conversions"]
        y = conv * float(payload["value_per_conversion"])
    keep = y.notna()
    wide, y = wide[keep], y[keep].astype(float)
    T = len(wide)
    df = wide.reset_index().rename(columns={"week": "date"})
    df["date"] = pd.to_datetime(df["date"])
    df["trend"] = np.arange(T) / max(T, 1)
    m = MMM(date_column="date", channel_columns=chans, control_columns=["trend"],
            adstock=GeometricAdstock(l_max=6), saturation=LogisticSaturation(),
            yearly_seasonality=2 if T >= 52 else None)
    yy = pd.Series(y.to_numpy(), name="y")
    tests = [t for t in payload.get("tests", []) if t["channel"] in chans and t.get("weeks")]
    if tests:
        m.build_model(df, yy)
        rows = []
        for t in tests:
            wk = float(t["weeks"])
            dx = t["spend"] / wk
            x = max(float(wide[t["channel"]].mean()) - dx, 0.0)
            v = float(payload["value_per_conversion"])
            rows.append({"channel": t["channel"], "x": x, "delta_x": dx,
                         "delta_y": t["incremental_conversions"] * v / wk,
                         "sigma": max((t["ci_high"] - t["ci_low"]) / 3.29 * v / wk, 1e-6)})
        m.add_lift_test_measurements(pd.DataFrame(rows))
    t0 = time.time()
    m.fit(df, yy, draws=1000, tune=1000, chains=4, cores=min(4, os.cpu_count() or 1), target_accept=0.95,
          random_seed=7, progressbar=False)
    post = m.idata.posterior
    post = post.to_dataset() if hasattr(post, "to_dataset") else post
    st = m.idata.sample_stats
    st = st.to_dataset() if hasattr(st, "to_dataset") else st
    import arviz as az
    rhat = max(float(np.nanmax(np.asarray(az.rhat(post[v])))) for v in ("saturation_beta", "saturation_lam", "adstock_alpha"))
    div = int(np.asarray(st["diverging"]).sum())
    stacked = post.stack(s=("chain", "draw"))
    A = stacked["adstock_alpha"].transpose("channel", "s").values
    LAM = stacked["saturation_lam"].transpose("channel", "s").values
    B = stacked["saturation_beta"].transpose("channel", "s").values
    sc = m.get_scales_as_xarray()
    cs = np.asarray(sc["channel_scale"]).ravel()
    ts = float(np.asarray(sc["target_scale"]))
    idx = np.linspace(0, A.shape[1] - 1, N_DRAWS_OUT).astype(int)

    def contrib(spend, a, lam, b, cscale):
        x = spend / cscale
        w = a ** np.arange(6)
        w = w / w.sum()
        ad = np.zeros_like(x)
        for lag in range(6):
            ad[lag:] += w[lag] * x[: len(x) - lag]
        return float((b * (1 - np.exp(-lam * ad)) / (1 + np.exp(-lam * ad))).sum() * ts)

    out = []
    for c, ch in enumerate(chans):
        s = wide[ch].to_numpy(dtype=float)
        total = s.sum()
        avg, nxt, curve = [], [], {mlt: [] for mlt in MULTIPLIERS}
        for k in idx:
            base = contrib(s, A[c, k], LAM[c, k], B[c, k], cs[c])
            up = contrib(s * 1.1, A[c, k], LAM[c, k], B[c, k], cs[c])
            avg.append(base / total)
            nxt.append((up - base) / (0.1 * total))
            for mlt in MULTIPLIERS:
                curve[mlt].append(contrib(s * mlt, A[c, k], LAM[c, k], B[c, k], cs[c]) / T)
        out.append({"channel": ch, "weekly_spend": round(total / T, 4),
                    "avg_roas": [round(v, 5) for v in avg], "next_roas": [round(v, 5) for v in nxt],
                    "curve": [{"multiplier": mlt, "revenue": [round(v, 4) for v in curve[mlt]]} for mlt in MULTIPLIERS]})
    return {"weeks": T, "max_rhat": round(rhat, 4), "divergences": div, "draws": int(A.shape[1]),
            "channels": out, "fit_seconds": round(time.time() - t0, 1)}


def main() -> None:
    src, dst = sys.argv[1], sys.argv[2]
    payload = json.loads(Path(src).read_text())
    Path(dst).write_text(json.dumps(_fit(payload)))


if __name__ == "__main__":
    main()
