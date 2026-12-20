#!/usr/bin/env bash
# Usage: ct_tbb_verify.sh <wt-name> <JOBS>   Release build with Module_ITKTBB=ON and the TBB default threader, then full ctest.
set -uo pipefail
W=$1; J=$2; H=$HOME/clangtidy-incubator
export CI=1 PATH=$HOME/.pixi/bin:$PATH CCACHE_BASEDIR=$H CCACHE_NOHASHDIR=1
WT=$H/wt/$W; B=$H/build/tbb-$W; L=$H/logs/tbb_$W; mkdir -p "$L"
git -C "$WT" log -1 --format='%h %s'
cmake -G Ninja -S "$WT" -B "$B" -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=ON -DBUILD_EXAMPLES=OFF \
  -DITK_WRAP_PYTHON=OFF -DModule_ITKTBB=ON -DITK_DEFAULT_THREADER=TBB \
  -DCMAKE_C_COMPILER_LAUNCHER=ccache -DCMAKE_CXX_COMPILER_LAUNCHER=ccache > "$L/configure.log" 2>&1; echo "configure rc=$?"
awk -F'[:=]' '$1=="Module_ITKTBB"||$1=="ITK_DEFAULT_THREADER"||$1=="TBB_DIR"' "$B/CMakeCache.txt"
ninja -C "$B" -j"$J" -k0 > "$L/build.log" 2>&1; echo "build rc=$?"
echo "TBB threader object: $(find "$B" -name 'itkTBBMultiThreader.cxx.o' | wc -l)"
ctest --test-dir "$B" -j"$J" --timeout 600 --output-on-failure > "$L/ctest.log" 2>&1; echo "ctest rc=$?"
awk '/tests passed|did not run|Skipped|Failed|\*\*\*/' "$L/ctest.log" | head -20
