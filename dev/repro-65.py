#!/usr/bin/env python3
"""
Reproducer for issue #65: dozap() use-after-free when a shopkeeper grabs
your pack while you zap a wand of digging downward.

Wizard mode, forced shops (SHOPTYPE), and INVENT gives a wand of digging
(167) plus a ring of teleport control (194). The script random-teleports
(^T) until a shopkeeper is in view, teleports with control onto a square
next to it, and zaps the wand down. Run it against an ASan build:

    python3 dev/repro-65.py path/to/asan-build/hack [tries]

Exit 0 = shopdig reached and no ASan report; 1 = ASan report; 2 = setup
failure (no shopkeeper reached etc.).
"""
import os
import random
import re
import sys
import tempfile
import time

import pexpect
import pyte

WAN_DIGGING, RIN_TELEPORT_CONTROL, FOOD_RATION = 167, 194, 2  # hack.onames.h
ROWS, COLS = 24, 80


class Game:
    def __init__(self, binary, log):
        env = dict(os.environ, SHOPTYPE='=', TERM='vt100',
                   INVENT=f'{WAN_DIGGING},{RIN_TELEPORT_CONTROL},{FOOD_RATION},{FOOD_RATION}',
                   ASAN_OPTIONS='abort_on_error=0:halt_on_error=1')
        self.screen = pyte.Screen(COLS, ROWS)
        self.stream = pyte.ByteStream(self.screen)
        self.raw = b''
        self.child = pexpect.spawn(binary, ['-D', '-u', 'Repro'], env=env,
                                   dimensions=(ROWS, COLS), timeout=5,
                                   cwd=os.path.dirname(binary))
        self.child.logfile_read = log

    def settle(self, quiet=0.15, limit=5.0):
        end = time.time() + limit
        while time.time() < end:
            try:
                data = self.child.read_nonblocking(65536, timeout=quiet)
            except pexpect.TIMEOUT:
                return
            except pexpect.EOF:
                return
            self.raw += data
            self.stream.feed(data)

    def send(self, keys, quiet=0.15):
        self.child.send(keys)
        self.settle(quiet)

    def text(self):
        return '\n'.join(self.screen.display)

    def more(self):
        """Dismiss --More-- / Hit space prompts."""
        for _ in range(10):
            t = self.text()
            if '--More--' in t or 'Hit space' in t:
                self.send(' ')
            else:
                return

    def alive(self):
        return self.child.isalive()

    def asan(self):
        return b'AddressSanitizer' in self.raw or b'runtime error' in self.raw


def inv_letter(g, pattern):
    """Open the inventory and return the letter of the first matching item."""
    g.send('i', 0.3)
    found = None
    for _ in range(5):
        m = re.search(r'([a-zA-Z]) - [^\n]*' + pattern, g.text())
        if m:
            found = m.group(1)
        if '--More--' in g.text() or '(end)' in g.text():
            g.send(' ')
        else:
            break
    g.more()
    return found


def positions(g):
    """Return (player, other_ats) in screen coordinates (col, row)."""
    me = (g.screen.cursor.x, g.screen.cursor.y)
    others = []
    for r in range(1, ROWS - 2):
        line = g.screen.display[r]
        for c, ch in enumerate(line):
            if ch == '@' and (c, r) != me:
                others.append((c, r))
    return me, others


