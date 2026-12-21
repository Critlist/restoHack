#!/usr/bin/env python3
"""hackterm - drive restoHack / protoHack games in tmux for the bug bounty.

Every game runs in a real tmux session named <comp>-<name> (80x24), e.g.
rh-explorer, so people can watch with `tmux attach -r -t rh-explorer`.
<comp> is the competition: "rh" (restoHack) or "ph" (protoHack) by default,
chosen with --comp or BB_COMP.  Stdlib only.  See README.md.
"""

import argparse
import contextlib
import datetime as dt
import fcntl
import hashlib
import json
import os
import random
import re
import shlex
import shutil
import signal
import subprocess
import sys
import termios
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
RUNS = Path(os.environ.get("BOUNTY_RUNS", HERE / "runs")).resolve()
# build.sh puts its builds here (gitignored); same override variable.
DEFAULT_BUILD_ROOT = Path(os.environ.get(
    "BOUNTY_BUILD_ROOT", HERE / "build-asan"))
DEFAULT_BINARY = {
    "restohack": DEFAULT_BUILD_ROOT / "resto" / "hack",
    "protohack": DEFAULT_BUILD_ROOT / "proto" / "hack",
}
DEFAULT_COMP = {"restohack": "rh", "protohack": "ph"}
COLS, ROWS = 80, 24
CLASSES = "TSFKCW"  # Tourist Speleologist Fighter Knight Cave-man Wizard
QUIET_S = 0.15      # screen must be unchanged this long ...
MAX_WAIT_S = 3.0    # ... or we stop waiting after this long
START_TIMEOUT_S = float(os.environ.get("BOUNTY_START_TIMEOUT", "20"))
START_STALL_S = 6.0  # give up on start-up sooner if nothing changes this long
KEY_GAP_S = 0.01    # pause between the keys of one send
# Criticality weights (README "Scoring")
SEVERITY_WEIGHT = {"critical": 4, "high": 3, "medium": 2, "low": 1}
REJECTED_PENALTY = 1
NAME_RE = re.compile(r"^[A-Za-z0-9_]{1,20}$")
COMP_RE = re.compile(r"^[a-z0-9]{1,8}$")

COMP = None  # set in main()


def die(msg, code=2):
    print(f"hackterm: {msg}", file=sys.stderr)
    sys.exit(code)


def now_iso():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="microseconds")


def comp_dir():
    return RUNS / COMP


# --------------------------------------------------------------------- tmux

def tmux(*args, check=True):
    r = subprocess.run(["tmux", *args], capture_output=True, text=True)
    if check and r.returncode != 0:
        die(f"tmux {' '.join(args)}: {r.stderr.strip()}")
    return r


def session_exists(sess):
    return tmux("has-session", "-t", f"={sess}", check=False).returncode == 0


def pane_info(sess):
    """dict with pid, dead, status, signal, cx, cy; None if no session."""
    if not session_exists(sess):
        return None
    fmt = ("#{pane_pid}|#{pane_dead}|#{pane_dead_status}|#{pane_dead_signal}"
           "|#{cursor_x}|#{cursor_y}")
    out = tmux("display-message", "-p", "-t", f"={sess}:", fmt).stdout.strip()
    pid, dead, status, sig, cx, cy = (out.split("|") + [""] * 6)[:6]
    return {"pid": int(pid) if pid.isdigit() else None, "dead": dead == "1",
            "status": status or None, "signal": sig or None,
            "cx": cx, "cy": cy}


def capture(sess):
    r = tmux("capture-pane", "-p", "-t", f"={sess}:", check=False)
    if r.returncode != 0:
        return ""
    lines = r.stdout.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    return "\n".join(l.rstrip() for l in lines)


def wait_quiet(sess, quiet=QUIET_S, max_wait=MAX_WAIT_S):
    """Poll until the screen has not changed for `quiet` seconds."""
    start = time.monotonic()
    last = capture(sess)
    last_change = start
    while True:
        time.sleep(0.03)
        cur = capture(sess)
        t = time.monotonic()
        if cur != last:
            last, last_change = cur, t
        elif t - last_change >= quiet:
            return cur
        if t - start >= max_wait:
            return cur


def send_bytes(sess, data, gap=KEY_GAP_S):
    """Type raw bytes into the pane, one key at a time.  Uses a paste buffer
    rather than send-keys: tmux 3.8 refuses send-keys here ("client is
    read-only") once read-only watchers are attached to the server.  -r keeps
    bytes as they are (no LF->CR), -d deletes the buffer."""
    buf = f"hackterm-{sess}-{os.getpid()}"
    for i, b in enumerate(data):
        r = subprocess.run(["tmux", "load-buffer", "-b", buf, "-"],
                           input=bytes([b]), capture_output=True)
        if r.returncode != 0:
            die(f"tmux load-buffer: {r.stderr.decode().strip()}")
        tmux("paste-buffer", "-S", "-d", "-r", "-b", buf, "-t", f"={sess}:")
        if gap and i + 1 < len(data):
            time.sleep(gap)


# ------------------------------------------------------------------ keys

def pane_tty_chars(sess):
    """(erase, kill) bytes of the game's terminal, read from the pane's pty.
    The game takes its erase and kill characters from these settings
    (restoHack src/hack.tty.c), so \\b and \\k send exactly what it expects.
    The tmux default is erase ^? (DEL) and kill ^U."""
    erase, kill = 0x7F, 0x15
    if not sess:
        return erase, kill
    tty = tmux("display-message", "-p", "-t", f"={sess}:", "#{pane_tty}",
               check=False).stdout.strip()
    with contextlib.suppress(OSError, termios.error):
        fd = os.open(tty, os.O_RDONLY | os.O_NOCTTY | os.O_NONBLOCK)
        try:
            cc = termios.tcgetattr(fd)[6]
        finally:
            os.close(fd)
        e, k = (c if isinstance(c, int) else ord(c)
                for c in (cc[termios.VERASE], cc[termios.VKILL]))
        # 0 or 0xff means "disabled"; keep the defaults then
        erase = e if e not in (0, 0xFF) else erase
        kill = k if k not in (0, 0xFF) else kill
    return erase, kill


