"""Strongly-typed safe GP expression tree DSL (zero eval/exec, NaN/Inf-protected, constant folding)."""

from __future__ import annotations

import copy
import random
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from evondab.gp.features import ALL_INDICES, FEATURE_NAMES

CONSTANTS: Tuple[float, ...] = (-2.0, -1.0, -0.5, 0.25, 0.5, 1.0, 2.0, 4.0)

# (name, arity)
UNARY_OPS: Tuple[Tuple[str, int], ...] = (
    ("NEG", 1),
    ("ABS", 1),
    ("LOG1P", 1),
    ("SQRT_ABS", 1),
)
BINARY_OPS: Tuple[Tuple[str, int], ...] = (
    ("ADD", 2),
    ("SUB", 2),
    ("MUL", 2),
    ("SAFE_DIV", 2),
    ("MIN", 2),
    ("MAX", 2),
)
TERNARY_OPS: Tuple[Tuple[str, int], ...] = (
    ("IF_POS", 3),  # if arg0 > 0 then arg1 else arg2
)
ALL_OPS: Tuple[Tuple[str, int], ...] = UNARY_OPS + BINARY_OPS + TERNARY_OPS


def _clip(x: np.ndarray) -> np.ndarray:
    return np.clip(np.nan_to_num(x, nan=0.0, posinf=1e4, neginf=-1e4), -1e4, 1e4)


@dataclass
class GPNode:
    kind: str  # "feat", "const", or op name
    value: Optional[float] = None
    feat_idx: Optional[int] = None
    children: Tuple["GPNode", ...] = ()

    def size(self) -> int:
        return 1 + sum(c.size() for c in self.children)

    def depth(self) -> int:
        if not self.children:
            return 0
        return 1 + max(c.depth() for c in self.children)

    def features_used(self) -> List[int]:
        if self.kind == "feat":
            return [int(self.feat_idx)]
        out: List[int] = []
        for c in self.children:
            out.extend(c.features_used())
        return out

    def evaluate(self, X: np.ndarray) -> np.ndarray:
        """Vectorized evaluation over X shape (M, F) -> (M,) float32."""
        m = X.shape[0]
        if self.kind == "const":
            return np.full(m, float(self.value), dtype=np.float32)
        if self.kind == "feat":
            idx = int(self.feat_idx)
            if idx >= X.shape[1]:
                return np.zeros(m, dtype=np.float32)
            return X[:, idx].astype(np.float32, copy=False)

        vals = [c.evaluate(X) for c in self.children]
        k = self.kind
        if k == "NEG":
            return _clip(-vals[0])
        if k == "ABS":
            return _clip(np.abs(vals[0]))
        if k == "LOG1P":
            return _clip(np.log1p(np.abs(vals[0])))
        if k == "SQRT_ABS":
            return _clip(np.sqrt(np.abs(vals[0])))
        if k == "ADD":
            return _clip(vals[0] + vals[1])
        if k == "SUB":
            return _clip(vals[0] - vals[1])
        if k == "MUL":
            return _clip(vals[0] * vals[1])
        if k == "SAFE_DIV":
            denom = np.where(np.abs(vals[1]) < 1e-3, np.sign(vals[1]) * 1e-3 + (vals[1] == 0) * 1e-3, vals[1])
            return _clip(vals[0] / denom)
        if k == "MIN":
            return _clip(np.minimum(vals[0], vals[1]))
        if k == "MAX":
            return _clip(np.maximum(vals[0], vals[1]))
        if k == "IF_POS":
            return _clip(np.where(vals[0] > 0.0, vals[1], vals[2]))
        raise ValueError(f"Unknown GP op: {k}")

    def simplify(self) -> "GPNode":
        """Algebraic constant folding & trivial-identity simplification."""
        if self.kind in ("feat", "const"):
            return self
        sc = tuple(c.simplify() for c in self.children)
        if all(c.kind == "const" for c in sc):
            dummy = np.zeros((1, len(FEATURE_NAMES)), dtype=np.float32)
            v = float(GPNode(self.kind, children=sc).evaluate(dummy)[0])
            return GPNode("const", value=round(v, 4))
        if self.kind == "NEG" and sc[0].kind == "NEG":
            return sc[0].children[0]
        if self.kind == "ABS" and sc[0].kind == "ABS":
            return sc[0]
        if self.kind == "ADD":
            if sc[0].kind == "const" and abs(sc[0].value) < 1e-9:
                return sc[1]
            if sc[1].kind == "const" and abs(sc[1].value) < 1e-9:
                return sc[0]
        if self.kind == "SUB" and sc[1].kind == "const" and abs(sc[1].value) < 1e-9:
            return sc[0]
        if self.kind == "MUL":
            if (sc[0].kind == "const" and abs(sc[0].value) < 1e-9) or (sc[1].kind == "const" and abs(sc[1].value) < 1e-9):
                return GPNode("const", value=0.0)
            if sc[0].kind == "const" and abs(sc[0].value - 1.0) < 1e-9:
                return sc[1]
            if sc[1].kind == "const" and abs(sc[1].value - 1.0) < 1e-9:
                return sc[0]
        return GPNode(self.kind, children=sc)

    def to_expr(self, feature_names: Optional[Sequence[str]] = None) -> str:
        fnames = feature_names if feature_names is not None else FEATURE_NAMES
        if self.kind == "const":
            return f"{self.value:.3g}"
        if self.kind == "feat":
            idx = int(self.feat_idx)
            return fnames[idx] if idx < len(fnames) else f"f{idx}"
        cs = [c.to_expr(fnames) for c in self.children]
        if self.kind == "ADD":
            return f"({cs[0]} + {cs[1]})"
        if self.kind == "SUB":
            return f"({cs[0]} - {cs[1]})"
        if self.kind == "MUL":
            return f"({cs[0]} * {cs[1]})"
        if self.kind == "SAFE_DIV":
            return f"div({cs[0]}, {cs[1]})"
        if self.kind == "IF_POS":
            return f"if({cs[0]}>0, {cs[1]}, {cs[2]})"
        return f"{self.kind.lower()}({', '.join(cs)})"

    def to_dict(self) -> Dict:
        return {
            "kind": self.kind,
            "value": self.value,
            "feat_idx": self.feat_idx,
            "children": [c.to_dict() for c in self.children],
        }

    @staticmethod
    def from_dict(d: Dict) -> "GPNode":
        return GPNode(
            kind=d["kind"],
            value=d.get("value"),
            feat_idx=d.get("feat_idx"),
            children=tuple(GPNode.from_dict(c) for c in d.get("children", [])),
        )


