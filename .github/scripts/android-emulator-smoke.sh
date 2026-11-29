#!/bin/sh
set -eu

DEVICE="${ANDROID_SERIAL:-emulator-5554}"
APK="android/app/build/outputs/apk/debug/app-debug.apk"
PACKAGE="com.maalenex.moto"
ACTIVITY="$PACKAGE/.MainActivity"
ARTIFACT_DIR="artifacts/android-smoke"
LOG_FILE="$ARTIFACT_DIR/logcat.txt"
EVIDENCE_FILE="$ARTIFACT_DIR/evidence.txt"

mkdir -p "$ARTIFACT_DIR"

adb_cmd() {
  adb -s "$DEVICE" "$@"
}

capture_diagnostics() {
  adb_cmd logcat -b all -d -v brief -t 5000 > "$LOG_FILE" 2>&1 || true
  tail -n 2000 "$LOG_FILE" > "$ARTIFACT_DIR/logcat-bounded.txt" 2>/dev/null || true
  {
    echo "DEVICE=$DEVICE"
    echo "PACKAGE=$PACKAGE"
    echo "CAPTURED_AT_UTC=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    echo "--- app pid ---"
    adb_cmd shell pidof "$PACKAGE" 2>&1 || true
    echo "--- resumed activity ---"
    adb_cmd shell dumpsys activity activities 2>&1 | grep -E 'mResumedActivity|topResumedActivity|Resumed:' || true
    echo "--- connectivity state ---"
    adb_cmd shell dumpsys connectivity 2>&1 | grep -E -C 2 'VALIDATED|INTERNET|WIFI|CELLULAR|NetworkAgentInfo|NetworkCapabilities' | tail -n 160 || true
    echo "--- IP routes ---"
    adb_cmd shell ip -4 route show table all 2>&1 || true
    adb_cmd shell ip -6 route show table all 2>&1 || true
    echo "--- DNS resolver ---"
    adb_cmd shell dumpsys dnsresolver 2>&1 | tail -n 100 || true
    echo "--- DNS properties and private DNS mode ---"
    adb_cmd shell getprop 2>&1 | grep -E 'net\.dns[0-9]+' || true
    adb_cmd shell settings get global private_dns_mode 2>&1 || true
    adb_cmd shell settings get global private_dns_specifier 2>&1 || true
  } >> "$EVIDENCE_FILE"
}

diagnose() {
  echo "::error::Android emulator readiness or WebView probe verification failed"
  echo "--- adb version ---"
  adb version 2>&1 || true
  echo "--- adb devices -l ---"
  adb devices -l 2>&1 || true
  echo "--- emulator processes ---"
  ps aux 2>&1 | grep -E '[e]mulator|[q]emu' || true
  echo "--- boot properties ---"
  adb_cmd shell getprop sys.boot_completed 2>&1 || true
  echo "--- recent Android logcat ---"
  capture_diagnostics
  tail -n 300 "$ARTIFACT_DIR/logcat-bounded.txt" 2>/dev/null || true
}

trap 'status=$?; if [ "$status" -ne 0 ]; then diagnose; fi; exit "$status"' 0

echo "Waiting for $DEVICE to be online and fully booted"
ready=false
attempt=0
while [ "$attempt" -lt 60 ]; do
  state="$(adb devices 2>/dev/null | awk -v d="$DEVICE" '$1==d {print $2}' || true)"
  if [ "$state" = "device" ]; then
    boot="$(adb_cmd shell getprop sys.boot_completed 2>/dev/null | tr -d '\r' || true)"
    if [ "$boot" = "1" ]; then
      ready=true
      break
    fi
  fi
  attempt=$((attempt + 1))
  sleep 2
done
if [ "$ready" != "true" ]; then
  echo "Emulator did not become ready"
  exit 1
fi

