#!/usr/bin/env bash
# Build the bug-bounty game binaries: GCC Debug + ASan + UBSan, Ninja.
#
#   dev/bounty/build.sh              # restoHack (this checkout)
#   dev/bounty/build.sh protohack    # also protoHack, relative HACKDIR (see README)
#
# Prints the binary path(s) on the last line(s) of output.
# Builds go to dev/bounty/build-asan/ (gitignored); BOUNTY_BUILD_ROOT
# overrides that (hackterm.py reads the same variable).  PROTOHACK_SRC
# overrides the protoHack checkout.
#
# -DHACK_TEST_SEED makes the game read HACK_SEED from the environment so a
# game can be reproduced (hackterm.py always sets HACK_SEED).  It is a
# test-only define (restoHack src/hack.unix.c, protoHack src/root/hack.main.c);
# release builds never have it.
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
src="$(cd "$here/../.." && pwd)"
root="${BOUNTY_BUILD_ROOT:-$here/build-asan}"
out="$root/resto"

mkdir -p "$root"
cmake -S "$src" -B "$out" -G Ninja \
  -DCMAKE_BUILD_TYPE=Debug -DENABLE_SANITIZERS=ON \
  -DCMAKE_C_COMPILER=gcc -DCMAKE_C_FLAGS=-DHACK_TEST_SEED >"$root/cmake-resto.log"
cmake --build "$out" >"$root/build-resto.log" || { tail -40 "$root/build-resto.log"; exit 1; }
echo "restohack: $out/hack"

if [[ "${1:-}" == protohack ]]; then
  psrc="${PROTOHACK_SRC:-/home/mjh/projects/protoHack}"
  pout="$root/proto"
  # HACKDIR_OVERRIDE=hackdir is relative: the game finds its hackdir in its
  # working directory, so hackterm copies binary + hackdir into each run dir.
  # hack-exp1 appends "-exp1" (hackdir-exp1).
  # -DHACK_TEST_SEED: root hack seeds its own rand() from HACK_SEED.  Its
  # levels come from the separate mklev process, which seeds from its pid,
  # and hack-exp1 has no HACK_TEST_SEED code, so protoHack runs are only
  # partly reproducible (see README).
  cmake -S "$psrc" -B "$pout" -G Ninja -DCMAKE_BUILD_TYPE=Debug \
    -DCMAKE_C_COMPILER=gcc -DHACKDIR_OVERRIDE=hackdir \
    -DCMAKE_C_FLAGS="-DHACK_TEST_SEED -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer" \
    -DCMAKE_EXE_LINKER_FLAGS="-fsanitize=address,undefined" >"$root/cmake-proto.log"
  cmake --build "$pout" >"$root/build-proto.log" || { tail -40 "$root/build-proto.log"; exit 1; }
  for b in hack hack-exp1; do [[ -x "$pout/$b" ]] && echo "protohack: $pout/$b"; done
fi