def main():
    binary = os.path.abspath(sys.argv[1])
    tries = int(sys.argv[2]) if len(sys.argv) > 2 else 40
    log = open(os.path.join(tempfile.gettempdir(), f'repro-65.{os.getpid()}.log'), 'wb')  # raw pty output
    # A leftover save (e.g. from a hangup) would be restored instead, so the
    # save dir is emptied: only ever do that in a CMake build directory,
    # never next to an installed game with real players' saves.
    if not os.path.exists(os.path.join(os.path.dirname(binary), 'CMakeCache.txt')):
        print('refusing: point this at a hack in a CMake build directory')
        return 2
    savedir = os.path.join(os.path.dirname(binary), 'hackdir', 'save')
    for root, _, files in os.walk(savedir):
        for f in files:
            os.unlink(os.path.join(root, f))
    g = Game(binary, log)
    g.settle(0.5)

    # Start-up prompts
    for _ in range(15):
        t = g.text()
        if '[TSFKCW]' in t:                  # checked first: the question above stays on screen
            g.send('K', 0.4)                 # Knight: short, fixed inventory
        elif 'experienced player' in t and 'Tell me' not in t:
            g.send('y', 0.4)                 # then pick the class ourselves
        elif 'Restore' in t and '[yn]' in t:
            g.send('n', 0.4)
        elif '--More--' in t or 'Hit space' in t:
            g.send(' ', 0.4)
        else:
            break

    wand = inv_letter(g, r'wand \(4\)')   # unidentified; digging has 4 charges, wishing 20
    ring = inv_letter(g, r' ring\.')
    print(f'wand={wand} ring={ring}')
    if not wand or not ring:
        print('setup: items not found'); print(g.text()); g.child.kill(9); return 2

    g.send('P' + ring, 0.3)
    if 'ring-finger' in g.text() or 'Right or Left' in g.text():
        g.send('r', 0.3)
    g.more()

    for attempt in range(tries):
        if not g.alive():
            break
        # Each ^T costs 100 nutrition; eat before hunger stops teleporting
        if 'Hungry' in g.screen.display[ROWS - 1] or 'Weak' in g.screen.display[ROWS - 1]:
            food = inv_letter(g, r'food ration')
            if food:
                g.send('e' + food, 1.0)
                g.more()
        me, others = positions(g)
        shop = g.text().count('=') >= 3   # forced ring shop: '=' items
        if others and shop:
            # Choose a free floor square next to the nearest '@'
            sx, sy = min(others, key=lambda p: abs(p[0]-me[0]) + abs(p[1]-me[1]))
            target = None
            for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1),
                           (-1, -1), (1, -1), (-1, 1), (1, 1)]:
                x, y = sx + dx, sy + dy
                if (x, y) == me:
                    target = me; break
                if g.screen.display[y][x] in '.=':
                    target = (x, y); break
            if target:
                if target != me:
                    keys = ('l' * (target[0]-me[0]) if target[0] > me[0]
                            else 'h' * (me[0]-target[0]))
                    keys += ('j' * (target[1]-me[1]) if target[1] > me[1]
                             else 'k' * (me[1]-target[1]))
                    g.send('\x14', 0.3)          # ^T, controlled teleport
                    g.more()
                    g.send(keys + '.', 0.4)
                    g.more()
                me, others = positions(g)
                if others and min(max(abs(o[0]-me[0]), abs(o[1]-me[1]))
                                  for o in others) <= 1:
                    print(f'attempt {attempt}: next to shopkeeper at {me}, zapping down')
                    g.send('z' + wand, 0.3)
                    g.send('>', 1.0)
                    for _ in range(6):
                        g.more()
                        g.settle(0.5)
                    grabbed = b'grabs your backpack' in g.raw
                    print('grabbed:', grabbed)
                    if g.asan():
                        print('ASAN REPORT:')
                        txt = g.raw.decode('latin-1')
                        i = txt.find('ERROR: AddressSanitizer')
                        print(txt[i:i+1500] if i >= 0 else txt[-1500:])
                        return 1
                    if grabbed:
                        print('shopdig reached, no ASan report')
                        g.send('\x1b', 0.2)
                        g.child.kill(9)   # SIGHUP would save the game
                        return 0
                    print('no grab this time; continuing')
        # Random teleport: answer the controlled prompt with '.' (stay) is
        # useless, so walk the cursor somewhere random-ish instead.
        g.send('\x14', 0.3)
        g.more()
        if 'desired position' in g.text() or 'instructions' in g.text():
            g.send(random.choice('hjklyubn') * random.randint(5, 30) + '.', 0.4)
            g.more()
        if 'strength' in g.text():
            print('too hungry to teleport'); break
    print('setup: never got next to a shopkeeper')
    print(g.text())
    g.child.kill(9)
    return 2


if __name__ == '__main__':
    sys.exit(main())
