from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List

DATA = Path(__file__).resolve().parent.parent / "data" / "statements.json"


def quarterly(symbol: str) -> List[Dict]:
    """Quarterly statement rows as the vendor sends them (unsorted; restated quarters appear twice: the row
    with the later `filed` date replaces the earlier one). Values can be null when not reported."""
    return [r for r in json.loads(DATA.read_text())["rows"] if r["symbol"] == symbol]
