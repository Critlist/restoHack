# Changelog

All notable changes to restoHack will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- Release pipeline: Actions > Release > Run workflow cuts a release in one step. It runs the full CI, moves the `[Unreleased]` notes under the new version, bumps CMake's VERSION, tags, builds static musl binaries for **x86_64 and aarch64**, smoke tests them, and publishes the GitHub Release with the source tarball and SHA-256 checksums, then bumps the AUR package. The pipeline is shared with protoHack. `dev/release.sh` now stops after pushing the tag. (#68)
- WebAssembly port: play in the browser, offline, with saves kept in IndexedDB (IDBFS under `/save`). Built with Emscripten 3.1.47 (pinned) via `wasm/build-wasm.sh` into a self-contained bundle with SHA-256-verified xterm.js 5.5.0 / xterm-pty 0.12.0. The termcap shim, pty bridge and bundle staging come from the `unix-tui-to-wasm` template, pinned as the `wasm/utw` submodule (Critlist fork, `333eda3`). `__EMSCRIPTEN__` guards skip `gethdate()`'s executable stat, the BSD tty ioctls and `SUSPEND`; native builds are unchanged. Contributed by [@neuhaus](https://github.com/neuhaus). (#31)
- Raspberry Pi Pico (RP2040) images `hack.uf2` and `hack-volume.uf2`, built from `v1.1.8` by [@neuhaus](https://github.com/neuhaus), are attached to the v1.1.8 release with `SHA256SUMS-pico.txt`; the README now links there. (#27, #43)

### Changed

- **Save format v3: saved games survive game updates.** A header (magic, version, build fingerprint, length, CRC32) is checked before any game state is read, monsters are saved by stable ID instead of raw pointer, and the whole file is validated before anything is loaded; the loader reads only the checked bytes. A refused or failed restore keeps the save unchanged as `.outdated[.N]` and exits cleanly, and a kept save that is compatible is offered back at start-up. Bones files carry the same header. Saves from earlier versions are kept, not loaded: finish them with the release that made them. (#64)
- K&R-to-ANSI conversion finished: every function has an ANSI definition and prototype, headers are idempotent (include guards), shared globals are declared once, 39 block-scope `extern`s moved to headers, unbounded `strcpy`/`strcat` calls replaced with bounded copies, `index()` replaced with ISO `strchr()`. Original lines that were removed are kept as `/* Original 1984: ... */` comments, and `outrumor()` keeps its original `goto`. Contributed by [@neuhaus](https://github.com/neuhaus). (#59, #60)
- Stricter warnings: `-pedantic`, `-Wredundant-decls`, `-Wold-style-definition`, `-Wstrict-prototypes` and other portable checks (GCC-only flags compiler-guarded); clean on GCC, Clang, aarch64 cross and the wasm build. (#59)
- dev/: opt-in Valgrind memcheck lane (`dev/run-valgrind.py`). (#59)
- Cleanups: one definition of `goodpos()` (#46); the three copies of the format-neutralizing code in `sanitize_format_1984()` factored into `neutralize_spec()`, output unchanged (#47); one `Sprintf()` bound shared via `hack.h` (#48); duplicate prototypes removed from `hack.h` (#49); unused modern `enlarge()` removed, the `#if 0` original stays (#50); unreachable bounds checks in `makemon()` and `aggravate()` removed (#51); unused original `Strcpy`/`Strcat` macros in `hack.u_init.c` disabled with `#if 0` (#53); unused length update after the last `snprintf` in the options string builder removed (#52). Contributed by [@neuhaus](https://github.com/neuhaus).
- Repo: stopped tracking the runtime `hackdir/record_lock` (#56); removed the duplicate `hackdir/hh` and stale `hackdir/help`, CMake copies the root assets (#58); removed the `windows/pdcurses` submodule entry from master, which had no `.gitmodules` URL and made `git submodule update --init` fail in fresh clones (the Windows port keeps it on the `windows-port` branch). Reported by [@neuhaus](https://github.com/neuhaus). (#66)
- README: K&R modernization claim reworded. (#54)
- CMake project version raised from 1.1.1 to 1.1.8 to match the release. The version does not affect where saves are stored. Contributed by [@neuhaus](https://github.com/neuhaus). (#55)

### Fixed

- **Bug bounty (2026-12-20)**: five agents played this release candidate against each other for an hour under ASan/UBSan, scored on verified bugs and their criticality. A judge replayed every claim. 26 bugs were verified and fixed before release (#70, #71, #72, #73). Winner: gremlin (10 bugs), then persister (7), archaeologist (6), tinkerer (2), explorer (1).
  - **SECURITY / save safety** (#73): one rule now holds hangup, terminate, quit and interrupt signals while saving, dying or changing level. A held hangup saves only once the game is consistent, and a SIGTERM that arrives at a `--More--` during a held section (e.g. a server shutdown) now saves at once instead of waiting for a key. Fixed: SIGTERM at the tombstone saved the dead hero, who restored alive with 0 HP; SIGTERM or SIGQUIT during a save re-entered the save (use after free); a hangup during a level change wrote an unrestorable save; after one failed save, hangups stayed ignored for the rest of the game; a save that failed at the last step kept playing on freed memory (the finished save is now kept as `.outdated` and offered back); a full disk during a save panicked (it now reports the error and keeps the previous save, though the game in progress still ends); the save writer now refuses object chains the reader would reject. A missing level file still ends the game as "tricked", as in 1985. Found by persister.
  - **SECURITY** (#71): memory errors and crashes from the 1985 code: an 11+ digit count prefix (signed overflow), wishing for `-2147483648` of an item, a NUL keypress at a direction prompt (read past the direction tables), a scroll of genocide overflowing the genocided-monster list, and cutting a long worm's only segment ("wormsee: wtmp==0" panic). Found by gremlin, tinkerer, archaeologist.
  - **CORRECTNESS** (#72): regressions from the modernization, restored to 1985 behaviour: worthless green glass (the last object) was treated as invalid by the new bounds checks, so wishing for it panicked, it was never randomly generated, and a save holding it was refused; Esc no longer cancelled naming a monster (unsigned `coord`); an engraving with leading spaces lost its last characters; a nymph that found nothing to steal stayed instead of teleporting away; general-store shopkeepers had generic names ("things") instead of the 1985 place names; two messages joined on the top line one column early. Found by gremlin, archaeologist.
  - **CORRECTNESS** (#70): ^C answered with `n` at "Really quit?" ate the next keystroke; HACKOPTIONS with more than 50 entries or over 1024 characters lost options; endgame counts above 9999 were rejected; the pick-up prompt gave up after 100 invalid keys. Found by explorer, gremlin, tinkerer.
- **SECURITY**: `dozap()` read the zapped wand after it had been freed when digging down next to a shopkeeper, who grabs your pack before you fall (heap use after free, in the 1985 code). Gameplay is unchanged. `dev/repro-65.py` reproduces it under ASan. (#65, #67)
- **SECURITY**: Saving while held (e.g. by an eel) read the holding monster after `savelev()` had freed it, a use after free from 1985 that could crash and lose the game. (#64)
- **CORRECTNESS**: Restoring a save in a different build of the game could crash or draw monsters wrongly (the "pet drawn as `=`" bug): `restmonchn()` relocated monster data pointers, which breaks for pets, ghosts, eels and other monsters defined outside `mons[]`. Fixed by stable monster IDs in save format v3. (#64)
- **CORRECTNESS**: A hangup before any game existed (at a start-up prompt) wrote an empty game as the save file, which then failed to restore. (#64)
- **CORRECTNESS**: `somegold()` was defined `long long` (a stray `long` from the K&R-to-ANSI conversion) but declared `long` in `hack.bones.c`; where `long` is 32 bits (wasm32, i386) the two disagreed. Restored the original `long`. (#42)
- **CORRECTNESS**: The options help and the "Bad option" message told players to press `o` (open) for options; the command is `O` (`doset`). Also in the original code. (#45)
- **STABILITY**: `sanitize_format_1984()` wrote its terminator through a NULL cursor when `neutralize_spec()` could not fit a rejected sequence; the cursor is now kept. Found with `-Wnull-dereference`. (#59)
- **STABILITY**: `alloc()` now zeroes new blocks, so save files no longer carry heap residue in struct padding. Found with Valgrind. (#59)
- **CORRECTNESS**: Restoring a saved game reset unidentified potions, scrolls, wands, rings and gems to their default appearances, so items changed names after a restore and every restored game shared one mapping (since v1.1.4). The shuffle is now saved as an index list in a tagged block at the end of the save file and validated on restore. A damaged block falls back to the defaults with a warning. (#62)
- **CORRECTNESS**: Updating the game deleted every in-progress save. The original 1985 `uptodate()` check removes any save older than the game binary, and every new build is newer. Out-of-date saves are now renamed to `<save>.outdated` (then `.outdated.1` and so on, never overwriting an existing file) and the game says so. If the rename fails, the new game refuses to save over the old file. (#63)

## [1.1.8] - 2026-10-28

### Added

- `qwertz` option for QWERTZ keyboards (off by default): with `HACKOPTIONS=qwertz` the key labelled Z moves northwest and the one labelled Y zaps, as in NetHack's `swap_yz`. Contributed by [@neuhaus](https://github.com/neuhaus); a counted zap (`2y`) replayed as a move until fixed before merge. CI now checks the bindings and the counted replay (`.github/scripts/qwertz-test.exp`). (#29, #40)
- README: link to the bare-metal Raspberry Pi Pico (RP2040) port by [@neuhaus](https://github.com/neuhaus). (#26)

### Changed

- dev/ soak setup: hardened lane runnable (`run-hardened.py`, `run-all.py --hardened`, in the default set); `--seed-offset` for fresh dungeons per soak and `--only-run` to replay one run; enhanced mode adds `<`/`>` and terminal shrink/restore cycles; moves drain output instead of sleeping (1000-step runs practical); non-zero game exit now fails a run; soak recipe in dev/README.
- dev/ sanitizer harness: runners start (H1), cleanup stays inside the lane's hackdir (H3), sanitizer log files and failed quits now fail runs (H2, H4), `--steps` honoured, README fixed (H5); test builds (`-DHACK_TEST_SEED`) seed the game RNG from `HACK_SEED` so runs replay; hardened lane now configures (RelWithDebInfo, `_FORTIFY_SOURCE=3`).
- README: Hack 1.0.3 is dated 1985 (not 1984); security and strength-overflow claims reworded to match what was actually fixed; protoHack description credits Brian Harvey and Dan Stormont for preserving and publishing Fenlason's source.
- README: current status updated to v1.1.7.
- HISTORY_OF_HACK.md: replaced a misquoted `struct monst` with the verbatim original; fixed a misattributed Fenlason quote; Rogue trip dated to summer 1981 (per TIMELINE); custody dates and protoHack's role corrected; removed uncited sections (Dark Ages, Digital Archaeology, Technical Legacy, Philosophy, Conclusion).
- TIMELINE/COMPARISON: `READ_Me` → `READ_ME`; 82-1 tape submitter and licensing wording corrected.
- Package descriptions (CPack), CODING_STANDARDS, dev/README: Hack 1.0.3 is dated 1985; removed unsourced "94.2%/100% authentic" figures.
- TODO: save-system plan marked as shipped in v1.1.5.
- COMPARISON.md re-synced from protoHack after a source audit (line refs, counts, Hack 1.0 differences, stat-line survival, mechanics dated by the source).
- HISTORY_OF_HACK.md: Hack 1.0 has 62 monster types; "unique" names corrected (wumpus survives as Hack 1.0's NOWORM fallback); mklev merged in 1.0.2.
- TIMELINE: Harvey's account of sending JOVE to USENIX (jonmacs/jove#34); Bresnick vs Craddock on Jay's school year.
- README: FreeBSD CI ran on Cirrus until its June 2026 shutdown; Linux and macOS are CI-tested on GitHub Actions.

### Fixed

- **STABILITY**: Shrinking the terminal below 80x24 mid-game exited without saving (`check_resize()` re-ran `startup()`, whose size check calls `error()`). The new `term_getsize()` re-reads the size via `TIOCGWINSZ`, and the game now waits on the "TERMINAL TOO SMALL" screen until the window is big enough; EOF there saves and exits through `hangup()`. (#21)
- **MEMORY**: Save/restore leaks from the original code. `save_engravings()` dropped the engraving list without freeing it on every level save; `dorecover()` read the current level twice and leaked the first copy (monsters, objects, gold, traps, engravings, worm segments). Engravings are now freed as they're written, and the new `freelev()` frees the first copy before the reread. (#23)
- **MEMORY**: `savelev()` cleared the worm segment lists without freeing them, leaking every worm segment on each level save (stairs, level teleport, `S`, and the level copies during restore); also in the original code. Segments are now freed as they're written.
- **STABILITY**: `enexto()` hung when the nearest free square was 49 or more columns away: its `xchar` (signed char) loop counters wrapped past 127, so the scan never ended. Now `int`. (#38)
- **STABILITY**: `getlock()` closed the lock file descriptor a second time when `veryold()` closed it and then failed to unlink a stale lock; the caller now owns the descriptor. (#32)
- **STABILITY**: The lock name was copied from `plname` with the destination's size (35 bytes from a 32-byte array); now bounded by `PL_NSIZ`. Latent, as `plname` is always terminated. (#33)
- **STABILITY**: `freeobj()`/`freegold()` dereferenced the list pointer before their NULL check could run, so a missing object crashed instead of reaching `panic()`; also in the original code. (#34)
- **STABILITY**: `RND()` divides by zero for a modulus of 0; it now returns 0 for non-positive arguments. Latent: level generation never passes one (checked over 1000 seeds of every dungeon level). (#36)
- **CORRECTNESS**: A nymph stealing cursed armor always said "you start taking" off: the curse bit was cleared before the message tested it; also in the original code. Now uses the saved value. (#35)
- **CORRECTNESS**: `hack.o_init.c` declared `bwrite()`/`mread()` as `int (int, char *, int)`, conflicting with their `void (int, char *, unsigned)` definitions (undefined behavior). (#30)
- **CORRECTNESS**: `safe_strcat()`/`safe_strcpy()` (hack.objnam.c) rejected pointers outside an assumed 64-bit address range, which breaks on targets such as WebAssembly; now a NULL check only. (#30)
- Removed a duplicated `scrsym` test in `mpickgold()`/`mpickgems()` introduced during modernization. (#37)
- Help file: the diagonal directions were listed swapped (`y: ne, u: nw, b: se, n: sw`); the original 1985 file has the same error and is kept unchanged in `docs/historical/`. (#39)

## [1.1.7] - 2026-06-05

### Fixed

- **SECURITY**: Format string vulnerabilities in inventory display
  - `pline(xprname(...))` in `hack.invent.c` — user-named objects containing `%` became format strings
  - `pline(buf)` in `hack.options.c` — option state buffer passed directly as format string
- **SECURITY**: `free()` on arena-allocated `toptenentry` in `prscore()` (hack.end.c)
  - `newttentry()` returns pointers into a static arena; the old `free()` was undefined behavior
  - Removed; `reset_topten_arena()` at the top of each caller handles cleanup
- **SECURITY**: `getenv("HOME")` NULL dereference in `child()` (hack.pager.c)
  - Crashes in stripped environments (containers, setuid, cron) where HOME is unset
  - Now falls back to `/tmp` with a warning to stderr
- **SECURITY**: Missing `setuid(getuid())` privilege drop before `exec` in `child()`
  - Only `setgid` was being dropped; a comment at the call site already claimed `setuid` was done
  - Added `setuid(getuid())` after `setgid(getgid())` so the pager exec runs unprivileged
- **STABILITY**: Out-of-bounds read in `dowhatis()` (hack.pager.c)
  - `ep[-1]` when `ep == NULL` (no newline found by `index()`) caused a null pointer deref
  - Guard is now `ep && ep > buf && ep[-1] == ';'`
- **STABILITY**: Three file descriptor leaks in `dorecover()` on early-return paths (hack.save.c)
  - Struct size mismatch, unexpected version, and pre-versioned format rejection paths all leaked fd
- **STABILITY**: `check_save_header()` used panic-backed `mread()` for post-magic header fields
  - Truncated save files triggered `panic("dungeon collapses")` instead of a graceful rejection
  - Replaced `sr_u16`/`sr_u32` calls with a single `read()` that returns 0 on short read; removed now-dead `sr_u16`
- **STABILITY**: `save_pos` typed `long` instead of `off_t` in `dorecover()` (hack.save.c)
  - `lseek()` returns `off_t`; assignment to `long` truncates on ILP32 large-file platforms
  - Initial `lseek` now also checked for failure
- **STABILITY**: lseek I/O failure and "too old" save format were indistinguishable (hack.save.c)
  - Seek failure now branches to its own error path with a distinct message
- **CORRECTNESS**: `resize_pending` signal flag typed `volatile int` instead of `volatile sig_atomic_t`
  - Written from SIGWINCH handler; `sig_atomic_t` is required by the C standard for signal safety

## [1.1.6] 2026-03-15

### Fixed

- **CRITICAL**: ARM64/aarch64 crash during level generation (issue #15)
  - Resolved a segmentation fault that occurred after character selection on aarch64 systems
  - `typedef char schar` resolves to unsigned char on ARM64 by default (unlike x86), breaking
    the negative sentinel checks (`hx >= 0`) used throughout dungeon generation
  - `dosdoor()` loop incremented `broom` past the end of `rooms[]`, faulting on `broom->fdoor`
  - Fixed by changing to `typedef signed char schar` in `config.h`
  - Affects aarch64 Linux, Apple Silicon, Raspberry Pi, and any ARM64 platform
  - Reported and verified by @Filipsys — thank you for the detailed GDB backtrace and for
    confirming the fix on your system

- **SAVE**: Fixed `ustuck` garbage pointer in `dorecover()` on save restore
  - `u.ustuck` was read from the raw struct dump and could contain a stale pointer
  - Now clears `u.ustuck = NULL` after struct restore and uses the `has_ustuck` flag to relink
  - Initializes `mid = 0` to prevent uninitialized-use warnings in the monster restore loop

### Added

- Historical research documentation synced from protoHack project
  - `docs/research/TIMELINE.md`: corrected Hack origin timeline via primary sources
    (;login: June 1982, Craddock's *Dungeon Hacks* interviews)
  - `docs/research/COMPARISON.md`: feature attribution evidence across Fenlason,
    VU Amsterdam (Huisjes & de Wilde), and Brouwer branches
- CI: interactive smoke tests using `expect` for automated game startup and map rendering
- CI: `verify-map.sh` validates smoke test log for evidence of successful map render

### Changed

- **BUILD**: Stack clash protection (`-fstack-clash-protection`) now conditional on non-macOS
- **BUILD**: Security hardening linker flags conditional on non-Apple platforms
- **CI**: Workflows skip builds on documentation-only changes (push/PR path filters)
- **CI**: Smoke test drains multiple consecutive `--More--` prompts after map render
- README: added Hardfought online play instructions and acknowledgment to K2 for hosting
- README: updated binary download instructions and development status

## [1.1.5] 2025-12-12

### Changed

- **SAVE FORMAT**: Save version incremented from 1 to 2 for safe pointer serialization
  - Pointers in `struct you` now serialized as semantic IDs instead of raw memory addresses
  - `usick_cause` (sickness cause string) saved as object type index or special marker
  - `uprops[].p_tofn` (timeout function pointers) saved as function IDs
  - Struct dump now zeroes all pointer fields before writing
  - Version 1 saves automatically migrate to Version 2 on load
  - Pre-versioned saves (no magic number) now rejected with clear error message
  - Fixes segfault risk in multi-user server environments (ASLR, process address space changes)

### Fixed

- **SECURITY**: Pointer serialization vulnerabilities in save/restore system
  - `usick_cause` pointer became invalid after restore, causing segfaults on timeout
  - Function pointers in `uprops[]` saved as raw addresses, invalid on restore
  - Raw pointers in struct dump could cause undefined behavior across process invocations
  - Added post-restore validation for state consistency (Sick flag vs usick_cause)
  - Graceful handling of corrupted save data (fallback to safe defaults, no crashes)

## [1.1.4] - 2025-09-11

### Fixed

- **CRITICAL**: Fixed save/restore crash when accessing inventory after restore
  - Object tail strings (scroll labels, etc.) weren't NUL-terminated after restore
  - Class table pointers (oc_name, oc_descr) became stale after restore, pointing to old process addresses
  - Now properly allocates extra byte for NUL termination on restore
  - Preserves static string pointers from binary while maintaining shuffled descriptions
  - Added range checks for object name length and NULL guards for string operations

### Changed

- Updated README features section

## [1.1.3] - 2025-01-10

### Fixed

- **CRITICAL**: Fixed "Cannot get status of hack" error on Ubuntu systems
  - Bug prevented game from running when invoked with path (./hack, /usr/bin/hack)
  - Caused by security validation modifying argv[0] used for PATH resolution
  - Affected Ubuntu 22.04/24.04 but not Arch Linux due to invocation differences
  - Fix preserves original argv[0] for PATH search while validating basename separately

## [1.1.2] - 2025-01-05

### Changed

- **DOCUMENTATION**: Updated HISTORY_OF_HACK.md to include Hack 1.0.2 (April 1985) in timeline
- **DOCUMENTATION**: Updated references to cite original Linux.com article by Julie Bresnick (2000)
- **DOCUMENTATION**: Reduced restoHack content in history document to maintain focus on Hack's history
- **DOCUMENTATION**: Removed emojis from all documentation for consistency
- **DOCUMENTATION**: Removed incorrect save compatibility claims due to flock implementation

### Fixed

- **BUILD**: Fixed string overflow warning in hack.topl.c pline() function by adding n0 > 0 check

## [1.1.1] - 2025-08-28

### Added

- **Comprehensive security audit**: Systematic review and hardening of all game logic files
- **Portability layer**: Added compat.h for BSD function compatibility

### Fixed

- **SECURITY**: Fixed 150+ array bounds violations across all game systems
- **SECURITY**: Added bounds checking to prevent buffer overflows
- **SECURITY**: Fixed null pointer dereferences in monster, object, and room systems  
- **SECURITY**: Protected against integer overflow in tracking and scoring systems
- **SECURITY**: Secured format string vulnerabilities in error reporting
- **SECURITY**: Fixed memory corruption issues in worm segments and vault guards
- **CRITICAL**: Strength overflow bug that could instantly kill players (eating spinach, potions) *(2026 note: this is a defensive guard. The original arithmetic caps strength at 118, within `schar` range, so the overflow was not reachable in normal play.)*
- **CRITICAL**: Coordinate sign conversion bugs causing wraparound issues
- **BUILD**: Fixed format-nonliteral warnings with pragma directives
- **BUILD**: Resolved index/rindex macro collisions with variable names

### Changed

- Removed index/rindex macros from hack.h, moved to compat.h
- Renamed 'index' variable to 'idx' in makedefs.c to avoid collisions
- Added format string validation to block dangerous %n specifier

## [1.1.0] - 2025-08-23

### Added

- **Terminal resize protection**: SIGWINCH handler prevents display corruption from dynamic terminal sizing

### Fixed

- **CRITICAL**: Terminal resize corruption causing map display bugs and wall-walking glitches
- **CRITICAL**: Message buffer concatenation overflow with wide terminals (CO > 80)
- **CRITICAL**: --More-- prompt positioning bugs in topline system
- **SECURITY**: Eliminated all 151 char-subscript buffer underflow vulnerabilities
- **SECURITY**: Fixed 30 strict-aliasing undefined behavior violations
- **SECURITY**: Resolved all uninitialized variable warnings with -Werror gates
- **SECURITY**: Fixed 10 control-reaches-end-of-non-void-function undefined behavior issues
- **SECURITY**: Fixed 16 implicit-fallthrough undefined behavior cases
- **SECURITY**: Disabled dangerous fuzzing functions that could create undeletable files

### Changed

- Updated all signed char array indexing to safe unsigned char casting
- Enhanced EGD macro in hack.vault.c with proper function wrapper
- Added proper return statements to all void functions
- Implemented fallthrough annotations for intentional switch cases
- Configured MSan with non-aborting mode for uninstrumented library compatibility

## [1.0.6] - 2025-08-14

### Added

- Historical references and fixed build config in CMake

## [1.0.5] - 2025-08-12

### Added

- Coding standards documentation for non-original code contributions
- Historical source files and game commands documentation

### Changed  

- Refactored memory allocation to ANSI C standards
- Improved asset copying logic to handle files uniformly with better error messaging
- Updated CMake and CI configuration for BSD builds
- Enhanced CPack configuration with optional packaging support

### Technical

- Preserved original 1984 behavior while eliminating casting requirements in memory allocation
- Enhanced build system reliability across different platforms

## [1.0.4] - 2025-08-11

### Added

- Hybrid binary+source tarballs containing both static executable and source code
- BSD-specific build instructions for FreeBSD, OpenBSD, and NetBSD
- Support for building from hybrid tarballs without separate source download
- CI testing for published hybrid tarballs on release tags
- FreeBSD CI reliability improvements

### Fixed

- Shell syntax error in static-build.sh (apostrophe in comment breaking Docker string)
- BusyBox tar compatibility issues with GNU tar-specific options
- Missing source files in static binary releases preventing user rebuilds
- CI flakes in FreeBSD environment by removing interactive game execution
- TLS certificate issues in CI with ca_root_nss package addition

### Changed

- Static build script now includes CMakeLists.txt, config.h.in, and src/ directory
- Updated documentation with hybrid tarball usage instructions
- Improved cross-platform build documentation
- Enhanced CI with hard failure tests for required files instead of soft warnings

## [1.0.3] - 2025-08-10

### Added

- Portable RNG seeding with CMake feature detection
- Support for arc4random, arc4random_buf, getentropy, and srandomdev across platforms
- Proper curses library detection replacing hardcoded termcap linking
- Fallback delay_output implementation for systems without curses version

### Fixed

- Build failures on NetBSD/pkgsrc due to missing delay_output symbol
- Function name conflicts with curses library (unctrl, timeout, delay_output)
- OS-specific #ifdef dependencies that broke portability
- Hardcoded termcap library detection causing link failures

### Changed

- Replaced OS-specific `#ifdef __linux__` with portable feature detection
- Updated CMake to use `find_package(Curses REQUIRED)`
- Renamed internal functions to avoid curses conflicts: `unctrl()` → `hack_unctrl()`, `timeout()` → `hack_timeout()`
- Enhanced static build script with better library detection and quality checks

### Technical

- All original 1984 code preserved via comments, not deleted
- Added CMake feature detection for RNG functions
- Improved static binary build process with libbsd support
- Universal build compatibility across Linux, NetBSD, macOS

## [1.0.2] - 2025-08-08

### Added

- Static binary release for Linux x86_64
- Prebuilt distribution with no external dependencies
- Enhanced static build pipeline with Docker-based compilation

### Changed

- Updated static build script for better reliability and reproducibility
- Improved packaging with proper permissions and launcher script

### Technical

- Static linking against ncurses for zero-dependency distribution
- Optimized binary size and performance

## [1.0.1] - 2025-08-06

### Added

- Modern flock()-based locking system replacing unreliable 1984 link() locking
- Automatic cleanup of stale lock files on process death
- Enhanced save system with versioned directories and backup support

### Fixed

- "Game in progress" hangs caused by stale lock files
- Filesystem compatibility issues with modern systems
- Segfault in death screen (hack.rip.c) caused by buffer overflow in name centering
- RIP screen display issues with various username lengths

### Changed

- Complete K&R to ANSI C conversion for entire codebase (~250 functions)
- Updated read-only string literals to writable arrays for compiler compatibility
- Improved error handling and memory safety throughout

### Technical

- Preserved 100% authentic 1984 gameplay mechanics and balance
- Enhanced build system with CMake replacing vintage Makefiles
- Modern signal handling for Unix window environments

## [1.0.0] - 2025-08-01

### Added

- Initial public release of restoHack
- Complete playable restoration of 1984 Hack game
- All core game systems: character creation, inventory, combat, magic, shops
- Full dungeon generation with authentic maze algorithms
- Save/load system with proper exit handling
- Terminal display with complete termcap support

### Technical

- CMake-based build system for modern compatibility
- Cross-platform support (Linux, macOS, BSD)
- POSIX-only dependencies for maximum portability
- Complete preservation of original 1984 game logic
- Zero external dependencies beyond standard C library and curses

### Game Features

- Multiple character classes: Tourist, Wizard, Fighter, Caveman
- Authentic item generation and cursed/blessed mechanics
- Monster AI including pets, shopkeepers, and guards
- Magic system with potions, scrolls, and wands
- Shop system with authentic billing mechanics
- Permadeath with proper tombstone generation