# Emulator images can boot with Wi-Fi/data disabled or airplane mode retained.
# Explicitly restore connectivity before testing a WebView that must reach the
# pinned MapLibre CDN and OpenFreeMap tile origin. Preserve network diagnostics
# so an infrastructure failure is distinguishable from an application defect.
echo "Restoring Android emulator network connectivity"
adb_cmd shell settings put global airplane_mode_on 0 2>&1 || true
adb_cmd shell cmd connectivity airplane-mode disable 2>&1 || true
adb_cmd shell svc wifi enable 2>&1 || true
adb_cmd shell svc data enable 2>&1 || true
adb_cmd shell settings put global wifi_on 1 2>&1 || true
sleep 10
echo "--- emulator connectivity after network restore ---"
adb_cmd shell dumpsys connectivity 2>&1 | grep -E -C 2 'VALIDATED|INTERNET|WIFI|CELLULAR|NetworkAgentInfo|NetworkCapabilities' | tail -n 160 || true
echo "--- emulator IP routes ---"
adb_cmd shell ip -4 route show table all 2>&1 || true
adb_cmd shell ip -6 route show table all 2>&1 || true
echo "--- emulator DNS resolver ---"
adb_cmd shell dumpsys dnsresolver 2>&1 | tail -n 100 || true
echo "--- emulator DNS properties and private DNS mode ---"
adb_cmd shell getprop 2>&1 | grep -E 'net\.dns[0-9]+' || true
adb_cmd shell settings get global private_dns_mode 2>&1 || true
adb_cmd shell settings get global private_dns_specifier 2>&1 || true
CONNECTIVITY_SNAPSHOT="$(adb_cmd shell dumpsys connectivity 2>&1 || true)"
if ! printf '%s\n' "$CONNECTIVITY_SNAPSHOT" | grep -q 'VALIDATED' ||
   ! printf '%s\n' "$CONNECTIVITY_SNAPSHOT" | grep -q 'INTERNET'; then
  echo "Emulator network is not validated for Internet access after restoration"
  exit 1
fi
echo "PASS: emulator network exposes INTERNET and VALIDATED capabilities"

adb_cmd shell input keyevent 82
adb_cmd shell settings put global window_animation_scale 0
adb_cmd shell settings put global transition_animation_scale 0
adb_cmd shell settings put global animator_duration_scale 0
test -s "$APK"
adb_cmd install -r "$APK"

# Establish a clean evidence window before launching this exact APK.
adb_cmd logcat -c
adb_cmd shell am force-stop "$PACKAGE"
adb_cmd shell am start -n "$ACTIVITY"

launched=false
attempt=0
APP_PID=""
while [ "$attempt" -lt 60 ]; do
  activity_state="$(adb_cmd shell dumpsys activity activities 2>/dev/null | grep -E 'mResumedActivity|topResumedActivity|Resumed:' || true)"
  APP_PID="$(adb_cmd shell pidof "$PACKAGE" 2>/dev/null | tr -d '\r' || true)"
  if printf '%s\n' "$activity_state" | grep -F "$PACKAGE" | grep -F 'MainActivity' >/dev/null 2>&1 &&
     [ -n "$APP_PID" ]; then
    launched=true
    echo "Confirmed resumed activity: $activity_state"
    echo "APP_PID=$APP_PID" | tee -a "$EVIDENCE_FILE"
    break
  fi
  attempt=$((attempt + 1))
  sleep 2
done
if [ "$launched" != "true" ]; then
  echo "MainActivity did not become the resumed foreground activity within 120 seconds"
  exit 1
fi

webview_ready=false
attempt=0
while [ "$attempt" -lt 45 ]; do
  adb_cmd logcat -b all -d -v brief > "$ARTIFACT_DIR/logcat-live.txt" 2>/dev/null || true
  if grep -F "MaaleNexWebView" "$ARTIFACT_DIR/logcat-live.txt" | grep -F "WEBVIEW_PAGE_FINISHED" >/dev/null 2>&1 &&
     grep -F "MaaleNexWebView" "$ARTIFACT_DIR/logcat-live.txt" | grep -F "WEBVIEW_JS_PROBE_JSON" >/dev/null 2>&1 &&
     grep -F "MaaleNexWebView" "$ARTIFACT_DIR/logcat-live.txt" | grep -F "WEBVIEW_MAP_RUNTIME_JSON" >/dev/null 2>&1; then
    webview_ready=true
    break
  fi
  attempt=$((attempt + 1))
  sleep 2
done
if [ "$webview_ready" != "true" ]; then
  echo "WebView page load or decoded JavaScript probe did not complete"
  exit 1
fi

