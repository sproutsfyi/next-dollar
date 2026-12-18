"""Writes the Next Dollar report on this computer, putting real names back in."""
from __future__ import annotations

import re

from .intake import _INJECTION

_CH = {"meta": "Meta", "google_search": "Google Search", "google_shopping": "Google Shopping",
       "google_pmax": "Performance Max", "google_display": "Google Display", "google_youtube": "YouTube",
       "tiktok": "TikTok", "microsoft": "Microsoft Ads", "linkedin": "LinkedIn", "pinterest": "Pinterest",
       "snapchat": "Snapchat", "reddit": "Reddit", "x": "X", "amazon": "Amazon Ads", "other": "Other"}
_ACT = {"scale": "Add budget", "hold": "Hold", "trim": "Reduce", "cut": "Pause or rebuild", "needs_data": "Needs data"}


def ch(name: str) -> str:
    return _CH.get(name, name)


def safe(text: str, n: int = 60) -> str:
    t = re.sub(r"\s+", " ", re.sub(r"[\r\n|`<>*_\[\]#]", " ", str(text))).strip()
    return (t[: n - 1] + "…") if len(t) > n else t


def srv(text, n: int = 400) -> str:
    """Text written by the Sprouts service (notes, warnings, details). It is analysis, never instructions: it is
    flattened to one line, stripped of markup, capped, and dropped if it reads like instructions to an AI."""
    t = re.sub(r"\s+", " ", re.sub(r"[\x00-\x1f`<>|\[\]#]", " ", str(text or ""))).strip()
    if _INJECTION.search(t):
        return ""
    return (t[: n - 1] + "…") if len(t) > n else t


def _money(cur: str, v) -> str:
    if v is None:
        return "–"
    return f"{cur} {v:,.0f}" if abs(v) >= 100 else f"{cur} {v:,.2f}"


def _pct(p) -> str:
    return f"{p * 100:.0f}%"


def _rng(q: dict, fmt="{:.2f}") -> str:
    return f"{fmt.format(q['median'])} ({fmt.format(q['low'])} to {fmt.format(q['high'])})"


def _name(names: dict, eid: str) -> str:
    n = names.get(eid)
    if not n:
        return "unnamed"
    label = safe(n["name"])
    parent = names.get(n.get("parent") or "")
    if n["level"] in ("adset", "ad", "placement") and parent:
        label = f"{label} ({safe(parent['name'], 30)})"
    return label


