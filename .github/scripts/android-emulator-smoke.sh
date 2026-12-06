#!/usr/bin/env bash
set -euo pipefail

DEVICE="${ANDROID_SERIAL:-emulator-5554}"
PACKAGE="com.maalenex.moto"
ACTIVITY="$PACKAGE/.MainActivity"
APK="android/app/build/outputs/apk/debug/app-debug.apk"
ARTIFACT_DIR="artifacts/android-smoke"
LOG_FILE="$ARTIFACT_DIR/logcat.txt"
mkdir -p "$ARTIFACT_DIR"

adb_cmd() { adb -s "$DEVICE" "$@"; }

for attempt in $(seq 1 60); do
  state="$(adb devices | awk -v d="$DEVICE" '$1==d {print $2}')"
  boot="$(adb_cmd shell getprop sys.boot_completed 2>/dev/null | tr -d '\r' || true)"
  if [[ "$state" == "device" && "$boot" == "1" ]]; then break; fi
  if [[ "$attempt" == "60" ]]; then echo "FAIL: Android emulator did not finish booting"; exit 1; fi
  sleep 2
done

api_level="$(adb_cmd shell getprop ro.build.version.sdk | tr -d '\r')"
if [[ "$api_level" != "36" ]]; then
  echo "FAIL: expected Android 16 / API 36, found API $api_level"
  exit 1
fi

test -s "$APK"
adb_cmd install -r "$APK"
adb_cmd logcat -c
adb_cmd shell am force-stop "$PACKAGE"
adb_cmd shell am start -n "$ACTIVITY"

ready=false
for attempt in $(seq 1 60); do
  adb_cmd logcat -b all -d -v brief > "$LOG_FILE" 2>/dev/null || true
  if grep -F "WEBVIEW_RENDERER_RECOVERY_EXHAUSTED" "$LOG_FILE" >/dev/null; then
    echo "FAIL: Android WebView renderer recovery budget was exhausted"
    grep -F "WEBVIEW_RENDERER_" "$LOG_FILE" | tail -n 10
    exit 1
  fi
  renderer_exits="$(grep -c "WEBVIEW_RENDERER_GONE" "$LOG_FILE" || true)"
  renderer_recoveries="$(grep -c "WEBVIEW_RENDERER_RECOVERY attempt=" "$LOG_FILE" || true)"
  if [[ "$renderer_exits" -gt 1 || "$renderer_recoveries" -gt 1 ]]; then
    echo "FAIL: Android WebView renderer exceeded its single-recovery budget"
    grep -F "WEBVIEW_RENDERER_" "$LOG_FILE" | tail -n 10
    exit 1
  fi
  if [[ "$renderer_exits" -gt 0 && "$renderer_recoveries" -eq 0 ]]; then
    echo "FAIL: Android WebView renderer exited without a recovery action"
    grep -F "WEBVIEW_RENDERER_" "$LOG_FILE" | tail -n 10
    exit 1
  fi
  if grep -F "WEBVIEW_PAGE_FINISHED" "$LOG_FILE" | grep -F "appassets.androidplatform.net/assets/www/index.html" >/dev/null &&
     grep -F "WEBVIEW_JS_PROBE_JSON" "$LOG_FILE" >/dev/null; then
    ready=true
    break
  fi
  sleep 2
done

adb_cmd logcat -b all -d -v brief > "$LOG_FILE" 2>/dev/null || true
if [[ "$ready" != "true" ]]; then
  echo "FAIL: packaged WebView did not finish loading and emit its decoded document probe"
  tail -n 300 "$LOG_FILE"
  exit 1
fi

python3 - "$LOG_FILE" <<'PY'
import json
import re
import sys
from pathlib import Path

log = Path(sys.argv[1]).read_text(errors="replace")
records = []
page_finished = False
for line in log.splitlines():
    if "WEBVIEW_PAGE_FINISHED" in line and "appassets.androidplatform.net/assets/www/index.html" in line:
        page_finished = True
    marker = "WEBVIEW_JS_PROBE_JSON "
    if marker in line:
        records.append(line.split(marker, 1)[1])

if not page_finished:
    raise SystemExit("FAIL: packaged appassets document did not finish loading")
if len(records) != 1:
    raise SystemExit(f"FAIL: expected one native document probe, got {len(records)}")
payload = json.loads(records[0])
expected = {"schemaVersion", "readyState", "title", "rootPresent", "rootTextLength"}
if set(payload) != expected:
    raise SystemExit(f"FAIL: unexpected probe schema keys: {set(payload)}")
if payload["schemaVersion"] != 1 or payload["readyState"] != "complete":
    raise SystemExit(f"FAIL: document did not reach complete state: {payload}")
if payload["rootPresent"] is not True or not isinstance(payload["rootTextLength"], int) or payload["rootTextLength"] <= 0:
    raise SystemExit(f"FAIL: React root did not render meaningful content: {payload}")
if "WEBVIEW_MAIN_FRAME_ERROR" in log or "WEBVIEW_CSP_VIOLATION" in log or "FATAL EXCEPTION" in log:
    raise SystemExit("FAIL: WebView main-frame, CSP or native fatal error detected")
print("PASS: Android 16 (API 36) emulator booted")
print("PASS: packaged WebView loaded appassets document")
print(f"PASS: decoded document probe: {json.dumps(payload, separators=(',', ':'))}")
print("PASS: React root rendered non-empty application content")
print("PASS: no main-frame, CSP or fatal native error in smoke window")
PY
echo "PASS: $ACTIVITY launched and rendered on $DEVICE"
