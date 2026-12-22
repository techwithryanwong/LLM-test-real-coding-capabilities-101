"""Rewrite a saved chart's Python code for new tickers, so the chart can be redrawn without regenerating code."""
from __future__ import annotations

from typing import List


class NotPatchable(Exception):
    """The code can't be rewritten safely; the caller falls back to regenerating the chart."""


def patch(code: str, old: List[str], new: List[str]) -> str:
    for o, n in zip(old, new):
        code = code.replace(o, n)
    return code
