"""Sending charts to the client for review."""
from __future__ import annotations

from typing import Dict, List


class UnknownChart(ValueError):
    pass


def create_round(conn, codes: List[str], by: str = "admin") -> Dict:
    """Send the latest version of each chart (by code) in a new round. Returns {"number", "items"}."""
    number = (conn.execute("SELECT MAX(number) FROM rounds").fetchone()[0] or 0) + 1
    round_id = conn.execute("INSERT INTO rounds (number) VALUES (?)", (number,)).lastrowid
    items = []
    for position, code in enumerate(codes, 1):
        chart = conn.execute("SELECT id, latest_version FROM charts WHERE code = ?", (code,)).fetchone()
        if chart is None:
            raise UnknownChart(code)
        conn.execute("INSERT INTO items (round_id, chart_id, version, position) VALUES (?, ?, ?, ?)",
                     (round_id, chart["id"], chart["latest_version"], position))
        conn.execute("UPDATE charts SET status = 'in_review' WHERE id = ?", (chart["id"],))
        conn.execute("INSERT INTO notes (chart_id, round_id, kind, text, version, author) VALUES (?, ?, 'status', ?, ?, ?)",
                     (chart["id"], round_id, f"Sent for review in round {number} (v{chart['latest_version']})",
                      chart["latest_version"], by))
        items.append(code)
    return {"number": number, "items": items}
