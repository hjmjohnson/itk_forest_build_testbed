#!/usr/bin/env bash
# Usage: ct_check_job.sh <check> <JOBS>   (run on the node that holds the worktree)
# pre-commit -> commit -> Release build with tests -> full ctest. Logs under $H/logs/<check>/
set -uo pipefail
C=$1; J=$2; H=$HOME/clangtidy-incubator
export CI=1 PATH=$HOME/.pixi/bin:$PATH CCACHE_BASEDIR=$H CCACHE_NOHASHDIR=1
WT=$H/wt/$C; B=$H/build/$C; L=$H/logs/$C; mkdir -p "$L" "$B"
cd "$WT"
echo "== pre-commit"; pre-commit run --all-files > "$L/precommit1.log" 2>&1; tail -3 "$L/precommit1.log"
git add -u
git commit -q -F "$H/msg/$C.txt" 2>&1 | tail -5; echo "commit rc=${PIPESTATUS[0]}"
pre-commit run --all-files > "$L/precommit2.log" 2>&1; echo "pre-commit rc=$?"
git log -1 --format='%h %s'; git show --shortstat --format= HEAD
echo "== configure"
cmake -G Ninja -S "$WT" -B "$B" -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=ON -DBUILD_EXAMPLES=OFF \
  -DITK_WRAP_PYTHON=OFF -DCMAKE_C_COMPILER_LAUNCHER=ccache -DCMAKE_CXX_COMPILER_LAUNCHER=ccache > "$L/configure.log" 2>&1 || { echo CONFIGURE FAILED; exit 1; }
echo "== build"
ninja -C "$B" -j"$J" -k0 > "$L/build.log" 2>&1; echo "build rc=$?"; tail -3 "$L/build.log"
echo "== ctest"
ctest --test-dir "$B" -j"$J" --timeout 600 --output-on-failure > "$L/ctest.log" 2>&1; echo "ctest rc=$?"
tail -12 "$L/ctest.log"
