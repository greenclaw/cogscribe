#!/bin/sh
# The plugin's hooks call engram through this: from PATH, else ~/.local/bin (a hook may not see the login PATH).
# A missing or broken engram never blocks a prompt, a write or a stop; only check-note's own exit code passes through,
# because its exit 2 refuses a bad note. An engram too old to know check-note exits 2 as well (argparse): that passes.
case "${ENGRAM_DISABLE:-0}" in 0) ;; *) exit 0 ;; esac
bin=$(command -v engram) || bin=$HOME/.local/bin/engram
if [ ! -x "$bin" ]; then
  [ "$1" = hook ] && echo "engram: not installed - run: uv tool install git+https://github.com/greenclaw/engram && engram setup"
  exit 0
fi
if [ "$1" = check-note ]; then
  { err=$("$bin" "$@" 2>&1 1>&3); rc=$?; } 3>&1
  case "$rc:$err" in
    2:engram:*) ;;  # its own refusal, whatever text it quotes
    2:*"invalid choice:"*check-note*)
      echo "engram: note not checked, this engram has no check-note - run: uv tool upgrade engram && engram setup" >&2
      exit 0 ;;
  esac
  [ -z "$err" ] || printf '%s\n' "$err" >&2
  exit "$rc"
fi
"$bin" "$@"
rc=$?
[ "$rc" -eq 0 ] || echo "engram: $* failed (exit $rc)"
exit 0
