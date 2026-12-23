"""Rewrite a saved chart's plan and code for a user's new companies, period and frequency.

The saved code is never rebuilt: we parse it, rewrite the parts that name the old companies or dates, and print it
back. What is rewritten:

    plan steps        symbols / start / end / freq of steps that load the chart's companies
    ticker strings    "HRBR" -> "NOVA" where a company was swapped for another
    lists and sets    ["HRBR", "SKYL"] -> the new companies, in the user's order
    dicts by ticker   {"HRBR": "#1f77b4", ...} -> one entry per new company (values reused or renamed)
    free text         titles and notes: lists of names, single names, "since 2004", ISO dates, frequency words

    per-company code  one variable per company (px_hrbr = data["prices"]["HRBR"]): an added company gets its
                      own copy of the last company's statements, a dropped one loses its statements, and the
                      lists, dicts and `a + b + c` joins that use those variables are rebuilt to match

A dropped company that the code still names outside a list or dict can't be removed safely: NotPatchable is
raised and the caller falls back to a full rebuild (slow, but never wrong). An added company is only copied
from code that reads nothing but its own company's data; otherwise it is left out, and the checks (which read
what is drawn) send the redraw to the fallback.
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


def _token_re(ticker: str):
    return re.compile(r"(?:^|(?<=_))" + re.escape(ticker.lower()) + r"(?=_|$)")


def _consts(node) -> List[str]:
    return [n.value for n in ast.walk(node) if isinstance(n, ast.Constant) and isinstance(n.value, str)]


def _names(node) -> List[str]:
    return [n.id for n in ast.walk(node) if isinstance(n, ast.Name)]


def _assigned(stmt) -> Optional[str]:
    if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
        return stmt.targets[0].id
    return None


class Families:
    """Module-level variables that belong to one company: named after its ticker and built from its data.

    family[ticker] = [statement index, ...]; var_owner[name] = ticker; bound = every module variable whose value
    was built from one company's data (family or not: `first = data["prices"]["HRBR"]` is bound, not a family)."""

    def __init__(self, tree: ast.Module, old: List[str]):
        self.family: Dict[str, List[int]] = {}
        self.var_owner: Dict[str, str] = {}
        self.bound: Dict[str, str] = {}
        old_set = set(old)
        for i, stmt in enumerate(tree.body):
            var = _assigned(stmt)
            if var is None:
                continue
            used = {c for c in _consts(stmt.value) if c in old_set}
            used |= {self.bound[n] for n in _names(stmt.value) if n in self.bound}
            if len(used) != 1:
                continue
            (t,) = used
            self.bound[var] = t
            matches = [o for o in old if _token_re(o).search(var)]
            if matches and max(matches, key=len) == t:
                self.family.setdefault(t, []).append(i)
                self.var_owner[var] = t

    @staticmethod
    def rename(var: str, old_t: str, new_t: str) -> str:
        return _token_re(old_t).sub(new_t.lower(), var)


class _Rename(ast.NodeTransformer):
    """Copy code written for one company so it is about another: ticker, name and family variables."""

    def __init__(self, old_t: str, new_t: str, ch: Change, fam: Families):
        self.old_t, self.new_t, self.ch, self.fam = old_t, new_t, ch, fam

    def visit_Constant(self, node):
        if node.value == self.old_t:
            return ast.Constant(self.new_t)
        if isinstance(node.value, str) and node.value == self.ch.name(self.old_t) and self.ch.name(self.old_t) != self.old_t:
            return ast.Constant(self.ch.name(self.new_t))
        return node

    def visit_Name(self, node):
        if self.fam.var_owner.get(node.id) == self.old_t:
            return ast.copy_location(ast.Name(Families.rename(node.id, self.old_t, self.new_t), node.ctx), node)
        return node


