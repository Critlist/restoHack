#!/bin/sh
#
# Save format v3: a game saved by one build must restore in another.
# Saves a new game with <first>, restores it with <second> (both under
# ASan/UBSan in CI) and saves it again, and checks that the final save is a
# v3 file still holding the pet (a little dog, stable monster ID 1004), that
# its build fingerprint is the golden one, that nothing was kept aside, and
# that no run printed a sanitizer report.
#
# A new game does not always have a pet: when mklev() put a monster on the
# up stairs, where you start, makedog() finds the square taken and makes no
# dog (1985 behaviour, about 1 game in 100). So the first save is checked
# too, and a game without a pet is replaced by a new one before the
# restore; a pet missing only after the restore is a save/restore bug.
#
# Usage: save-compat.sh <first-build-dir> <second-build-dir>
#
set -eu

FIRST="$1"
SECOND="$2"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
HD="$(mktemp -d)"
trap 'rm -rf "$HD"' EXIT
cp -R "$FIRST/hackdir/." "$HD/"
rm -f "$HD"/save/[0-9]*
: > /tmp/hack-save-compat.log

export ASAN_OPTIONS="${ASAN_OPTIONS:-detect_leaks=1}"
export UBSAN_OPTIONS="${UBSAN_OPTIONS:-print_stacktrace=1}"

# A tame little dog record: int xl = sizeof(struct edog) (40, little-endian
# on the x86_64/aarch64 CI runners), then the big-endian ID 1004 (0x3ec).
has_pet() {
  LC_ALL=C grep -qaP '\x28\x00\x00\x00\x00\x00\x03\xec' "$1"
}

# run_exp new|restore <build-dir>: one step of save-compat.exp
run_exp() {
  perl -e 'alarm 120; exec @ARGV' \
    expect -f "$SCRIPT_DIR/save-compat.exp" "$1" "$2/hack" "$HD"
}

show_log() {
  cat /tmp/hack-save-compat.log | tr -d '\000' | tail -c 2000 || true
  echo
}

FAIL=0

# 1. A new game with a pet, saved by the first build (at most 5 tries).
tries=0
while :; do
  tries=$((tries + 1))
  rm -f "$HD"/save/[0-9]*
  rc=0
  run_exp new "$FIRST" || rc=$?
  SAVE="$(ls "$HD"/save/[0-9]* 2>/dev/null | head -1 || true)"
  if [ "$rc" -ne 0 ] || [ -z "$SAVE" ]; then
    show_log
    echo "FAIL: new game with $FIRST: expect exited with $rc"
    [ -n "$SAVE" ] || echo "FAIL: no save file after the first run"
    exit 1
  fi
  if has_pet "$SAVE"; then
    break
  fi
  echo "NOTE: new game $tries has no pet (a monster on the up stairs)"
  if [ "$tries" -ge 5 ]; then
    show_log
    echo "FAIL: no new game in $tries had a pet"
    exit 1
  fi
done

# 2. Restore with the second build and save again.
rc=0
run_exp restore "$SECOND" || rc=$?
show_log
if [ "$rc" -ne 0 ]; then
  echo "FAIL: expect exited with $rc"
  FAIL=1
fi

SAVE="$(ls "$HD"/save/[0-9]* 2>/dev/null | head -1 || true)"
if [ -z "$SAVE" ]; then
  echo "FAIL: no save file after the second run"
  FAIL=1
else
  if [ "$(head -c 4 "$SAVE")" != "RHCK" ]; then
    echo "FAIL: $SAVE is not a save format v3 file"
    FAIL=1
  fi
  # Golden build fingerprint (header bytes 12-19) for x86_64 Linux. Every
  # save is tied to it: a change orphans all existing saves (they are kept
  # aside, not restored), so it must be deliberate: bump RH_VERSION in
  # src/hack.save.c and update GOLDEN_FP here.
  GOLDEN_FP=dd350d72655abda6
  FP="$(od -An -tx1 -j12 -N8 "$SAVE" | tr -d ' \n')"
  if [ "$(uname -m)" != "x86_64" ]; then
    echo "SKIP: golden fingerprint is for x86_64 (got $FP on $(uname -m))"
  elif [ "$FP" = "$GOLDEN_FP" ]; then
    echo "OK: build fingerprint $FP matches the golden value"
  else
    echo "FAIL: build fingerprint $FP, expected $GOLDEN_FP. A fingerprint"
    echo "  change makes every existing save unrestorable (kept aside). If"
    echo "  it is deliberate, bump RH_VERSION and update GOLDEN_FP in $0."
    FAIL=1
  fi
  if has_pet "$SAVE"; then
    echo "OK: pet present after restore"
  else
    echo "FAIL: pet missing from the save after restore (it was in the first)"
    FAIL=1
  fi
fi
if ls "$HD"/save/*.outdated* >/dev/null 2>&1; then
  echo "FAIL: the save was kept aside instead of restored"
  FAIL=1
fi
if grep -aqE 'ERROR: AddressSanitizer|runtime error|ERROR: LeakSanitizer' \
  /tmp/hack-save-compat.log; then
  echo "FAIL: sanitizer report"
  FAIL=1
fi
if [ "$FAIL" -ne 0 ]; then
  exit 1
fi
echo "PASS: saved with $FIRST, restored with $SECOND"
