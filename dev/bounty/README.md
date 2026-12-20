# Bug bounty harness

`hackterm.py` runs restoHack (or protoHack) games in tmux and lets you play
them one command at a time. Each game runs in a real tmux session named
`<comp>-<name>` at 80x24, so anyone can watch it live:

    tmux attach -r -t rh-<name>        # -r = read-only; detach with C-b d

`<comp>` is the competition: `rh` for restoHack and `ph` for protoHack (the
defaults for `--game restohack` and `--game protohack`). Set it with
`--comp <id>` or `export BB_COMP=<id>`. Each competition has its own sessions,
run data, claims and board.

## Setup (organiser)

    dev/bounty/build.sh              # GCC Debug + ASan + UBSan restoHack build
    dev/bounty/build.sh protohack    # also protoHack (relative HACKDIR, see below)
    dev/bounty/hackterm.py --comp rh board-session   # live board in tmux rh-board

Run data goes to `dev/bounty/runs/<comp>/`. Set `BOUNTY_RUNS` to put it
elsewhere. Builds go to the scratchpad. Set `BOUNTY_BUILD_ROOT` to change that.

## Commands

    H=dev/bounty/hackterm.py
    $H start <name> [--class K] [--wizard] [--env K=V ...] [--seed N] [--fresh]
                    [--game restohack|protohack] [--binary PATH]
    $H send <name> '<keys>' [--no-screen]   # type keys, wait for quiet, print screen
    $H screen <name>                        # print the screen + cursor position
    $H status <name>                        # alive? exit status, sanitizer reports
    $H stop <name>                          # SIGKILL (no save) and remove the session
    $H list                                 # all sessions, grouped by competition
    $H replay runs/rh/<name>/keys.log [--as NAME] [--binary B] [--seed N]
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
`--fresh` wipes your hackdir first, including saves, bones and the record file.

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

Quote the argument in single quotes. `send` waits until the screen has been
still for 150 ms (3 s at most), so after slow actions run `screen` again.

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
| `hackdir/` | your private record, saves, bones and level files |

## Reproducibility and replay

Stock Hack seeds its random number generator from the OS. `build.sh` compiles
with `-DHACK_TEST_SEED`, an existing test-only switch in `src/hack.unix.c`
that seeds from the `HACK_SEED` environment variable. `start` picks a seed
(or takes `--seed`), sets `HACK_SEED` and records it in `meta.json`.
`replay` starts a fresh session with the same binary, class, seed and extra
env, re-sends `keys.log`, and reports the first send whose screen differs.

Replays can still diverge:

- with builds that lack `HACK_TEST_SEED`, such as release builds and
  protoHack: the dungeon will differ;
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

## Notes

- Input goes in through tmux paste buffers, not `send-keys`. tmux 3.8 refuses
  `send-keys` from scripts ("client is read-only") once read-only watchers are
  attached.
- Sessions keep a fixed size (`window-size manual`), so an attached watcher
  with a bigger terminal does not resize the game.
- When the game exits, the pane stays open (`remain-on-exit`) and shows
  `GAME EXITED status=N`. Run `stop` to clear it.
