#!/bin/sh
# Static release build for the CI release pipeline
# (.github/workflows/release-pipeline.yml). Runs as root inside an
# alpine:3.20 container with the repo at /src, on x86_64 or aarch64.
#
# Usage: dev/ci-static-build.sh <tag> <arch> <outdir>
# Writes <outdir>/restoHack-<tag>-linux-<arch>-static.tar.gz, laid out
# like the tarballs dev/prepare-release.sh has always made.
set -eu

TAG="$1"
ARCH="$2"
OUT="$3"

PKGS="build-base cmake pkgconf ncurses-dev ncurses-static libbsd-dev libbsd-static"
for i in 1 2 3; do
  apk add --no-cache $PKGS && break
  echo "apk failed (attempt $i), retrying"; sleep 5
done
apk add --no-cache $PKGS # fails the build if the packages never installed

rm -rf alp-build && mkdir alp-build && cd alp-build
cmake .. \
  -G "Unix Makefiles" \
  -DCMAKE_BUILD_TYPE=Release \
  -DBUILD_SHARED_LIBS=OFF \
  -DCMAKE_FIND_LIBRARY_SUFFIXES=".a" \
  -DCMAKE_EXE_LINKER_FLAGS="-static" \
  -DCMAKE_C_FLAGS="-D_STATIC_BUILD" \
  -DHACKDIR_OVERRIDE=hackdir \
  -DCURSES_FOUND=TRUE \
  -DCURSES_INCLUDE_DIR=/usr/include \
  -DCURSES_INCLUDE_DIRS=/usr/include \
  -DCURSES_LIBRARY=/usr/lib/libncursesw.a \
  -DCURSES_LIBRARIES=/usr/lib/libncursesw.a \
  -DCURSES_HAVE_CURSES_H=1 \
  -DCURSES_HAVE_NCURSES_H=1 \
  -DHAVE_DELAY_OUTPUT=1
make -j"$(nproc)"
strip hack

STAGE=/tmp/stage
rm -rf "$STAGE" && mkdir -p "$STAGE"
cp hack "$STAGE/"
cp -r hackdir "$STAGE/"
chmod 775 "$STAGE/hackdir"
install -d -m 775 "$STAGE/hackdir/save"
: > "$STAGE/hackdir/record" && chmod 664 "$STAGE/hackdir/record"
: > "$STAGE/hackdir/perm" && chmod 664 "$STAGE/hackdir/perm"
rm -f "$STAGE/hackdir/CLAUDE.md" "$STAGE/hackdir/record_lock" "$STAGE/hackdir/safelock"

cat > "$STAGE/run-hack.sh" << "EOF"
#!/bin/sh
# restoHack launcher - ensures proper permissions
chmod 664 hackdir/record hackdir/perm 2>/dev/null || true
chmod 775 hackdir/save 2>/dev/null || true
exec ./hack "$@"
EOF
chmod +x "$STAGE/run-hack.sh"
cp /src/README.md /src/LICENSE "$STAGE/"

cat > "$STAGE/README-STATIC.txt" << EOF
restoHack ${TAG} - Static Linux Binary (${ARCH})

This is a statically-linked binary that should run on any ${ARCH} Linux system.
No dependencies required!

To run:
  ./run-hack.sh

Or directly:
  ./hack

The run-hack.sh script ensures proper permissions for save files.

Files included:
  hack         - The game executable (static binary)
  hackdir/     - Game data directory
  run-hack.sh  - Launcher script
  README.md    - Full documentation
  LICENSE      - BSD 3-Clause License

Enjoy your dungeon crawling!
EOF

mkdir -p "/src/$OUT"
(cd "$STAGE" && tar --numeric-owner -czf \
  "/src/$OUT/restoHack-${TAG}-linux-${ARCH}-static.tar.gz" .)
echo "Built $OUT/restoHack-${TAG}-linux-${ARCH}-static.tar.gz"
