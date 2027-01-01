#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
tools="${MARKETING_TOOLS_REPO_DIR:-$repo_root/../AppStoreMarketingScreenshotsTools}"
runner="$tools/scripts/run_marketing_generation.sh"
if [[ ! -x "$runner" ]]; then
  echo "Shared marketing runner not found or not executable: $runner" >&2
  exit 1
fi

export MARKETING_REPO_ROOT="$repo_root/android"
export ORG_GRADLE_PROJECT_marketingScreenshots=true
export MARKETING_GRADLE_TASK=":app:updateDebugMarketingDefaultTestSuite"
export MARKETING_SCREENSHOT_RESULTS_DIR="build/app/intermediates/debug/updateDebugMarketingDefaultTestSuite/results/rendered/ca/amandeep/path/ui/main/MarketingScreenshotsKt"
export MARKETING_REFERENCE_CLEANUP_DIR="app/src/marketingDefaultDebug/reference/ca/amandeep/path/ui/main/MarketingScreenshotsKt"

exec "$runner" "$@"
