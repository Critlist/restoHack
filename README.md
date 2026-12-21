# restoHack: Bringing 1985 Hack Back from the Dead

**restoHack** is a full-blooded resurrection of *Hack* 1.0.3 (1985), the version of Hack that spawned *NetHack*.
Not a remake. Not a reboot. This is *software preservation with a blowtorch and a scalpel*.

The goal: make the original code compile, run, and dungeon-crawl exactly as it did when floppies were king.

Think resto-mod: the soul stays vintage, the internals get a precision rebuild.

**Philosophy**: "Fix what breaks, preserve what works" - authentic 1985 gameplay with modern build system and safety improvements.

**[Read the Complete History of Hack](docs/HISTORY_OF_HACK.md)**  
*From Rogue (1980) to NetHack's rise, through decades of digital decay, to restoHack's 2025 resurrection*

---

<h3 align="Left">Screenshots</h3>
<p align="center"><em>Luck and death, in that order.</em></p>

<p align="center">
  <a href="https://github.com/Critlist/restoHack/releases">
    <img src="docs/media/FullMoon.png" alt="Full moon event" width="420"/>
  </a>
  <a href="https://github.com/Critlist/restoHack/releases">
    <img src="docs/media/Tombstone.png" alt="Tombstone" width="420"/>
  </a>
</p>

---

## Features

* **Modern Build System** – CMake replaces Makefiles. Clean builds on Linux, FreeBSD, and other Unix systems.
* **Authentic Systems** – Over a dozen original systems restored from source, untouched in design.
* **Ongoing K\&R Modernization** – Most of the codebase is converted to ANSI C; some 1985-era definitions and unprototyped declarations remain.
* **Unix/Linux Fixes** – No more hardcoded BSD paths or FS quirks.
* **Cross-Platform Verified** – Linux (glibc/musl) and macOS are CI-tested on GitHub Actions; FreeBSD was CI-tested on Cirrus CI until that service shut down in June 2026.

> **Tested on:** Arch, Alpine, FreeBSD 14.3, WSL, and aarch64.
> macOS support verified via runner. Arch users can install via the AUR.

---

