"""Rewrite a saved chart's plan and code for a user's new companies, period and frequency.

The saved code is never rebuilt: we parse it, rewrite the parts that name the old companies or dates, and print it
back. What is rewritten:

    plan steps        symbols / start / end / freq of steps that load the chart's companies
    ticker strings    "HRBR" -> "NOVA" where a company was swapped for another
    lists and sets    ["HRBR", "SKYL"] -> the new companies, in the user's order
    dicts by ticker   {"HRBR": "#1f77b4", ...} -> one entry per new company (values reused or renamed)
    free text         titles and notes: lists of names, single names, "since 2004", ISO dates, frequency words

A dropped company that the code still names outside a list or dict can't be removed safely: NotPatchable is
raised and the caller falls back to a full rebuild (slow, but never wrong).
"""
from __future__ import annotations

import ast
import copy
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from chartlab.runtime import join_names

FREQ_WORDS = ("daily", "weekly", "monthly")


class NotPatchable(Exception):
    """The saved code can't be rewritten safely for this change."""


@dataclass
class Change:
    old_symbols: List[str]
    new_symbols: List[str]
    names: Dict[str, str] = field(default_factory=dict)  # ticker -> company name, old and new
    old_start: Optional[str] = None
    new_start: Optional[str] = None
    old_end: Optional[str] = None
    new_end: Optional[str] = None
    old_freq: Optional[str] = None
    new_freq: Optional[str] = None

    def __post_init__(self):
        gone = [s for s in self.old_symbols if s not in self.new_symbols]
        came = [s for s in self.new_symbols if s not in self.old_symbols]
        self.swaps: Dict[str, str] = dict(zip(gone, came))  # old ticker -> the new ticker taking its place
        self.dropped: List[str] = gone[len(came):]  # removed with nothing in their place
        self.added: List[str] = came[len(gone):]  # new with no old ticker to take the place of
        self.kept: List[str] = [s for s in self.old_symbols if s in self.new_symbols]

    @property
    def symbols_changed(self) -> bool:
        return self.old_symbols != self.new_symbols

    def name(self, sym: str) -> str:
        return self.names.get(sym, sym)

    @property
    def name_swaps(self) -> Dict[str, str]:
        return {self.name(o): self.name(n) for o, n in self.swaps.items() if self.name(o) != o}


@dataclass
class Patched:
    plan: List[Dict]
    transform: str
    chart: str
    report: Dict = field(default_factory=dict)


# -- the plan ------------------------------------------------------------------------------------------------------

def patch_plan(plan: List[Dict], ch: Change) -> List[Dict]:
    out = copy.deepcopy(plan)
    old = set(ch.old_symbols)
    for step in out:
        syms = step.get("symbols")
        if syms is not None and set(syms) == old:
            step["symbols"] = list(ch.new_symbols)
        elif syms is not None:
            step["symbols"] = [ch.swaps.get(s, s) for s in syms if s not in ch.dropped]
        if ch.new_start and step.get("start") == ch.old_start:
            step["start"] = ch.new_start
        if ch.new_end and step.get("end") == ch.old_end:
            step["end"] = ch.new_end
        if ch.new_freq and "freq" in step:
            step["freq"] = ch.new_freq
    return out


# -- free text -----------------------------------------------------------------------------------------------------

def _word(s: str) -> str:
    return r"(?<![A-Za-z0-9])" + re.escape(s) + r"(?![A-Za-z0-9])"


def rewrite_text(s: str, ch: Change) -> str:
    if ch.symbols_changed:
        for label in (ch.name, lambda t: t):
            old = [label(t) for t in ch.old_symbols]
            new = [label(t) for t in ch.new_symbols]
            if len(old) > 1:
                for joiner in (join_names, ", ".join):
                    if joiner(old) in s:
                        s = s.replace(joiner(old), joiner(new))
                        break
        for o, n in list(ch.name_swaps.items()) + list(ch.swaps.items()):
            s = re.sub(_word(o), n, s)
    if ch.new_start and ch.old_start and ch.new_start != ch.old_start:
        s = s.replace(ch.old_start, ch.new_start)
        s = re.sub(r"\bsince " + ch.old_start[:4] + r"\b", "since " + ch.new_start[:4], s)
        s = re.sub(r"\b" + ch.old_start[:4] + r"(\s*[–-]\s*)(\d{4})\b", ch.new_start[:4] + r"\1\2", s)
    if ch.new_end and ch.old_end and ch.new_end != ch.old_end:
        s = s.replace(ch.old_end, ch.new_end)
        s = re.sub(r"\b(\d{4})(\s*[–-]\s*)" + ch.old_end[:4] + r"\b", r"\g<1>\g<2>" + ch.new_end[:4], s)
    if ch.new_freq and ch.old_freq and ch.new_freq != ch.old_freq:
        s = re.sub(_word(ch.old_freq), ch.new_freq, s)
        s = re.sub(_word(ch.old_freq.capitalize()), ch.new_freq.capitalize(), s)
    return s


