#!/bin/zsh
# Reinstall the global cogscribe tool from origin/main and its lock, then prove the installed hook works.
set -euo pipefail
fail() { print -r -u2 -- "cogscribe reinstall FAILED: $1"; exit 1 }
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
uv tool install --force -c $tmp/constraints.txt $release
mkdir $tmp/store
print -r -- $'---\nname: reinstall-probe\ndescription: how to reinstall the cogscribe tool\ntype: project\n---\nReinstall the cogscribe tool.' >$tmp/store/reinstall-probe.md
bin=$(uv tool dir --bin)/cogscribe
[[ $(command -v cogscribe) == $bin ]] || print -r -u2 -- "warning: PATH does not resolve cogscribe to $bin, which the hooks may need"
rc=0
out=$(print -r -- '{"prompt":"how to reinstall the cogscribe tool"}' | COGSCRIBE_DISABLE=0 $bin hook --dir $tmp/store) || rc=$?
# "recall is OFF", not "is OFF": a journal notice does not mean the install is broken
[[ $rc == 0 && $out != *"recall is OFF"* && $out == *"] reinstall-probe "* ]] || fail "installed hook gave no hit (exit $rc): ${out:-<no output>}"
print -r -- "installed commit $(git -C $release rev-parse --short HEAD)"$'\n'"cogscribe reinstalled"
