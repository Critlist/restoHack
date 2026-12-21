# Bug bounty harness

`hackterm.py` runs restoHack (or protoHack) games in tmux and lets you play
them one command at a time. Each game runs in a real tmux session named
`<comp>-<name>` at 80x24, so anyone can watch it live:

    tmux attach -r -t rh-<name>        # -r = read-only; detach with C-b d

`<comp>` is the competition: `rh` for restoHack and `ph` for protoHack (the
defaults for `--game restohack` and `--game protohack`). Set it with
`--comp <id>` or `export BB_COMP=<id>`. Each competition has its own sessions,
run data, claims and board.

## Running a competition, end to end

1. **Build** the sanitizer binaries:

       dev/bounty/build.sh              # GCC Debug + ASan + UBSan restoHack
       dev/bounty/build.sh protohack    # also protoHack (relative HACKDIR, see below)

   Builds go to `dev/bounty/build-asan/` (`resto/`, `proto/`; gitignored).
   Set `BOUNTY_BUILD_ROOT` to put them elsewhere; `hackterm.py` reads the same
   variable to find its default binaries. `PROTOHACK_SRC` points at the
   protoHack checkout (default `/home/mjh/projects/protoHack`).

2. **Start the board** in its own tmux session, `<comp>-board`:

       dev/bounty/hackterm.py --comp rh board-session

3. **Brief the contestants.** Each one gets a name and this README; they
   play with the contestant commands below (`start`, `send`, `screen`,
   `status`, `claims`, `claim`). Give every contestant the same `--comp`
   (or `export BB_COMP=rh`). Run data goes to `dev/bounty/runs/<comp>/`
   (gitignored); set `BOUNTY_RUNS` to put it elsewhere.

