# Changelog

## 1.1.3 (2026-12-20)
- Pro installs again: the engine now uses Python 3.12 to 3.14. On Python 3.15 one of Pro's libraries (h5py) has no
  ready-made package yet, so Pro stopped with "could not be fitted".

## 1.1.2 (2026-12-19)
- Listing copy: plugin and skill descriptions now name ad budget allocation, marketing mix modeling (MMM), paid
  media and the platforms Next Dollar reads, so people searching for those find it. More keywords, a README FAQ and
  a fuller `llms.txt`. No engine changes.

## 1.1.1 (2026-12-18)
- The engine always runs on uv's own managed Python (`--python-preference only-managed`). On Apple-chip Macs with an
  Intel Python on the PATH, uv could pick that Python and install Intel-only numpy, so the first start failed.

## 1.1.0 (2026-12-18)
- Ready for Anthropic's plugin directory: dependencies pinned with a committed `uv.lock` and `uv run --frozen`;
  listing icon, privacy, terms, support and documentation links, and declared network host in `plugin.json`.
- API key now comes from the plugin's "Sprouts API key" setting (stored in Claude Code's credential store) or from
  `next_dollar_save_key`. The engine no longer reads `SPROUTS_API_KEY` or `~/.sprouts/api_key`: set the key in the
  plugin settings, or ask Claude to save it again.
- Tool titles and read-only / destructive annotations on every tool.
- Text returned by the Sprouts service is sanitized before Claude sees it.
- The skill explains what to do where the engine can't run (claude.ai chat).
- README lists everything the plugin runs, downloads, sends and stores, with example prompts and troubleshooting.

## 1.0.0 (2026-12-17)
- First release: Starter and Pro modules, file intake for Meta, Google Ads, TikTok, GA4, Shopify, Stripe and
  generic sheets, screenshot and connector rows, placement and creative fatigue flags, test planner.