def random_tree(
    rng: random.Random,
    max_depth: int,
    allowed_feats: Sequence[int] = ALL_INDICES,
    grow: bool = True,
    depth: int = 0,
) -> GPNode:
    if depth >= max_depth or (grow and depth >= 1 and rng.random() < 0.35):
        if rng.random() < 0.78:
            return GPNode("feat", feat_idx=rng.choice(list(allowed_feats)))
        return GPNode("const", value=rng.choice(CONSTANTS))
    op, arity = rng.choice(ALL_OPS)
    children = tuple(random_tree(rng, max_depth, allowed_feats, grow=grow, depth=depth + 1) for _ in range(arity))
    return GPNode(op, children=children)


def _collect_paths(node: GPNode, path: Tuple[int, ...] = ()) -> List[Tuple[Tuple[int, ...], GPNode]]:
    out = [(path, node)]
    for i, c in enumerate(node.children):
        out.extend(_collect_paths(c, path + (i,)))
    return out


def _replace_at(node: GPNode, path: Tuple[int, ...], repl: GPNode) -> GPNode:
    if not path:
        return repl
    i = path[0]
    new_ch = list(node.children)
    new_ch[i] = _replace_at(new_ch[i], path[1:], repl)
    return GPNode(node.kind, node.value, node.feat_idx, tuple(new_ch))


def subtree_crossover(
    rng: random.Random,
    t1: GPNode,
    t2: GPNode,
    max_depth: int = 5,
    max_nodes: int = 25,
) -> GPNode:
    p1s = _collect_paths(t1)
    p2s = _collect_paths(t2)
    for _ in range(6):
        path1, _ = rng.choice(p1s)
        _, sub2 = rng.choice(p2s)
        cand = _replace_at(t1, path1, copy.deepcopy(sub2)).simplify()
        if cand.depth() <= max_depth and cand.size() <= max_nodes:
            return cand
    return copy.deepcopy(t1)


def mutate_tree(
    rng: random.Random,
    tree: GPNode,
    allowed_feats: Sequence[int] = ALL_INDICES,
    max_depth: int = 5,
    max_nodes: int = 25,
) -> GPNode:
    paths = _collect_paths(tree)
    path, target = rng.choice(paths)
    roll = rng.random()
    if roll < 0.45:
        # Subtree mutation
        sub_d = max(1, max_depth - len(path))
        repl = random_tree(rng, min(2, sub_d), allowed_feats, grow=True)
    elif roll < 0.78:
        # Point mutation preserving arity
        arity = len(target.children)
        if arity == 0:
            if target.kind == "const":
                repl = GPNode("const", value=rng.choice(CONSTANTS))
            else:
                repl = GPNode("feat", feat_idx=rng.choice(list(allowed_feats)))
        else:
            same = [op for op, ar in ALL_OPS if ar == arity]
            repl = GPNode(rng.choice(same), children=target.children)
    else:
        # Constant jitter or feature swap
        if target.kind == "const":
            repl = GPNode("const", value=round(float(target.value) + rng.choice([-0.5, -0.25, 0.25, 0.5]), 3))
        else:
            repl = GPNode("feat", feat_idx=rng.choice(list(allowed_feats)))
    cand = _replace_at(tree, path, repl).simplify()
    if cand.depth() <= max_depth and cand.size() <= max_nodes:
        return cand
    return copy.deepcopy(tree)
