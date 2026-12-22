"""Sending charts to the client for review."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict, List

LABELS = {"approved": "Approved", "changes": "Changes requested"}


class UnknownChart(ValueError):
    pass


def create_round(conn, codes: List[str], by: str = "admin") -> Dict:
    """Send the latest version of each chart (by code) in a new round. Charts waiting in an older open round move
    here (answers kept on the same version, put in the thread on a newer one); emptied older rounds close.
    Returns {"number", "items", "moved_from"}. All or nothing."""
    codes = list(dict.fromkeys(codes))
    conn.execute("BEGIN")
    try:
        out = _create(conn, codes, by)
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    conn.execute("COMMIT")
    return out


def _create(conn, codes: List[str], by: str) -> Dict:
    charts = []
    for code in codes:
        chart = conn.execute("SELECT id, latest_version FROM charts WHERE code = ?", (code,)).fetchone()
        if chart is None:
            raise UnknownChart(code)
        charts.append((code, chart))
    number = (conn.execute("SELECT MAX(number) FROM rounds").fetchone()[0] or 0) + 1
    round_id = conn.execute("INSERT INTO rounds (number) VALUES (?)", (number,)).lastrowid
    moved: Dict[int, int] = {}  # old round number -> charts moved
    old_round_ids: Dict[int, int] = {}
    items = []
    for position, (code, chart) in enumerate(charts, 1):
        version = chart["latest_version"]
        old = conn.execute(
            "SELECT i.*, r.number AS round_number FROM items i JOIN rounds r ON r.id = i.round_id "
            "WHERE i.chart_id = ? AND r.status = 'open' AND r.id != ?", (chart["id"], round_id)).fetchall()
        verdict = comment = answered_by = None
        for o in old:
            if o["version"] == version:
                verdict, comment, answered_by = o["verdict"], o["comment"], o["answered_by"]
            elif o["verdict"] or o["comment"]:
                if o["comment"]:
                    conn.execute(
                        "INSERT INTO notes (chart_id, round_id, kind, text, version, author) "
                        "VALUES (?, ?, 'client_comment', ?, ?, ?)",
                        (chart["id"], o["round_id"], o["comment"], o["version"], o["answered_by"]))
                label = LABELS.get(o["verdict"] or "", "Comment")
                conn.execute(
                    "INSERT INTO notes (chart_id, round_id, kind, text, version, author) VALUES (?, ?, 'status', ?, ?, ?)",
                    (chart["id"], o["round_id"],
                     f"{label} in round {o['round_number']} (v{o['version']}) before v{version} was sent",
                     o["version"], o["answered_by"]))
            conn.execute("DELETE FROM items WHERE id = ?", (o["id"],))
            moved[o["round_number"]] = moved.get(o["round_number"], 0) + 1
            old_round_ids[o["round_number"]] = o["round_id"]
        conn.execute(
            "INSERT INTO items (round_id, chart_id, version, position, verdict, comment, answered_by) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)", (round_id, chart["id"], version, position, verdict, comment, answered_by))
        conn.execute("UPDATE charts SET status = 'in_review' WHERE id = ?", (chart["id"],))
        conn.execute("INSERT INTO notes (chart_id, round_id, kind, text, version, author) VALUES (?, ?, 'status', ?, ?, ?)",
                     (chart["id"], round_id, f"Sent for review in round {number} (v{version})", version, by))
        items.append(code)
    now = datetime.now(timezone.utc).isoformat()
    moved_from = []
    for n in sorted(moved):
        rid = old_round_ids[n]
        empty = conn.execute("SELECT COUNT(*) FROM items WHERE round_id = ?", (rid,)).fetchone()[0] == 0
        if empty:
            conn.execute("UPDATE rounds SET status = 'closed', closed_at = ? WHERE id = ?", (now, rid))
        moved_from.append({"round": n, "charts": moved[n], "closed": empty})
    return {"number": number, "items": items, "moved_from": moved_from}
