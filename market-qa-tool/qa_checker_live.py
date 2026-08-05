#!/usr/bin/env python3
"""
qa_checker_live.py — fetches live market landing pages by URL and runs
the same QA rules as the local-file checker (qa_rules.py).

Designed to be run on a schedule (e.g. hourly via cron). Each run is
appended to qa_history.jsonl, and the report highlights which issues
are NEW since the previous run for that market vs RECURRING (already
known, still unresolved) — so an hourly cron job doesn't spam the same
finding 24 times a day.

Usage:
    python3 qa_checker_live.py sites_config.json [history_file] [report_file]

    sites_config.json  required. Same as market_config.json, but each
                        market entry has a "url" field instead of a
                        local file path.
    history_file        optional. Defaults to qa_history.jsonl.
                        Override this to keep a self-test run's history
                        separate from production history.
    report_file          optional. Defaults to qa_report_live.md.

Exit code: 0 if no NEW issues this run, 1 if there are NEW issues
(useful for cron: `... || mail -s "QA alert" you@company.com`).
"""

import re
import sys
import json
import time
import urllib.request
import urllib.error
from datetime import datetime, timezone

from qa_rules import check_html

TIMEOUT_SECONDS = 10
USER_AGENT = "Mozilla/5.0 (compatible; MarketQA-Bot/1.0)"


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as resp:
            status = resp.status
            charset = resp.headers.get_content_charset() or "utf-8"
            body = resp.read().decode(charset, errors="replace")
            return status, body, None
    except urllib.error.HTTPError as e:
        return e.code, "", f"HTTP {e.code}: {e.reason}"
    except urllib.error.URLError as e:
        return None, "", f"Unreachable: {e.reason}"
    except Exception as e:
        return None, "", f"Fetch error: {e}"


def issue_signature(issue):
    """Stable key to compare issues across runs (type + detail text)."""
    return f"{issue['type']}::{issue['detail']}"


def load_last_run(history_file, market):
    """Return the most recent previous set of issues for this market, if any."""
    try:
        with open(history_file, "r", encoding="utf-8") as f:
            last = None
            for line in f:
                rec = json.loads(line)
                if rec["market"] == market:
                    last = rec
            return last
    except FileNotFoundError:
        return None


def append_history(history_file, record):
    with open(history_file, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def run(config_path, history_file="qa_history.jsonl", report_file="qa_report_live.md"):
    with open(config_path, "r", encoding="utf-8") as f:
        config = json.load(f)

    timestamp = datetime.now(timezone.utc).isoformat()
    any_new_issues = False
    report_lines = [f"# Live QA run — {timestamp}\n"]

    for market, cfg in config.items():
        url = cfg.get("url")
        if not url:
            report_lines.append(f"\n## {market.upper()}\n- WARNING: no URL configured, skipped.")
            continue

        status, html, err = fetch(url)

        if err:
            issues = [{"type": "site_unreachable", "severity": "high",
                       "detail": f"{err} (url: {url})"}]
        elif status and status >= 400:
            issues = [{"type": "site_http_error", "severity": "high",
                       "detail": f"HTTP {status} from {url}"}]
        else:
            issues = check_html(html, market, cfg)

        prev = load_last_run(history_file, market)
        prev_sigs = {issue_signature(i) for i in prev["issues"]} if prev else set()
        curr_sigs = {issue_signature(i) for i in issues}
        new_sigs = curr_sigs - prev_sigs

        append_history(history_file, {"market": market, "timestamp": timestamp, "url": url, "issues": issues})

        report_lines.append(f"\n## {market.upper()}  ({url})")
        if not issues:
            report_lines.append("- PASS: No issues detected.")
        for iss in issues:
            tag = "NEW" if issue_signature(iss) in new_sigs else "RECURRING"
            report_lines.append(f"- **[{iss['severity'].upper()}] {iss['type']}** ({tag}) — {iss['detail']}")
            if issue_signature(iss) in new_sigs:
                any_new_issues = True

    report_text = "\n".join(report_lines)
    with open(report_file, "w", encoding="utf-8") as f:
        f.write(report_text)
    print(report_text)

    return 1 if any_new_issues else 0


if __name__ == "__main__":
    cfg_path = sys.argv[1] if len(sys.argv) > 1 else "sites_config.json"
    hist_path = sys.argv[2] if len(sys.argv) > 2 else "qa_history.jsonl"
    rep_path = sys.argv[3] if len(sys.argv) > 3 else "qa_report_live.md"
    sys.exit(run(cfg_path, hist_path, rep_path))
