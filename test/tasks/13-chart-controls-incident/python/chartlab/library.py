"""The library of saved charts (data/library.json).

Each chart was built once by the chart builder and approved. What is saved:
    defaults   the companies, period and frequency it was built with
    plan       the data steps: which vendor data to load for which symbols and dates
    transform  Python that turns the loaded `data` into `result`
    chart      Python that turns `result` into the chart spec `chart` (title, series, notes …)
Saved charts are never rebuilt; a user's changes are applied by patching a copy of the plan and code.
"""
from __future__ import annotations

import copy
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

LIBRARY = Path(__file__).resolve().parent.parent / "data" / "library.json"


@dataclass(frozen=True)
class Chart:
    id: str
    title: str
    description: str
    defaults: Dict
    plan: List[Dict]
    transform: str
    chart: str
    tags: List[str] = field(default_factory=list)

    @property
    def symbols(self) -> List[str]:
        return list(self.defaults["symbols"])

    def copy_plan(self) -> List[Dict]:
        return copy.deepcopy(self.plan)


def load(path: Optional[Path] = None) -> Dict[str, Chart]:
    raw = json.loads(Path(path or LIBRARY).read_text())
    return {c["id"]: Chart(id=c["id"], title=c["title"], description=c.get("description", ""), defaults=c["defaults"],
                           plan=c["plan"], transform=c["transform"], chart=c["chart"], tags=c.get("tags", []))
            for c in raw["charts"]}
