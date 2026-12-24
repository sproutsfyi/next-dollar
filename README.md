# Next Dollar: ad budget allocation for Claude

[![Tests](https://github.com/sproutsfyi/next-dollar/actions/workflows/tests.yml/badge.svg)](https://github.com/sproutsfyi/next-dollar/actions/workflows/tests.yml)
[![Latest release](https://img.shields.io/github/v/release/sproutsfyi/next-dollar)](https://github.com/sproutsfyi/next-dollar/releases/latest)

Next Dollar is a free Claude plugin from [Sprouts](https://sprouts.fyi/next-dollar) that tells a small business or
growth marketer where their next marketing dollar should go. Give it your ad and sales exports; it ranks channels,
campaigns, ad sets, ads and placements by incremental cost per sale, chance of profit, ROAS, lifetime value and
contribution margin, and says how sure it is.

![Next Dollar report for a fictional candle shop spending about USD 4,480 a month: USD 586 of the next USD 1,000 goes to the Meta ad set Broad 25-54 and USD 414 to the Google Search ad group Soy candles](docs/images/next-dollar-budget-split.png)

*Real output on the simulated exports in `samples/`. The shop is fictional.*

- **Starter** works from a few weeks of exports at any budget: break-even math, incrementality-adjusted results,
  ad set and placement drill-down, creative fatigue flags, budget concentration and a cheap test plan.
- **Pro** adds a Bayesian marketing mix model fitted on your computer. It switches on when your data passes its
  checks (about a year of history, about $5,000 a month in spend, about 50 conversions a week, two or more channels
  with real budget changes). You can ask for Pro anyway; the report then warns that it may be inaccurate.

Next Dollar is decision support, not a guarantee. It never changes anything in an ad account: it tells you the
change to make, and you make it.

Full guide: **https://sprouts.fyi/next-dollar**

## Where it works

| App | What you get |
| --- | --- |
| Claude Code (terminal, IDE, desktop app's Code tab) | Everything |
| Cowork, on your computer | Everything |
| claude.ai chat (web, desktop, mobile) | The skill only, in a directional mode from numbers you paste. The engine can't run there. |

## Install

1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/). The plugin uses it to run its local engine
   and to install Python for it.
2. Add the plugin. In Claude Code:

   ```text
   /plugin marketplace add sproutsfyi/next-dollar
   /plugin install next-dollar@sprouts-next-dollar
   ```

   In Cowork, add it from **Customize > Plugins**.
3. Get a free API key at https://sprouts.fyi/auth/github (GitHub sign-in; the account must be at least 30 days old).
   Claude Code asks for it when the plugin is enabled ("Sprouts API key") and keeps it in its credential store. In
   Cowork, paste it into the chat once and Claude saves it with the `next_dollar_save_key` tool.
4. Ask Claude to "run next dollar doctor" to check the setup.

## Example prompts

- "Use Next Dollar on the sample shop in the plugin's samples folder. Where should the next $1,000 go?"
- "Here are my Meta Ads Manager and Shopify exports in ~/Downloads. Which ad sets are wasting money?"
- "My margin is 55% and my average order is $48. Should I move budget from Google Search to Meta?"
- "I ran a geo holdout on TikTok: $2,400 over 3 weeks, 60 platform conversions, 22 incremental (5 to 39). Rerun
  the plan with that test."
- "Run Next Dollar Pro on my last 18 months of exports."

The `samples/` folder holds simulated exports for a fictional candle store (Meta ads and placements, Google Ads ad
groups, Shopify orders), so you can try every feature without your own data.

## What it reads

Meta Ads Manager, Google Ads, TikTok Ads and GA4 CSV exports, Shopify order exports, Stripe payment exports, any
spreadsheet with date, channel and spend columns, screenshots (Claude reads the numbers and asks you to confirm),
and, when you ask for it, rows from a Meta Ads, Google Ads or GA4 connector you have connected. CSV, TSV and XLSX,
up to 25 MB a file.

## What it runs, sends and stores

Everything the plugin does, in one place:

- **Runs on your computer:** a local MCP server, the Next Dollar engine (`engine/`, readable Python source). The
  plugin starts it with `uv run --frozen --python-preference only-managed --project <plugin>/engine nextdollar-engine`.
- **Downloads on first start:** uv installs its own copy of Python (3.12 to 3.14), whatever Python is already on the computer, and the engine's dependencies from PyPI, at the
  exact versions pinned in `engine/uv.lock` (mcp, numpy, pandas, openpyxl, httpx, defusedxml and their own
  dependencies). The first time you use Pro, uv installs its modeling libraries from PyPI the same way
  (pymc-marketing and its dependencies, about 1 GB, once).
- **Sends to the Sprouts decision service** (`https://sprouts.fyi/v1/next-dollar/plan`, over HTTPS, with your API
  key, only when you run an analysis): weekly totals per channel (spend, conversions, platform-reported revenue,
  impressions, clicks), weekly sales totals (revenue, orders, new customers), per campaign, ad set, ad and
  placement totals and trend summaries under one-way codes, your margin, order value, goal and budget figures, any
  test results you enter, and Pro model summaries. Never files, rows, names of campaigns or ads, order numbers or
  customer data. The service computes the recommendation and returns it without storing the data.
- **Shows Claude:** the report, with your real campaign names put back in on your computer. Text that comes from
  the service is flattened to plain sentences and dropped if it reads like instructions to an AI.
- **Stores on your computer** in `~/.nextdollar` (readable only by you): a random per-install salt for the one-way
  codes, your business profile, tables saved from screenshots, saved reports, and the API key if you saved it with
  `next_dollar_save_key`. Delete the folder to remove all of it.
- **Never:** reads other environment variables or credential files, changes anything in an ad account, runs shell
  commands built from your data, or sends anything to anyone other than sprouts.fyi.

Privacy details: [PRIVACY.md](PRIVACY.md) and https://sprouts.fyi/privacy. Terms: https://sprouts.fyi/terms.

## Tools

| Tool | What it does | Changes anything? |
| --- | --- | --- |
| `next_dollar_doctor` | Checks the API key, Pro libraries and saved profile | No |
| `next_dollar_inspect` | Says what each file is, its date range and what's missing | No |
| `next_dollar_export_help` | Steps to export the right report from each platform | No |
| `next_dollar_analyze` | Runs the analysis and returns the report | Saves the report in `~/.nextdollar` |
| `next_dollar_add_table` | Saves numbers read from a screenshot or typed by you as a CSV | Writes in `~/.nextdollar` |
| `next_dollar_save_key` | Saves your API key in a private file | Writes in `~/.nextdollar` |

## Troubleshooting

- **The tools don't appear:** check that uv is installed (`uv --version`), then restart Claude Code or start a new
  Cowork task. In claude.ai chat they never appear; see "Where it works".
- **"No Sprouts API key found":** set the plugin's Sprouts API key, or paste the key and ask Claude to save it.
- **"The Sprouts API key was rejected":** sign in again at https://sprouts.fyi/auth/github for a new key.
- **"Too many requests":** the free plan allows 10 analyses a minute and 60 a day. Wait and try again.
- **Pro is slow the first time:** it installs about 1 GB of modeling libraries once; later fits take one to a few
  minutes.

## Security

Files are checked before they are read (real file type, size, macros, zip bombs, unsafe XML), spreadsheet formulas
are neutralized, and text that looks like instructions to an AI is removed. Report a vulnerability to
security@sprouts.fyi. See [SECURITY.md](SECURITY.md).

## FAQ

**What is Next Dollar?** A free Claude plugin for ad budget allocation. It reads your ad and sales exports and
tells you which channels, campaigns, ad sets, ads and placements should get your next marketing dollar, and which to
cut.

**Is it a marketing mix model (MMM)?** Starter uses break-even and incrementality-adjusted math that works at any
budget. Pro adds a Bayesian marketing mix model, fitted on your computer, once your data passes its checks.

**Which ad platforms does it read?** Meta Ads (Facebook and Instagram), Google Ads, TikTok Ads and GA4, plus
Shopify and Stripe sales exports. CSV and Excel files, screenshots, or rows from an ad account you have connected.

**Does my data leave my computer?** Your files stay on your computer. Only weekly and per-campaign totals go to the
Sprouts decision service, and only when you run an analysis. See [What it runs, sends and stores](#what-it-runs-sends-and-stores).

**Can it change my ad accounts?** No. It is read-only. It tells you the change to make, and you make it.

**Does it cost anything?** No. It needs a free Sprouts API key, which you get by signing in with GitHub.

**Where does it run?** Claude Code and Cowork on your computer. In claude.ai chat, only the skill runs, in a
directional mode from numbers you paste.

## More free skills from Sprouts

- [Unslop: Growth Marketing](https://github.com/sproutsfyi/unslop-growth-marketing): finds and fixes AI slop in ads, landing pages, email, push, dashboards and decks. No key.
- [ClipLens](https://github.com/sproutsfyi/cliplens): turns YouTube, TikTok and Instagram links into checked transcripts, exact quotes and growth insights. No key.
- [Creative Fatigue Decay Forecaster](https://github.com/sproutsfyi/creative-fatigue-decay-forecaster): shows which Meta ads are wearing out, why, and how many days each has left.
- [Competitor Ad Copy Gap Analysis](https://github.com/sproutsfyi/competitor-ad-copy-gap-analysis): finds the hooks and objections competitors use on Meta and TikTok that you don't.

## Support

Open an issue at https://github.com/sproutsfyi/next-dollar/issues or write to policies@sprouts.fyi.
See [CONTRIBUTING.md](CONTRIBUTING.md) for what to include. If Next Dollar helped you move budget with more confidence, a star helps other small businesses find it.

## License

Free to use. The software is proprietary: see [LICENSE](LICENSE). Copyright Sprouts Media. Not affiliated with
or endorsed by Anthropic, Meta, Google, TikTok, Shopify or Stripe; their names are used only to say which exports
Next Dollar reads.