4. **Watch** the games and the board on one screen (see "Watching a
   competition"):

       dev/bounty/wall.sh rh

5. **Judge** claims as they come in (see "Judging"), and run `verify-board`
   now and then and at the end.

6. **Clean up**: `hackterm.py stop <name>` for each game (or
   `tmux kill-session -t rh-<name>`), and kill `rh-board` and `rh-wall`.
   The run data stays in `runs/<comp>/`.

## Watching a competition

    dev/bounty/wall.sh rh|ph [--no-attach]

`wall.sh` opens tmux session `<comp>-wall`. Its first window, `all`, tiles
the board and every running `<comp>-*` game; then there is one full-size
window per game. In the wall, `C-b z` zooms the pane under the cursor,
`C-b o` moves to the next pane, `C-b n`/`C-b p` change window, and `C-b d`
leaves (the games keep running). Re-run it to pick up games started later.

Each pane runs `view.sh <session>`, which mirrors a session with
`capture-pane` and redraws only when the screen changes. It attaches no tmux
client, so it can never type into a game, resize it, or break the driver's
input (see "tmux gotchas"). To watch one game directly instead:

    tmux attach -r -t rh-<name>        # -r = read-only; detach with C-b d

## Commands

    H=dev/bounty/hackterm.py
    $H start <name> [--class K] [--wizard] [--env K=V ...] [--seed N] [--fresh]
                    [--game restohack|protohack] [--binary PATH] [--timeout S]
    $H send <name> '<keys>' [--no-screen]   # type keys, wait for quiet, print screen
    $H screen <name>                        # print the screen + cursor position
    $H status <name>                        # alive? exit status, sanitizer reports
    $H stop <name>                          # SIGKILL (no save) and remove the session
    $H list                                 # all sessions, grouped by competition
    $H replay runs/rh/<name>/keys.log [--as NAME] [--binary B] [--seed N]
    $H board-session                        # live board in tmux <comp>-board
    $H claim <name> --title ... --severity critical|high|medium|low \
                    --where file:line --repro <keys.log or steps file> --explain ...
    $H claims [--mine <name>]               # titles only, so you can avoid duplicates
    $H board [--watch]                      # leaderboard
    $H verify-board                         # check the claim log for tampering
    $H judge <id> --status verified|rejected|duplicate-of:<id> \
                  [--severity LEVEL] [--note ...]          # JUDGE ONLY

Names are 1-20 letters, digits or `_`.

`start` creates your private hackdir, launches the game and answers the
start-up prompts for you: experienced player, class (random unless you give
`--class`, one of T S F K C W), and the "Hit space" and `--More--` screens.
It stops at the first map. If you have a saved game, `start` restores it.
`meta.json` records the class the game was actually given, or `null` when it
never asked (a restored save, or protoHack, which has no classes);
`class_requested` keeps what you passed.

`--fresh` wipes your hackdir first, including saves, bones and the record
file, and starts new logs: `keys.log` and `screens.log` move to `keys.log.1`
and `screens.log.1` (older ones shift to `.2`, `.3`, ...), and old sanitizer
reports move to `reports.1/`. So after `--fresh`, `keys.log` holds exactly
this game and `status` shows only this game's reports.

`start` gives up when the map has not appeared after 20 s (`--timeout S`, or
`BOUNTY_START_TIMEOUT`), or after 6 s on a screen it has no answer for that
does not change. It then prints the last screen and exits with status 1; the
session stays up so you can `send` keys or `stop` it.

### Keys

`send` types its argument literally, with these escapes:

| write      | sends                    |
|------------|--------------------------|
| `^X`       | Ctrl-X (`^[` is Esc, `^?` is DEL) |
| `\e`       | Esc                      |
| `\r`       | Enter (CR)               |
| `\n`       | LF (also works as Enter in Hack) |
| `\t` `\s`  | Tab, space               |
| `\^` `\\`  | a literal `^` or `\`     |
| `\xHH`     | any byte                 |
| `\b`       | erase one character (the pane's erase character, DEL) |
| `\k`       | erase the whole line (the pane's kill character, ^U; restoHack only) |

Quote the argument in single quotes. `send` waits until the screen has been
still for 150 ms (3 s at most), so after slow actions run `screen` again.

**Editing at a prompt** (engrave, call, wish, genocide, options, ...): use
`\b` to erase a character. It sends the erase character from the game
pty's terminal settings (`stty erase`, `^?` = DEL in tmux), which is what
every prompt in restoHack and protoHack accepts. restoHack also accepts
`^H`, but protoHack's root `hack` takes only DEL and stores `^H` as a
character (its 1982 comment: "only delete will delete chars (BUG)").
`\k` sends the kill character (`^U`): restoHack erases the line, protoHack
has no kill character and stores it. Esc cancels a restoHack prompt and
ends a protoHack one (with what was typed so far).

Spaces you type at a prompt are invisible. If a prompt keeps coming back
("To what level do you want to teleport?"), you probably typed spaces into
it (for example `\s` meant for a `--More--` that was already gone): erase
them with `\b`, or Esc and start again.

## Playing Hack (1984)

- Move with `h j k l` (west, south, north, east) and `y u b n` (diagonals).
  Capitals (`H J K L ...`) run.
- `--More--` needs a **space**. Esc does not dismiss it.
- `i` inventory, `,` pick up, `d` drop, `w` wield, `W` wear, `T` take off,
  `P` put on ring, `R` remove ring, `q` quaff, `r` read, `z` zap, `e` eat,
  `t` throw, `a` apply, `s` search, `>` `<` stairs, `.` rest.
- `S` saves and quits. `Q` quits.
- `?` shows help, `/` identifies a map symbol.
- `^T` teleport, `^R` redraw, `^P` repeat the last message, `#` extended
  command, `O` options, `\` discoveries, `^` identify a trap.
- Wizard mode (`--wizard`, `-D`, player name "wizard"). 1984 Hack has no
  wizard debug commands. Wizard mode instead gives extra starting inventory
  (`--env INVENT=<n>,<n>,...`, object numbers), writes no bones or record entry,
  and reads more environment variables: `--env SHOPTYPE=<c>` forces the shop
  type on every level that gets a shop (`z` zoo, `m` morgue, or a shop
  symbol), `--env GENOCIDED=<letters>` pre-genocides monsters (`!abc` means
  all except a, b, c), and `--env MAGIC=n<c>` reseeds the RNG with the byte
  `<c>`.

## Finding and claiming a bug

1. Play, poke at edge cases, read the source (`src/`) and compare with the
   1984 original (`docs/historical/original-source/`).
2. Watch for the banner. `send` and `screen` print
   `!!! SANITIZER REPORT: <file>` as soon as ASan or UBSan writes a report.
   `status` lists every report. A report is the strongest evidence you can
   have.
3. Keep your evidence: your `keys.log` already records every key you sent.
   Check that `replay` reproduces the bug.
4. Look first: `claims` lists the titles already filed. The earliest claim
   wins, and later copies are ruled duplicates.
5. File the claim: `claim <name> --title ... --severity ... --where file:line
   --repro runs/rh/<name>/keys.log --explain "what happens, what should happen"`.
   The CLI copies your repro, screens, meta and sanitizer logs into
   `runs/<comp>/claims/<id>/`.

## Scoring

Severity weights (the judge may re-grade a claim):

| severity | weight | meaning |
|----------|--------|---------|
| critical | 4 | memory error, crash, save loss or corruption |
| high     | 3 | game-breaking or outcome-changing deviation from the 1984 game |
| medium   | 2 | minor deviation from the 1984 behaviour |
| low      | 1 | cosmetic or display |

- **Bugs**: the number of your claims ruled verified.
- **Criticality**: the sum of the weights of your verified claims.
- **Grade** = Bugs + Criticality − rejected claims. Each rejected claim costs
  1 point. Duplicates cost nothing and earn nothing.

The board is sorted by Grade, with ties broken by Criticality.

`runs/<comp>/claims.jsonl` is an append-only log of claim and judge events.
Each line carries the hash of the line before it. Only the CLI writes to it:
the file is read-only between writes, and writes take a `flock` on
`.claims.lock`. `verify-board` checks the hash chain, ids, timestamps, the head
anchor (`.claims.head`) and the `board.json` snapshot, and recomputes every
score from the history, so a hand edit shows up. A determined local process
could rewrite the whole chain, so the judge should note the head hash that
`verify-board` prints from time to time.

## Logs (`runs/<comp>/<name>/`)

| file | content |
|------|---------|
| `keys.log` | one JSON line per `send`: seq, time, keys, a hash of the screen afterwards |
| `screens.log` | the screen text after every send, and after start-up |
| `meta.json` | binary and its sha256, git commit, class, seed, env, argv, last exit |
| `events.log` | start, stop and exit events |
| `asan.<pid>`, `ubsan.<pid>` | sanitizer reports |
| `keys.log.N`, `screens.log.N`, `reports.N/` | logs and reports of earlier games, archived by `start --fresh` (1 = the most recent) |
| `hackdir/` | your private record, saves, bones and level files |

## Reproducibility and replay

Stock Hack seeds its random number generator from the OS. `build.sh` compiles
with `-DHACK_TEST_SEED`, an existing test-only switch in `src/hack.unix.c`
that seeds from the `HACK_SEED` environment variable. `start` picks a seed
(or takes `--seed`), sets `HACK_SEED` and records it in `meta.json`.
`replay` starts a fresh session with the same binary, class, seed and extra
env, re-sends `keys.log`, and reports the first send whose screen differs.

Replays can still diverge:

- with builds that lack `HACK_TEST_SEED`, such as release builds: the
  dungeon will differ;
- in protoHack. `build.sh protohack` adds `-DHACK_TEST_SEED` and `start`
  always passes `HACK_SEED` (no `--env HACK_SEED=<n>` needed), but only root
  `hack` reads it, and only for its own `rand()`: every level is made by the
  separate `mklev` program, which seeds from its pid, so level layouts
  differ. `hack-exp1` has no `HACK_TEST_SEED` code at all;
- on date-dependent events (moon phase, Friday the 13th, night);
- after a save and restore, or with leftover bones in your hackdir. `replay`
  always uses a fresh hackdir.

## Hackdir isolation

- **restoHack** has a runtime `-d <dir>` option (`src/hack.main.c`). Every
  contestant gets a copy of the build's hackdir in `runs/<comp>/<name>/hackdir`,
  and the shared binary runs with `-d` pointing at it.
- **protoHack** has no `-d`, and its HACKDIR is compiled in.
  `build.sh protohack` builds with `-DHACKDIR_OVERRIDE=hackdir`, a relative
  path. `hackterm` copies the binary into the run dir next to a private
  `hackdir` (or `hackdir-exp1` for `hack-exp1`, plus `mklev` for root hack)
  and runs it with the run dir as its working directory. If the binary has an
  absolute HACKDIR compiled in, `start` warns that contestants would share it.
- The game environment is clean (`env -i`). It always sets `USER` and
  `LOGNAME`, because protoHack crashes when `getlogin()` fails.

## Judging

The judge rules on each claim with the evidence in `runs/<comp>/claims/<id>/`:
the repro, `keys.log`, `screens.log`, `meta.json`, `events.log` and any
sanitizer reports. To check a repro, replay it:

    $H replay runs/rh/claims/<id>/keys.log --as judge<id>

(the claim dir has the contestant's `meta.json`, so the replay uses the same
binary, class, seed and env). Then rule:

    $H judge <id> --status verified [--severity high] --note "reproduced"
    $H judge <id> --status rejected --note "1984 behaviour, see hack.do.c:123"
    $H judge <id> --status duplicate-of:<earlier id>

A later ruling on the same claim replaces the earlier one. `--severity`
re-grades the claim. The board updates within 5 s.

## Verifying the board

    $H verify-board

prints the board recomputed from the claim log, the number of events and
the head hash, then `VERIFY OK` or `VERIFY FAILED` with the problems (exit
status 1). It catches hand edits of `claims.jsonl` (record hash, chain),
removed or added lines (head anchor `.claims.head`), out-of-order ids or
timestamps, missing evidence dirs, and a `board.json` that does not match
the recomputed scores. Note the head hash it prints during the contest, and
compare at the end.

## tmux gotchas (tmux 3.8a)

- **Read-only clients break `send-keys`.** Once any client is attached with
  `tmux attach -r`, `send-keys` from a script fails with "client is
  read-only". So the driver types with `load-buffer` + `paste-buffer`, one
  byte per paste, and `wall.sh`/`view.sh` mirror sessions with
  `capture-pane` rather than attaching clients.
- **`paste-buffer` needs `-S`.** Without it tmux 3.8a sanitizes control
  characters in the paste: Esc arrived as `^` `[`, and `^P` as `^` `P`, so
  Esc could not cancel a prompt and `^P`/`^R`/`^T` ran the `^` command.
  `-S` delivers the raw bytes. `-r` keeps LF as LF, `-d` deletes the buffer.

## Notes

- Sessions keep a fixed size (`window-size manual`), so an attached watcher
  with a bigger terminal does not resize the game.
- When the game exits, the pane stays open (`remain-on-exit`) and shows
  `GAME EXITED status=N`. Run `stop` to clear it.
