"""Turn parsed exports into the anonymous aggregates the decision service needs.

Names stay on this computer: every campaign, ad set, ad and placement gets a
one-way id (salted per install), and the id-to-name map is kept locally to
write the report.
"""
from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .mapping import Parsed

LEVELS = ("campaign", "adset", "ad")
_RETARGET = re.compile(r"retarget|remarket|\brtg\b|\brmkt\b|\bwarm\b|\bhot\b|\bbofu\b|cart abandon|visitors|engagers|\bmofu\b",
                       re.IGNORECASE)
_BRAND = re.compile(r"\bbrand(ed)?\b|\btrademark\b|\btm\b", re.IGNORECASE)
_NONBRAND = re.compile(r"\b(non|un|no|not)[\s_-]?brand(ed)?\b|\bgeneric\b", re.IGNORECASE)


@dataclass
class Bundle:
    channel_weeks: list[dict] = field(default_factory=list)
    outcome_weeks: list[dict] = field(default_factory=list)
    entities: list[dict] = field(default_factory=list)
    names: dict[str, dict] = field(default_factory=dict)       # id -> {"level","name","channel","parent"}
    facts: dict = field(default_factory=dict)
    issues: list[str] = field(default_factory=list)
    suggested: dict = field(default_factory=dict)
    daily_channel: pd.DataFrame = field(default_factory=pd.DataFrame)
    weekly_outcome: pd.Series | None = None


def _eid(salt: bytes, *parts: str) -> str:
    return "e_" + hashlib.sha256(salt + "\x1f".join(parts).encode()).hexdigest()[:12]


def _week(d: pd.Series) -> pd.Series:
    return (d - pd.to_timedelta(d.dt.day_of_week, unit="D")).dt.normalize()


def _tactic(channel: str, names: str, ctype: str, brand_terms: list[str]) -> str:
    n = names.lower()
    if channel in ("google_search", "microsoft"):
        if _NONBRAND.search(n):
            return "nonbrand_search"
        if _BRAND.search(n) or any(b and b.lower() in n for b in brand_terms):
            return "brand_search"
        return "nonbrand_search"
    if channel == "google_shopping":
        return "shopping"
    if channel == "google_pmax":
        return "pmax"
    if channel == "google_youtube":
        return "video"
    if _RETARGET.search(n):
        return "retargeting"
    if channel in ("meta", "tiktok", "pinterest", "snapchat", "reddit", "x", "linkedin"):
        return "prospecting"
    return "other"


def _elasticity(daily: pd.DataFrame) -> tuple[float | None, float | None]:
    d = daily[daily["spend"] > 0]
    if len(d) < 14:
        return None, None
    x = np.log(d["spend"].to_numpy())
    if x.std() < 0.15:
        return None, None
    y = d["conversions"].to_numpy(dtype=float)
    if y.sum() < 10:
        return None, None
    # Poisson regression of counts on log spend (IRLS). Unlike OLS on log(conversions + c), it is not biased
    # toward zero when daily counts are small, which is the normal case for a small business.
    X = np.column_stack([np.ones_like(x), x - x.mean()])
    beta = np.array([math.log(max(y.mean(), 1e-3)), 0.0])
    for _ in range(50):
        mu = np.exp(np.clip(X @ beta, -30, 30))
        info = X.T @ (X * mu[:, None])
        try:
            step = np.linalg.solve(info, X.T @ (y - mu))
        except np.linalg.LinAlgError:
            return None, None
        beta = beta + step
        if np.abs(step).max() < 1e-8:
            break
    mu = np.exp(np.clip(X @ beta, -30, 30))
    try:
        cov = np.linalg.inv(X.T @ (X * mu[:, None]))
    except np.linalg.LinAlgError:
        return None, None
    disp = max(1.0, float((((y - mu) ** 2) / np.maximum(mu, 1e-9)).sum()) / max(len(y) - 2, 1))
    se = math.sqrt(float(cov[1, 1]) * disp)
    if not math.isfinite(se) or se <= 0 or not math.isfinite(beta[1]):
        return None, None
    return float(np.clip(beta[1], -5, 5)), float(min(max(se, 1e-3), 50))