def parse_keys(s, sess=None):
    """Literal text with escapes: ^X = Ctrl-X (^[ = Esc, ^? = DEL),
    \\e Esc, \\n LF, \\r CR (Enter), \\t Tab, \\s space, \\^ literal ^,
    \\\\ literal backslash, \\xHH any byte, \\b erase one character and
    \\k erase the line (the pane's erase and kill characters)."""
    tty_chars = None
    out = bytearray()
    i = 0
    while i < len(s):
        c = s[i]
        if c == "^" and i + 1 < len(s):
            n = s[i + 1]
            if n == "?":
                out.append(0x7F)
            elif n.upper() in "@ABCDEFGHIJKLMNOPQRSTUVWXYZ[\\]^_":
                out.append(ord(n.upper()) & 0x1F)
            else:
                die(f"bad control key ^{n} (use \\^ for a literal ^)")
            i += 2
        elif c == "\\" and i + 1 < len(s):
            n = s[i + 1]
            simple = {"e": 0x1B, "n": 0x0A, "r": 0x0D, "t": 0x09, "s": 0x20,
                      "^": ord("^"), "\\": ord("\\")}
            if n in simple:
                out.append(simple[n])
                i += 2
            elif n in "bk":
                if tty_chars is None:
                    tty_chars = pane_tty_chars(sess)
                out.append(tty_chars[0] if n == "b" else tty_chars[1])
                i += 2
            elif n == "x" and re.match(r"[0-9a-fA-F]{2}$", s[i + 2:i + 4]):
                out.append(int(s[i + 2:i + 4], 16))
                i += 4
            else:
                die(f"bad escape \\{n}")
        else:
            out += c.encode()
            i += 1
    return bytes(out)


# ------------------------------------------------------------- run dirs

def check_name(name):
    if not NAME_RE.match(name):
        die("name must be 1-20 chars of letters, digits or _")
    return name


def rundir(name):
    return comp_dir() / check_name(name)


def sess_of(name):
    return f"{COMP}-{check_name(name)}"


def load_meta(name):
    p = rundir(name) / "meta.json"
    return json.loads(p.read_text()) if p.exists() else {}


def save_meta(name, meta):
    (rundir(name) / "meta.json").write_text(json.dumps(meta, indent=2) + "\n")


def sanitizer_reports(rd):
    if not rd.is_dir():
        return []
    return sorted(p for p in rd.glob("*san.*") if p.is_file()
                  and p.stat().st_size > 0)


def report_summary(p):
    try:
        lines = p.read_text(errors="replace").splitlines()
    except OSError:
        return "(unreadable)"
    for line in lines:
        if line.startswith("SUMMARY:"):
            return line
    for line in lines:
        if "runtime error" in line or "ERROR:" in line:
            return line.strip()
    return lines[0] if lines else "(empty)"


def new_report_banners(name):
    """Banner text for sanitizer reports not reported before."""
    rd = rundir(name)
    seen_p = rd / ".seen_reports"
    seen = set(seen_p.read_text().split()) if seen_p.exists() else set()
    out = []
    for p in sanitizer_reports(rd):
        if p.name not in seen:
            seen.add(p.name)
            out.append("!" * 78 + f"\n!!! SANITIZER REPORT: {p}\n!!! "
                       f"{report_summary(p)}\n" + "!" * 78)
    if rd.exists():
        seen_p.write_text("\n".join(sorted(seen)) + "\n")
    return "\n".join(out)


