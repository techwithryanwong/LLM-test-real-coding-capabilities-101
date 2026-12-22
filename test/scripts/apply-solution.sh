#!/usr/bin/env bash
# Overlay the reference solution for a task/language onto a copy of the starter project.
# Usage: scripts/apply-solution.sh task-01 go /path/to/candidate/go
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if [[ $# -ne 3 ]]; then
  echo "usage: $0 <task-01..task-07> <go|typescript> <target-project-dir>" >&2
  exit 2
fi
TASK="$1"
LANG="$2"
TARGET="$3"
SRC="$ROOT/answer-key/$TASK/solution/$LANG"
if [[ ! -d "$SRC" ]]; then
  echo "no solution overlay at $SRC" >&2
  exit 1
fi
if [[ ! -d "$TARGET" ]]; then
  echo "target directory does not exist: $TARGET" >&2
  exit 1
fi
cp -R "$SRC/." "$TARGET/"
echo "Applied $TASK/$LANG solution overlay to $TARGET"
