#!/usr/bin/env bash
# Overlay the reference solution for a task/language onto a copy of the starter project.
# Usage: scripts/apply-solution.sh task-01 go /path/to/candidate/go
#        scripts/apply-solution.sh task-08 python /path/to/candidate/python
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# answer-key/ may sit next to tasks/ or one level up (kept out of the candidate folder)
AK="$ROOT/answer-key"; [[ -d "$AK" ]] || AK="$(cd "$ROOT/.." && pwd)/answer-key"
if [[ $# -ne 3 ]]; then
  echo "usage: $0 <task-01..task-12> <go|typescript|python> <target-project-dir>" >&2
  exit 2
fi
TASK="$1"
LANG="$2"
TARGET="$3"
SRC="$AK/$TASK/solution/$LANG"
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
