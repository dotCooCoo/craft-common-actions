#!/bin/sh
# Starts a command on a virtual X server with software rendering. Passes when a visible window of
# the app appears within 90 seconds and the app is still running 30 seconds later.
# Usage: session.sh COMMAND OUTPUT-FOLDER
set -u
export PATH=/sbin:/bin:/usr/sbin:/usr/bin:/usr/local/sbin:/usr/local/bin
command=$1
out=$2
export DISPLAY=:99 LIBGL_ALWAYS_SOFTWARE=1 RUST_BACKTRACE=1
export RUST_LOG="warn,vectorcraft*=info,wgpu_core=info,eframe=info,egui_wgpu=info"
export XDG_RUNTIME_DIR="$HOME/runtime"
unset WAYLAND_DISPLAY
mkdir -p "$XDG_RUNTIME_DIR"
chmod 700 "$XDG_RUNTIME_DIR"

Xvfb :99 -screen 0 1600x1000x24 -nolisten tcp > "$out/xvfb.log" 2>&1 &
server=$!
i=0
until xwininfo -root > "$out/root.txt" 2>&1; do
  i=$((i + 1))
  if [ "$i" -ge 30 ]; then
    echo "error: the X server did not start" >&2
    cat "$out/xvfb.log" >&2
    exit 1
  fi
  sleep 1
done

# A process that has ended but was not waited for is a zombie, which kill -0 still finds.
alive() {
  state=$(ps -o state= -p "$1" 2>/dev/null) || return 1
  case "$state" in
    '' | Z*) return 1 ;;
  esac
}

# Prints the id of each visible window at least 200 pixels wide and high that carries the app's name.
windows() {
  xwininfo -root -tree 2>/dev/null | awk 'tolower($0) ~ /vectorcraft/ && $1 ~ /^0x/ { print $1 }' | while read -r id; do
    xwininfo -id "$id" 2>/dev/null | awk -v id="$id" '
      /^  Width:/ { width = $2 }
      /^  Height:/ { height = $2 }
      /Map State: IsViewable/ { visible = 1 }
      END { if (visible && width >= 200 && height >= 200) print id }'
  done
}

"$command" > "$out/app.log" 2>&1 &
app=$!
result=
found=
i=0
while [ "$i" -lt 90 ]; do
  if ! alive "$app"; then
    result="the app ended before a window appeared"
    break
  fi
  found=$(windows)
  [ -z "$found" ] || break
  i=$((i + 1))
  sleep 1
done
if [ -n "$found" ]; then
  echo "a window appeared after about $i seconds"
  j=0
  while [ "$j" -lt 30 ]; do
    if ! alive "$app"; then
      result="the app ended about $j seconds after its window appeared"
      break
    fi
    if [ "$j" = 5 ]; then scrot "$out/window-05s.png" || echo "warning: no screenshot at 5 seconds"; fi
    j=$((j + 1))
    sleep 1
  done
  [ -n "$result" ] || [ -n "$(windows)" ] || result="the app has no visible window after 30 seconds"
elif [ -z "$result" ]; then
  result="no window appeared in 90 seconds"
fi
scrot "$out/window-end.png" || echo "warning: no screenshot at the end"
xwininfo -root -tree > "$out/windows.txt" 2>&1 || true
ps -o pid,state,etime,time,rss,command -p "$app" || true

if alive "$app"; then
  kill -TERM "$app"
  i=0
  while alive "$app" && [ "$i" -lt 15 ]; do
    i=$((i + 1))
    sleep 1
  done
  if alive "$app"; then
    echo "note: the app ran on for 15 seconds after SIGTERM"
    kill -KILL "$app"
  fi
  wait "$app"
  echo "status after the stop signal: $?"
else
  wait "$app"
  echo "the app's exit status: $?"
fi
kill "$server" 2>/dev/null
wait "$server" 2>/dev/null

echo "== Windows"
cat "$out/windows.txt"
echo "== X server log"
tail -n 40 "$out/xvfb.log"
echo "== App log"
tail -n 300 "$out/app.log"
if grep -q 'font folder' "$out/app.log"; then result="${result:-the app log has a font folder warning}"; fi
if [ -n "$result" ]; then
  echo "error: $result" >&2
  exit 1
fi
echo "passed: the app kept its window for 30 seconds"
