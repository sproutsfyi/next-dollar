"""Detect where an export came from and map it to one common shape.

Ad rows:    date, channel, campaign, adset, ad, placement, campaign_type,
            spend, impressions, reach, clicks, conversions, revenue
Order rows: date, order_key, customer_key, revenue
Sales rows: date, revenue, orders            (daily or weekly totals)
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field

import pandas as pd

from .intake import Table, norm, read_table, to_number

SYN = {
    "date": ["day", "date", "reporting starts", "reporting_starts", "week", "month", "created at", "created (utc)",
             "created date (utc)", "paid at", "order date", "stat_time_day", "by day"],
    "campaign": ["campaign name", "campaign", "campaign_name"],
    "adset": ["ad set name", "ad group", "ad group name", "adset name", "ad_group_name", "adgroup name"],
    "ad": ["ad name", "ad", "ad_name"],
    "placement": ["placement", "platform position", "publisher platform", "platform", "network",
                  "network (with search partners)", "ad network type"],
    "campaign_type": ["campaign type", "advertising channel type", "campaign_type"],
    "spend": ["amount spent (usd)", "amount spent", "spend", "cost", "cost (usd)", "amount spent (cad)",
              "amount spent (eur)", "amount spent (gbp)", "amount spent (aud)", "total cost"],
    "impressions": ["impressions", "impr.", "impr"],
    "reach": ["reach"],
    "clicks": ["link clicks", "clicks", "clicks (all)", "clicks (destination)"],
    "conversions": ["results", "purchases", "website purchases", "conversions", "conv.", "leads", "complete payment",
                    "key events", "registrations completed", "app installs", "total conversions"],
    "revenue": ["purchases conversion value", "website purchases conversion value", "conv. value", "conversion value",
                "total complete payment value", "purchase value", "revenue", "total revenue", "purchase revenue",
                "net sales", "total sales", "gross sales"],
    "channel": ["channel", "source", "platform name", "session default channel group", "session source / medium"],
    "order_key": ["name", "order id", "order", "order number", "id", "charge id", "payment id"],
    "customer_key": ["email", "customer email", "customer id", "customer", "billing email"],
    "order_total": ["total", "amount", "order total", "net amount", "converted amount"],
    "refunded": ["amount refunded", "refunded amount", "refunds", "converted amount refunded"],
    "orders": ["orders", "order count", "transactions"],
    "status": ["financial status", "status"],
    "currency": ["currency", "presentment currency"],
}
KNOWN = {s for v in SYN.values() for s in v}


@dataclass
class Parsed:
    name: str
    source: str            # meta | google_ads | tiktok | ga4 | shopify_orders | stripe | sales | generic_ads | unknown
    kind: str              # ads | orders | sales | unknown
    level: str = ""        # deepest ad level present: campaign | adset | ad
    frame: pd.DataFrame = field(default_factory=pd.DataFrame)
    issues: list[str] = field(default_factory=list)
    currency: str | None = None


def _col(df: pd.DataFrame, field_name: str) -> str | None:
    cols = list(df.columns)
    for s in SYN[field_name]:
        if s in cols:
            return s
    for s in SYN[field_name]:  # prefix match, e.g. "amount spent (usd)__1"
        for c in cols:
            if c.split("__")[0] == s:
                return c
    return None


def _fingerprint(cols: set[str]) -> str:
    if {"ad set name", "amount spent (usd)"} & cols or ("reporting starts" in cols and "reach" in cols) \
            or any(c.startswith("amount spent") for c in cols):
        return "meta"
    if {"impr.", "conv.", "conv. value", "ad group"} & cols or ("cost" in cols and "campaign type" in cols):
        return "google_ads"
    if {"stat_time_day", "ad group name", "complete payment", "total complete payment value"} & cols:
        return "tiktok"
    if {"session default channel group", "session source / medium", "key events"} & cols:
        return "ga4"
    if {"financial status", "paid at"} & cols or ({"name", "email", "total", "created at"} <= cols):
        return "shopify_orders"
    if {"amount refunded", "created (utc)", "created date (utc)"} & cols:
        return "stripe"
    if ("net sales" in cols or "total sales" in cols or "gross sales" in cols) and ("orders" in cols):
        return "sales"
    if any(s in cols for s in SYN["spend"]):
        return "generic_ads"
    return "unknown"


def _dates(s: pd.Series) -> pd.Series:
    s = s.astype(str).str.strip().str.slice(0, 32)
    d = pd.to_datetime(s, errors="coerce", utc=True, format="mixed")
    return d.dt.tz_localize(None).dt.normalize()


def _hash(salt: bytes, value: str) -> str:
    return hashlib.sha256(salt + value.strip().lower().encode()).hexdigest()[:16]


def parse_file(path: str, salt: bytes, default_channel: str | None = None) -> Parsed:
    t: Table = read_table(path, KNOWN)
    df = t.frame
    cols = set(df.columns)
    src = _fingerprint({c.split("__")[0] for c in cols})
    out = Parsed(name=t.path, source=src, kind="unknown", issues=list(t.issues))
    dcol = _col(df, "date")
    if src in ("meta", "google_ads", "tiktok", "generic_ads", "ga4"):
        spend_c = _col(df, "spend")
        if src == "ga4" and not spend_c:
            # GA4 without cost data: use as daily sales totals.
            rev_c, conv_c = _col(df, "revenue"), _col(df, "conversions") or _col(df, "orders")
            if not (dcol and rev_c):
                out.issues.append("GA4 export needs a Date column and a revenue column.")
                return out
            f = pd.DataFrame({"date": _dates(df[dcol]), "revenue": to_number(df[rev_c]),
                              "orders": to_number(df[conv_c]) if conv_c else 0.0})
            out.kind, out.frame = "sales", _drop_bad(f, out)
            out.issues.append("GA4 revenue can undercount (consent, ad blockers); a store or payment export is more accurate.")
            return out
        if not spend_c:
            out.issues.append("No spend or cost column found.")
            return out
        if not dcol:
            out.issues.append("No day or date column found: export with a daily (or weekly) breakdown so trends can be read.")
        f = pd.DataFrame(index=df.index)
        f["date"] = _dates(df[dcol]) if dcol else pd.NaT
        for k in ("campaign", "adset", "ad", "placement", "campaign_type"):
            c = _col(df, k)
            f[k] = df[c].astype(str).str.slice(0, 200) if c else ""
        plat = next((c for c in ("platform", "publisher platform") if c in df.columns), None)
        if plat and "placement" in df.columns:
            f["placement"] = (df[plat].astype(str) + " " + df["placement"].astype(str)).str.slice(0, 200)
        for k in ("spend", "impressions", "reach", "clicks", "conversions", "revenue"):
            c = _col(df, k)
            f[k] = to_number(df[c]).fillna(0.0) if c else 0.0
        chan_c = _col(df, "channel")
        f["channel"] = _channels(src, f, df[chan_c] if chan_c is not None else None, default_channel)
        # Drop totals rows that exports add at the bottom.
        tot = f["campaign"].str.lower().str.startswith(("total", "grand total")) | \
              f["ad"].str.lower().str.startswith("total")
        f = f[~tot]
        out.kind = "ads"
        out.level = "ad" if (f["ad"] != "").any() else "adset" if (f["adset"] != "").any() else \
            "campaign" if (f["campaign"] != "").any() else "account"
        out.frame = _drop_bad(f, out)
        cur = [c for c in df.columns if c.startswith("amount spent (")]
        if cur:
            out.currency = cur[0].split("(")[-1].rstrip(")").upper()[:3]
        return out
    if src in ("shopify_orders", "stripe"):
        key_c, cust_c, tot_c = _col(df, "order_key"), _col(df, "customer_key"), _col(df, "order_total")
        if not (dcol and tot_c):
            out.issues.append("Order export needs a created date and a total or amount column.")
            return out
        f = pd.DataFrame({"date": _dates(df[dcol]), "revenue": to_number(df[tot_c]).fillna(0.0)})
        ref_c = _col(df, "refunded")
        if ref_c:
            f["revenue"] = f["revenue"] - to_number(df[ref_c]).fillna(0.0)
        st = _col(df, "status")
        if st:
            bad = df[st].astype(str).str.lower().isin(["failed", "voided", "refunded", "canceled", "cancelled"])
            f = f[~bad]
        f["order_key"] = df[key_c].astype(str).map(lambda v: _hash(salt, v)) if key_c else f.index.astype(str)
        f["customer_key"] = df[cust_c].astype(str).map(lambda v: _hash(salt, v)) if cust_c else ""
        # Shopify repeats the order on one row per line item: keep one row per order.
        f = f.drop_duplicates(subset=["order_key"], keep="first")
        out.kind, out.frame = "orders", _drop_bad(f, out)
        return out
    if src == "sales":
        rev_c, ord_c = _col(df, "revenue"), _col(df, "orders")
        f = pd.DataFrame({"date": _dates(df[dcol]) if dcol else pd.NaT, "revenue": to_number(df[rev_c]).fillna(0.0),
                          "orders": to_number(df[ord_c]).fillna(0.0)})
        out.kind, out.frame = "sales", _drop_bad(f, out)
        return out
    out.issues.append("Couldn't tell what this file is. Use a Meta Ads, Google Ads, TikTok, GA4, Shopify or Stripe export, "
                      "or a sheet with date, channel and spend columns.")
    return out


def _drop_bad(f: pd.DataFrame, out: Parsed) -> pd.DataFrame:
    n = len(f)
    num = [c for c in ("spend", "impressions", "reach", "clicks", "conversions", "revenue", "orders") if c in f.columns]
    for c in num:
        f[c] = f[c].fillna(0.0)
    nonrev = [c for c in num if c != "revenue"]
    neg = (f[nonrev] < 0).any(axis=1) if nonrev else pd.Series(False, index=f.index)
    if neg.any():
        out.issues.append(f"{int(neg.sum())} row(s) with negative values were skipped.")
        f = f[~neg]
    if "spend" in f.columns:
        huge = f["spend"] > 1e8
        if huge.any():
            out.issues.append(f"{int(huge.sum())} row(s) with impossible spend were skipped.")
            f = f[~huge]
    if "clicks" in f.columns and "impressions" in f.columns:
        bad = (f["impressions"] > 0) & (f["clicks"] > f["impressions"])
        if bad.any():
            out.issues.append(f"{int(bad.sum())} row(s) had more clicks than impressions; check the export columns.")
    if "date" in f.columns and f["date"].notna().any():
        nat = f["date"].isna()
        if nat.any() and nat.sum() < n:
            f = f[~nat]
            out.issues.append(f"{int(nat.sum())} row(s) without a readable date were skipped.")
        future = f["date"] > pd.Timestamp.now().normalize() + pd.Timedelta(days=1)
        if future.any():
            out.issues.append(f"{int(future.sum())} row(s) dated in the future were skipped.")
            f = f[~future]
    return f.reset_index(drop=True)


_SEARCH_TYPES = {"search": "google_search", "shopping": "google_shopping", "performance max": "google_pmax",
                 "display": "google_display", "video": "google_youtube", "demand gen": "google_display",
                 "discovery": "google_display", "app": "google_display"}
_FREEFORM = {"facebook": "meta", "instagram": "meta", "meta": "meta", "google": "google_search", "adwords": "google_search",
             "youtube": "google_youtube", "tiktok": "tiktok", "bing": "microsoft", "microsoft": "microsoft",
             "linkedin": "linkedin", "pinterest": "pinterest", "snap": "snapchat", "reddit": "reddit",
             "twitter": "x", "amazon": "amazon"}


def _channels(src: str, f: pd.DataFrame, raw: pd.Series | None, default_channel: str | None) -> pd.Series:
    if src == "meta":
        return pd.Series("meta", index=f.index)
    if src == "tiktok":
        return pd.Series("tiktok", index=f.index)
    if src == "google_ads":
        ct = f["campaign_type"].str.lower()
        return ct.map(lambda v: next((ch for k, ch in _SEARCH_TYPES.items() if k in v), "google_search"))
    if raw is not None:
        def m(v: str) -> str:
            v = str(v).lower()
            return next((ch for k, ch in _FREEFORM.items() if k in v), "other")
        return raw.map(m)
    return pd.Series(default_channel or "other", index=f.index)
