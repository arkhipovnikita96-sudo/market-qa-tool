#!/usr/bin/env bash
# run_hourly.sh — wrapper for cron. Logs each run with a timestamped line
# and only makes noise (non-zero exit / log entry marked ALERT) when
# qa_checker_live.py reports genuinely NEW issues.
#
# Setup (Linux/macOS): run `crontab -e` and add:
#   0 * * * * /path/to/qa_tool/run_hourly.sh >> /path/to/qa_tool/cron.log 2>&1
# That runs it at the top of every hour.

cd "$(dirname "$0")" || exit 1

python3 qa_checker_live.py sites_config.json
STATUS=$?

if [ "$STATUS" -ne 0 ]; then
    echo "[$(date -u +%Y-%m-%dT%H:%M:%SZ)] ALERT: new QA issue(s) found — see qa_report_live.md"
    # Hook your notification here, e.g.:
    #   curl -X POST -H 'Content-type: application/json' \
    #     --data "{\"text\":\"QA alert — new landing page issue(s) found\"}" \
    #     "$SLACK_WEBHOOK_URL"
else
    echo "[$(date -u +%Y-%m-%dT%H:%M:%SZ)] OK: no new issues."
fi

exit $STATUS