capture_diagnostics
python3 - "$ARTIFACT_DIR/logcat-live.txt" "$ARTIFACT_DIR/logcat-bounded.txt" "$APP_PID" "$ARTIFACT_DIR/probe.json" <<'PY'
import json
import re
import sys
from pathlib import Path

full_log = Path(sys.argv[1]).read_text(errors="replace")
pid = sys.argv[3]
probe_path = Path(sys.argv[4])
summary = Path(__import__("os").environ["GITHUB_STEP_SUMMARY"]) if __import__("os").environ.get("GITHUB_STEP_SUMMARY") else None

def fail(message):
    print(f"FAIL: {message}")
    if summary:
        with summary.open("a", encoding="utf-8") as stream:
            stream.write(f"- **FAIL**: {message}\n")
    raise SystemExit(1)

# Android logcat brief format includes the emitting process PID.
pid_marker = re.compile(rf"\(\s*{re.escape(pid)}\)\s*:")
records = []
page_finished = False
for line in full_log.splitlines():
    if not pid_marker.search(line):
        continue
    if "WEBVIEW_PAGE_FINISHED" in line and "https://appassets.androidplatform.net/assets/www/index.html" in line:
        page_finished = True
    marker = "WEBVIEW_JS_PROBE_JSON "
    if marker in line:
        records.append((line, line.split(marker, 1)[1]))

if not page_finished:
    fail("expected packaged-document WEBVIEW_PAGE_FINISHED evidence missing for app PID")
if len(records) != 1:
    fail(f"expected exactly one decoded probe record for app PID; observed {len(records)}")

original_line, raw_json = records[0]
try:
    payload = json.loads(raw_json)
except Exception as error:
    fail(f"decoded probe payload is not valid JSON ({type(error).__name__})")

expected = {"schemaVersion", "readyState", "title", "rootPresent", "rootTextLength"}
if not isinstance(payload, dict) or set(payload) != expected:
    fail("probe object keys do not exactly match the version-1 schema")
if type(payload["schemaVersion"]) is not int or payload["schemaVersion"] != 1:
    fail("schemaVersion must be integer 1")
if payload["readyState"] != "complete" or type(payload["readyState"]) is not str:
    fail('readyState must be the string "complete"')
if type(payload["title"]) is not str:
    fail("title must be a string")
if type(payload["rootPresent"]) is not bool or payload["rootPresent"] is not True:
    fail("rootPresent must be boolean true")
if type(payload["rootTextLength"]) is not int or payload["rootTextLength"] <= 0:
    fail("rootTextLength must be a positive integer")

# Restrict WebView assertions to records emitted by this app process.
# The workflow log also echoes this script, so scanning full_log would match
# the assertion strings in the script itself and create a false positive.
app_log = "\\n".join(line for line in full_log.splitlines() if pid_marker.search(line))
for forbidden, label in (
    ("WEBVIEW_MAIN_FRAME_ERROR", "main-frame load error"),
    ("WEBVIEW_RENDERER_GONE", "WebView renderer loss"),
    ("FATAL EXCEPTION", "fatal Android exception"),
    ("WEBVIEW_CSP_VIOLATION", "Content Security Policy violation"),
):
    if forbidden in app_log:
        fail(f"{label} detected during smoke window")
for line in full_log.splitlines():
    if pid in line and (
        "has died" in line or "am_proc_died" in line or "Process died" in line
    ):
        fail("app process-death event detected during smoke window")

# Persist and summarize the exact JSON text emitted by native code, without re-serialization.
probe_path.write_text(raw_json + "\n", encoding="utf-8")
print("PASS: WEBVIEW_PAGE_FINISHED for the packaged document")
print(f"PASS: exactly one decoded probe record from app PID {pid}")
print(f"WEBVIEW_JS_PROBE_JSON {raw_json}")
# The map probe is emitted by the real Android WebView after the real
# MapLibre renderer has loaded OpenFreeMap vector tiles and exercised a marker
# selection plus a map zoom interaction. No provider key is involved.
map_marker = "WEBVIEW_MAP_RUNTIME_JSON "
map_records = [
    (line, line.split(map_marker, 1)[1])
    for line in full_log.splitlines()
    if pid_marker.search(line) and map_marker in line
]
if len(map_records) != 1:
    fail(f"expected exactly one MapLibre runtime probe from app PID; observed {len(map_records)}")
