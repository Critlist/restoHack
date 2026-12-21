#!/bin/sh
# Watch every game of a bug-bounty competition at once.
#
#   dev/bounty/wall.sh ph     # protoHack games (ph-*)
#   dev/bounty/wall.sh rh     # restoHack games (rh-*)
#
# Opens tmux session <comp>-wall: window "all" tiles one live, read-only
# view per game, plus the board; then one full-size window per game.
# Views only copy the screen (capture-pane): they can never type into a game,
# resize it, or get in the way of the driver's input. Re-run to pick
# up games started later.
#
# In the wall:  Ctrl-b z  zoom/unzoom the pane under the cursor
#               Ctrl-b o  next pane     Ctrl-b n / p  next/previous window
#               Ctrl-b d  leave (the games keep running)
set -eu
comp="${1:?usage: $0 rh|ph [--no-attach]}"
wall="$comp-wall"

games=$(tmux ls -F '#{session_name}' 2>/dev/null |
        grep "^$comp-" | grep -v -e "^$wall\$" -e "^$comp-board\$" -e "^$comp-ctl\$" || true)
[ -n "$games" ] || { echo "no $comp-* games running"; exit 1; }

# Each view is dev/bounty/view.sh: a capture-pane mirror that attaches no
# tmux client (a read-only client would make every contestant's send-keys
# fail with "client is read-only") and redraws only on change, without
# flicker. It survives the game being restarted.
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
view() { echo "sh '$here/view.sh' '$1'"; }

tmux kill-session -t "$wall" 2>/dev/null || true
tmux new-session -d -s "$wall" -n all -x 240 -y 80 "$(view "$comp-board")" 2>/dev/null ||
  tmux new-session -d -s "$wall" -n all -x 240 -y 80 "echo no board yet; sleep 1d"
for g in $games; do
  tmux split-window -t "$wall:all" "$(view "$g")"
  tmux select-layout -t "$wall:all" tiled >/dev/null
done
for g in $games; do
  tmux new-window -d -t "$wall" -n "${g#"$comp"-}" "$(view "$g")"
done
tmux set -t "$wall" pane-border-status top >/dev/null
tmux set -t "$wall" pane-border-format ' #{pane_title} ' >/dev/null
i=0
for g in "$comp-board" $games; do
  tmux select-pane -t "$wall:all.$i" -T "$g"; i=$((i + 1))
done

if [ "${2:-}" = --no-attach ]; then
  echo "built $wall; watch it with: tmux attach -t $wall"
elif [ -n "${TMUX:-}" ]; then
  tmux switch-client -t "$wall"
else
  exec tmux attach -t "$wall"
fi
