"""Rewrite a saved chart's Python code for new tickers, so the chart can be redrawn without regenerating code."""
from __future__ import annotations

import ast
import re
from typing import List

SEPARATORS = (", ", " vs ", " / ", " and ")
_B, _E = r"(?<![A-Za-z0-9_])", r"(?![A-Za-z0-9_])"


class NotPatchable(Exception):
    """The code can't be rewritten safely; the caller falls back to regenerating the chart."""


def patch(code: str, old: List[str], new: List[str]) -> str:
    old, new = list(old), list(new)
    if new == old:
        return code
    if not old or not new:
        raise NotPatchable("no tickers to map")
    tree = ast.parse(code)
    tree = _Patcher(old, new).visit(tree)
    ast.fix_missing_locations(tree)
    return ast.unparse(tree)


class _Patcher(ast.NodeTransformer):
    def __init__(self, old: List[str], new: List[str]):
        self.old, self.new, self.olds = old, new, set(old)
        alts = "|".join(re.escape(t) for t in sorted(old, key=len, reverse=True))
        self.occ = re.compile(f"{_B}(?:{alts}){_E}")
        self.runs = [(sep, re.compile(_B + re.escape(sep).join(re.escape(t) for t in old) + _E)) for sep in SEPARATORS]
        self.pos = dict(zip(old, new)) if len(old) == len(new) else None

    # rule 1: ticker collections
    def _ticker_elts(self, elts) -> bool:
        return bool(elts) and all(isinstance(e, ast.Constant) and isinstance(e.value, str) for e in elts) \
            and {e.value for e in elts} == self.olds

    def _collection(self, node):
        if self._ticker_elts(node.elts):
            node.elts = [ast.Constant(value=t) for t in self.new]
            return node
        return self.generic_visit(node)

    visit_List = visit_Tuple = visit_Set = _collection

    # rule 2: ticker-keyed dicts
    def visit_Dict(self, node):
        if None not in node.keys and self._ticker_elts(node.keys):
            if self.pos is None:
                raise NotPatchable(f"a dict keyed by {', '.join(self.old)} can't take {len(self.new)} tickers")
            node.keys = [ast.Constant(value=self.pos[k.value]) for k in node.keys]
            node.values = [self.visit(v) for v in node.values]
            return node
        return self.generic_visit(node)

    # f-strings: literal parts are text, even when a part is exactly a ticker
    def visit_JoinedStr(self, node):
        values = []
        for v in node.values:
            if isinstance(v, ast.Constant) and isinstance(v.value, str):
                values.append(ast.Constant(value=self._text(v.value)))
            else:
                values.append(self.visit(v))
        node.values = values
        return node

    # rules 3 and 4
    def visit_Constant(self, node):
        if not isinstance(node.value, str):
            return node
        if node.value in self.olds:
            raise NotPatchable(f"the code's logic names {node.value}")
        new = self._text(node.value)
        return node if new == node.value else ast.copy_location(ast.Constant(value=new), node)

    def _text(self, s: str) -> str:
        if not self.occ.search(s):
            return s
        for sep, rx in self.runs:
            if rx.search(s):
                parts, last = [], 0
                for m in rx.finditer(s):
                    parts.append(self._positional(s[last:m.start()], s))
                    parts.append(sep.join(self.new))
                    last = m.end()
                parts.append(self._positional(s[last:], s))
                return "".join(parts)
        return self._positional(s, s)

    def _positional(self, piece: str, whole: str) -> str:
        if not self.occ.search(piece):
            return piece
        if self.pos is None:
            raise NotPatchable(f"text names some of the old tickers and can't be rewritten: {whole[:80]!r}")
        return self.occ.sub(lambda m: self.pos[m.group(0)], piece)