**Recognition:**  
RestoHack was recognized by **GitHub** as a *For the Love of Code* category winner (2025).  
Featured in the official GitHub Blog:  
[From Karaoke Terminals to AI Resumes — The Winners of GitHub’s For the Love of Code Challenge](https://github.blog/open-source/from-karaoke-terminals-to-ai-resumes-the-winners-of-githubs-for-the-love-of-code-challenge/)

---

## Play in Your Browser

Play restoHack in the browser, offline-capable, with your saves kept in the browser: **https://critlist.github.io/restoHack/**

The WebAssembly port and its Pages deployment are by [@neuhaus](https://github.com/neuhaus) (#31, #69); every release updates it. See [wasm/README.md](wasm/README.md) to build it yourself.

## Play Online (Hardfought)

restoHack is now available on [Hardfought](https://www.hardfought.org/) — no installation required.

```bash
ssh nethack@us.hardfought.org
```

1. Login or register (`l` / `r`)
2. Select `5) Miscellaneous games`
3. Select `$) Hack 1.0.3`

Hardfought also lets you watch games in progress (`w` from the main menu).

---

## Installation

### Arch Linux (AUR)

```bash
yay -S restohack
```

### Download Pre-built Binary (Linux)

Download the static binary from [Releases](https://github.com/Critlist/restoHack/releases):

```bash
mkdir -p ~/Games/restohack
cd ~/Games/restohack
tar -xzf restoHack-*-linux-x86_64-static.tar.gz   # or -linux-aarch64-static
./run-hack.sh
```

*Note: As of v1.1.1, we provide separate binary and source tarballs instead of hybrid packages.*

*(static binaries for x86_64 and aarch64, e.g. Raspberry Pi 4/5; no dependencies required)*

Also available on [itch.io](https://critlist.itch.io/restohack) — no compiling required.

### Build from Source

**Requirements:** `git`, `cmake`, a C compiler, `ncurses`

```bash
git clone https://github.com/Critlist/restoHack.git
cd restoHack
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build
cd build && ./hack
```

**Alternative** (if your system supports CMake presets):

```bash
cmake --preset=release && cmake --build build
```

**For BSD systems, development builds, IDE integration, and troubleshooting:** see [**Build Instructions**](docs/BUILD.md)

### Raspberry Pi Pico (RP2040)

Hack 1.0.3 runs bare-metal on the Raspberry Pi Pico via
[rp2040-console](https://github.com/neuhaus/rp2040-console), a minimal
terminal platform for the board, ported by [@neuhaus](https://github.com/neuhaus).
Prebuilt `hack.uf2` and `hack-volume.uf2` images are attached to the
[v1.1.8 release](https://github.com/Critlist/restoHack/releases/tag/v1.1.8)
(checksums in `SHA256SUMS-pico.txt`); hold BOOTSEL and copy each file to the
board in turn. See the
[restoHack recipe](https://github.com/neuhaus/rp2040-console/tree/main/applications/restohack)
for build and flash instructions.

### Windows (Work in Progress)

A `windows-port` branch exists targeting **MSVC** and **MinGW64** using **PDCurses**.

The MinGW build currently compiles but is **not yet playable**. Build system
details and testing are still in progress.

The long-term goal is a simple Windows build so people curious about early
roguelike and Hack history can experience the game without needing a Unix
terminal. A free Steam release is planned once the Windows build is stable.

---

## Current Status

v1.1.9 — Stable Release
Saved games now survive game updates (save format 3, validated before loading; a save is never deleted). A bug bounty before release found and fixed 26 bugs: memory errors, crashes, save loss on hangups and full disks, and places where the restoration had drifted from 1985. Static binaries now ship for x86_64 and aarch64. See [CHANGELOG](docs/CHANGELOG.md).

---

## Recent Fixes

* **Saves Survive Updates** – Save format 3: a checked header, stable monster IDs and full validation; out-of-date or damaged saves are kept, never deleted
* **Bug Bounty** – 26 bugs verified and fixed before v1.1.9, including saves lost or corrupted by hangups, signals and full disks
* **Back to 1985** – Restored behaviour the modernization had changed: green glass, fleeing nymphs, Esc to cancel naming, shopkeeper names
* **aarch64 Crash** – Fixed segfault after character selection on aarch64 Ubuntu (reported by [@Filipsys](https://github.com/Filipsys))
* **Save System Safety** – Version 2 save format with pointer serialization
* **Ubuntu Fix** – Resolved PATH resolution bug preventing game launch on Ubuntu 22.04/24.04
* **Hardening** – Made 151 char-typed array subscripts safe, fixed a format-string bug and privilege-drop handling, and added bounds checks
* **Terminal Resize** – Added SIGWINCH handler to prevent display corruption on window resize
* **Overflow Guards** – Defensive caps on strength arithmetic (spinach/potions); the original math already stays within range in normal play

---

## Preservation Philosophy

Fix what breaks, preserve what works.

---

## Source Code

Built from Andries Brouwer's Hack 1.0.3 (1985) preserved in FreeBSD's games collection. Original source in [`docs/historical/original-source/`](docs/historical/original-source/)

See [CODING_STANDARDS.md](docs/CODING_STANDARDS.md) for how changes are documented.

Full history: [HISTORY_OF_HACK.md](docs/HISTORY_OF_HACK.md)

---

## Historical Research

**[protoHack](https://github.com/Critlist/protoHack)** restores Jay Fenlason's original 1981-82 source code (preserved by Brian Harvey and published by Dan Stormont as [fenlason-hack](https://github.com/Sustainable-Games/fenlason-hack)) and conducts primary-source research into Hack's origins. **restoHack** is the stabilized restoration of Brouwer's Hack 1.0.3 with curated history. The [`docs/research/`](docs/research/) directory is the shared evidence base maintained across both projects.

---

## Gameplay

You’re the `@`, diving into the Mazes of Menace to steal the Amulet of Yendor.
Expect monsters, magic, cursed loot, and permadeath. Controls are Vi-style (`hjkl`). Survival is… unlikely.

---

## Saved Games

`S` saves your game to `save/<uid><name>` in the game directory (in the
browser version: in the browser's storage). From save format 3 on, a saved
game survives updates of the game: it is restored by any build with the
same save format and the same build fingerprint, i.e. the same platform ABI
(a native 64-bit build and the browser build differ) and unchanged game
tables. Compiler, optimisation level and unrelated code changes do not
matter.

A save the running build cannot restore (an older save format, a build with
a different layout, or a damaged file) is never deleted. It is renamed to
`save/<uid><name>.outdated` (or `.outdated.1`, `.2`, ...), you are told,
and a new game starts. If you later start a build that can restore such a
file while you have no current save, the game offers to restore it.

Saves from releases before save format 3 (v1.1.8 and earlier) are
unsupported for automatic migration, but they are kept, not lost. To finish
such a game, use the release that made it: rename the file back to
`save/<uid><name>`, `touch` it so it is newer than that release's binary,
and start that release. Bones files from those releases are discarded, as
the original game always discarded out-of-date bones.

Updates only go forward: an older release may not read a newer save, so do
not run an older release on a save directory a newer one has written to.

---

## Contributing

Bug fixes, portability patches, packaging help—welcome.
Want to port to Plan 9? Go for it. Just document changes and respect the code.

---

## Acknowledgments

Thanks to **K2** for hosting restoHack on [Hardfought](https://www.hardfought.org/) and keeping the roguelike public server tradition alive.

---

## License

3-Clause BSD. Do what you want, just don’t sue me. See `LICENSE`.
