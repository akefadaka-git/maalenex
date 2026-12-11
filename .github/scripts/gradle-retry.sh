#!/usr/bin/env bash
set -euo pipefail

# Retry only Gradle failures that explicitly report Maven Central HTTP 429.
# Other dependency, compilation, lint, and test failures remain fail-fast.
MAX_ATTEMPTS="${GRADLE_RETRY_MAX_ATTEMPTS:-5}"
BASE_DELAY_SECONDS=15
MAX_DELAY_SECONDS=60
LOG_FILE="${RUNNER_TEMP:-/tmp}/maalenex-gradle-resolution.log"

if ! [[ "$MAX_ATTEMPTS" =~ ^[1-9][0-9]*$ ]] || (( MAX_ATTEMPTS > 8 )); then
  echo "FAIL: GRADLE_RETRY_MAX_ATTEMPTS must be an integer from 1 to 8"
  exit 2
fi

for ((attempt = 1; attempt <= MAX_ATTEMPTS; attempt++)); do
  echo "Gradle build attempt $attempt/$MAX_ATTEMPTS"
  set +e
  gradle --no-daemon :app:testDebugUnitTest :app:assembleDebug :app:lintDebug 2>&1 | tee "$LOG_FILE"
  status=${PIPESTATUS[0]}
  set -e

  if (( status == 0 )); then
    echo "PASS: Android Gradle verification completed"
    exit 0
  fi

  if ! grep -Eiq 'HTTP[[:space:]_-]*429|429[[:space:]]+Too Many Requests|Too Many Requests|status code[[:space:]]+429|response code[[:space:]]+429' "$LOG_FILE"; then
    echo "FAIL: Gradle exited with status $status without an HTTP 429 rate-limit response; not retrying"
    exit "$status"
  fi

  if (( attempt == MAX_ATTEMPTS )); then
    echo "FAIL: Maven Central HTTP 429 persisted after $MAX_ATTEMPTS bounded attempts"
    exit "$status"
  fi

  delay=$(( BASE_DELAY_SECONDS * (1 << (attempt - 1)) ))
  if (( delay > MAX_DELAY_SECONDS )); then delay=$MAX_DELAY_SECONDS; fi
  jitter=$(( RANDOM % 6 ))
  delay=$(( delay + jitter ))
  echo "WARN: Maven Central HTTP 429; retrying in ${delay}s (attempt $((attempt + 1))/$MAX_ATTEMPTS)"
  sleep "$delay"
done

echo "FAIL: Gradle retry loop exited unexpectedly"
exit 1
