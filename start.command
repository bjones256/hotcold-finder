#!/bin/bash
# macOS launcher for hotcold-finder.
# Double-click it, or run ./start.command [options] from Terminal.
# The first run creates a local .venv and installs the Bluetooth library (bleak).
# With --scan, it prints only the JSON report on stdout (status messages go to stderr).
DIR="$(cd "$(dirname "$0")" && pwd)"
VENV="$DIR/.venv"

SCAN=0
for a in "$@"; do [ "$a" = "--scan" ] && SCAN=1; done
INTERACTIVE=0
[ -t 0 ] && [ -t 1 ] && [ "$SCAN" = 0 ] && INTERACTIVE=1

say_msg() { echo "$@" >&2; }
pause_and_exit() {
  if [ "$INTERACTIVE" = 1 ]; then read -n 1 -s -r -p "Press any key to close."; echo; fi
  exit "$1"
}

[ "$INTERACTIVE" = 1 ] && clear
say_msg "hotcold-finder"

# Prefer a newer Python (e.g. from Homebrew); fall back to the system one.
PY=""
for c in /opt/homebrew/bin/python3.13 /opt/homebrew/bin/python3.12 /opt/homebrew/bin/python3.11 \
         /opt/homebrew/bin/python3.10 /usr/local/bin/python3.13 /usr/local/bin/python3.12 \
         /usr/local/bin/python3.11 /usr/local/bin/python3.10 python3.13 python3.12 python3.11 \
         python3.10 /opt/homebrew/bin/python3 /usr/local/bin/python3 python3; do
  if command -v "$c" >/dev/null 2>&1 && \
     "$c" -c "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)" >/dev/null 2>&1; then
    PY="$(command -v "$c")"
    break
  fi
done

if [ -z "$PY" ]; then
  say_msg "Python 3 isn't set up on this Mac yet."
  say_msg "If macOS offers to install the Command Line Tools, accept, then run this again."
  pause_and_exit 3
fi

if [ ! -x "$VENV/bin/python" ] || ! "$VENV/bin/python" -c "import bleak" >/dev/null 2>&1; then
  say_msg "First run: installing the Bluetooth library with $("$PY" --version 2>&1) (about a minute)..."
  if "$PY" -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)"; then
    PKGS="bleak"
  else
    PKGS="bleak==0.22.3"   # last release that works with Python 3.9
  fi
  if ! "$PY" -m venv --clear "$VENV" >&2 || \
     ! "$VENV/bin/python" -m pip install --quiet --disable-pip-version-check --upgrade pip >&2 || \
     ! "$VENV/bin/python" -m pip install --quiet --disable-pip-version-check --prefer-binary $PKGS >&2; then
    say_msg ""
    say_msg "Setup failed (see the message above)."
    pause_and_exit 3
  fi
fi

if [ "$INTERACTIVE" = 1 ]; then
  say_msg "If macOS asks whether Terminal can use Bluetooth, click Allow."
  sleep 2
fi
"$VENV/bin/python" "$DIR/hotcold.py" "$@"
STATUS=$?
pause_and_exit "$STATUS"