try:
    map_payload = json.loads(map_records[0][1])
except Exception as error:
    fail(f"MapLibre runtime probe was not valid JSON ({type(error).__name__})")
map_expected = {
    "schemaVersion", "status", "mapLibreLoaded", "mapCanvasPresent",
    "styleLoaded", "vectorSourceCount", "vectorTilesLoaded", "markerCount",
    "interactionCount", "selectedLocation", "errorMessage",
}
if not isinstance(map_payload, dict) or set(map_payload) != map_expected:
    fail("MapLibre runtime probe keys did not match schema version 2")
if type(map_payload["schemaVersion"]) is not int or map_payload["schemaVersion"] != 3:
    fail("MapLibre runtime probe schemaVersion must be integer 3")
if type(map_payload["errorMessage"]) is not str:
    fail("MapLibre runtime errorMessage must be a string")
if map_payload["status"] != "ready":
    fail(f"MapLibre passenger map did not reach ready state: {map_payload['status']}; detail={map_payload['errorMessage']}")
for field in ("mapLibreLoaded", "mapCanvasPresent", "styleLoaded", "vectorTilesLoaded"):
    if type(map_payload[field]) is not bool or map_payload[field] is not True:
        fail(f"MapLibre runtime {field} must be boolean true")
for field, minimum in (("vectorSourceCount", 1), ("markerCount", 4), ("interactionCount", 1)):
    if type(map_payload[field]) is not int or map_payload[field] < minimum:
        fail(f"MapLibre runtime {field} must be an integer >= {minimum}")
if type(map_payload["selectedLocation"]) is not str or not map_payload["selectedLocation"]:
    fail("MapLibre marker interaction did not select a location")
if "WEBVIEW_MAPLIBRE_CONSOLE_ERROR" in app_log:
    fail("MapLibre, WebGL or OpenFreeMap reported a console error")
print("PASS: MapLibre GL JS initialized in the Android WebView")
print("PASS: Liberty style loaded from OpenFreeMap")
print(f"PASS: {map_payload['vectorSourceCount']} OpenFreeMap vector source(s) loaded")
print("PASS: visible vector tiles reached the loaded/idle state")
print(f"PASS: {map_payload['markerCount']} Ethiopian test markers rendered")
print(f"PASS: marker click selected {map_payload['selectedLocation']}")
print("PASS: MapLibre zoom interaction completed")
print(f"WEBVIEW_MAP_RUNTIME_JSON {json.dumps(map_payload, separators=(',', ':'))}")

for check in (
    "schemaVersion == 1",
    'readyState == "complete"',
    "rootPresent == true",
    "rootTextLength is a positive integer",
    "no main-frame error, renderer loss, or FATAL EXCEPTION",
    "no Content Security Policy violation",
    "MapLibre Liberty style and OpenFreeMap vector tiles loaded",
    "Ethiopian marker click and zoom interaction completed",
):
    print(f"PASS: {check}")
if summary:
    with summary.open("a", encoding="utf-8") as stream:
        stream.write("## Android WebView runtime probe\n\n")
        stream.write(f"- App PID: `{pid}`\n")
        stream.write("- PASS: exactly one decoded probe record from the current app process\n")
        stream.write(f"- Exact decoded payload: `WEBVIEW_JS_PROBE_JSON {raw_json}`\n")
        stream.write("- PASS: schemaVersion=1; readyState=complete; rootPresent=true; rootTextLength is a positive integer\n")
        stream.write("- PASS: no main-frame error, renderer loss, or fatal exception in the smoke window\n")
PY

CURRENT_PID="$(adb_cmd shell pidof "$PACKAGE" 2>/dev/null | tr -d '\r' || true)"
if [ "$CURRENT_PID" != "$APP_PID" ]; then
  echo "FAIL: app process identity changed or process died (before=$APP_PID after=$CURRENT_PID)"
  exit 1
fi
echo "PASS: app process remained alive with PID $APP_PID"
echo "CAPACITOR_BRIDGE: NOT PRESENT — this app uses Android WebView directly"
echo "NATIVE_PLUGINS: NOT REGISTERED — no Capacitor plugin runtime/dependencies are configured"
echo "PASS: APK installed and $ACTIVITY reached resumed foreground state on $DEVICE"
