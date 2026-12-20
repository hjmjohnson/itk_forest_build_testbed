#!/usr/bin/env bash
# Idempotent per-node bootstrap for the ITK-Incubator clang-tidy sweep.
# Usage: ct_node_setup.sh <ROOT> <SHA>
#   ROOT = node-local work root (needs ~60 GB free); SHA = pinned incubator main.
# Creates: $ROOT/llvm-22, $ROOT/src (blobless clone at SHA), $ROOT/build-survey
set -euo pipefail
ROOT=${1:?root}
SHA=${2:?sha}
mkdir -p "$ROOT"

# 1. LLVM 22 (cortex has the apt copy; other nodes only have clang-tidy-18).
if [ ! -x "$ROOT/llvm-22/bin/clang-tidy" ]; then
  if [ -x /usr/lib/llvm-22/bin/clang-tidy ]; then
    ln -sfn /usr/lib/llvm-22 "$ROOT/llvm-22"
  else
    echo "llvm-22 missing; push it with ct_push.sh" >&2; exit 1
  fi
fi
"$ROOT/llvm-22/bin/clang-tidy" --version | sed -n 2p

# 2. Source at the pinned SHA.
if [ ! -d "$ROOT/src/.git" ]; then
  git clone --filter=blob:none --no-checkout \
    https://github.com/InsightSoftwareConsortium/ITK-Incubator.git "$ROOT/src"
fi
git -C "$ROOT/src" fetch --quiet origin main
git -C "$ROOT/src" checkout --quiet --detach "$SHA"
git -C "$ROOT/src" log -1 --format='src at %h %s'

# 3. Survey build tree (configure only; compile_commands.json for clang-tidy).
export CCACHE_BASEDIR="$ROOT" CCACHE_NOHASHDIR=1
if [ ! -f "$ROOT/build-survey/compile_commands.json" ]; then
  cmake -G Ninja -S "$ROOT/src" -B "$ROOT/build-survey" \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_EXPORT_COMPILE_COMMANDS=ON \
    -DCMAKE_C_COMPILER_LAUNCHER=ccache -DCMAKE_CXX_COMPILER_LAUNCHER=ccache \
    -DBUILD_TESTING=ON -DBUILD_EXAMPLES=OFF -DITK_WRAP_PYTHON=OFF \
    -DITK_USE_GPU=OFF
fi
ls -l "$ROOT/build-survey/compile_commands.json"
python3 -c "import json,sys;print(len(json.load(open(sys.argv[1]))),'TUs')" \
  "$ROOT/build-survey/compile_commands.json"
