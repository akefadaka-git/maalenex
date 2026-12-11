#!/usr/bin/env bash
set -euo pipefail

SDK_ROOT="${ANDROID_HOME:-${ANDROID_SDK_ROOT:-/usr/local/lib/android/sdk}}"
export ANDROID_HOME="$SDK_ROOT"
export ANDROID_SDK_ROOT="$SDK_ROOT"
# Pin AVD creation and emulator lookup to the same per-user directory.
export ANDROID_AVD_HOME="${ANDROID_AVD_HOME:-$HOME/.android/avd}"
mkdir -p "$ANDROID_AVD_HOME"
export PATH="$SDK_ROOT/platform-tools:$SDK_ROOT/emulator:$SDK_ROOT/cmdline-tools/latest/bin:$PATH"

ARTIFACT_DIR="artifacts/android-smoke"
mkdir -p "$ARTIFACT_DIR"
EMULATOR_LOG="$ARTIFACT_DIR/emulator.log"
LOGCAT_LOG="$ARTIFACT_DIR/logcat-on-failure.txt"
AVD_NAME="maalenex-ci-api36"
DEVICE="emulator-5554"
SYSTEM_IMAGE="system-images;android-36;google_apis;x86_64"
EMULATOR_PID=""

collect_diagnostics() {
  set +e
  if adb devices | grep -q "^$DEVICE[[:space:]]"; then
    adb -s "$DEVICE" logcat -b all -d -v threadtime > "$LOGCAT_LOG" 2>&1
    adb -s "$DEVICE" shell getprop > "$ARTIFACT_DIR/device-properties.txt" 2>&1
    adb -s "$DEVICE" shell dumpsys activity services > "$ARTIFACT_DIR/activity-services.txt" 2>&1
    adb -s "$DEVICE" shell dumpsys webviewupdate > "$ARTIFACT_DIR/webview-provider.txt" 2>&1
    adb -s "$DEVICE" shell dumpsys meminfo com.maalenex.moto > "$ARTIFACT_DIR/app-memory.txt" 2>&1
  fi
}

cleanup() {
  status=$?
  if [[ "$status" -ne 0 ]]; then
    collect_diagnostics
  fi
  if [[ -n "$EMULATOR_PID" ]]; then
    adb -s "$DEVICE" emu kill >/dev/null 2>&1 || true
    kill "$EMULATOR_PID" >/dev/null 2>&1 || true
    # Bound shutdown polling, then force-stop and reap any stuck emulator.
    for attempt in $(seq 1 15); do
      kill -0 "$EMULATOR_PID" 2>/dev/null || break
      sleep 1
    done
    if kill -0 "$EMULATOR_PID" 2>/dev/null; then
      kill -9 "$EMULATOR_PID" >/dev/null 2>&1 || true
    fi
    wait "$EMULATOR_PID" 2>/dev/null || true
  fi
  exit "$status"
}
trap cleanup EXIT

SDKMANAGER="$(find "$SDK_ROOT/cmdline-tools" -type f -name sdkmanager | sort | tail -n 1)"
AVDMANAGER="$(find "$SDK_ROOT/cmdline-tools" -type f -name avdmanager | sort | tail -n 1)"
test -n "$SDKMANAGER" && test -n "$AVDMANAGER"
"$SDKMANAGER" "$SYSTEM_IMAGE" "platform-tools" "emulator"
echo "no" | "$AVDMANAGER" create avd --force --name "$AVD_NAME" --package "$SYSTEM_IMAGE" --device "pixel_2"
test -s "$ANDROID_AVD_HOME/$AVD_NAME.ini"
"$SDK_ROOT/emulator/emulator" -list-avds | grep -Fx "$AVD_NAME"

# GitHub-hosted Ubuntu runners expose /dev/kvm, but it is commonly
# group-owned and inaccessible to the runner user. Grant this ephemeral job
# access, then fail closed unless the Android Emulator confirms KVM is usable.
if [[ ! -e /dev/kvm ]]; then
  echo "FAIL: GitHub runner does not expose /dev/kvm; refusing 10+ minute TCG boot"
  exit 1
fi
sudo chmod 666 /dev/kvm
"$SDK_ROOT/emulator/emulator" -accel-check
# Use hardware virtualization; never silently fall back to slow TCG emulation.
emulator -avd "$AVD_NAME" -port 5554 -no-window -gpu swiftshader_indirect \
  -no-snapshot -noaudio -no-boot-anim -camera-back none -accel on \
  > "$EMULATOR_LOG" 2>&1 &
EMULATOR_PID=$!
adb start-server
timeout 120 adb -s "$DEVICE" wait-for-device

booted=false
for attempt in $(seq 1 900); do
  if ! kill -0 "$EMULATOR_PID" 2>/dev/null; then
    echo "FAIL: emulator process exited before Android completed boot"
    tail -n 160 "$EMULATOR_LOG"
    exit 1
  fi
  boot="$(adb -s "$DEVICE" shell getprop sys.boot_completed 2>/dev/null | tr -d '\r' || true)"
  if [[ "$boot" == "1" ]]; then
    booted=true
    break
  fi
  sleep 1
done
if [[ "$booted" != "true" ]]; then
  echo "FAIL: Android did not complete boot within 900 seconds"
  tail -n 160 "$EMULATOR_LOG"
  exit 1
fi

# Wait for package manager/system services, not just the boot property.
services_ready=false
for attempt in $(seq 1 120); do
  if adb -s "$DEVICE" shell cmd package list packages >/dev/null 2>&1; then
    services_ready=true
    break
  fi
  sleep 2
done
if [[ "$services_ready" != "true" ]]; then
  echo "FAIL: Android package manager did not become responsive after boot"
  exit 1
fi

# Capture the provider selected by Android before the app starts. Fail fast if
# the image still bundles the obsolete WebView build observed in Android 15.
adb -s "$DEVICE" shell dumpsys webviewupdate > "$ARTIFACT_DIR/webview-provider-before-launch.txt"
if grep -q "124.0.6367.219" "$ARTIFACT_DIR/webview-provider-before-launch.txt"; then
  echo "FAIL: Android 16 emulator selected obsolete WebView 124.0.6367.219"
  exit 1
fi

export ANDROID_SERIAL="$DEVICE"
bash .github/scripts/android-emulator-smoke.sh
