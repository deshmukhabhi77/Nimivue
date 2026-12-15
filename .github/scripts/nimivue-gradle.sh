#!/usr/bin/env bash
# Retry only proven transient dependency fetches, never compilation or test failures.
set -euo pipefail
script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
log="$(mktemp "${RUNNER_TEMP:-/tmp}/nimivue-gradle.XXXXXX")"
trap 'rm -f "$log"' EXIT
for attempt in 1 2 3; do
  if ./gradlew --no-build-cache --no-parallel --max-workers=2 "$@" 2>&1 | tee "$log"; then
    if [[ -n "${GITHUB_ENV:-}" ]]; then
      printf 'NIMIVUE_CENTRAL_MIRROR=%s\n' "${NIMIVUE_CENTRAL_MIRROR:-}" >> "$GITHUB_ENV"
    fi
    exit 0
  else
    pipeline_status=("${PIPESTATUS[@]}")
    status="${pipeline_status[0]}"
  fi
  if [[ "${pipeline_status[1]}" -ne 0 ]]; then
    echo "::error::Could not retain Gradle output; not retrying."
    if [[ "$status" -eq 0 ]]; then status="${pipeline_status[1]}"; fi
    exit "$status"
  fi
  if ! decision="$(python3 "$script_dir/nimivue-gradle-retry.py" "$log")"; then
    echo "::error::Could not classify the Gradle failure; not retrying."
    exit "$status"
  fi
  case "$decision" in
    retry|retry-central) ;;
    *)
      echo "::error::Gradle did not fail solely on a recognized transient dependency fetch; not retrying."
      exit "$status"
      ;;
  esac
  if [[ "$attempt" -eq 3 ]]; then
    echo "::error::Repository/network failure persisted after three attempts."
    exit "$status"
  fi
  if [[ "$decision" == retry-central ]]; then
    case "${NIMIVUE_CENTRAL_MIRROR:-canonical}" in
      google) export NIMIVUE_CENTRAL_MIRROR=repo1 ;;
      repo1) export NIMIVUE_CENTRAL_MIRROR=canonical ;;
      *) export NIMIVUE_CENTRAL_MIRROR=google ;;
    esac
    echo "::warning::Retrying allowlisted Maven Central dependencies via $NIMIVUE_CENTRAL_MIRROR with the original version."
  fi
  delay=$((attempt * 60))
  echo "::warning::Transient repository error; retrying in ${delay}s without deleting dependency caches."
  sleep "$delay"
done