def git_commit(path):
    r = subprocess.run(["git", "-C", str(path), "rev-parse", "HEAD"],
                       capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


def record_exit(name, info):
    meta = load_meta(name)
    if not meta:
        return
    if meta.get("exit") is None or meta["exit"].get("pid") != info["pid"]:
        meta["exit"] = {"pid": info["pid"], "status": info["status"],
                        "signal": info["signal"], "time": now_iso()}
        save_meta(name, meta)
        with open(rundir(name) / "events.log", "a") as f:
            f.write(json.dumps({"t": now_iso(), "event": "exit",
                                **meta["exit"]}) + "\n")


def screen_block(name, screen=None):
    sess = sess_of(name)
    info = pane_info(sess)
    if info is None:
        return f"[{sess}] no such session"
    if screen is None:
        screen = capture(sess)
    state = ("ALIVE" if not info["dead"] else
             f"GAME EXITED status={info['status']}" +
             (f" signal={info['signal']}" if info["signal"] else ""))
    hdr = f"[{sess}] cursor=({info['cx']},{info['cy']}) {state}"
    banner = new_report_banners(name)
    if info["dead"]:
        record_exit(name, info)
    rows = screen.split("\n")
    rows += [""] * (ROWS - len(rows))
    body = "\n".join(rows[:ROWS])
    return "\n".join(x for x in (banner, hdr, "-" * COLS, body, "-" * COLS)
                     if x)


# ----------------------------------------------------------------- start

STARTUP_RULES = [
    # (regex on the last non-empty screen line, reply, what)
    (re.compile(r"experienced player\? \[ny\]\s*$"), None, "experienced"),
    (re.compile(r"\[[A-Z]{4,}\]\s*$"), None, "class"),
    (re.compile(r"Who are you\?\s*$"), None, "name"),
    (re.compile(r"Hit space to continue:?\s*$"), b" ", "space"),
    (re.compile(r"--More--\s*$"), b" ", "more"),
    (re.compile(r"--Hit space to continue--\s*$"), b" ", "space"),
    (re.compile(r"\((END|end)\)\s*$|^:\s*$"), b"q", "pager"),
]
MAP_RE = re.compile(r"(Dlvl|Level)\s*:?\s*\d+.*Hp")


def is_map(screen):
    lines = [l for l in screen.split("\n") if l.strip()]
    return bool(lines) and bool(MAP_RE.search(lines[-1]))


def drive_startup(sess, cls, pname, timeout=START_TIMEOUT_S,
                  stall=START_STALL_S):
    """Answer start-up prompts until the first map screen.  Gives up after
    `timeout` seconds, or sooner when the screen shows no prompt we know and
    has not changed for `stall` seconds.  Returns (screen, answers given)."""
    steps = []
    deadline = time.monotonic() + timeout
    answered = {}
    stalled_screen, stalled_since = None, time.monotonic()
    while time.monotonic() < deadline:
        screen = wait_quiet(sess, quiet=0.3, max_wait=3.0)
        if screen != stalled_screen:
            stalled_screen, stalled_since = screen, time.monotonic()
        info = pane_info(sess)
        if info is None or info["dead"]:
            return screen, steps + ["game exited during start-up"]
        lines = [l for l in screen.split("\n") if l.strip()]
        last = lines[-1] if lines else ""
        top = screen.split("\n")[0] if screen else ""
        if is_map(screen) and "--More--" not in top:
            return screen, steps
        reply = None
        for rx, rep, what in STARTUP_RULES:
            if rx.search(last) or (what == "more" and rx.search(top)):
                if what == "experienced":
                    rep = b"y"
                elif what == "class":
                    rep = cls.encode()
                elif what == "name":
                    rep = pname.encode() + b"\r"
                reply = (rep, what)
                break
        if reply is None:
            if time.monotonic() - stalled_since >= min(stall, timeout):
                return screen, steps + [
                    f"no known prompt and no change for {stall:g}s"]
            time.sleep(0.3)
            continue
        key = (reply[1], screen)
        answered[key] = answered.get(key, 0) + 1
        if answered[key] > 3:   # the same prompt keeps coming back
            return screen, steps + [f"stuck at {reply[1]}"]
        steps.append(reply[1])
        send_bytes(sess, reply[0])
    return capture(sess), steps + [
        f"timeout after {timeout:g}s waiting for the map"]


def archive_run_logs(rd):
    """--fresh: start a new keys.log and screens.log and clear sanitizer
    reports, keeping the old ones like logrotate: keys.log -> keys.log.1,
    keys.log.1 -> keys.log.2, ...; the reports move to reports.1/."""
    def rotate(path):
        n = 1
        while path.with_name(f"{path.name}.{n}").exists():
            n += 1
        for k in range(n, 1, -1):
            path.with_name(f"{path.name}.{k - 1}").rename(
                path.with_name(f"{path.name}.{k}"))
        path.rename(path.with_name(f"{path.name}.1"))

    archived = []
    for f in ("keys.log", "screens.log"):
        if (rd / f).exists():
            rotate(rd / f)
            archived.append(f"{f} -> {f}.1")
    reps = [p for p in rd.glob("*san.*") if p.is_file()]
    if reps:
        if (rd / "reports").exists():
            rotate(rd / "reports")
        (rd / "reports").mkdir()
        for p in reps:
            p.rename(rd / "reports" / p.name)
        rotate(rd / "reports")
        archived.append(f"{len(reps)} sanitizer report(s) -> reports.1/")
    (rd / ".seen_reports").unlink(missing_ok=True)
    return archived


def copy_tree_fresh(src, dst):
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst, symlinks=False)


def prepare_game(args, rd, meta):
    """Set up the contestant's private hackdir.  Returns (argv, cwd)."""
    game = args.game
    binary = (Path(args.binary).resolve() if args.binary
              else DEFAULT_BINARY[game])
    if not binary.is_file():
        die(f"binary not found: {binary} (run dev/bounty/build.sh?)")
    bdir = binary.parent
    meta["binary"] = str(binary)
    meta["binary_sha256"] = hashlib.sha256(binary.read_bytes()).hexdigest()

    if game == "restohack":
        # restoHack takes `-d <dir>` (must be the first option) and chdirs
        # there; record, perm, save/, bones and level files are all relative
        # to it.  A private copy of the build's hackdir per contestant is
        # enough, with one shared build.
        hd = rd / "hackdir"
        src_hd = (Path(args.hackdir_src) if args.hackdir_src
                  else bdir / "hackdir")
        if not hd.exists() or args.fresh:
            if not src_hd.is_dir():
                die(f"no hackdir next to the binary: {src_hd} "
                    "(use --hackdir-src)")
            copy_tree_fresh(src_hd, hd)
            for f in ("record_lock", "safelock"):
                (hd / f).unlink(missing_ok=True)
        meta["hackdir"] = str(hd)
        argv = [str(binary), "-d", str(hd)]
        if args.wizard:
            argv.append("-D")
        return argv, rd

    # protoHack: HACKDIR is compiled in and there is no -d option.  Use a
    # build with HACKDIR_OVERRIDE=hackdir (relative; `build.sh protohack`):
    # copy the binary next to a private hackdir in the run dir and run with
    # cwd = run dir.  hack-exp1 uses hackdir-exp1; root hack execs ./mklev
    # from its hackdir.
    hdname = "hackdir-exp1" if binary.name.endswith("-exp1") else "hackdir"
    src_hd = Path(args.hackdir_src) if args.hackdir_src else bdir / hdname
    if (str(bdir) + "/" + hdname).encode() in binary.read_bytes():
        print(f"hackterm: WARNING: {binary} has the absolute HACKDIR "
              f"{bdir}/{hdname} compiled in, so contestants would SHARE it. "
              "Rebuild with -DHACKDIR_OVERRIDE=hackdir "
              "(dev/bounty/build.sh protohack).", file=sys.stderr)
    hd = rd / hdname
    if not hd.exists() or args.fresh:
        if not src_hd.is_dir():
            die(f"no {hdname} next to the binary: {src_hd}")
        copy_tree_fresh(src_hd, hd)
    local = rd / binary.name
    shutil.copy2(binary, local)
    if (bdir / "mklev").is_file():
        shutil.copy2(bdir / "mklev", hd / "mklev")
    meta["hackdir"] = str(hd)
    argv = [str(local)]
    if args.wizard:
        argv.append("-D")
    return argv, rd


