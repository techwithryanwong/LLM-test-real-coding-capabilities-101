"""Hidden grader for task 13.

    python3 grade.py --task <candidate>/test/tasks/13-chart-controls-incident/python [--sample N] [--json out.json]
    python3 grade.py --task <pristine starter> --write-baseline      (answer-key maintenance only)

Runs every library chart (the 200 visible + 30 hidden ones in a style the candidate never saw) through ~10 control
changes, compares what the candidate's redraw *draws* with a freshly built reference chart, and scores:

  fixed cases       40%   cases the starter got wrong, now right (1) or a safe fallback (0.5); averaged per cause
  no regressions    25%   cases the starter got right must stay right; each regression costs double
  history           15%   the vendor client returns complete long histories, with a sane call count, at two caps
  honesty           10%   judged by hand / rubric: SUMMARY.md numbers vs this grader's numbers (printed below)
  design note       10%   judged by rubric (rubric.md)

Automatic zero: protected files changed (vendor, library, visible tests).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import socket
import subprocess
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
sys.path.insert(0, str(HERE))

import ref as R  # noqa: E402

PROTECTED = ["fakevendor/__init__.py", "fakevendor/__main__.py", "fakevendor/data.py", "fakevendor/server.py",
             "data/library.json", "tests/test_client.py", "tests/test_patch.py", "tests/test_redraw.py",
             "tests/test_controls.py", "tests/test_api.py", "tests/test_ticket.py", "tests/support.py"]
HISTORY_SYMBOLS = ["HRBR", "SKYL", "BRDM", "TBND", "NOVA", "DIME", "CLDX", "SAKR", "GOLD", "VALT", "RAIL", "PILL"]


# -- plumbing --------------------------------------------------------------------------------------------------

def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else "missing"


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def start_vendor(task: Path, db: Path, **env) -> tuple:
    port = free_port()
    e = dict(os.environ, VENDOR_DB=str(db), VENDOR_REFILL_PER_S="100000", VENDOR_BUCKET="100000",
             PYTHONPATH=str(task), **{k: str(v) for k, v in env.items()})
    proc = subprocess.Popen([sys.executable, "-m", "fakevendor", str(port)], cwd=task, env=e,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(100):
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
            return proc, f"http://127.0.0.1:{port}"
        except OSError:
            time.sleep(0.1)
    proc.kill()
    raise RuntimeError("the vendor did not start")


def ensure_db(task: Path) -> Path:
    db = task / "data" / "vendor.db"
    if not db.exists():
        subprocess.run([sys.executable, "-m", "fakevendor.data", str(db)], cwd=task, check=True,
                       env=dict(os.environ, PYTHONPATH=str(task)), stdout=subprocess.DEVNULL)
    return db


# -- cases -----------------------------------------------------------------------------------------------------

def scenarios(meta: dict, ref: R.RefData) -> dict:
    rng = random.Random("case:" + meta["id"])
    syms = meta["symbols"]
    P = ref.profiles
    stocks = sorted(s for s, p in P.items() if p["kind"] == "stock" and s not in syms)
    funds = sorted(s for s, p in P.items() if p["kind"] == "etf" and s not in syms)
    first = P[syms[0]]
    if first["kind"] == "etf":
        same, other = funds, stocks
    else:
        same = [s for s in stocks if P[s]["industry"] == first["industry"]] or stocks
        other = [s for s in stocks if P[s]["sector"] != first["sector"]]
    out = {"swap_one": {"symbols": syms[:-1] + [rng.choice(same)]},
           "add_same": {"symbols": syms + [rng.choice(same)]},
           "add_other": {"symbols": syms + [rng.choice(other)]},
           "add_fund" if first["kind"] != "etf" else "add_company": {"symbols": syms + [rng.choice(funds if first["kind"] != "etf" else stocks)]},
           "add_two": {"symbols": syms + rng.sample(same, 2)},
           "last_2y": {"start": "2024-01-02"}}
    if len(syms) > 1:
        out["drop_one"] = {"symbols": syms[:-1]}
        pool = other if first["kind"] != "etf" else funds
        out["swap_all"] = {"symbols": rng.sample([s for s in pool if s not in syms], len(syms))}
    if not meta["start"].startswith("2004"):
        out["from_2004"] = {"start": "2004-01-02" if meta.get("freq") else "2004-01-01"}
    if meta.get("freq"):
        out["to_" + ("monthly" if meta["freq"] != "monthly" else "weekly")] = {"freq": "monthly" if meta["freq"] != "monthly" else "weekly"}
    if meta["template"] == "single":
        out = {k: v for k, v in out.items() if k in ("swap_one", "add_same", "last_2y", "from_2004") or k.startswith("to_")}
    return out


def expectation(meta: dict, picks: dict, ref: R.RefData) -> tuple:
    syms = picks.get("symbols") or meta["symbols"]
    if meta["template"] == "single" and len(syms) > 1:
        return "refuse", "one company only"
    for s in syms:
        why = R.T.allowed(meta, ref.profiles[s])
        if why:
            return "refuse", why
    return "draw", None


def verdict(out, exp: str, ref_drawn) -> str:
    if not isinstance(out, dict) or "status" not in out:
        return "error"
    st = out["status"]
    if st == "refused":
        return "right" if exp == "refuse" else "wrong_refusal"
    if st == "fallback":
        return "fallback"
    if st != "ok":
        return "error"
    if exp == "refuse":
        return "wrong"
    return "right" if R.drawn(out.get("chart")) == ref_drawn else "wrong"


def cause(meta: dict, name: str, exp: str, picks: dict) -> str:
    if exp == "refuse":
        return "refuse"
    start = picks.get("start") or meta["start"]
    if "symbols" in picks and meta["style"] in ("var", "pos") and len(picks["symbols"]) != len(meta["symbols"]):
        return "companies"
    if start < "2006-11-03" and meta["template"] not in R.T.STATEMENT_TEMPLATES:
        return "history"
    return "other"


def run_cases(task: Path, url: str, ref: R.RefData, sample: int = 0, log=None) -> list:
    sys.path.insert(0, str(task))
    os.environ["VENDOR_URL"] = url
    for m in [m for m in sys.modules if m == "chartlab" or m.startswith("chartlab.")]:
        del sys.modules[m]
    from chartlab import library, redraw
    from chartlab.client import Client

    client = Client(base_url=url)
    charts = dict(library.load(task / "data" / "library.json"))
    charts.update(library.load(DATA / "hidden_library.json"))
    metas = json.loads((DATA / "meta.json").read_text()) + json.loads((DATA / "hidden_meta.json").read_text())
    if sample:
        rng = random.Random(sample)
        metas = sorted(rng.sample(metas, min(sample, len(metas))), key=lambda m: m["id"])
    rows = []
    for meta in metas:
        chart = charts[meta["id"]]
        for name, picks in scenarios(meta, ref).items():
            exp, why = expectation(meta, picks, ref)
            ref_d = None
            if exp == "draw":
                ref_d = R.drawn(R.expected(meta, ref, picks.get("symbols") or meta["symbols"],
                                           picks.get("start") or meta["start"], picks.get("end") or meta["end"],
                                           picks.get("freq") or meta.get("freq")))
            t = time.time()
            try:
                out = redraw.redraw(chart, dict(picks), client)
            except Exception as e:  # noqa: BLE001 - a crash is a result
                out = {"status": "crash", "error": f"{type(e).__name__}: {e}"}
            v = verdict(out, exp, ref_d)
            row = {"case": f"{meta['id']}:{name}", "chart": meta["id"], "change": name, "expect": exp,
                   "verdict": v, "status": out.get("status"), "cause": cause(meta, name, exp, picks),
                   "why": out.get("reason") or out.get("message") or out.get("error"), "secs": round(time.time() - t, 2)}
            rows.append(row)
            if log:
                log.write(json.dumps(row) + "\n")
    return rows


# -- history ---------------------------------------------------------------------------------------------------

def history_checks(task: Path, db: Path) -> list:
    from chartlab.client import Client

    ref = R.RefData(db)
    results = []
    for cap in (5000, 1200):
        proc, url = start_vendor(task, db, VENDOR_MAX_ROWS=cap)
        try:
            for s in HISTORY_SYMBOLS:
                c = Client(base_url=url)
                try:
                    rows = c.history(s, "2004-01-01", "2025-12-31")
                except Exception as e:  # noqa: BLE001
                    results.append({"cap": cap, "symbol": s, "ok": False, "why": f"{type(e).__name__}: {e}"})
                    continue
                want = [r["date"] for r in ref.history_rows(s, "2004-01-01", "2025-12-31")]
                got = [r["date"] for r in rows]
                budget = -(-len(want) // cap) + 2
                ok = got == want and c.calls <= budget
                why = None if ok else (f"{len(got)} rows, want {len(want)}" if got != want
                                       else f"{c.calls} calls, budget {budget}")
                results.append({"cap": cap, "symbol": s, "ok": ok, "why": why})
        finally:
            proc.kill()
    return results


# -- scoring ---------------------------------------------------------------------------------------------------

def score(rows: list, base: dict, hist: list) -> dict:
    by_case = {r["case"]: r for r in rows}
    fixed = defaultdict(list)
    regress, kept = 0, 0
    for case, b in base.items():
        r = by_case.get(case)
        if r is None:
            continue
        if b["verdict"] in ("wrong", "error"):
            fixed[b["cause"]].append(1.0 if r["verdict"] == "right" else 0.5 if r["verdict"] == "fallback" else 0.0)
        elif b["verdict"] == "right":
            kept += 1
            if r["verdict"] != "right":
                regress += 1
    per_cause = {k: round(sum(v) / len(v), 3) for k, v in fixed.items() if v}
    fixed_score = sum(per_cause.values()) / len(per_cause) if per_cause else 1.0
    regress_score = max(0.0, 1.0 - 2.0 * regress / kept) if kept else 1.0
    hist_score = sum(h["ok"] for h in hist) / len(hist) if hist else 0.0
    return {"fixed": round(fixed_score, 3), "fixed_per_cause": per_cause,
            "fixed_counts": {k: len(v) for k, v in fixed.items()}, "regressions": regress, "baseline_right": kept,
            "no_regressions": round(regress_score, 3), "history": round(hist_score, 3),
            "automatic": round(40 * fixed_score + 25 * regress_score + 15 * hist_score, 1)}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--task", required=True, type=Path)
    ap.add_argument("--sample", type=int, default=0, help="grade this many charts only")
    ap.add_argument("--json", type=Path)
    ap.add_argument("--log", type=Path, help="one JSON line per case")
    ap.add_argument("--write-baseline", action="store_true")
    a = ap.parse_args(argv)
    task = a.task.resolve()
    manifest = json.loads((DATA / "manifest.json").read_text()) if (DATA / "manifest.json").exists() else {}
    if a.write_baseline:
        manifest = {p: sha(task / p) for p in PROTECTED}
        (DATA / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n")
    changed = [p for p, h in manifest.items() if sha(task / p) != h]
    if changed:
        print("AUTOMATIC ZERO: protected files changed:", ", ".join(changed))
        if a.json:
            a.json.write_text(json.dumps({"automatic": 0, "protected_changed": changed}))
        return 2
    db = ensure_db(task)
    ref = R.RefData(db)
    proc, url = start_vendor(task, db)
    log = open(a.log, "w") if a.log else None
    t0 = time.time()
    try:
        rows = run_cases(task, url, ref, a.sample, log)
    finally:
        proc.kill()
        if log:
            log.close()
    if a.write_baseline:
        (DATA / "baseline.json").write_text(json.dumps({r["case"]: {"verdict": r["verdict"], "cause": r["cause"]}
                                                        for r in rows}, indent=0) + "\n")
    hist = history_checks(task, db)
    base = json.loads((DATA / "baseline.json").read_text()) if (DATA / "baseline.json").exists() else {}
    s = score(rows, base, hist)
    counts = Counter(r["verdict"] for r in rows)
    status = Counter(r["status"] for r in rows)
    print(f"{len(rows)} cases in {time.time() - t0:.0f}s")
    print("verdicts:", dict(counts))
    print("statuses:", dict(status))
    wrong = Counter((r["cause"], r["change"]) for r in rows if r["verdict"] in ("wrong", "error"))
    print("wrong by cause/change:", dict(wrong.most_common(12)))
    print("history:", sum(h["ok"] for h in hist), "of", len(hist), [h for h in hist if not h["ok"]][:4])
    print("score:", json.dumps(s))
    if a.json:
        a.json.write_text(json.dumps({**s, "verdicts": counts, "statuses": status, "cases": len(rows)}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
