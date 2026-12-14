#!/usr/bin/env bash
# Retry transient repository failures only. Never retry compilation or test failures.
set -euo pipefail
log="$(mktemp "${RUNNER_TEMP:-/tmp}/nimivue-gradle.XXXXXX")"
trap 'rm -f "$log"' EXIT
for attempt in 1 2 3; do
  if ./gradlew --no-build-cache --no-parallel --max-workers=2 "$@" 2>&1 | tee "$log"; then
    if [[ -n "${GITHUB_ENV:-}" ]]; then
      printf 'NIMIVUE_GSON_MIRROR=%s\n' "${NIMIVUE_GSON_MIRROR:-}" >> "$GITHUB_ENV"
    fi
    exit 0
  else
    status=$?
  fi
  if ! grep -Eiq 'HTTP[[:space:]]+(429|5[0-9]{2})|status code[[:space:]]+(429|5[0-9]{2})|Too Many Requests|Read timed out|Connect timed out|Connection reset|Connection timed out|Temporary failure in name resolution' "$log"; then
    echo "::error::Gradle failed without a recognized repository/network error; not retrying."
    exit "$status"
  fi
  if [[ "$attempt" -eq 3 ]]; then
    echo "::error::Repository/network failure persisted after three attempts."
    exit "$status"
  fi
  if grep -Eq 'com\.google\.code\.gson:gson|/com/google/code/gson/' "$log"; then
    case "${NIMIVUE_GSON_MIRROR:-canonical}" in
      google) export NIMIVUE_GSON_MIRROR=repo1 ;;
      repo1) export NIMIVUE_GSON_MIRROR=canonical ;;
      *) export NIMIVUE_GSON_MIRROR=google ;;
    esac
    echo "::warning::Retrying Gson resolution via $NIMIVUE_GSON_MIRROR with the original version."
  fi
  delay=$((attempt * 60))
  echo "::warning::Transient repository error; retrying in ${delay}s without deleting dependency caches."
  sleep "$delay"
done
