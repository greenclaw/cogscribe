#!/bin/sh
# The plugin's hooks call cogscribe through this: from PATH, else ~/.local/bin (a hook may not see the login PATH).
# A missing or broken cogscribe never blocks a prompt, a write or a stop; only check-note's own exit code passes through,
# because its exit 2 refuses a bad note. A cogscribe too old to know check-note exits 2 as well (argparse): that passes.
# ENGRAM_DISABLE: the switch's name from before the rename still works.
case "${COGSCRIBE_DISABLE:-0}${ENGRAM_DISABLE:-0}" in 00) ;; *) exit 0 ;; esac
bin=$(command -v cogscribe) || bin=$HOME/.local/bin/cogscribe
if [ ! -x "$bin" ]; then
  [ "$1" = hook ] && echo "cogscribe: not installed - run: uv tool install git+https://github.com/greenclaw/cogscribe && cogscribe setup"
  exit 0
fi
if [ "$1" = check-note ]; then
  { err=$("$bin" "$@" 2>&1 1>&3); rc=$?; } 3>&1
  case "$rc:$err" in
    2:cogscribe:*) ;;  # its own refusal, whatever text it quotes
    2:*"invalid choice:"*check-note*)
      echo "cogscribe: note not checked, this cogscribe has no check-note - run: uv tool upgrade cogscribe && cogscribe setup" >&2
      exit 0 ;;
  esac
  [ -z "$err" ] || printf '%s\n' "$err" >&2
  exit "$rc"
fi
"$bin" "$@"
rc=$?
[ "$rc" -eq 0 ] || echo "cogscribe: $* failed (exit $rc)"
exit 0
