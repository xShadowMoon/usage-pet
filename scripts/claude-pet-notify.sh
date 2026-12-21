#!/usr/bin/env bash
# Purpose: Forward lifecycle events to the local pet on macOS or Linux.
# Usage: claude-pet-notify.sh <event> [port] [wake]
EVT="$1"
PORT="${2:-47828}"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT_DIR="$SCRIPT_DIR"
BASE="$(basename "$SCRIPT_DIR")"
if [ "$BASE" = "scripts" ] || [ "$BASE" = "tools" ]; then
  if [ -d "$SCRIPT_DIR/../src/petapp" ] || [ -f "$SCRIPT_DIR/../UsagePet" ]; then
    ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
  fi
fi
if ! curl -s -m 2 --noproxy 127.0.0.1 -X POST -H "Content-Type: application/json" --data-binary @- \
  -o /dev/null "http://127.0.0.1:${PORT}/e/${EVT}?src=claude-pet" >/dev/null 2>&1; then
  if [ "$3" = "wake" ] && [ ! -e "$ROOT_DIR/data/no-autowake" ]; then
    if [ -x "$ROOT_DIR/UsagePet" ]; then
      (cd "$ROOT_DIR" && nohup "$ROOT_DIR/UsagePet" --autowake >/dev/null 2>&1 &)
    elif [ -d "$ROOT_DIR/../../MacOS" ] && [ -x "$ROOT_DIR/../../MacOS/UsagePet" ]; then
      (nohup "$ROOT_DIR/../../MacOS/UsagePet" --autowake >/dev/null 2>&1 &)
    elif [ -d "$ROOT_DIR/src/petapp" ]; then
      (cd "$ROOT_DIR" && PYTHONPATH="$ROOT_DIR/src${PYTHONPATH:+:$PYTHONPATH}" nohup python3 -m petapp --autowake >/dev/null 2>&1 &)
    fi
  fi
fi
exit 0