def build(parsed: list[Parsed], salt: bytes, brand_terms: list[str] | None = None) -> Bundle:
    b = Bundle()
    brand_terms = brand_terms or []
    ads = [p for p in parsed if p.kind == "ads" and not p.frame.empty]
    orders = [p for p in parsed if p.kind == "orders" and not p.frame.empty]
    sales = [p for p in parsed if p.kind == "sales" and not p.frame.empty]

    # ---- Channel weeks: per channel use the single file set with the best date coverage (no double counting).
    rows = []
    if ads:
        by_channel: dict[str, list[tuple[int, pd.DataFrame]]] = {}
        for p in ads:
            for ch, g in p.frame.groupby("channel"):
                by_channel.setdefault(ch, []).append((g["date"].nunique(), g))
        daily_parts = []
        for ch, options in by_channel.items():
            _, g = max(options, key=lambda o: (o[0], len(o[1])))
            if g["date"].isna().all():
                continue
            daily_parts.append(g.groupby("date")[["spend", "conversions", "revenue", "impressions", "clicks"]].sum()
                               .assign(channel=ch).reset_index())
        if daily_parts:
            daily = pd.concat(daily_parts)
            b.daily_channel = daily
            daily = daily.assign(week=_week(daily["date"]))
            wk = daily.groupby(["channel", "week"])[["spend", "conversions", "revenue", "impressions", "clicks"]].sum()
            # Drop a partial first or last week.
            span = daily.groupby("week")["date"].nunique()
            full = set(span[span >= 7].index) if (span >= 7).any() else set(span.index)
            for (ch, w), r in wk.iterrows():
                if w in full:
                    rows.append({"channel": ch, "week": w.date().isoformat(), **{k: round(float(r[k]), 4) for k in
                                 ("spend", "conversions", "revenue", "impressions", "clicks")}})
    b.channel_weeks = rows

    # ---- Outcomes from orders (preferred) or sales totals.
    if orders:
        o = pd.concat([p.frame for p in orders]).drop_duplicates(subset=["order_key"])
        o = o.dropna(subset=["date"])
        o = o.assign(week=_week(o["date"]))
        first = o.sort_values("date").drop_duplicates(subset=["customer_key"]) if (o["customer_key"] != "").any() else None
        wk = o.groupby("week").agg(revenue=("revenue", "sum"), orders=("order_key", "count"))
        if first is not None:
            wk["new_customers"] = first.groupby("week").size().reindex(wk.index).fillna(0)
        b.outcome_weeks = [{"week": w.date().isoformat(), "revenue": round(float(r.revenue), 2),
                            "orders": float(r.orders),
                            **({"new_customers": float(r.new_customers)} if "new_customers" in wk.columns else {})}
                           for w, r in wk.iterrows()]
        b.weekly_outcome = wk["revenue"]
        days = (o["date"].max() - o["date"].min()).days
        if len(o):
            b.suggested["value_per_conversion"] = round(float(o["revenue"].mean()), 2)
        if first is not None and days >= 90 and o["customer_key"].nunique() > 20:
            b.suggested["repeat_orders"] = round(float(len(o) / o["customer_key"].nunique()), 2)
    elif sales:
        s = pd.concat([p.frame for p in sales]).dropna(subset=["date"])
        s = s.assign(week=_week(s["date"]))
        wk = s.groupby("week")[["revenue", "orders"]].sum()
        b.outcome_weeks = [{"week": w.date().isoformat(), "revenue": round(float(r.revenue), 2), "orders": float(r.orders)}
                           for w, r in wk.iterrows()]
        b.weekly_outcome = wk["revenue"]
        if wk["orders"].sum() > 0:
            b.suggested["value_per_conversion"] = round(float(wk["revenue"].sum() / wk["orders"].sum()), 2)

    # ---- Entities from each ad file at its own level (dedupe by id).
    ents: dict[str, dict] = {}
    for p in ads:
        f = p.frame
        n_days = max(f["date"].nunique(), 1) if f["date"].notna().any() else 0
        for lvl_i, lvl in enumerate(LEVELS):
            if (f[lvl] == "").all():
                break
            keys = ["channel"] + list(LEVELS[: lvl_i + 1])
            for key_vals, g in f.groupby(keys):
                key_vals = (key_vals,) if not isinstance(key_vals, tuple) else key_vals
                ch, *names = key_vals
                if names[-1] == "":
                    continue
                eid = _eid(salt, ch, *names)
                parent = _eid(salt, ch, *names[:-1]) if lvl_i > 0 else None
                if eid in ents and ents[eid]["_rows"] >= len(g):
                    continue
                ents[eid] = _entity(eid, parent, lvl, ch, names, g, n_days, brand_terms)
                b.names[eid] = {"level": lvl, "name": names[-1], "channel": ch, "parent": parent}
        if (f["placement"] != "").any():
            deepest = next((lv for lv in ("adset", "campaign") if (f[lv] != "").any()), None)
            keys = ["channel"] + ([*LEVELS[: LEVELS.index(deepest) + 1]] if deepest else []) + ["placement"]
            for key_vals, g in f.groupby(keys):
                ch, *names = key_vals
                if names[-1] == "":
                    continue
                eid = _eid(salt, ch, *names, "placement")
                parent = _eid(salt, ch, *names[:-1]) if deepest else None
                ents[eid] = _entity(eid, parent, "placement", ch, names, g, n_days, brand_terms)
                b.names[eid] = {"level": "placement", "name": names[-1], "channel": ch, "parent": parent}
    # Placement rows repeat ad totals; ad-level entities built from them are still correct sums.
    for e in ents.values():
        e.pop("_rows", None)
        if e["parent_id"] and e["parent_id"] not in ents:
            e["parent_id"] = None
    b.entities = sorted(ents.values(), key=lambda e: -e["spend"])[:1500]

    b.facts = _facts(b)
    for p in parsed:
        b.issues += [f"{p.name}: {i}" for i in p.issues]
    return b


