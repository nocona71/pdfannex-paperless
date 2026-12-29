#!/usr/bin/env bash
set -euo pipefail

Xvfb "$DISPLAY" -screen 0 1920x1080x24 -nolisten tcp &
xvfb_pid=$!
trap 'kill "$xvfb_pid" 2>/dev/null || true' EXIT
for ((i = 0; i < 50; i++)); do
  if xdpyinfo -display "$DISPLAY" >/dev/null 2>&1; then
    openbox &
    wm_pid=$!
    hsetroot -solid '#182c35' >/dev/null
    # Rounded corners and shadows for the windows; full-screen windows keep square corners.
    picom --backend xrender --corner-radius 22 --shadow --shadow-radius 26 --shadow-opacity 0.5 \
      --shadow-offset-x -26 --shadow-offset-y -18 >/dev/null 2>&1 &
    wait -n "$xvfb_pid" "$wm_pid"
    echo "Desktop process exited unexpectedly" >&2
    exit 1
  fi
  sleep 0.1
done
echo "Virtual display did not start" >&2
exit 1