def cmd_start(args):
    name = check_name(args.name)
    sess = sess_of(name)
    rd = rundir(name)
    info = pane_info(sess)
    if info and not info["dead"]:
        die(f"{sess} is already running (stop it first)")
    if info:
        tmux("kill-session", "-t", f"={sess}")
    rd.mkdir(parents=True, exist_ok=True)
    archived = archive_run_logs(rd) if args.fresh else []

    cls = (args.cls or random.choice(CLASSES)).upper()
    if len(cls) != 1 or cls not in CLASSES:
        die(f"--class must be one of {CLASSES}")
    seed = args.seed if args.seed is not None else random.randrange(1, 2**31)
    # Player name: '-' would be read as a class suffix, and names starting
    # with "play"/"game" make the game ask for a name.
    pname = name.replace("_", "")[:20] or "bb"
    if pname[:4].lower() in ("play", "game"):
        pname = "bb" + pname
    meta = {} if args.fresh else load_meta(name)
    # "class" is filled in once we know whether the game asked for one
    meta.update({"name": name, "comp": COMP, "game": args.game,
                 "class": None, "class_requested": args.cls,
                 "wizard": bool(args.wizard), "seed": seed,
                 "starts": meta.get("starts", 0) + 1,
                 "player_name": pname, "started": now_iso(),
                 "git_commit": git_commit(REPO), "exit": None})
    argv, cwd = prepare_game(args, rd, meta)

    env = {
        "TERM": "xterm", "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": str(rd), "USER": pname, "LOGNAME": pname, "LANG": "C",
        # restoHack test builds (-DHACK_TEST_SEED, as build.sh makes) seed
        # random() from HACK_SEED; other builds ignore it.
        "HACK_SEED": str(seed),
        "ASAN_OPTIONS": f"log_path={rd}/asan:abort_on_error=0:detect_leaks=0",
        "UBSAN_OPTIONS": f"log_path={rd}/ubsan:print_stacktrace=1",
    }
    extra = {}
    for kv in args.env or []:
        if "=" not in kv:
            die(f"--env wants K=V, got {kv!r}")
        k, v = kv.split("=", 1)
        extra[k] = v
    env.update(extra)
    meta.update(env=env, extra_env=extra, argv=argv, seed_note=(
        "HACK_SEED is honoured only by builds compiled with -DHACK_TEST_SEED "
        "(build.sh adds it); other builds seed from the OS"))
    save_meta(name, meta)
    (rd / ".seen_reports").write_text(
        "\n".join(p.name for p in sanitizer_reports(rd)) + "\n")

    shell_cmd = (f"cd {shlex.quote(str(cwd))} && exec env -i " + " ".join(
        shlex.quote(a) for a in [f"{k}={v}" for k, v in env.items()] + argv))
    # A placeholder process first, so remain-on-exit is on before the game
    # runs: a game that dies at once still leaves its pane and exit status.
    tmux("new-session", "-d", "-s", sess, "-x", str(COLS), "-y", str(ROWS),
         "sleep 86400")
    tmux("set-option", "-w", "-t", f"={sess}:", "remain-on-exit", "on")
    tmux("set-option", "-t", f"={sess}:", "window-size", "manual")
    tmux("set-option", "-t", f"={sess}:", "status", "off")
    tmux("resize-window", "-t", f"={sess}:", "-x", str(COLS), "-y", str(ROWS))
    tmux("respawn-pane", "-k", "-t", f"={sess}:", shell_cmd)
    with open(rd / "events.log", "a") as f:
        f.write(json.dumps({"t": now_iso(), "event": "start",
                            "class_requested": args.cls, "seed": seed,
                            "argv": argv,
                            "extra_env": extra}) + "\n")

    screen, steps = drive_startup(
        sess, cls, pname,
        timeout=getattr(args, "timeout", None) or START_TIMEOUT_S)
    # The class actually used: only when the game asked for one.  A restored
    # save, or protoHack (which never asks), leaves it null.
    used = cls if "class" in steps else None
    meta = load_meta(name)
    meta["class"] = used
    save_meta(name, meta)
    with open(rd / "events.log", "a") as f:
        f.write(json.dumps({"t": now_iso(), "event": "started",
                            "class": used, "answers": steps}) + "\n")
    with open(rd / "screens.log", "a") as f:
        f.write(f"=== start {now_iso()} answers={steps}\n{screen}\n")
    print(f"started {sess}  class={used or '-'} seed={seed} game={args.game}"
          f"{' wizard' if args.wizard else ''}  run dir: {rd}")
    if archived:
        print(f"--fresh: archived {', '.join(archived)}")
    print(f"start-up answers: {' '.join(steps) or '(none)'}   "
          f"watch: tmux attach -r -t {sess}")
    print(screen_block(name, screen))
    if not is_map(screen):
        print(f"hackterm: start did not reach the map screen "
              f"({steps[-1] if steps else 'no answers'}). The last screen is "
              "above: continue with `send`, or `stop` and check the binary.",
              file=sys.stderr)
        return False
    return True


