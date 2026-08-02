#!/usr/bin/env python3
"""
run_selftest.py — verifies this QA automation works correctly on YOUR
machine, using the same 4 sample pages it was originally built and
tested against. Run this once, right after downloading the tool,
BEFORE you configure it against real production URLs.

What it does, step by step:
  1. Starts a temporary local web server on http://localhost:8123,
     serving the sample pages in selftest/qa_fixture/.
  2. Runs qa_checker_live.py against those local URLs — the exact same
     code path that will later run against your real market sites.
  3. Compares what it found against the known, expected result.
  4. Prints a clear PASS / FAIL summary.
  5. Shuts the local server down and exits.

This does NOT touch the internet and does NOT need real site URLs.
It only proves the tool itself is correctly installed and working.

Run it with:
    python3 selftest/run_selftest.py
(from the market-qa-tool/ folder)
"""

import http.server
import socketserver
import threading
import subprocess
import sys
import os
import json
import time
import functools

PORT = 8123
SELFTEST_DIR = os.path.dirname(os.path.abspath(__file__))
FIXTURE_DIR = os.path.join(SELFTEST_DIR, "qa_fixture")
CONFIG_PATH = os.path.join(SELFTEST_DIR, "sites_config.selftest.json")
HISTORY_PATH = os.path.join(SELFTEST_DIR, "qa_history.selftest.jsonl")
REPORT_PATH = os.path.join(SELFTEST_DIR, "qa_report.selftest.md")
ROOT_DIR = os.path.dirname(SELFTEST_DIR)  # market-qa-tool/

# Known, expected result for the sample pages this tool ships with.
# If the checker's rules ever change on purpose, update this too.
EXPECTED_ISSUE_COUNT = {"us": 0, "de": 1, "fr": 3, "ae": 2}
EXPECTED_ISSUE_TYPES = {
    "de": {"currency_mismatch"},
    "fr": {"date_inconsistency", "unexpected_year", "broken_link"},
    "ae": {"currency_mismatch", "unreplaced_placeholder"},
}


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    """Same as SimpleHTTPRequestHandler, just without noisy access logs."""
    def log_message(self, fmt, *args):
        pass


class ReusableTCPServer(socketserver.TCPServer):
    # Lets us rebind immediately even if a previous (e.g. crashed) run
    # left the port in TIME_WAIT, instead of failing with "Address in use".
    allow_reuse_address = True


def start_local_server():
    handler = functools.partial(QuietHandler, directory=FIXTURE_DIR)
    last_err = None
    for port in (PORT, PORT + 1, PORT + 2):
        try:
            httpd = ReusableTCPServer(("localhost", port), handler)
            thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            thread.start()
            return httpd, port
        except OSError as e:
            last_err = e
    raise last_err


def main():
    print("=" * 60)
    print("QA AUTOMATION SELF-TEST")
    print("=" * 60)

    # Clean up any leftover files from a previous self-test run
    for p in (HISTORY_PATH, REPORT_PATH):
        if os.path.exists(p):
            os.remove(p)

    print(f"\n[1/4] Starting local test server (trying ports {PORT}-{PORT+2}) ...")
    try:
        httpd, port = start_local_server()
    except OSError as e:
        print(f"\n❌ Could not start local server: {e}")
        print(f"   Ports {PORT}-{PORT+2} all appear to be in use.")
        print("   Close whatever is using them and try again.")
        sys.exit(1)

    time.sleep(0.5)
    print(f"      Server is up on http://localhost:{port}, serving selftest/qa_fixture/")

    # Build the effective config pointing at whichever port we actually bound
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    for market in cfg:
        cfg[market]["url"] = cfg[market]["url"].replace(f":{PORT}/", f":{port}/")
    effective_config_path = os.path.join(SELFTEST_DIR, "sites_config.selftest.effective.json")
    with open(effective_config_path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)

    print("\n[2/4] Running qa_checker_live.py against the local test pages...")
    result = subprocess.run(
        [sys.executable, "qa_checker_live.py", effective_config_path, HISTORY_PATH, REPORT_PATH],
        cwd=ROOT_DIR, capture_output=True, text=True
    )
    httpd.shutdown()
    httpd.server_close()
    if os.path.exists(effective_config_path):
        os.remove(effective_config_path)

    if result.returncode not in (0, 1):
        print("\n❌ FAIL — the checker script crashed instead of completing normally.")
        print(result.stdout)
        print(result.stderr)
        sys.exit(1)

    print("      Checker finished. Full output written to selftest/qa_report.selftest.md")

    print("\n[3/4] Verifying the result against the known expected outcome...")
    actual = {}
    with open(HISTORY_PATH, "r", encoding="utf-8") as f:
        for line in f:
            rec = json.loads(line)
            actual[rec["market"]] = rec["issues"]

    all_ok = True
    for market, expected_count in EXPECTED_ISSUE_COUNT.items():
        issues = actual.get(market, [])
        found_types = {i["type"] for i in issues}
        expected_types = EXPECTED_ISSUE_TYPES.get(market, set())

        count_ok = len(issues) == expected_count
        types_ok = expected_types.issubset(found_types)
        ok = count_ok and types_ok

        status = "✅ PASS" if ok else "❌ FAIL"
        print(f"      {status}  {market.upper():4s} — expected {expected_count} issue(s), found {len(issues)}")
        if not ok:
            all_ok = False
            print(f"             expected types: {sorted(expected_types) or '(none)'}")
            print(f"             found types:    {sorted(found_types) or '(none)'}")

    print("\n[4/4] Result:")
    if all_ok:
        print("      ✅ SELF-TEST PASSED — the tool is correctly installed and")
        print("         detecting the same known issues it was built to catch.")
        print("\n      Next step: open sites_config.json (NOT the selftest one)")
        print("      and replace the placeholder URLs with your real market")
        print("      site URLs. See README.md for scheduling instructions.")
    else:
        print("      ❌ SELF-TEST FAILED — something is not behaving as expected.")
        print("         Check that qa_rules.py and qa_checker_live.py were not")
        print("         modified, and that selftest/qa_fixture/*.html are intact.")

    # cleanup selftest artifacts so they don't get mistaken for real data
    for p in (HISTORY_PATH,):
        if os.path.exists(p):
            os.remove(p)

    sys.exit(0 if all_ok else 1)


if __name__ == "__main__":
    main()