def _entity(eid, parent, lvl, ch, names, g, n_days, brand_terms) -> dict:
    spend = float(g["spend"].sum())
    imps, reach = float(g["impressions"].sum()), float(g["reach"].sum())
    e = {
        "id": eid, "parent_id": parent, "level": lvl, "channel": ch,
        "tactic": _tactic(ch, " ".join(names), " ".join(g["campaign_type"].unique()[:3]), brand_terms),
        "spend": round(spend, 4), "conversions": round(float(g["conversions"].sum()), 4),
        "revenue": round(float(g["revenue"].sum()), 4), "impressions": imps, "clicks": float(g["clicks"].sum()),
        "days_active": int(g.loc[g["spend"] > 0, "date"].nunique()) if g["date"].notna().any() else 0,
        "_rows": len(g),
    }
    if reach > 0 and imps >= reach:
        e["frequency"] = round(imps / reach, 3)
    if g["date"].notna().any() and n_days >= 8:
        d = g.groupby("date")[["spend", "conversions", "impressions", "clicks"]].sum().sort_index()
        half = len(d) // 2
        a, z = d.iloc[:half], d.iloc[half:]
        if a["impressions"].sum() > 500 and z["impressions"].sum() > 500:
            e["ctr_first_half"] = round(min(a["clicks"].sum() / a["impressions"].sum(), 1.0), 6)
            e["ctr_second_half"] = round(min(z["clicks"].sum() / z["impressions"].sum(), 1.0), 6)
        el, se = _elasticity(d)
        if el is not None:
            e["elasticity"], e["elasticity_se"] = round(el, 4), round(se, 4)
    return e


def _facts(b: Bundle) -> dict:
    cw = pd.DataFrame(b.channel_weeks)
    if cw.empty:
        return {"weeks": 0, "channels": 0, "monthly_spend": 0.0, "weekly_conversions": 0.0}
    weeks = cw["week"].nunique()
    return {
        "weeks": int(weeks),
        "channels": int((cw.groupby("channel")["spend"].sum() > 0).sum()),
        "monthly_spend": float(cw["spend"].sum() / weeks * 52 / 12),
        "weekly_conversions": float(cw["conversions"].sum() / weeks),
        "first_week": cw["week"].min(), "last_week": cw["week"].max(),
    }