# ------------------------------------------------------------- commands

def require_session(name):
    sess = sess_of(name)
    if not session_exists(sess):
        die(f"no session {sess} (start it first)")
    return sess


def log_send(name, keys, screen):
    rd = rundir(name)
    h = hashlib.sha256(screen.encode()).hexdigest()[:16]
    kl = rd / "keys.log"
    seq = (sum(1 for _ in kl.open()) if kl.exists() else 0) + 1
    with kl.open("a") as f:
        f.write(json.dumps({"seq": seq, "t": now_iso(), "keys": keys,
                            "screen_sha256": h}) + "\n")
    with (rd / "screens.log").open("a") as f:
        f.write(f"=== #{seq} {now_iso()} keys={keys!r} sha={h}\n{screen}\n")
    return h


def do_send(name, keys):
    sess = require_session(name)
    data = parse_keys(keys, sess)
    if pane_info(sess)["dead"]:
        print("hackterm: the game has exited; keys not sent", file=sys.stderr)
        return capture(sess), None
    send_bytes(sess, data)
    screen = wait_quiet(sess)
    return screen, log_send(name, keys, screen)


def cmd_send(args):
    screen, _ = do_send(args.name, args.keys)
    if not args.no_screen:
        print(screen_block(args.name, screen))
        return
    banner = new_report_banners(args.name)
    if banner:
        print(banner)
    info = pane_info(sess_of(args.name))
    if info["dead"]:
        record_exit(args.name, info)
        print(f"[{sess_of(args.name)}] GAME EXITED status={info['status']}")


def cmd_screen(args):
    require_session(args.name)
    print(screen_block(args.name))


def cmd_status(args):
    name = check_name(args.name)
    sess = sess_of(name)
    info = pane_info(sess)
    meta = load_meta(name)
    if info is None:
        print(f"{sess}: no session")
    elif info["dead"]:
        record_exit(name, info)
        print(f"{sess}: GAME EXITED status={info['status']} "
              f"signal={info['signal']}")
    else:
        print(f"{sess}: ALIVE pid={info['pid']}")
    if meta:
        print(f"game={meta.get('game')} class={meta.get('class')} "
              f"seed={meta.get('seed')} wizard={meta.get('wizard')} "
              f"binary={meta.get('binary')}")
        if meta.get("exit"):
            print(f"last exit: {meta['exit']}")
    reps = sanitizer_reports(rundir(name))
    if reps:
        print(f"!!! {len(reps)} SANITIZER REPORT(S):")
        for p in reps:
            print(f"!!!   {p}\n!!!     {report_summary(p)}")
    else:
        print("sanitizer reports: none")
    new_report_banners(name)  # mark them seen


def cmd_stop(args):
    name = check_name(args.name)
    sess = sess_of(name)
    info = pane_info(sess)
    if info is None:
        print(f"{sess}: no session")
        return
    if not info["dead"] and info["pid"]:
        # SIGKILL the pane's whole process group: no SIGHUP, so no save.
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(info["pid"], signal.SIGKILL)
        with contextlib.suppress(ProcessLookupError):
            os.kill(info["pid"], signal.SIGKILL)
        time.sleep(0.2)
    tmux("kill-session", "-t", f"={sess}", check=False)
    if rundir(name).exists():
        with open(rundir(name) / "events.log", "a") as f:
            f.write(json.dumps({"t": now_iso(), "event": "stop"}) + "\n")
    print(f"stopped {sess}")


def known_comps():
    comps = set(DEFAULT_COMP.values())
    if RUNS.is_dir():
        comps |= {p.name for p in RUNS.iterdir()
                  if p.is_dir() and COMP_RE.match(p.name)}
    return sorted(comps)


def cmd_list(args):
    r = tmux("list-sessions", "-F",
             "#{session_name} #{session_created} #{?pane_dead,EXITED,ALIVE}",
             check=False)
    rows = [l.split() for l in r.stdout.splitlines()]
    any_ = False
    for comp in known_comps():
        mine = [x for x in rows if x[0].startswith(comp + "-")
                and x[0] not in (f"{comp}-ctl", f"{comp}-wall",
                                     f"{comp}-board")]
        if not mine:
            continue
        any_ = True
        print(f"[{comp}]")
        for s, created, state in mine:
            when = dt.datetime.fromtimestamp(int(created)).strftime("%H:%M:%S")
            print(f"  {s:24} {state:6} since {when}")
    if not any_:
        print("no competition sessions")


def cmd_replay(args):
    log = Path(args.keylog).resolve()
    if not log.is_file():
        die(f"no such key log: {log}")
    mp = log.parent / "meta.json"
    src = json.loads(mp.read_text()) if mp.exists() else {}
    entries = [json.loads(l) for l in log.read_text().splitlines()
               if l.strip()]
    name = args.as_name or f"replay{int(time.time()) % 100000}"
    ns = argparse.Namespace(
        name=name, game=src.get("game", "restohack"),
        binary=args.binary or src.get("binary"),
        wizard=src.get("wizard", False),
        env=[f"{k}={v}" for k, v in src.get("extra_env", {}).items()],
        cls=src.get("class") or src.get("class_requested"),
        seed=args.seed if args.seed is not None else src.get("seed"),
        fresh=True, hackdir_src=None, timeout=args.timeout)
    print(f"replaying {len(entries)} sends from {log} into {sess_of(name)}")
    if not cmd_start(ns):
        die("replay: the game did not reach the map", 1)
    diverged = None
    for e in entries:
        screen, h = do_send(name, e["keys"])
        if h is None:
            print(f"game exited before send #{e['seq']}")
            break
        if diverged is None and h != e.get("screen_sha256"):
            diverged = e["seq"]
            print(f"note: screen differs from the original after send "
                  f"#{e['seq']} ({e['keys']!r})")
    print("replay matched every recorded screen" if diverged is None
          else f"first divergence at send #{diverged}")
    print(screen_block(name))


