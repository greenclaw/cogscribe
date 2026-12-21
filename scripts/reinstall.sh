#!/bin/zsh
# Reinstall the global cogscribe tool from origin/main and its lock, then prove the installed hook works.
# Where the tool from before the rename (engram, until 2026-12-21) is installed, this replaces it: hooks that call engram
# go on working through a link engram -> cogscribe, and stores keep their state (state.py), so nothing is converted.
set -euo pipefail
fail() { print -r -u2 -- "cogscribe reinstall FAILED: $1"; exit 1 }
bin=$(uv tool dir --bin) tools=$(uv tool dir)
old=$bin/engram
# before any change: an engram that is neither uv's entry of the old tool nor our link belongs to somebody else, and so
# does a uv tool engram whose command is not this tool's. -ef: a home or tool directory may be reached through a link
entry=$tools/engram/bin/engram
if [[ -e $old || -L $old ]]; then
  case "$(readlink $old || true)" in
    cogscribe | $entry) ;;
    *) [[ $old -ef $entry || $old -ef $bin/cogscribe ]] ||
        fail "$old is another program; nothing was changed. Move it away, or install by hand (README, Manual setup)" ;;
  esac
fi
[[ ! -e $entry ]] || grep -q '^from engram\.cli import main' $entry ||
  fail "the uv tool engram ($entry) is another program; nothing was changed. Install by hand (README, Manual setup)"
repo=$(git -C ${0:A:h} rev-parse --path-format=absolute --git-common-dir)
repo=${repo:h}
release=$repo/.worktrees/release
git -C $repo fetch origin
if [[ -e $release ]]; then
  # a plain directory here would resolve to the main checkout and detach it
  [[ $(git -C $release rev-parse --show-toplevel) == $release ]] || fail "$release is not a git worktree, move it away"
  [[ -z $(git -C $release status --porcelain) ]] || fail "$release has local changes, they would be installed"
  git -C $release checkout --detach origin/main
else
  # -f: also re-creates a worktree that is still registered but whose dir was deleted
  git -C $repo worktree add -f --detach .worktrees/release origin/main
fi
tmp=$(mktemp -d); trap 'rm -rf -- $tmp' EXIT
uv export --project $release --frozen --no-hashes --no-dev --no-emit-project -o $tmp/constraints.txt >/dev/null
if [[ -d $tools/engram ]]; then
  # The old version's machine-wide curator lock, held through the swap: no curator of its is cut off half-way, and none
  # starts. A flock belongs to the open file, here descriptor 9 of this shell, so it outlives the python that takes it.
  mkdir -p ~/.cache/engram
  exec 9>>~/.cache/engram/auto.lock
  $tools/engram/bin/python -c '
import fcntl
try:
    fcntl.flock(9, fcntl.LOCK_EX | fcntl.LOCK_NB)
except BlockingIOError:
    print("a curator run of the old version is in progress, waiting for it to end (half an hour at most; Ctrl-C stops "
          "here and leaves the old version in place)", flush=True)
    fcntl.flock(9, fcntl.LOCK_EX)
' || fail "cannot take the old version's curator lock ~/.cache/engram/auto.lock; the old version is still in place"
fi
uv tool install --force -c $tmp/constraints.txt $release
if [[ -d $tools/engram || -L $old ]]; then
  # New hooks run the new version from here on. Those that already run in the old one import parts of it as they go, so its
  # files stay until they are done. ponytail: no time limit; the longest is an index build of a few minutes
  ln -sfn cogscribe $old || fail "hooks that call $old find nothing; run: ln -sfn cogscribe $old"
  waiting=
  while pgrep -f "^($tools|${tools:A})/engram/bin/python" >/dev/null; do
    [[ -n $waiting ]] || print -r -- "hooks or an index build of the old version still run, waiting for them (Ctrl-C is safe: hooks already get the new version, run this script again to finish)"
    waiting=1
    sleep 0.2
  done
  trap '' INT TERM HUP  # between the two commands a hook that calls engram finds nothing
  uninstalled=yes
  [[ ! -d $tools/engram ]] || uv tool uninstall engram || uninstalled=no
  ln -sfn cogscribe $old || fail "hooks that call $old find nothing; run: ln -sfn cogscribe $old"
  trap - INT TERM HUP
  exec 9>&-
  installed=$(uv tool list) || fail "cannot list the uv tools (above), so it is unknown whether the old version is gone. Hooks already get the new one; run this script again"
  [[ $uninstalled == yes && $'\n'$installed != *$'\n'"engram v"* ]] || fail "the old version is still installed. Hooks already get the new one; run this script again. To remove it by hand: uv tool uninstall engram; ln -sfn cogscribe $old (the uninstall takes that link away, and hooks need it)"
fi
mkdir $tmp/store
print -r -- $'---\nname: reinstall-probe\ndescription: how to reinstall the cogscribe tool\ntype: project\n---\nReinstall the cogscribe tool.' >$tmp/store/reinstall-probe.md
[[ $(command -v cogscribe) == $bin/cogscribe ]] || print -r -u2 -- "warning: PATH does not resolve cogscribe to $bin/cogscribe, which the hooks may need"
names=(cogscribe)
[[ ! -L $old ]] || names+=(engram)
for name in $names; do  # by absolute path and with a short PATH, as a hook may call it
  rc=0
  out=$(print -r -- '{"prompt":"how to reinstall the cogscribe tool"}' |
    PATH=/usr/bin:/bin COGSCRIBE_DISABLE=0 ENGRAM_DISABLE=0 $bin/$name hook --dir $tmp/store) || rc=$?
  # "recall is OFF", not "is OFF": a journal notice does not mean the install is broken
  [[ $rc == 0 && $out != *"recall is OFF"* && $out == *"] reinstall-probe "* ]] || fail "installed hook $bin/$name gave no hit (exit $rc): ${out:-<no output>}"
done
print -r -- "installed commit $(git -C $release rev-parse --short HEAD)"$'\n'"cogscribe reinstalled"
if [[ -L $old ]]; then
  print -r -- "$old is now a link to cogscribe, for hooks that still call engram. Remove it (rm $old) once no settings"
  print -r -- "file names engram any more and the sessions opened before that change are closed."
fi
