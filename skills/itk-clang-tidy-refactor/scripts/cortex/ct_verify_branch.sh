#!/usr/bin/env bash
# Usage: ct_verify_branch.sh <wt-name> <build-name> <JOBS> <branch>...   (checks out each branch in turn)
set -uo pipefail
W=$1; BN=$2; J=$3; shift 3; H=$HOME/clangtidy-incubator
export CI=1 PATH=$HOME/.pixi/bin:$PATH CCACHE_BASEDIR=$H CCACHE_NOHASHDIR=1
cd "$H/wt/$W"; B=$H/build/$BN
for br in "$@"; do
  echo "######## $br"; L=$H/logs/verify_$br; mkdir -p "$L"
  git -c core.hooksPath=/dev/null checkout -q "$br" && git log -1 --format='%h %s'
  pre-commit run --all-files > "$L/precommit.log" 2>&1; echo "pre-commit rc=$?"; git status --short | wc -l
  ninja -C "$B" -j"$J" -k0 > "$L/build.log" 2>&1; echo "build rc=$?"
  ctest --test-dir "$B" -j"$J" --timeout 600 --output-on-failure > "$L/ctest.log" 2>&1; echo "ctest rc=$?"
  awk '/tests passed|did not run|Skipped|Failed/' "$L/ctest.log" | head -5
done
