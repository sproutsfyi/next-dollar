"""Step-by-step export recipes, so users with no connectors can get the right files."""

RECIPES = {
    "meta": (
        "Meta Ads Manager: open Ads Manager, pick the date range (ideally the last 12 months, at least 4 weeks), "
        "open the Ad sets tab (or Ads), click Breakdown > By time > Day, then Columns > Performance and add Amount spent, "
        "Impressions, Reach, Link clicks, Results and Purchases conversion value. For placements, add Breakdown > By delivery > "
        "Placement in a second export. Then Reports > Export table data > CSV."
    ),
    "google_ads": (
        "Google Ads: Campaigns > Ad groups, set the date range, Segment > Time > Day, make sure the columns include Cost, "
        "Impr., Clicks, Conversions, Conv. value and Campaign type, then Download (the arrow icon) > CSV."
    ),
    "tiktok": (
        "TikTok Ads Manager: Campaign > Ad group tab, set the range, Custom columns with Cost, Impressions, Clicks, "
        "Conversions and Total complete payment value, choose Day in the breakdown, then Export > CSV."
    ),
    "ga4": (
        "Google Analytics 4: Reports > Acquisition > Traffic acquisition, set the date range, add a Date secondary "
        "dimension, then Share this report > Download file > CSV. Use only if you have no store or payment export."
    ),
    "shopify": (
        "Shopify: Orders > Export > All orders (or a date range) > CSV for Excel. Email addresses are turned into "
        "one-way codes on your computer and never leave it."
    ),
    "stripe": (
        "Stripe: Payments > Export, choose the date range and the default columns (they include Amount, Amount Refunded, "
        "Created and Customer), then Export."
    ),
    "any": (
        "Any spreadsheet works if it has a date column, a channel column and a spend column, plus conversions or revenue. "
        "One row per day (or week) per channel is enough."
    ),
}
