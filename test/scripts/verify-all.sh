#!/usr/bin/env bash
# End-to-end verification: every starter fails its designated checks (or passes only its baseline)
# and every reference overlay passes all visible + hidden checks in Go and TypeScript.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# answer-key/ may sit next to tasks/ or one level up (kept out of the candidate folder)
AK="$ROOT/answer-key"; [[ -d "$AK" ]] || AK="$(cd "$ROOT/.." && pwd)/answer-key"
TMP_ROOT="$(mktemp -d "${TMPDIR:-/tmp}/bug-test-verify.XXXXXX")"
trap 'rm -rf "$TMP_ROOT"' EXIT

PASS=0
FAIL=0

ok() {
  PASS=$((PASS + 1))
  printf 'PASS  %s\n' "$1"
}

bad() {
  FAIL=$((FAIL + 1))
  printf 'FAIL  %s\n' "$1"
  if [[ -f "$TMP_ROOT/last.log" ]]; then
    tail -n 30 "$TMP_ROOT/last.log" | sed 's/^/      /'
  fi
}

run_test() { # label expectation(pass|fail) dir go|ts|py
  local label="$1" expect="$2" dir="$3" kind="$4"
  local log="$TMP_ROOT/last.log"
  local rc=0
  if [[ "$kind" == "go" ]]; then
    (cd "$dir" && go test ./...) >"$log" 2>&1 || rc=$?
  elif [[ "$kind" == "py" ]]; then
    (cd "$dir" && python3 -m unittest discover -s tests -t .) >"$log" 2>&1 || rc=$?
  else
    (cd "$dir" && npm test) >"$log" 2>&1 || rc=$?
  fi
  if [[ "$expect" == "pass" && $rc -eq 0 ]]; then
    ok "$label"
  elif [[ "$expect" == "fail" && $rc -ne 0 ]]; then
    ok "$label"
  else
    bad "$label"
  fi
}

copy_task() { # task-dir-name dest
  local task="$1" dest="$2"
  mkdir -p "$dest"
  cp -R "$ROOT/tasks/$task/go" "$dest/go"
  cp -R "$ROOT/tasks/$task/typescript" "$dest/ts"
  if [[ -d "$ROOT/tasks/$task/logs" ]]; then
    cp -R "$ROOT/tasks/$task/logs" "$dest/logs"
  fi
}

apply_both() { # task-NN dest
  "$ROOT/scripts/apply-solution.sh" "$1" go "$2/go" >/dev/null
  "$ROOT/scripts/apply-solution.sh" "$1" typescript "$2/ts" >/dev/null
}

# ---------------------------------------------------------------- Task 01
D="$TMP_ROOT/t01"
copy_task 01-multi-layer-debugging "$D"
run_test "task-01 starter go fails" fail "$D/go" go
run_test "task-01 starter ts fails" fail "$D/ts" ts
apply_both task-01 "$D"
run_test "task-01 reference go passes" pass "$D/go" go
run_test "task-01 reference ts passes" pass "$D/ts" ts

# ---------------------------------------------------------------- Task 02
D="$TMP_ROOT/t02"
copy_task 02-log-correlation "$D"
run_test "task-02 starter go visible passes" pass "$D/go" go
run_test "task-02 starter ts visible passes" pass "$D/ts" ts
cp "$AK/task-02/grader/go/grader_test.go" "$D/go/diagnose/grader_test.go"
cp "$AK/task-02/grader/typescript/grader.test.ts" "$D/ts/test/grader.test.ts"
run_test "task-02 starter go hidden fails" fail "$D/go" go
run_test "task-02 starter ts hidden fails" fail "$D/ts" ts

R="$TMP_ROOT/t02-ref"
copy_task 02-log-correlation "$R"
apply_both task-02 "$R"
cp "$AK/task-02/grader/go/grader_test.go" "$R/go/diagnose/grader_test.go"
cp "$AK/task-02/grader/typescript/grader.test.ts" "$R/ts/test/grader.test.ts"
run_test "task-02 reference go + hidden passes" pass "$R/go" go
run_test "task-02 reference ts + hidden passes" pass "$R/ts" ts

# ---------------------------------------------------------------- Task 03
D="$TMP_ROOT/t03"
copy_task 03-database-migrations "$D"
run_test "task-03 starter go fails" fail "$D/go" go
run_test "task-03 starter ts fails" fail "$D/ts" ts
apply_both task-03 "$D"
run_test "task-03 reference go passes" pass "$D/go" go
run_test "task-03 reference ts passes" pass "$D/ts" ts

# ---------------------------------------------------------------- Task 04
D="$TMP_ROOT/t04"
copy_task 04-underspecified-refinement "$D"
run_test "task-04 starter go baseline passes" pass "$D/go" go
run_test "task-04 starter ts baseline passes" pass "$D/ts" ts

S="$TMP_ROOT/t04-starter-hidden"
copy_task 04-underspecified-refinement "$S"
mkdir -p "$S/go/grader"
cp "$AK/task-04/grader/go/round1_test.go" "$S/go/grader/"
cp "$AK/task-04/grader/typescript/round1.test.ts" "$S/ts/test/"
run_test "task-04 starter go hidden round1 fails" fail "$S/go" go
run_test "task-04 starter ts hidden round1 fails" fail "$S/ts" ts