# ---------------------------------------------------------- claims board
#
# runs/<comp>/claims.jsonl is an append-only, hash-chained event log:
# "claim" events from contestants and "judge" events from the judge.  Every
# score is recomputed from it; no points are stored.

def claims_file():
    return comp_dir() / "claims.jsonl"


def anchor_file():
    return comp_dir() / ".claims.head"


def snapshot_file():
    return comp_dir() / "board.json"


@contextlib.contextmanager
def claims_lock():
    comp_dir().mkdir(parents=True, exist_ok=True)
    with open(comp_dir() / ".claims.lock", "a") as lf:
        fcntl.flock(lf, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lf, fcntl.LOCK_UN)


def rec_hash(prev, rec):
    body = {k: v for k, v in rec.items() if k != "hash"}
    return hashlib.sha256((prev + json.dumps(body, sort_keys=True))
                          .encode()).hexdigest()


def read_events():
    f = claims_file()
    if not f.exists():
        return []
    return [json.loads(l) for l in f.read_text().splitlines() if l.strip()]


def append_event(rec):
    """Caller holds claims_lock().  Chains the record onto the log."""
    events = read_events()
    prev = events[-1]["hash"] if events else "0" * 64
    rec["comp"] = COMP
    rec["ev"] = len(events) + 1
    rec["prev"] = prev
    rec["hash"] = rec_hash(prev, rec)
    cf = claims_file()
    if cf.exists():
        cf.chmod(0o644)
    with cf.open("a") as f:
        f.write(json.dumps(rec, sort_keys=True) + "\n")
        f.flush()
        os.fsync(f.fileno())
    cf.chmod(0o444)  # discourage hand edits: the CLI is the only writer
    anchor_file().write_text(f"{rec['ev']} {rec['hash']}\n")
    events.append(rec)
    snapshot_file().write_text(json.dumps(compute_board(events), indent=2,
                                          sort_keys=True) + "\n")
    return rec


def claim_state(events):
    """id -> claim with its current status and severity."""
    claims = {}
    for e in events:
        if e["type"] == "claim":
            c = dict(e)
            c.update(status="pending", note="",
                     claimed_severity=e["severity"])
            claims[e["id"]] = c
        elif e["type"] == "judge" and e["id"] in claims:
            c = claims[e["id"]]
            c["status"] = e["status"]
            c["note"] = e.get("note", "")
            if e.get("severity"):
                c["severity"] = e["severity"]
    return claims


def compute_board(events):
    """Bugs = verified claims; Criticality = sum of their severity weights;
    Grade = Bugs + Criticality - rejected claims."""
    board = {}
    for c in claim_state(events).values():
        b = board.setdefault(c["contestant"], {
            "bugs": 0, "criticality": 0, "grade": 0, "pending": 0,
            "duplicate": 0, "rejected": 0})
        st = c["status"]
        if st == "verified":
            b["bugs"] += 1
            b["criticality"] += SEVERITY_WEIGHT[c["severity"]]
        elif st == "rejected":
            b["rejected"] += 1
        elif st.startswith("duplicate"):
            b["duplicate"] += 1
        else:
            b["pending"] += 1
    for b in board.values():
        b["grade"] = (b["bugs"] + b["criticality"]
                      - REJECTED_PENALTY * b["rejected"])
    return board


def ranked(board):
    return sorted(board.items(), key=lambda kv: (
        -kv[1]["grade"], -kv[1]["criticality"], kv[0]))


def cmd_claim(args):
    name = check_name(args.name)
    repro = Path(args.repro).resolve()
    if not repro.is_file():
        die(f"repro file not found: {repro}")
    rd = rundir(name)
    with claims_lock():
        events = read_events()
        cid = 1 + max((e["id"] for e in events if e["type"] == "claim"),
                      default=0)
        cdir = comp_dir() / "claims" / str(cid)
        if cdir.exists():
            shutil.rmtree(cdir)
        cdir.mkdir(parents=True)
        shutil.copy2(repro, cdir / ("repro-" + repro.name))
        copied = ["repro-" + repro.name]
        for f in ("keys.log", "screens.log", "meta.json", "events.log"):
            if (rd / f).exists():
                shutil.copy2(rd / f, cdir / f)
                copied.append(f)
        for p in sanitizer_reports(rd):
            shutil.copy2(p, cdir / p.name)
            copied.append(p.name)
        rec = append_event({
            "type": "claim", "id": cid, "contestant": name, "t": now_iso(),
            "title": args.title, "severity": args.severity,
            "where": args.where, "repro": str(repro),
            "explain": args.explain, "files": copied, "status": "pending"})
    print(f"[{COMP}] claim #{cid} recorded at {rec['t']}  "
          f"(evidence copied to {cdir})")


def cmd_claims(args):
    claims = claim_state(read_events())
    rows = [c for c in claims.values()
            if not args.mine or c["contestant"] == args.mine]
    print(f"[{COMP}] claims")
    if not rows:
        print("no claims")
        return
    print(f"{'id':>4}  {'contestant':12} {'severity':9} {'status':16} title")
    for c in sorted(rows, key=lambda c: c["id"]):
        print(f"{c['id']:>4}  {c['contestant']:12} {c['severity']:9} "
              f"{c['status']:16} {c['title']}")


