# Multi-Market Landing Page QA Automation

Automatically checks localized campaign landing pages (one per market) for
common, high-risk errors — wrong currency symbol, unreplaced template tags,
inconsistent/wrong dates, broken links, wrong `lang` attribute, missing promo
code — and can run on a schedule (e.g. hourly) against live URLs, alerting
only when something **new** breaks.

## What's in this folder

```
market-qa-tool/
├── qa_rules.py                 the actual check logic (do not edit unless you're adding a new rule)
├── qa_checker_live.py          fetches URLs and runs the checks
├── run_hourly.sh               wrapper script for scheduling (cron)
├── sites_config.json           <-- YOU edit this: your real market URLs + rules per market
├── qa_demo.html                interactive browser demo — same 6 rules in JS, no server needed
├── README.md                   this file
└── selftest/
    ├── run_selftest.py         run this FIRST to verify everything works
    ├── sites_config.selftest.json
    └── qa_fixture/             4 sample pages with known, intentional errors
```

`qa_demo.html` is a single self-contained file — open it directly in any
browser (double-click it, or serve it via GitHub Pages) to click through
the sample markets and see pass/fail with the offending text highlighted
in the raw source. It reimplements the same 6 rules in JavaScript purely
for a zero-install way to look at how the checks work; it does not fetch
live URLs (browsers block that — see the note inside the file for why).

## Requirements

- Python 3.8 or newer, nothing else. No `pip install` needed — everything
  used is part of Python's standard library.
- Check you have it: `python3 --version`

---

## Step 1 — Verify it works on your machine (do this first)

Before pointing this at any real site, confirm the tool itself runs
correctly on your computer using the built-in sample pages:

```bash
cd market-qa-tool
python3 selftest/run_selftest.py
```

This will:
1. Start a temporary local web server (no internet needed) serving 4
   sample landing pages that have known, intentional errors planted in them.
2. Run the real checker against those local pages, exactly the way it will
   later run against your production sites.
3. Compare the result against the known correct answer.
4. Print `✅ SELF-TEST PASSED` or `❌ SELF-TEST FAILED`, then shut the
   local server down automatically.

Expected output ends with:
```
✅ PASS  US   — expected 0 issue(s), found 0
✅ PASS  DE   — expected 1 issue(s), found 1
✅ PASS  FR   — expected 3 issue(s), found 3
✅ PASS  AE   — expected 2 issue(s), found 2

✅ SELF-TEST PASSED — the tool is correctly installed and
   detecting the same known issues it was built to catch.
```

If you see `❌ SELF-TEST FAILED`, don't proceed to Step 2 — something in
the install is broken (wrong Python version, files got modified in
transfer, etc.). The failure output tells you exactly which market and
which check didn't match.

If port 8123 is busy on your machine, the script automatically tries
8124 and 8125 — no action needed.

---

## Step 2 — Point it at your real sites

Open `sites_config.json` (the one in the root folder, **not** the one
inside `selftest/`) and replace the placeholder URLs:

```json
"us": {
  "url": "https://REPLACE-ME.example.com/us",
  "expected_lang_prefix": "en",
  "currency_symbols": ["$"],
  "promo_code": "GIFT20",
  "campaign_year": 2025
}
```

Only change `url` per market unless the rules themselves changed (e.g. a
different promo code this campaign, or a market switched currency).

Test a single manual run against your real URLs:
```bash
python3 qa_checker_live.py sites_config.json
```
This creates/updates `qa_history.jsonl` (a running log of every check) and
writes the latest result to `qa_report_live.md`.

---

## Step 3 — Schedule it to run hourly

**Linux / macOS (cron)** — the most reliable option if this runs on a server:
```bash
chmod +x run_hourly.sh
crontab -e
```
Add this line (edit the path to match where you put this folder):
```
0 * * * * /path/to/market-qa-tool/run_hourly.sh >> /path/to/market-qa-tool/cron.log 2>&1
```
`0 * * * *` means "at the top of every hour." Cron takes it from there.

**Windows (Task Scheduler)**:
1. Open Task Scheduler → *Create Task*
2. Trigger: *Daily*, repeat task every *1 hour*
3. Action: run `python.exe` with argument
   `C:\path\to\market-qa-tool\qa_checker_live.py C:\path\to\market-qa-tool\sites_config.json`

**No access to cron / Task Scheduler** (e.g. just testing on a laptop)? Use
a simple loop instead — note this stops if the machine sleeps or restarts,
so it's only a stopgap, not for production:
```bash
while true; do
  python3 qa_checker_live.py sites_config.json
  sleep 3600
done
```

---

## How alerting works

Each run is compared against the previous run for the same market. Issues
are tagged:
- **🆕 NEW** — wasn't there last time, something just broke
- **↩️ recurring** — already known, still unresolved (won't spam you again)

`qa_checker_live.py` exits with code `1` if there are any NEW issues, and
`0` otherwise. `run_hourly.sh` uses this to only make noise when something
actually changed. To wire up real notifications (Slack, email, etc.), open
`run_hourly.sh` — there's a commented example for a Slack webhook near the
bottom; uncomment and add your webhook URL.

---

## What this does NOT decide on its own

- It only **flags** problems — it never edits a live page or blocks a
  release by itself. A person always makes the ship/fix decision.
- It only checks objective, rule-based facts (currency symbol, date
  consistency, placeholders, broken links, language tag, promo code
  presence). It does not judge tone, brand voice, or subjective quality —
  route that kind of review to a person.

## Weekly health check

Track the **false-negative rate**: any real bug a human found in
production that this tool didn't catch that week. If that stays near
zero as you add new markets/pages, the tool is keeping up. When you find
a bug it missed, add that page (or a minimal reproduction of the bug) to
`selftest/qa_fixture/` and extend `qa_rules.py` — that's how the checker
gets better over time instead of staying frozen at today's rule set.

## Known limitations (honest, not hidden)

- Currency/date/link checks are pattern-based (regex), not a full visual
  render — a genuinely novel phrasing could slip through. Treat it as a
  strong first pass, not a replacement for occasional human spot-checks.
- The broken-link check only flags obviously suspicious patterns (e.g.
  `-404` in a URL, empty hrefs) — it does not actually follow each link to
  confirm it returns 200. A production hardening step would add that.
- `qa_history.jsonl` grows indefinitely. Fine for a while; if it gets large,
  either rotate/archive it periodically or move history into a small
  database (SQLite is a quick upgrade path).