class _Patcher(ast.NodeTransformer):
    def __init__(self, ch: Change, fam: Optional[Families] = None):
        self.ch = ch
        self.old = set(ch.old_symbols)
        self.old_names = {ch.name(t): t for t in ch.old_symbols if ch.name(t) != t}
        self.fam = fam or Families(ast.Module(body=[], type_ignores=[]), ch.old_symbols)
        self.report: Dict[str, int] = {"lists": 0, "dicts": 0, "strings": 0, "family_statements": 0, "joins": 0}

    # which company an expression is about (None: none or several)
    def owner(self, node) -> Optional[str]:
        owners = {c for c in _consts(node) if c in self.old}
        owners |= {self.fam.bound[n] for n in _names(node) if n in self.fam.bound}
        return next(iter(owners)) if len(owners) == 1 else None

    def can_copy(self, node, owner: str) -> bool:
        """Safe to copy for another company: every company-bound variable it reads is the owner's family."""
        for n in _names(node):
            if n in self.fam.bound and self.fam.var_owner.get(n) != owner:
                return False
        return True

    def copy_for(self, node, owner: str, new_t: str):
        return _Rename(owner, new_t, self.ch, self.fam).visit(copy.deepcopy(node))

    def source_of(self, s: str, have) -> Optional[str]:
        if s in have:
            return s
        return next((o for o, n in self.ch.swaps.items() if n == s and o in have), None)

    def rebuild(self, items: Dict[str, ast.AST], order: List[str]) -> Optional[List[ast.AST]]:
        """One item per new company: kept/swapped items as they are (patched), added ones copied from the last."""
        out = []
        template = order[-1]
        for s in self.ch.new_symbols:
            src = self.source_of(s, items)
            if src is not None:
                out.append(self.visit(copy.deepcopy(items[src])))
            elif self.can_copy(items[template], template):
                out.append(self.copy_for(items[template], template, s))
        return out

    def _owned_seq(self, elts) -> Optional[Dict[str, ast.AST]]:
        if len(elts) < 2 and len(self.old) > 1:
            return None
        items: Dict[str, ast.AST] = {}
        for e in elts:
            o = self.owner(e)
            if o is None or o in items:
                return None
            items[o] = e
        return items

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
        done = self._rewrite_seq(node)
        if done is not None:
            return done
        if self.ch.symbols_changed and node.elts and not isinstance(node, ast.Set):
            items = self._owned_seq(node.elts)
            if items is not None:
                node.elts = self.rebuild(items, list(items))
                self.report["lists"] += 1
                return node
        return self.generic_visit(node)

    def visit_BinOp(self, node):
        """`a + b + c` where each operand is one company's variable (tables joined from per-company rows)."""
        if not self.ch.symbols_changed or not isinstance(node.op, ast.Add):
            return self.generic_visit(node)
        parts, cur = [], node
        while isinstance(cur, ast.BinOp) and isinstance(cur.op, ast.Add):
            parts.append(cur.right)
            cur = cur.left
        parts.append(cur)
        parts.reverse()
        if len(parts) < 2 or not all(isinstance(p, ast.Name) and p.id in self.fam.var_owner for p in parts):
            return self.generic_visit(node)
        items = self._owned_seq(parts)
        if items is None:
            return self.generic_visit(node)
        new = self.rebuild(items, list(items))
        if not new:
            raise NotPatchable("no companies left in a joined expression")
        out = new[0]
        for p in new[1:]:
            out = ast.BinOp(left=out, op=ast.Add(), right=p)
        self.report["joins"] += 1
        return ast.copy_location(out, node)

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
            else:  # an added company: reuse the last entry's value (renamed for the new company)
                template = by_key[keys[-1]]
                if isinstance(template, ast.Constant):
                    if _str(template) == self.ch.name(keys[-1]) and self.ch.name(keys[-1]) != keys[-1]:
                        value = ast.Constant(self.ch.name(s))
                    else:
                        value = copy.deepcopy(template)
                elif self.can_copy(template, keys[-1]):
                    value = self.copy_for(template, keys[-1], s)
                else:
                    continue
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


def _grow_families(tree: ast.Module, fam: Families, ch: Change) -> Tuple[List[ast.stmt], int]:
    """Copy the last company's statements for each added company; drop the statements of dropped companies."""
    changed = 0
    if not fam.family:
        return list(tree.body), changed
    drop = {i for t in ch.dropped if t in fam.family for i in fam.family[t]}
    template = next((t for t in reversed(ch.old_symbols) if t in fam.family), None)
    copies: List[ast.stmt] = []
    if template is not None:
        stmts = [tree.body[i] for i in fam.family[template]]
        ok = all(_Patcher(ch, fam).can_copy(st.value, template) for st in stmts)
        for s in ch.added if ok else []:
            copies += [_Rename(template, s, ch, fam).visit(copy.deepcopy(st)) for st in stmts]
    last = max(i for idx in fam.family.values() for i in idx)
    body = []
    for i, st in enumerate(tree.body):
        if i in drop:
            changed += 1
            continue
        body.append(st)
        if i == last:
            body.extend(copies)
            changed += len(copies)
    return body, changed


def patch_code(code: str, ch: Change) -> Tuple[str, Dict]:
    tree = ast.parse(code)
    fam = Families(tree, ch.old_symbols)
    n = 0
    if ch.symbols_changed:
        tree.body, n = _grow_families(tree, fam, ch)
    p = _Patcher(ch, fam)
    tree = p.visit(tree)
    ast.fix_missing_locations(tree)
    gone = {v for v, t in fam.var_owner.items() if t in ch.dropped}
    left = sorted(gone & set(_names(tree)))
    if left:
        raise NotPatchable(f"the code still uses {left[0]}, the data of a removed company")
    p.report["family_statements"] += n
    return ast.unparse(tree) + "\n", p.report


def patch(chart, ch: Change) -> Patched:
    """Patch a copy of `chart` (a library.Chart) for the change. Raises NotPatchable."""
    plan = patch_plan(chart.plan, ch)
    transform, r1 = patch_code(chart.transform, ch)
    chart_code, r2 = patch_code(chart.chart, ch)
    report = {k: r1.get(k, 0) + r2.get(k, 0) for k in set(r1) | set(r2)}
    return Patched(plan=plan, transform=transform, chart=chart_code, report=report)