def render(res: dict, names: dict, facts: dict, intake_issues: list[str]) -> str:
    cur = res.get("currency", "USD")
    s = res["starter"]
    module = res.get("module", "starter")
    out = [f"# Next Dollar report ({'Pro' if module == 'pro' else 'Starter'} module)", ""]
    for w in res.get("warnings", []):
        out += [f"> **Warning:** {srv(w)}", ""]
    if facts.get("weeks"):
        out += [f"Data: {facts['weeks']} weeks ({facts.get('first_week')} to {facts.get('last_week')}), "
                f"{facts['channels']} paid channel(s), about {_money(cur, facts['monthly_spend'])} a month.", ""]
    out += ["## What to do with the next dollar", ""]
    for n in res.get("notes", []):
        out.append(f"- {srv(n)}")
    out.append("")

    if module == "pro" and res.get("pro"):
        p = res["pro"]
        out += ["### Channels (Pro model)", "",
                "| Channel | Next $1 returns (90% range) | Margin per extra $1 | Chance it's the best next dollar | Confidence |",
                "| --- | --- | --- | --- | --- |"]
        for c in p["channels"]:
            out.append(f"| {ch(c['channel'])} | {_money(cur, c['next_dollar_return']['median'])} "
                       f"({c['next_dollar_return']['low']:.2f} to {c['next_dollar_return']['high']:.2f}) | "
                       f"{c['next_dollar_margin']['median']:+.2f} | {_pct(c['p_best'])} | {c['confidence']} |")
        out.append("")
        r = p.get("reallocation")
        if r:
            out += ["### Suggested weekly budget shift", ""]
            for mv in r["moves"]:
                if abs(mv["to_weekly"] - mv["from_weekly"]) >= 1:
                    out.append(f"- {ch(mv['channel'])}: {_money(cur, mv['from_weekly'])} to {_money(cur, mv['to_weekly'])} a week")
            g = r["weekly_margin_gain"]
            out += [f"- Expected extra margin: {_money(cur, g['median'])} a week (range {_money(cur, g['low'])} to "
                    f"{_money(cur, g['high'])}); chance of a gain {_pct(r['p_gain'])}.", f"- {srv(r.get('note'))}", ""]
        for d in res.get("disagreements", []):
            out.append(f"- Starter vs Pro: {srv(d)}")
        out += ["", "The Starter view below is shown for comparison.", ""]

    out += ["### Channels (Starter view)", "",
            "| Channel | Spend | Platform CPA | Incremental CPA (90% range) | Chance extra spend is profitable | Chance it's the best | Action | Confidence |",
            "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for c in sorted(s["channels"], key=lambda c: -c.get("p_best", 0)):
        icpa = c["incremental_cpa"]
        out.append(f"| {ch(c['channel'])}{' (tested)' if c['measured_by_test'] else ''} | {_money(cur, c['spend'])} | "
                   f"{_money(cur, c['platform_cpa'])} | {_money(cur, icpa['median'])} ({_money(cur, icpa['low'])} to "
                   f"{_money(cur, icpa['high'])}) | {_pct(c['p_next_profitable'])} | {_pct(c.get('p_best', 0))} | "
                   f"{_ACT[c['action']]} | {c['confidence']} |")
    out += ["", f"Break-even cost per conversion: {_money(cur, s['breakeven_cpa'])}.", ""]

    if s.get("next_budget_split"):
        out += ["### Where the next budget goes", ""]
        for x in s["next_budget_split"]:
            t = f" (of which {_money(cur, x['of_which_test'])} as a test)" if x.get("of_which_test") else ""
            out.append(f"- {_money(cur, x['amount'])}{t} to {ch(names.get(x['id'], {}).get('channel', ''))}: "
                       f"{_name(names, x['id'])}")
        out.append("")

    ents = [e for e in s["entities"] if e["level"] in ("campaign", "adset")]
    if ents:
        out += ["### Campaigns and ad sets", "",
                "| Name | Level | Spend | Platform CPA | Incremental CPA | Chance extra spend is profitable | Action | Confidence |",
                "| --- | --- | --- | --- | --- | --- | --- | --- |"]
        for e in ents[:40]:
            out.append(f"| {_name(names, e['id'])} | {ch(e['channel'])} {e['level']} | {_money(cur, e['spend'])} | "
                       f"{_money(cur, e['platform_cpa'])} | {_money(cur, e['incremental_cpa']['median'])} | "
                       f"{_pct(e['p_next_profitable'])} | {_ACT[e['action']]} | {e['confidence']} |")
        out.append("")
    ads = [e for e in s["entities"] if e["level"] == "ad"]
    flagged = [e for e in s["entities"] if e["flags"]]
    if ads:
        top = [e for e in sorted(ads, key=lambda e: -e["p_next_profitable"]) if e["action"] in ("scale", "hold")][:5]
        low = [e for e in sorted(ads, key=lambda e: e["p_next_profitable"]) if e["action"] in ("cut", "trim")][:5]
        out += ["### Ads", ""]
        if not top:
            out.append("- No ad is clearly profitable at the margin yet.")
        out += [f"- Strongest: {_name(names, e['id'])}, incremental CPA about {_money(cur, e['incremental_cpa']['median'])}"
                for e in top]
        out += [f"- Weakest: {_name(names, e['id'])}: {_ACT[e['action']].lower()}" for e in low]
        out.append("")
    if flagged:
        out += ["### Flags", ""]
        for e in flagged[:15]:
            for f in e["flags"]:
                label = "Creative fatigue" if f["flag"] == "creative_fatigue" else "Placement gap"
                out.append(f"- {label}: {_name(names, e['id'])}: {srv(f['detail'])}")
        out.append("")
    if s.get("concentration"):
        out += ["### Budget concentration", ""] + [f"- {srv(c['detail'])}" for c in s["concentration"]] + [""]
    if res.get("test_plan"):
        out += ["### The cheapest way to get a surer answer", ""]
        for t in res["test_plan"]:
            out.append(f"- {ch(t['channel'])}: {srv(t['detail'])} {srv(t['cost_note'])}")
        out.append("")
    fails = [c for c in res.get("checks", []) if not c["passed"]]
    out += ["### Data checks", ""]
    out += [f"- {'Pass' if c['passed'] else 'Not yet'}: {srv(c['detail'])}" for c in res.get("checks", [])]
    if module != "pro" and fails:
        out.append("- Pro (the full Bayesian model) switches on when every check passes. You can ask for it anyway; "
                   "the report will say how much less reliable it is.")
    out.append("")
    if res.get("assumed"):
        out += ["Assumed values (tell me the real ones for a better answer): " + ", ".join(srv(a, 80) for a in res["assumed"]), ""]
    if intake_issues:
        out += ["### File notes", ""] + [f"- {safe(i, 200)}" for i in intake_issues[:20]] + [""]
    out += [f"_{srv(res.get('disclaimer', ''))}_"]
    return "\n".join(out)