# -- the code ------------------------------------------------------------------------------------------------------

def _str(node) -> Optional[str]:
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


class _Patcher(ast.NodeTransformer):
    def __init__(self, ch: Change):
        self.ch = ch
        self.old = set(ch.old_symbols)
        self.old_names = {ch.name(t): t for t in ch.old_symbols if ch.name(t) != t}
        self.report: Dict[str, int] = {"lists": 0, "dicts": 0, "strings": 0}

    # lists / tuples / sets of tickers or of names
    def _rewrite_seq(self, node):
        values = [_str(e) for e in node.elts]
        if not node.elts or any(v is None for v in values) or not self.ch.symbols_changed:
            return None
        tickers = [v for v in values if v in self.old]
        names = [v for v in values if v in self.old_names]
        if tickers and (len(tickers) > 1 or len(self.old) == 1):
            fresh = list(self.ch.new_symbols)
            is_member = lambda v: v in self.old
        elif names and (len(names) > 1 or len(self.old) == 1):
            fresh = [self.ch.name(t) for t in self.ch.new_symbols]
            is_member = lambda v: v in self.old_names
        else:
            return None
        elts, placed = [], False
        for e, v in zip(node.elts, values):
            if is_member(v):
                if not placed:
                    elts.extend(ast.Constant(x) for x in fresh)
                    placed = True
            else:
                elts.append(e)
        node.elts = elts
        self.report["lists"] += 1
        return node

    def visit_List(self, node):
        return self._rewrite_seq(node) or self.generic_visit(node)

    visit_Tuple = visit_List
    visit_Set = visit_List

    # dicts keyed by ticker
    def visit_Dict(self, node):
        keys = [_str(k) if k is not None else None for k in node.keys]
        if not self.ch.symbols_changed or not keys or any(k not in self.old for k in keys):
            return self.generic_visit(node)
        by_key = dict(zip(keys, node.values))
        new_keys, new_values = [], []
        for s in self.ch.new_symbols:
            source = s if s in by_key else next((o for o, n in self.ch.swaps.items() if n == s), None)
            if source in by_key:
                value = self.visit(copy.deepcopy(by_key[source]))
            else:  # an added company: reuse the last entry's value if it is a plain constant
                template = by_key[keys[-1]]
                if not isinstance(template, ast.Constant):
                    continue
                if _str(template) == self.ch.name(keys[-1]) and self.ch.name(keys[-1]) != keys[-1]:
                    value = ast.Constant(self.ch.name(s))
                else:
                    value = copy.deepcopy(template)
            new_keys.append(ast.Constant(s))
            new_values.append(value)
        node.keys, node.values = new_keys, new_values
        self.report["dicts"] += 1
        return node

    # single strings
    def visit_Constant(self, node):
        v = _str(node)
        if v is None:
            return node
        ch = self.ch
        if v in self.old and ch.symbols_changed:
            if v in ch.dropped:
                raise NotPatchable(f"the code uses {v} outside a list of companies, so it can't be removed")
            return ast.copy_location(ast.Constant(ch.swaps.get(v, v)), node)
        if v in self.old_names and ch.symbols_changed:
            t = self.old_names[v]
            if t in ch.dropped:
                raise NotPatchable(f"the code uses the name {v!r} outside a list, so it can't be removed")
            return ast.copy_location(ast.Constant(ch.name(ch.swaps.get(t, t))), node)
        out = rewrite_text(v, ch)
        if out != v:
            self.report["strings"] += 1
            return ast.copy_location(ast.Constant(out), node)
        return node


def patch_code(code: str, ch: Change) -> Tuple[str, Dict]:
    tree = ast.parse(code)
    p = _Patcher(ch)
    tree = p.visit(tree)
    ast.fix_missing_locations(tree)
    return ast.unparse(tree) + "\n", p.report


def patch(chart, ch: Change) -> Patched:
    """Patch a copy of `chart` (a library.Chart) for the change. Raises NotPatchable."""
    plan = patch_plan(chart.plan, ch)
    transform, r1 = patch_code(chart.transform, ch)
    chart_code, r2 = patch_code(chart.chart, ch)
    report = {k: r1.get(k, 0) + r2.get(k, 0) for k in set(r1) | set(r2)}
    return Patched(plan=plan, transform=transform, chart=chart_code, report=report)
