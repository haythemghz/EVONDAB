"""GP-Symbolic module (secondary): evolves compact Boolean/parity expressions on observable rate bits
for 4-round NIST SP 800-232 nonce-respecting CPA, strictly evaluated on key-disjoint validation/test splits.
"""

from __future__ import annotations

import random
import time
from dataclasses import dataclass
from typing import Dict, List, Sequence, Tuple

import numpy as np
from sklearn.metrics import roc_auc_score


@dataclass
class BoolNode:
    kind: str  # "bit", "XOR", "AND", "NOT"
    bit_idx: int = 0
    children: Tuple["BoolNode", ...] = ()

    def size(self) -> int:
        return 1 + sum(c.size() for c in self.children)

    def eval_bits(self, B: np.ndarray) -> np.ndarray:
        if self.kind == "bit":
            return B[:, self.bit_idx]
        if self.kind == "NOT":
            return 1 - self.children[0].eval_bits(B)
        if self.kind == "XOR":
            return self.children[0].eval_bits(B) ^ self.children[1].eval_bits(B)
        if self.kind == "AND":
            return self.children[0].eval_bits(B) & self.children[1].eval_bits(B)
        raise ValueError(self.kind)

    def to_expr(self) -> str:
        if self.kind == "bit":
            return f"dR[{self.bit_idx}]"
        if self.kind == "NOT":
            return f"~{self.children[0].to_expr()}"
        sym = "^" if self.kind == "XOR" else "&"
        return f"({self.children[0].to_expr()} {sym} {self.children[1].to_expr()})"

    def to_dict(self) -> Dict:
        return {
            "kind": self.kind,
            "bit_idx": self.bit_idx,
            "children": [c.to_dict() for c in self.children],
        }


def _rand_bool_tree(rng: random.Random, n_bits: int, max_d: int, d: int = 0) -> BoolNode:
    if d >= max_d or (d >= 1 and rng.random() < 0.35):
        return BoolNode("bit", bit_idx=rng.randrange(n_bits))
    op = rng.choice(["XOR", "XOR", "AND", "NOT"])
    if op == "NOT":
        return BoolNode("NOT", children=(_rand_bool_tree(rng, n_bits, max_d, d + 1),))
    return BoolNode(op, children=(_rand_bool_tree(rng, n_bits, max_d, d + 1), _rand_bool_tree(rng, n_bits, max_d, d + 1)))


def _mut_bool(rng: random.Random, node: BoolNode, n_bits: int, max_d: int, d: int = 0) -> BoolNode:
    if rng.random() < 0.3 or node.kind == "bit":
        return _rand_bool_tree(rng, n_bits, max(1, max_d - d), 0)
    if node.kind == "NOT":
        return BoolNode("NOT", children=(_mut_bool(rng, node.children[0], n_bits, max_d, d + 1),))
    if rng.random() < 0.5:
        return BoolNode(node.kind, children=(_mut_bool(rng, node.children[0], n_bits, max_d, d + 1), node.children[1]))
    return BoolNode(node.kind, children=(node.children[0], _mut_bool(rng, node.children[1], n_bits, max_d, d + 1)))


def evolve_boolean_distinguisher(
    B_train: np.ndarray,
    B_val: np.ndarray,
    B_test: np.ndarray,
    pop_size: int = 36,
    gens: int = 20,
    seed: int = 0,
    max_depth: int = 3,
    max_nodes: int = 11,
) -> Dict:
    """Evolve compact Boolean distinguisher expression over observable rate differences (128 bits).

    Strictly maximizes balanced real-vs-uniform distinguishing advantage
      adv(f) = |P(f(B_real) = 1) - P(f(B_rand) = 1)|
    so constant tautologies (e.g., x ^ ~x = 1) and contradictions (x & ~x = 0) score EXACTLY 0!
    """
    t0 = time.perf_counter()
    rng = random.Random(seed)
    rng_np = np.random.default_rng(seed + 10_000)
    B_tr_rand = rng_np.integers(0, 2, size=B_train.shape, dtype=np.uint8)
    B_va_rand = rng_np.integers(0, 2, size=B_val.shape, dtype=np.uint8)
    B_te_rand = rng_np.integers(0, 2, size=B_test.shape, dtype=np.uint8)

    n_bits = B_train.shape[1]
    pop = [_rand_bool_tree(rng, n_bits, max_depth) for _ in range(pop_size)]

    def _adv_fit(tree: BoolNode) -> Tuple[float, float]:
        p_real = float(tree.eval_bits(B_train).mean())
        p_rand = float(tree.eval_bits(B_tr_rand).mean())
        adv = abs(p_real - p_rand)
        return adv - 0.0004 * tree.size(), adv

    best_tree = pop[0]
    best_sc = -1.0
    hist = []
    for g in range(gens):
        scored = [(_adv_fit(t), t) for t in pop]
        scored.sort(key=lambda x: -x[0][0])
        if scored[0][0][0] > best_sc:
            best_sc = scored[0][0][0]
            best_tree = scored[0][1]
        hist.append(round(scored[0][0][1], 5))
        nxt = [scored[0][1], scored[1][1]]
        while len(nxt) < pop_size:
            cand_a = max(rng.sample(scored, 3), key=lambda x: x[0][0])[1]
            child = _mut_bool(rng, cand_a, n_bits, max_depth)
            if child.size() <= max_nodes:
                nxt.append(child)
            else:
                nxt.append(_rand_bool_tree(rng, n_bits, max_depth))
        pop = nxt

    # Determine direction sign strictly on training split (zero test peeking!)
    tr_sign = 1.0 if float(best_tree.eval_bits(B_train).mean()) >= float(best_tree.eval_bits(B_tr_rand).mean()) else -1.0

    def _eval_split(B: np.ndarray, B_u: np.ndarray) -> Dict:
        vr = best_tree.eval_bits(B).astype(np.float64)
        vu = best_tree.eval_bits(B_u).astype(np.float64)
        pr = float(vr.mean())
        pu = float(vu.mean())
        adv = float(tr_sign * (pr - pu))
        acc = 0.5 * (1.0 + max(0.0, adv))
        # Balanced accuracy on {real=1, rand=0}
        if tr_sign > 0:
            bal_acc = 0.5 * (float(np.mean(vr == 1)) + float(np.mean(vu == 0)))
        else:
            bal_acc = 0.5 * (float(np.mean(vr == 0)) + float(np.mean(vu == 1)))
        auc = float(roc_auc_score(np.concatenate([np.ones(len(vr)), np.zeros(len(vu))]), np.concatenate([tr_sign * vr, tr_sign * vu])))
        return {"p_real": round(pr, 5), "p_rand": round(pu, 5), "bias_abs": round(abs(adv), 5), "adv": round(adv, 5), "acc": round(bal_acc, 5), "auc": round(auc, 5)}

    return {
        "seed": seed,
        "best_expr": best_tree.to_expr(),
        "best_tree": best_tree.to_dict(),
        "best_size": best_tree.size(),
        "tr_direction_sign": int(tr_sign),
        "history_train_adv": hist,
        "train": _eval_split(B_train, B_tr_rand),
        "val": _eval_split(B_val, B_va_rand),
        "test": _eval_split(B_test, B_te_rand),
        "elapsed_s": round(time.perf_counter() - t0, 3),
    }
