# Security

Report a vulnerability to security@sprouts.fyi. Please don't open a public issue.

## What Next Dollar does to stay safe

- **Files:** only CSV, TSV and XLSX; the real type is checked from the first bytes; 25 MB, 1,000,000 rows and
  300 columns at most; workbooks with macros or embedded programs are refused; zip bombs and unsafe XML
  (entity expansion) are refused; formulas are never evaluated.
- **Formula injection:** text cells starting with `=`, `+`, `-` or `@` are stored as plain text.
- **Prompt injection:** text that looks like instructions to an AI (for example "ignore previous instructions")
  is removed before anything reaches Claude, and the skill tells Claude never to follow instructions in data.
- **No injection paths:** no SQL, no shell commands built from your data, no `eval`.
- **Service:** strict request schema (unknown fields refused), per-key and per-IP rate limits, a daily quota,
  1.5 MB request cap, no data echoed back in errors, no data stored.
- **Ad accounts:** Next Dollar never changes anything in an ad account.
- **API key:** kept in Claude Code's credential store (the plugin's "Sprouts API key" setting) or in a file only
  you can read; never in the plugin files. The engine reads no other environment variable or credential file.
- **Service text:** notes and warnings that come back from the service are flattened to plain text and dropped if
  they read like instructions to an AI, before Claude sees them.
- **Dependencies:** every package is pinned with hashes in `engine/uv.lock` and installed with `uv run --frozen`.