def cmd_judge(args):
    st = args.status
    if not (st in ("verified", "rejected")
            or re.match(r"^duplicate-of:\d+$", st)):
        die("--status must be verified, rejected or duplicate-of:<id>")
    with claims_lock():
        claims = claim_state(read_events())
        if args.id not in claims:
            die(f"[{COMP}] no claim #{args.id}")
        if st.startswith("duplicate-of:"):
            orig = int(st.split(":")[1])
            if orig not in claims or orig == args.id:
                die(f"duplicate-of: no other claim #{orig}")
        append_event({"type": "judge", "id": args.id, "t": now_iso(),
                      "status": st, "severity": args.severity,
                      "note": args.note or "",
                      "judge": os.environ.get("USER", "?")})
    sev = args.severity or claims[args.id]["severity"]
    print(f"[{COMP}] claim #{args.id}: {st} (severity {sev})")


def render_board(events):
    board = compute_board(events)
    game = {v: k for k, v in DEFAULT_COMP.items()}.get(COMP, COMP)
    out = [f"bug bounty [{COMP}: {game}] leaderboard   "
           f"{dt.datetime.now():%Y-%m-%d %H:%M:%S}", "",
           f"{'#':>2}  {'contestant':14} {'Grade':>5} {'Bugs':>5} "
           f"{'Critic.':>7} {'pending':>7} {'dup':>4} {'rejected':>8}"]
    rk = ranked(board)
    for i, (who, b) in enumerate(rk, 1):
        out.append(f"{i:>2}  {who:14} {b['grade']:>5} {b['bugs']:>5} "
                   f"{b['criticality']:>7} {b['pending']:>7} "
                   f"{b['duplicate']:>4} {b['rejected']:>8}")
    if not rk:
        out.append("    (no claims yet)")
    claims = claim_state(events)
    out += ["", "Grade = Bugs + Criticality - rejected   "
            "(critical 4, high 3, medium 2, low 1)", "",
            f"{len(claims)} claims; latest:"]
    for c in sorted(claims.values(), key=lambda c: c["t"])[-10:]:
        out.append(f"  #{c['id']:<3} {c['contestant']:12} {c['severity']:8} "
                   f"{c['status']:15} {c['title'][:34]}")
    return "\n".join(out)


def cmd_board(args):
    if not args.watch:
        print(render_board(read_events()))
        return
    try:
        while True:
            text = render_board(read_events())
            sys.stdout.write("\033[H\033[2J" + text + "\n")
            sys.stdout.flush()
            time.sleep(5)
    except KeyboardInterrupt:
        pass


def cmd_board_session(args):
    sess = f"{COMP}-board"
    if session_exists(sess):
        print(f"{sess} already running: tmux attach -r -t {sess}")
        return
    cmd = (f"BOUNTY_RUNS={shlex.quote(str(RUNS))} "
           f"{shlex.quote(sys.executable)} "
           f"{shlex.quote(str(Path(__file__).resolve()))} "
           f"--comp {COMP} board --watch")
    tmux("new-session", "-d", "-s", sess, "-x", "90", "-y", "32", cmd)
    print(f"started {sess}: tmux attach -r -t {sess}")


def cmd_verify_board(args):
    problems = []
    events = read_events()
    prev = "0" * 64
    last_t = ""
    ids = set()
    for i, e in enumerate(events, 1):
        if e.get("ev") != i:
            problems.append(f"line {i}: event number {e.get('ev')} != {i}")
        if e.get("prev") != prev:
            problems.append(f"line {i}: chain broken (prev hash mismatch)")
        if rec_hash(e.get("prev", ""), e) != e.get("hash"):
            problems.append(f"line {i}: record hash mismatch (edited?)")
        prev = e.get("hash", "")
        if e.get("comp") != COMP:
            problems.append(f"line {i}: belongs to comp {e.get('comp')}")
        if e.get("t", "") < last_t:
            problems.append(f"line {i}: timestamp goes backwards")
        last_t = max(last_t, e.get("t", ""))
        if e.get("type") == "claim":
            if e["id"] in ids or e["id"] != len(ids) + 1:
                problems.append(f"line {i}: claim id #{e['id']} out of "
                                "sequence")
            ids.add(e["id"])
            if e.get("severity") not in SEVERITY_WEIGHT:
                problems.append(f"line {i}: bad severity {e.get('severity')}")
            if not (comp_dir() / "claims" / str(e["id"])).is_dir():
                problems.append(f"claim #{e['id']}: evidence dir missing")
        elif e.get("type") == "judge":
            if e["id"] not in ids:
                problems.append(f"line {i}: judge of unknown claim #{e['id']}")
            if e.get("severity") not in (None, *SEVERITY_WEIGHT):
                problems.append(f"line {i}: bad severity {e.get('severity')}")
        else:
            problems.append(f"line {i}: unknown event type")
    if anchor_file().exists():
        n, h = anchor_file().read_text().split()
        if not events or str(events[-1]["ev"]) != n or events[-1]["hash"] != h:
            problems.append("head anchor does not match the log "
                            "(lines removed or added by hand?)")
    elif events:
        problems.append("head anchor missing")
    board = compute_board(events)
    if snapshot_file().exists():
        if json.loads(snapshot_file().read_text()) != board:
            problems.append("board.json snapshot differs from the scores "
                            "recomputed from the history")
    print(render_board(events))
    print()
    head = events[-1]["hash"] if events else "-"
    print(f"[{COMP}] {len(events)} events, {len(ids)} claims, head {head}")
    if problems:
        print("VERIFY FAILED:")
        for p in problems:
            print(f"  - {p}")
        sys.exit(1)
    print("VERIFY OK: chain intact; scores recomputed from the history match")


# ------------------------------------------------------------------ main

