#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
umask 077

DURATION_MINUTES=20
INTERVAL_SECONDS=2
OUTPUT_DIR="/home/pi/Downloads"
INSTALL_DIR="/opt/zendure-controller"
DEFAULT_WEB_PORT=8080
BASE_URL="http://127.0.0.1:${DEFAULT_WEB_PORT}"
if [[ -f "$INSTALL_DIR/tools/deployment_contract.py" ]]; then
  resolved="$(python3 "$INSTALL_DIR/tools/deployment_contract.py" endpoint --target "$INSTALL_DIR" --json 2>/dev/null || true)"
  if [[ -n "$resolved" ]]; then
    resolved_port="$(python3 -c 'import json,sys; print(json.loads(sys.argv[1]).get("port",8080))' "$resolved" 2>/dev/null || echo 8080)"
    BASE_URL="http://127.0.0.1:${resolved_port}"
  fi
fi

usage() {
  cat <<'TXT'
Usage: collect_resync_diagnostics.sh [--minutes N] [--interval-seconds N] [--output-dir DIR]

Collects a bounded ZEC command-resync/MQTT freshness trace without stopping or
restarting services. The controller and MQTT command path are read-only from
this tool's perspective.
TXT
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --minutes) DURATION_MINUTES="$2"; shift 2 ;;
    --interval-seconds) INTERVAL_SECONDS="$2"; shift 2 ;;
    --output-dir) OUTPUT_DIR="$2"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage >&2; exit 2 ;;
  esac
done

[[ "$DURATION_MINUTES" =~ ^[0-9]+$ ]] || { echo "--minutes must be an integer" >&2; exit 2; }
[[ "$INTERVAL_SECONDS" =~ ^[0-9]+([.][0-9]+)?$ ]] || { echo "--interval-seconds must be numeric" >&2; exit 2; }

mkdir -p "$OUTPUT_DIR"
TS="$(date +%Y%m%d_%H%M%S)"
WORK="$OUTPUT_DIR/zec_resync_diag_${TS}"
ARCHIVE="${WORK}.tar.gz"
START_JOURNAL="$(date '+%Y-%m-%d %H:%M:%S')"
mkdir "$WORK"

python3 - "$WORK" "$DURATION_MINUTES" "$INTERVAL_SECONDS" "$BASE_URL" "$SCRIPT_DIR" <<'PYCODE'
import datetime as dt
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(sys.argv[5]).parent))
from tools.zec_support_bundle import fetch_diagnostic_json, http_snapshot, project_resync_status
work = Path(sys.argv[1])
duration_s = max(1.0, float(sys.argv[2]) * 60.0)
interval_s = max(0.5, float(sys.argv[3]))
base_url = sys.argv[4].rstrip("/")
events_url = base_url + "/operational-events?days=2&limit=1000&include_recovery_evidence=true"
http_snapshot(work, "operational_events_before", events_url)
end_at = time.monotonic() + duration_s

sample = 0
with (work / "status_samples.jsonl").open("w", encoding="utf-8", buffering=1) as out:
    while time.monotonic() < end_at:
        started = time.monotonic()
        sample += 1
        row = {"captured_at": dt.datetime.now().astimezone().isoformat(timespec="milliseconds"), "sample": sample}
        try:
            row.update(project_resync_status(fetch_diagnostic_json(base_url + "/status", timeout=3)))
            row["request_ok"] = True
        except Exception as exc:
            # Error bodies and arbitrary exception strings are not evidence.
            row.update({"request_ok": False, "request_error": type(exc).__name__})
        out.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
        remaining = interval_s - (time.monotonic() - started)
        if remaining > 0:
            time.sleep(remaining)
http_snapshot(work, "operational_events_after", events_url)
PYCODE

# Use journalctl's unambiguous local-time format. ISO strings containing T and
# a numeric UTC offset were rejected on the target Pi in the earlier helper.
journalctl -u zendure-controller.service --since "$START_JOURNAL" \
  --no-pager -o short-iso-precise > "$WORK/controller_journal.txt" 2>&1 || true

{
  echo "captured_from=$START_JOURNAL"
  echo "captured_to=$(date '+%Y-%m-%d %H:%M:%S')"
  echo
  free -h
  echo
  swapon --show --bytes
  echo
  vmstat 1 10
} > "$WORK/system_snapshot.txt" 2>&1 || true

# Reuse the shared redactor before publishing any archive; fail closed if it fails.
python3 - "$WORK" "$INSTALL_DIR/config.json" "$ARCHIVE" "$SCRIPT_DIR" <<'PYCODE'
import sys
from pathlib import Path
sys.path.insert(0, str(Path(sys.argv[4]).parent))
from tools.zec_support_bundle import (sanitize_work_tree, config_for_diagnostic_redaction,
                                      _secret_values_from_config, publish_resync_archive)
config = Path(sys.argv[2])
work = Path(sys.argv[1])
sanitize_work_tree(work, _secret_values_from_config(config), config_for_diagnostic_redaction(config))
publish_resync_archive(work, Path(sys.argv[3]))
PYCODE
rm -rf "$WORK"
echo "Fertig: $ARCHIVE"
ls -lh "$ARCHIVE"
