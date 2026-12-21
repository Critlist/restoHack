#!/bin/sh
# Live, read-only mirror of one tmux game session, used by wall.sh.
#   dev/bounty/view.sh <session>
# Copies the screen with capture-pane (no tmux client is attached, so it can
# never block a contestant's input). Redraws only when the screen changed,
# and in place (home cursor, clear each line's tail, clear below) rather than
# clearing the whole screen, so it does not flicker.
s="${1:?usage: $0 <session>}"
prev=""
printf '\033[?25l'          # hide our cursor
trap 'printf "\033[?25h"' EXIT
while :; do
  cur=$(tmux capture-pane -e -p -t "=$s:" 2>/dev/null) || cur="waiting for $s ..."
  if [ "$cur" != "$prev" ]; then
    printf '\033[H'
    printf '%s\n' "$cur" | sed 's/$/\x1b[0m\x1b[K/'
    printf '\033[J'
    prev=$cur
  fi
  sleep 0.25
done
