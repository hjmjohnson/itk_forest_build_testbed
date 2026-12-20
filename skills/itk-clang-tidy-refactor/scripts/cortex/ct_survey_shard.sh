#!/usr/bin/env bash
# Usage: ct_survey_shard.sh <ROOT> <NODE> <JOBS>
# Runs clang-tidy-22 (all surveyed checks) over this node's shard; ships fixes YAML to cortex.
set -euo pipefail
ROOT=$1; NODE=$2; JOBS=$3
OUT=$ROOT/survey_out; mkdir -p "$OUT"
cp "$ROOT/stage/shards/shard_$NODE.txt" "$ROOT/stage/checks_to_survey.txt" "$OUT/"
CH=$(paste -sd, "$OUT/checks_to_survey.txt")
cd "$ROOT/build-survey"
mapfile -t FILES < "$OUT/shard_$NODE.txt"
echo "$NODE: ${#FILES[@]} files, -j$JOBS"
"$ROOT/llvm-22/bin/run-clang-tidy" -quiet -p . -j "$JOBS" \
  -clang-tidy-binary "$ROOT/llvm-22/bin/clang-tidy" \
  -checks="-*,$CH" -header-filter='.*/src/Modules/.*' \
  -export-fixes "$OUT/fixes_$NODE.yaml" "${FILES[@]}" > "$OUT/run_$NODE.log" 2>&1 || true
echo "$NODE: done"