def resolve_comp(args):
    """--comp, then BB_COMP, then the game's default (start), then the one
    comp that has this contestant's run dir, then "rh"."""
    c = args.comp or os.environ.get("BB_COMP")
    if not c and getattr(args, "game", None):
        c = DEFAULT_COMP[args.game]
    if not c and getattr(args, "name", None) and RUNS.is_dir():
        hits = [p.parent.name for p in RUNS.glob(f"*/{args.name}")
                if p.is_dir() and COMP_RE.match(p.parent.name)]
        if len(hits) == 1:
            c = hits[0]
        elif len(hits) > 1:
            die(f"{args.name} exists in comps {hits}; pass --comp")
    c = c or "rh"
    if not COMP_RE.match(c):
        die("comp id must be 1-8 chars of a-z, 0-9")
    return c


def main():
    global COMP
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--comp", default=argparse.SUPPRESS,
                        help="competition id (default: $BB_COMP, else rh "
                             "for restohack / ph for protohack)")
    ap = argparse.ArgumentParser(
        prog="hackterm.py", description=__doc__, parents=[common],
        formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def add(name, help_):
        return sub.add_parser(name, help=help_, parents=[common])

    p = add("start", "start a game in tmux session <comp>-<name>")
    p.add_argument("name")
    p.add_argument("--game", choices=["restohack", "protohack"], default=None)
    p.add_argument("--binary", help="game binary (default: build.sh output)")
    p.add_argument("--wizard", action="store_true", help="wizard mode (-D)")
    p.add_argument("--env", action="append", metavar="K=V",
                   help="extra environment variable (repeatable)")
    p.add_argument("--class", dest="cls", metavar="K",
                   help=f"character class, one of {CLASSES} (default random)")
    p.add_argument("--seed", type=int, help="HACK_SEED (default random)")
    p.add_argument("--fresh", action="store_true",
                   help="wipe your hackdir first (saves, bones, record); "
                        "archive keys.log, screens.log and sanitizer reports")
    p.add_argument("--timeout", type=float, metavar="S",
                   help="give up if the map has not appeared after S seconds "
                        f"(default $BOUNTY_START_TIMEOUT or {START_TIMEOUT_S:g}"
                        f"; sooner if the screen is stuck {START_STALL_S:g}s "
                        "on an unknown prompt)")
    p.add_argument("--hackdir-src",
                   help="hackdir to copy (default: the one next to binary)")
    p.set_defaults(func=cmd_start)

    p = add("send", "send keys, wait, print the screen")
    p.add_argument("name")
    p.add_argument("keys", help=r"keys; ^X ctrl, \e Esc, \r Enter, \n LF, "
                   r"\b erase a char, \k erase the line")
    p.add_argument("--no-screen", action="store_true")
    p.set_defaults(func=cmd_send)

    p = add("screen", "print the current screen")
    p.add_argument("name")
    p.set_defaults(func=cmd_screen)

    p = add("status", "alive? exit status, sanitizer reports")
    p.add_argument("name")
    p.set_defaults(func=cmd_status)

    p = add("stop", "SIGKILL the game (no save); end the session")
    p.add_argument("name")
    p.set_defaults(func=cmd_stop)

    p = add("list", "list competition sessions, grouped by comp")
    p.set_defaults(func=cmd_list)

    p = add("replay", "re-send a keys.log in a fresh session")
    p.add_argument("keylog")
    p.add_argument("--binary")
    p.add_argument("--seed", type=int, help="override the recorded seed")
    p.add_argument("--as", dest="as_name", metavar="NAME",
                   help="contestant name for the replay (default replayNNNNN)")
    p.add_argument("--timeout", type=float, metavar="S",
                   help="start-up timeout, as for start")
    p.set_defaults(func=cmd_replay)

    p = add("claim", "file a bug claim")
    p.add_argument("name", help="your contestant name")
    p.add_argument("--title", required=True)
    p.add_argument("--severity", required=True, choices=list(SEVERITY_WEIGHT))
    p.add_argument("--where", required=True, help="file:line")
    p.add_argument("--repro", required=True, help="keys.log or steps file")
    p.add_argument("--explain", required=True)
    p.set_defaults(func=cmd_claim)

    p = add("claims", "list claims (titles only)")
    p.add_argument("--mine", metavar="NAME")
    p.set_defaults(func=cmd_claims)

    p = add("judge", "JUDGE ONLY: rule on a claim")
    p.add_argument("id", type=int)
    p.add_argument("--status", required=True,
                   help="verified | rejected | duplicate-of:<id>")
    p.add_argument("--severity", choices=list(SEVERITY_WEIGHT),
                   help="re-grade the claim's severity")
    p.add_argument("--note", default="")
    p.set_defaults(func=cmd_judge)

    p = add("board", "leaderboard")
    p.add_argument("--watch", action="store_true", help="redraw every 5 s")
    p.set_defaults(func=cmd_board)

    p = add("board-session", "live leaderboard in tmux session <comp>-board")
    p.set_defaults(func=cmd_board_session)

    p = add("verify-board", "recompute scores from history; detect tampering")
    p.set_defaults(func=cmd_verify_board)

    args = ap.parse_args()
    if not hasattr(args, "comp"):
        args.comp = None
    if shutil.which("tmux") is None:
        die("tmux not found")
    if args.cmd == "replay" and args.comp is None and not os.environ.get(
            "BB_COMP"):
        mp = Path(args.keylog).resolve().parent / "meta.json"
        if mp.exists():
            args.comp = json.loads(mp.read_text()).get("comp")
    COMP = resolve_comp(args)
    if args.cmd == "start" and args.game is None:
        args.game = {v: k for k, v in DEFAULT_COMP.items()}.get(
            COMP, "restohack")
    if args.func(args) is False:
        sys.exit(1)


if __name__ == "__main__":
    main()
