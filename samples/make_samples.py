"""Makes the sample exports in this folder for a fictional shop, Fernhill Candle Co.

The numbers are simulated with known true effects so tests can check the answers.
Run: python3 samples/make_samples.py
"""
from __future__ import annotations

import csv
import random
from datetime import date, timedelta
from pathlib import Path

OUT = Path(__file__).resolve().parent
START = date(2026, 5, 4)   # a Monday
DAYS = 26 * 7
AOV = 48.0

# (campaign, ad set, daily budget, true orders per $ at the margin, platform over-credit, retargeting?)
META = [
    ("Prospecting | Broad", "Broad 25-54", 38.0, 0.050, 1.5, False),
    ("Prospecting | Broad", "Interest - Home Decor", 22.0, 0.017, 1.8, False),
    ("Prospecting | Broad", "Lookalike 1% Buyers", 25.0, 0.042, 1.6, False),
    ("Retargeting | Site visitors", "Visitors 30d", 15.0, 0.010, 4.0, True),
]
GOOGLE = [
    ("Brand - Exact", "Brand terms", "Search", 12.0, 0.010, 5.0),
    ("Non-brand - Candles", "Soy candles", "Search", 18.0, 0.034, 1.3),
    ("PMax - All products", "Asset group 1", "Performance Max", 20.0, 0.018, 2.0),
]
ADS = {"Broad 25-54": ["UGC_Unboxing_v2", "Founder_Story_v1"], "Interest - Home Decor": ["Static_Offer_15pct"],
       "Lookalike 1% Buyers": ["UGC_Unboxing_v2", "Carousel_Bestsellers"], "Visitors 30d": ["DPA_Catalog"]}
PLACEMENTS = [("Facebook", "Feed", 0.45), ("Instagram", "Feed", 0.25), ("Instagram", "Reels", 0.2),
              ("Audience Network", "Native, banner and interstitial", 0.10)]


def main() -> None:
    rnd = random.Random(42)
    meta_rows, place_rows, g_rows, orders = [], [], [], []
    order_no, customers = 1001, []
    for d in range(DAYS):
        day = START + timedelta(days=d)
        wave = 1 + 0.25 * ((d // 14) % 2 * 2 - 1)        # budget pulses every two weeks
        true_orders = rnd.gauss(9, 3)                      # organic baseline
        for camp, aset, budget, rate, over, rt in META:
            spend = max(budget * wave * rnd.uniform(0.85, 1.15), 0)
            fatigue = 1 - 0.35 * (d / DAYS) if aset == "Interest - Home Decor" else 1
            inc = spend * rate * fatigue * (1 / (1 + spend / 120))
            true_orders += inc
            claimed = max(0, round(rnd.gauss(inc * over, (inc * over) ** 0.5 + 0.1)))
            imps = int(spend / rnd.uniform(0.011, 0.016) * 1)
            reach = int(imps / (1.4 + (3.5 * d / DAYS if aset == "Interest - Home Decor" else 0.6 * d / DAYS)))
            clicks = int(imps * rnd.uniform(0.009, 0.013) * fatigue)
            ads = ADS[aset]
            for i, ad in enumerate(ads):
                share = 1 / len(ads)
                meta_rows.append([day.isoformat(), camp, aset, ad, round(spend * share, 2), int(imps * share),
                                  int(reach * share), int(clicks * share), round(claimed * share, 2),
                                  round(claimed * share * AOV * rnd.uniform(0.9, 1.1), 2)])
            for plat, pos, sh in PLACEMENTS:
                place_rows.append([day.isoformat(), camp, aset, plat, pos, round(spend * sh, 2), int(imps * sh),
                                   int(clicks * sh * (0.4 if plat == "Audience Network" else 1)),
                                   round(claimed * sh * (0.3 if plat == "Audience Network" else 1.1), 2)])
        for camp, grp, ctype, budget, rate, over in GOOGLE:
            spend = max(budget * rnd.uniform(0.8, 1.2) * (wave if ctype != "Search" or "Non" in camp else 1), 0)
            inc = spend * rate
            true_orders += inc
            claimed = max(0, rnd.gauss(inc * over, (inc * over) ** 0.5 + 0.1))
            imps = int(spend / rnd.uniform(0.02, 0.05))
            clicks = int(imps * rnd.uniform(0.04, 0.08))
            g_rows.append([day.isoformat(), camp, grp, ctype, f"{spend:.2f}", imps, clicks, f"{claimed:.2f}",
                           f"{claimed * AOV:.2f}"])
        n = max(0, round(true_orders))
        for _ in range(n):
            if customers and rnd.random() < 0.22:
                cust = rnd.choice(customers)
            else:
                cust = f"customer{len(customers) + 1}@example.com"
                customers.append(cust)
            total = round(max(12.0, rnd.gauss(AOV, 14)), 2)
            for line in range(rnd.choice([1, 1, 2])):   # Shopify repeats the order on each line item
                orders.append([f"#{order_no}", cust, "paid", f"{day.isoformat()} 1{rnd.randint(0, 9)}:00:00 -0400",
                               f"{total:.2f}" if line == 0 else "", f"{total:.2f}"])
            order_no += 1

    with open(OUT / "meta-ads-manager-ads-daily.csv", "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["Day", "Campaign name", "Ad set name", "Ad name", "Amount spent (USD)", "Impressions", "Reach",
                    "Link clicks", "Results", "Purchases conversion value"])
        w.writerows(meta_rows)
    with open(OUT / "meta-ads-manager-placements-daily.csv", "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["Day", "Campaign name", "Ad set name", "Platform", "Placement", "Amount spent (USD)",
                    "Impressions", "Link clicks", "Results"])
        w.writerows(place_rows)
    with open(OUT / "google-ads-ad-groups-daily.csv", "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["Ad group report"])
        w.writerow([f"{START.isoformat()} - {(START + timedelta(days=DAYS - 1)).isoformat()}"])
        w.writerow(["Day", "Campaign", "Ad group", "Campaign type", "Cost", "Impr.", "Clicks", "Conversions", "Conv. value"])
        w.writerows(g_rows)
    with open(OUT / "shopify-orders.csv", "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["Name", "Email", "Financial Status", "Created at", "Subtotal", "Total"])
        w.writerows(orders)


if __name__ == "__main__":
    main()
