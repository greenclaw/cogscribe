#!/bin/zsh
# Reinstall the global engram tool from origin/main and its lock, then prove the installed hook works.
set -euo pipefail
repo=$(git -C ${0:A:h} rev-parse --path-format=absolute --git-common-dir)
repo=${repo:h}
release=$repo/.worktrees/release
git -C $repo fetch origin
if [[ -e $release ]]; then
  git -C $release checkout --detach origin/main
else
  git -C $repo worktree add --detach .worktrees/release origin/main
fi
tmp=$(mktemp -d)
trap 'rm -rf -- $tmp' EXIT
uv export --project $release --frozen --no-hashes --no-dev --no-emit-project -o $tmp/constraints.txt >/dev/null
uv tool install --force -c $tmp/constraints.txt $release
mkdir $tmp/store
print -r -- $'---\nname: reinstall-probe\ndescription: how to reinstall the engram tool\ntype: project\n---\nReinstall the engram tool.' >$tmp/store/reinstall-probe.md
out=$(print -r -- '{"prompt":"how to reinstall the engram tool"}' | $(command -v engram) hook --dir $tmp/store)
if [[ $out == *"is OFF"* || $out != *"] reinstall-probe "* ]]; then
  print -r -u2 -- "engram reinstall FAILED: installed hook gave no hit: ${out:-<no output>}"
  exit 1
fi
print -r -- "installed commit $(git -C $release rev-parse --short HEAD)"
print "engram reinstalled"
