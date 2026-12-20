#!/usr/bin/env bash
# Run on cortex. Usage: ct_push.sh <node> <ROOT-on-node>
# Streams llvm-22 (if absent) and staging files to a node through srun stdin.
set -euo pipefail
N=$1; ROOT=$2; H=$HOME/clangtidy-incubator
have=$(srun -w $N.ecn.uiowa.edu bash -c "mkdir -p $ROOT/stage $ROOT/bin; test -x $ROOT/llvm-22/bin/clang-tidy && echo HAVE || echo NEED")
if [[ "$have" == *NEED* ]]; then
  tar -C /usr/lib -cf - llvm-22 | srun -w $N.ecn.uiowa.edu tar -C $ROOT -xf -
fi
tar -C $H -cf - bin shards checks_to_survey.txt PINNED_SHA \
  | srun -w $N.ecn.uiowa.edu tar -C $ROOT/stage -xf -
echo "$N pushed"
