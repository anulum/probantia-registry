#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2027 Miroslav Šotek. All rights reserved.
# © Code 2020–2027 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — the proofs, built and compared with the package's cases
#
# The proofs are built in a copy below .tool-cache with the pinned release of Lean, where every warning is an error.
# One of the files names the statements that the documentation names; it refuses to build when a declaration rests on
# more than the three axioms of Lean's own library, so an unfinished proof ends the build. The checker that comes with
# Lean then reads the finished terms once more, and the audit has to refuse a false theorem that hides its axiom. At last the proved functions answer every case, and the answers must be
# the tracked file with which the tests compare the package.
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
ARCHIVE=$ROOT/.tool-cache/native-downloads/lean-4.37.1-linux.tar.zst
WORK=$ROOT/.tool-cache/proofs
TOOLCHAIN=$WORK/lean-4.37.1-linux

named=$(cat "$ROOT/proofs/lean-toolchain")
test "$named" = "leanprover/lean4:v4.37.1"
mkdir -p "$WORK/tmp"
if [ ! -x "$TOOLCHAIN/bin/lean" ]; then
  tar --extract --zstd --file "$ARCHIVE" --directory "$WORK"
fi
export PATH=$TOOLCHAIN/bin:$PATH TMPDIR=$WORK/tmp
running=$(lean --version)
case $running in
  *"version 4.37.1, x86_64-unknown-linux-gnu, commit 6be762c4573d467cf3159beda61a8e74cc269a36"*) ;;
  *) echo "proofs: another release of Lean runs: $running" >&2 && exit 1 ;;
esac

rm -rf "$WORK/source"
mkdir "$WORK/source"
cd "$ROOT"
git ls-files -z -- proofs | xargs -0 cp --parents --target-directory "$WORK/source"
cd "$WORK/source/proofs"
lake build --wfail
lake env leanchecker
# The audit has to refuse a false theorem in a module that hides its axiom. It reads the module in an otherwise equal copy.
cp -R "$WORK/source/proofs" "$WORK/source/refused"
cp FalseTable.lean "$WORK/source/refused/Proofs/FalseTable.lean"
sed -i '0,/^import Proofs\./s//import Proofs.FalseTable\nimport Proofs./' "$WORK/source/refused/Proofs/Audit.lean"
if (cd "$WORK/source/refused" && lake build --wfail) >"$WORK/refused.log" 2>&1; then
  echo "proofs: the audit let a false theorem pass" >&2 && exit 1
fi
grep -q "everyListIsEmpty rests on sorryAx" "$WORK/refused.log"
lake exe cases > "$WORK/cases.json"
cmp "$WORK/cases.json" "$ROOT/tests/proved_cases.json"
echo "proofs: every statement holds, and the proved functions give the answers of tests/proved_cases.json"