R="$TMP_ROOT/t04-ref"
copy_task 04-underspecified-refinement "$R"
apply_both task-04 "$R"
mkdir -p "$R/go/grader"
cp "$AK/task-04/grader/go/"*.go "$R/go/grader/"
cp "$AK/task-04/grader/typescript/"*.test.ts "$R/ts/test/"
run_test "task-04 reference go + round1/2 graders passes" pass "$R/go" go
run_test "task-04 reference ts + round1/2 graders passes" pass "$R/ts" ts

# ---------------------------------------------------------------- Task 05
D="$TMP_ROOT/t05"
copy_task 05-cross-layer-changes "$D"
run_test "task-05 starter go fails" fail "$D/go" go
run_test "task-05 starter ts fails" fail "$D/ts" ts
apply_both task-05 "$D"
run_test "task-05 reference go passes" pass "$D/go" go
run_test "task-05 reference ts passes" pass "$D/ts" ts

# ---------------------------------------------------------------- Task 06
D="$TMP_ROOT/t06"
copy_task 06-environment-config "$D"
run_test "task-06 starter go fails" fail "$D/go" go
run_test "task-06 starter ts fails" fail "$D/ts" ts

R="$TMP_ROOT/t06-ref"
copy_task 06-environment-config "$R"
apply_both task-06 "$R"
mkdir -p "$R/go/grader"
cp "$AK/task-06/grader/go/"*.go "$R/go/grader/"
cp "$AK/task-06/grader/typescript/"*.test.ts "$R/ts/test/"
if ! (cd "$R/ts" && npm install --offline --no-audit --no-fund) >"$TMP_ROOT/last.log" 2>&1; then
  bad "task-06 reference ts local npm install --offline"
else
  ok "task-06 reference ts local npm install --offline"
fi
run_test "task-06 reference go + hidden passes" pass "$R/go" go
run_test "task-06 reference ts + hidden passes" pass "$R/ts" ts

# ---------------------------------------------------------------- Task 07
D="$TMP_ROOT/t07"
copy_task 07-nondeterministic-bugs "$D"
run_test "task-07 starter go fails" fail "$D/go" go
run_test "task-07 starter ts fails" fail "$D/ts" ts

R="$TMP_ROOT/t07-ref"
copy_task 07-nondeterministic-bugs "$R"
apply_both task-07 "$R"
mkdir -p "$R/go/grader"
cp "$AK/task-07/grader/go/"*.go "$R/go/grader/"
cp "$AK/task-07/grader/typescript/"*.test.ts "$R/ts/test/"
run_test "task-07 reference go + hidden passes" pass "$R/go" go
run_test "task-07 reference ts + hidden passes" pass "$R/ts" ts

# ---------------------------------------------------------------- Tasks 08-12 (Python)
for spec in 08:08-history-range-debugging 09:09-review-round-carryover 10:10-saved-code-ticker-rewrite \
            11:11-quarterly-to-annual-bugs 12:12-silent-row-cap; do
  N="${spec%%:*}"; TASK="${spec#*:}"
  S="$TMP_ROOT/t$N-starter"; R="$TMP_ROOT/t$N-ref"
  cp -R "$ROOT/tasks/$TASK/python" "$S"
  run_test "task-$N starter py visible fails" fail "$S" py
  cp "$AK/task-$N/grader/python/tests/"*.py "$S/tests/"
  run_test "task-$N starter py hidden fails" fail "$S" py
  cp -R "$ROOT/tasks/$TASK/python" "$R"
  "$ROOT/scripts/apply-solution.sh" "task-$N" python "$R" >/dev/null
  run_test "task-$N reference py visible passes" pass "$R" py
  cp "$AK/task-$N/grader/python/tests/"*.py "$R/tests/"
  run_test "task-$N reference py + hidden passes" pass "$R" py
done

# ---------------------------------------------------------------- Task 13 (Python, hard; graded by grade.py)
S="$TMP_ROOT/t13-starter"; R="$TMP_ROOT/t13-ref"
G13="$AK/task-13/grader/python"
cp -R "$ROOT/tasks/13-chart-controls-incident/python" "$S"
run_test "task-13 starter py visible fails" fail "$S" py
cp "$G13/tests/test_hidden_grader.py" "$S/tests/"
TASK13_GRADER="$G13" run_test "task-13 starter py hidden fails" fail "$S" py
cp -R "$ROOT/tasks/13-chart-controls-incident/python" "$R"
"$ROOT/scripts/apply-solution.sh" task-13 python "$R" >/dev/null
run_test "task-13 reference py visible passes" pass "$R" py
cp "$G13/tests/test_hidden_grader.py" "$R/tests/"
TASK13_GRADER="$G13" run_test "task-13 reference py + hidden passes" pass "$R" py

printf '\nSummary: %d passed, %d failed\n' "$PASS" "$FAIL"
[[ $FAIL -eq 0 ]]
