#!/usr/bin/env bash
set -euo pipefail

ROOT=$(mktemp -d)
trap 'rm -rf "$ROOT"' EXIT
configure_git() {
  git config user.name "save-race-test"
  git config user.email "save-race-test@example.invalid"
}
setup() {
  name="$1"
  mkdir -p "$ROOT/$name/remote.git"
  git init --bare -q "$ROOT/$name/remote.git"
  git clone -q "$ROOT/$name/remote.git" "$ROOT/$name/seed"
  cd "$ROOT/$name/seed"
  configure_git
  git checkout -q -b main
  mkdir -p data outputs state docs
  echo original > data/snapshot.csv
  touch outputs/.keep state/.keep
  git add . && git commit -qm initial && git push -qu origin main
  git --git-dir="$ROOT/$name/remote.git" symbolic-ref HEAD refs/heads/main
  git clone -q "$ROOT/$name/remote.git" "$ROOT/$name/runner"
  git clone -q "$ROOT/$name/remote.git" "$ROOT/$name/editor"
  (cd "$ROOT/$name/runner" && configure_git)
  (cd "$ROOT/$name/editor" && configure_git)
}

# An unrelated remote commit lands after checkout and before the output save.
setup unrelated
cd "$ROOT/unrelated/editor"
mkdir -p docs
echo docs > docs/note.md
git add . && git commit -qm docs && git push -q origin main
cd "$ROOT/unrelated/runner"
echo generated > data/generated.csv
git add data outputs state && git commit -qm output
git fetch -q origin main
git rebase -q origin/main
git push -q origin HEAD:main
cd "$ROOT/unrelated/seed"
git pull -q origin main
[[ "$(cat docs/note.md)" == docs ]]
[[ "$(cat data/generated.csv)" == generated ]]
echo "PASS: unrelated remote commit and generated output both survive"

# A same-file immutable snapshot conflict must stop the rebase and retain remote data.
setup conflict
cd "$ROOT/conflict/editor"
echo remote-snapshot > data/snapshot.csv
git add data/snapshot.csv && git commit -qm remote-snapshot && git push -q origin main
cd "$ROOT/conflict/runner"
echo local-snapshot > data/snapshot.csv
git add data/snapshot.csv && git commit -qm local-snapshot
git fetch -q origin main
if git rebase -q origin/main; then
  echo "FAIL: conflicting snapshot rebase unexpectedly succeeded" >&2
  exit 1
fi
cd "$ROOT/conflict/seed"
git pull -q origin main
[[ "$(cat data/snapshot.csv)" == remote-snapshot ]]
echo "PASS: conflicting snapshot is refused and remote data remains unchanged"
