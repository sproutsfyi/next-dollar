# Next Dollar

Next Dollar is a free Claude skill from [Sprouts](https://sprouts.fyi/next-dollar) that tells a small business or
growth marketer where their next marketing dollar should go. Give it your ad and sales exports; it ranks channels,
campaigns, ad sets, ads and placements by incremental cost per sale, chance of profit, ROAS, lifetime value and
contribution margin, and says how sure it is.

- **Starter** works from a few weeks of exports at any budget: break-even math, incrementality-adjusted results,
  ad set and placement drill-down, creative fatigue flags, budget concentration and a cheap test plan.
- **Pro** adds a Bayesian marketing mix model fitted on your computer. It switches on when your data passes its
  checks (about a year of history, about $5,000 a month in spend, about 50 conversions a week, two or more channels
  with real budget changes). You can ask for Pro anyway; the report then warns that it may be inaccurate.

Full guide: **https://sprouts.fyi/next-dollar**

## Install (Claude Code, Claude Desktop, Cowork)

Needs [uv](https://docs.astral.sh/uv/getting-started/installation/) (it installs Python and the engine for you).

```bash
/plugin marketplace add sproutsfyi/next-dollar
/plugin install next-dollar@sprouts-next-dollar
```

Then get a free API key at https://sprouts.fyi/auth/github and ask Claude:

> Use Next Dollar on my Meta and Shopify exports in ~/Downloads. Where should my next $1,000 go?

Try it first on the sample shop in `samples/` (simulated data for a fictional candle store).

## What it reads

Meta Ads Manager, Google Ads, TikTok Ads and GA4 CSV exports, Shopify order exports, Stripe payment exports, any
spreadsheet with date, channel and spend columns, screenshots (Claude reads the numbers and asks you to confirm),
and rows from a connected Meta Ads, Google Ads or GA4 connector. CSV, TSV and XLSX, up to 25 MB a file.

## Privacy

Your files are read on your computer. Names of campaigns, ad sets, ads and placements become one-way codes, and
customer emails are never read beyond a one-way code. Only weekly totals and anonymous summaries go to the Sprouts
decision service, which keeps no copy. See [PRIVACY.md](PRIVACY.md).

## Security

Files are checked before they are read (real file type, size, macros, zip bombs, unsafe XML), spreadsheet formulas
are neutralized, and text that looks like instructions to an AI is removed. See [SECURITY.md](SECURITY.md).

## License

Free to use. The software is proprietary: see [LICENSE](LICENSE). Copyright Sprouts Ventures.
