#!/bin/sh
# The plugin's hooks call engram through this: from PATH, else ~/.local/bin (a hook may not see the login PATH).
# A missing or broken engram never blocks a prompt, a write or a stop; only check-note's own exit code passes through,
# because its exit 2 refuses a bad note.
case "${ENGRAM_DISABLE:-0}" in 0) ;; *) exit 0 ;; esac
bin=$(command -v engram) || bin=$HOME/.local/bin/engram
if [ ! -x "$bin" ]; then
  [ "$1" = hook ] && echo "engram: not installed - run: uv tool install git+https://github.com/greenclaw/engram && engram setup"
  exit 0
fi
[ "$1" = check-note ] && exec "$bin" "$@"
"$bin" "$@"
rc=$?
[ "$rc" -eq 0 ] || echo "engram: $* failed (exit $rc)"
exit 0
