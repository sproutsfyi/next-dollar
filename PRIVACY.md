# Next Dollar privacy

**Stays on your computer:** the files you give it, every row in them, campaign, ad set, ad and placement names,
order numbers, customer emails and IDs, the fitted Pro model, your business profile and saved reports
(in `~/.nextdollar`, readable only by you). Your API key stays in Claude Code's credential store if you set it in
the plugin's settings, or in `~/.nextdollar/api_key` if you asked Claude to save it.

**Sent to the Sprouts decision service (sprouts.fyi), over HTTPS, with your API key:**
- weekly totals per channel (spend, conversions, platform-reported revenue, impressions, clicks),
- weekly sales totals (revenue, orders, new customers),
- per campaign, ad set, ad and placement: totals and trend summaries under one-way codes that are different on
  every install, so they can't be linked to you or to other users,
- your margin, average order value, goal and budget figures, and Pro model summaries.

The service computes the recommendation and returns it. It does not store the data you send; it keeps only a
count of requests per API key for rate limits.

**Downloaded:** on first start, uv fetches Python and the engine's pinned dependencies from PyPI (and the Pro
modeling libraries the first time you use Pro). Those downloads send nothing about you or your data.

**Not for children:** Next Dollar is a business tool for adults and isn't directed at anyone under 18.

**Shared with Claude:** the report text and whatever you or Claude put in the conversation, as with any use of
Claude.

Questions: policies@sprouts.fyi. Full policy: https://sprouts.fyi/privacy
