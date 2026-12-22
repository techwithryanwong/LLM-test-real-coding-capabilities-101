"""Holdings filings source. Stands in for a remote data vendor: every call is counted (calls cost money)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List

DATA = Path(__file__).resolve().parent.parent / "data" / "filings.json"


class FilingSource:
    def __init__(self, path: Path = DATA):
        raw = json.loads(Path(path).read_text())
        self._filings: List[dict] = raw["filings"]
        self.index_weights: Dict[str, float] = raw["index"]
        self.calls = 0

    def filings(self, fund: str) -> List[dict]:
        """Every filing the vendor has for the fund, in no particular order. A fund can file an amendment for a
        period it already reported; the amendment has a later `accepted` time and replaces the earlier filing."""
        self.calls += 1
        return [dict(f) for f in self._filings if f["fund"] == fund]
