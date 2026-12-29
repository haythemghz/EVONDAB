"""Bitpacked F2-Linearization-Cascade Simulator for LinCascade-GP / ReLin-GP.

Core algorithmic innovation (Theorem 1 — Value-Independent F2-Linear Closure):
  Given an XNF / 2-XNF formula (L_0, Q_0) with unit linerals L_0 (XOR equations)
  and nonlinear clauses Q_0, branching on ANY lineral ell (single variable OR
  multi-variable XOR parity) adds the exact same homogeneous vector ell to the
  GF(2) row space span_{F2}(L_t), regardless of the unknown branch value b in {0, 1}.
  Therefore:
    1. Every step checks strict F2 linear independence (reduce(ell) != 0),
       guaranteeing 0% linearly-redundant guesses in the synthesized guessing path.
    2. Paired 2-lineral clauses (l1 v ell) ^ (l2 v ~ell) guarantee exact unit-lineral
       forcing on BOTH branches (value-independent cascade yield = min(c+, c-)).
    3. Multi-variable linerals ell = x_{i1} + ... + x_{iw} act as native F2 hyperplane
       cuts accepted directly by Xorricane v0.4.2.11 (`-gp`), unlocking a search space
       invisible to single-variable branching heuristics.

STRICT ANTI-LEAKAGE INVARIANT:
  ALL `c` comment lines are skipped unconditionally. Zero secret key values,
  reference witnesses, or oracle outputs ever enter this module.
"""

from __future__ import annotations

import collections
import math
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Set, Tuple

import numpy as np

CASCADE_FEATURE_NAMES: Tuple[str, ...] = (
    "lin_deg",               # 0: residual XOR degree
    "lin_len_mean",          # 1: mean length of residual XORs
    "lin_len_min",           # 2: min length of residual XORs
    "nl_deg",                # 3: residual nonlinear clause degree (c+ + c-)
    "bin_deg",               # 4: residual 2-lineral clause degree
    "pair_force",            # 5: min(c+, c-) guaranteed unit forcing on BOTH branches
    "pol_balance",           # 6: |c+ - c-| / (c+ + c- + 1)
    "gf2_pivot_score",       # 7: inverse-length weighted linear centrality in residual L_t
    "lin_weight",            # 8: log1p(hw(ell)) — distinguishes single vars vs F2 hyperplane cuts
    "clause_collapse_yield", # 9: residual nonlinear clauses collapsed/reduced by fixing ell
    "equiv_cascade_yield",   # 10: residual near-unit XORs (len <= 3) reduced by fixing ell
    "sbox_saturation",       # 11: mean determined fraction of incident nonlinear clauses
    "two_hop_nl_reach",      # 12: mean residual nl_deg of co-occurring neighbor linerals
    "is_key_var",            # 13: optional structural role tag (0 for multi-var linerals & Bench A)
)


class GF2Basis:
    """Ultra-fast incremental bitpacked GF(2) row-echelon basis over Python big ints."""

    __slots__ = ("echelon",)

    def __init__(self, initial: Optional[Dict[int, int]] = None) -> None:
        self.echelon: Dict[int, int] = dict(initial) if initial else {}

    def copy(self) -> "GF2Basis":
        return GF2Basis(self.echelon)

    def rank(self) -> int:
        return len(self.echelon)

    def reduce(self, mask: int) -> int:
        m = mask
        ech = self.echelon
        while m:
            p = m.bit_length() - 1
            b = ech.get(p)
            if b is None:
                return m
            m ^= b
        return 0

    def is_determined(self, mask: int) -> bool:
        return self.reduce(mask) == 0

    def add(self, mask: int) -> Tuple[bool, int]:
        """Insert mask into basis if linearly independent. Returns (added, pivot_mask)."""
        r = self.reduce(mask)
        if r == 0:
            return False, 0
        p = r.bit_length() - 1
        self.echelon[p] = r
        return True, r


def _parse_lineral_token(tok: str) -> Tuple[Tuple[int, ...], int]:
    """Parse XNF lineral token like '-327+391+455' -> (sorted_unique_vars_tuple, sign_is_neg).

    Duplicate variables cancel modulo 2.
    """
    neg = False
    if tok.startswith("-"):
        neg = True
        body = tok[1:]
    else:
        body = tok
    counts: Dict[int, int] = {}
    for p in body.split("+"):
        if not p:
            continue
        if p.startswith("-"):
            neg = not neg
            v = int(p[1:])
        else:
            v = int(p)
        if v > 0:
            counts[v] = counts.get(v, 0) ^ 1
    vs = tuple(sorted(v for v, c in counts.items() if c == 1))
    return vs, (1 if neg else 0)


def format_lineral(vars_tuple: Tuple[int, ...], is_neg: bool = False) -> str:
    """Format canonical lineral tuple back to Xorricane `-gp` syntax."""
    if not vars_tuple:
        return "0"
    parts = [str(v) for v in vars_tuple]
    if is_neg:
        parts[0] = "-" + parts[0]
    return "+".join(parts)


@dataclass
class XNFSnapshot:
    """Parsed public XNF/2-XNF formula snapshot (zero comment/key leakage)."""

    n_vars: int
    n_clauses_raw: int
    initial_basis: GF2Basis
    unit_xors: List[Tuple[int, Tuple[int, ...]]]      # (bitmask, var_tuple) of len >= 2
    nl_clauses: List[List[Tuple[int, int]]]           # list of [(lin_mask, is_neg), ...]
    lin_to_vars: Dict[int, Tuple[int, ...]]           # bitmask -> sorted var tuple
    var_to_bit: Dict[int, int]                        # original var ID -> compact bit index
    bit_to_var: List[int]                             # compact bit index -> original var ID
    cand_single: List[int]                            # top single-variable masks (independent of L_0)
    cand_multi: List[int]                             # top multi-variable lineral masks (independent of L_0)
    parse_time_s: float = 0.0
    key_var_set: Set[int] = field(default_factory=set)

    @property
    def n_active_xors(self) -> int:
        return len(self.unit_xors)

    @property
    def n_nl_clauses(self) -> int:
        return len(self.nl_clauses)


def _vars_to_mask(vs: Tuple[int, ...], var_to_bit: Dict[int, int]) -> int:
    m = 0
    for v in vs:
        b = var_to_bit.get(v)
        if b is None:
            b = len(var_to_bit)
            var_to_bit[v] = b
        m |= 1 << b
    return m


def parse_xnf_snapshot(
    xnf_path: Path,
    max_single: int = 120,
    max_multi: int = 80,
    key_var_set: Optional[Set[int]] = None,
) -> XNFSnapshot:
    """Parse any Unix-LF `.xnf` or `.2xnf` file into a bitpacked XNFSnapshot (skips ALL `c` lines!)."""
    t0 = time.perf_counter()
    n_vars = 0
    n_raw = 0
    var_to_bit: Dict[int, int] = {}
    lin_to_vars: Dict[int, Tuple[int, ...]] = {}
    basis = GF2Basis()
    raw_xors: List[Tuple[int, Tuple[int, ...]]] = []
    nl_clauses: List[List[Tuple[int, int]]] = []

    pos_cnt: Dict[int, int] = collections.Counter()
    neg_cnt: Dict[int, int] = collections.Counter()
    bin_cnt: Dict[int, int] = collections.Counter()
    var_nl_cnt: Dict[int, int] = collections.Counter()
    var_xor_cnt: Dict[int, int] = collections.Counter()

    with open(xnf_path, "r", encoding="ascii", errors="ignore") as f:
        for ln in f:
            s = ln.strip()
            if not s or s[0] == "c":
                continue
            if s[0] == "p":
                toks = s.split()
                if len(toks) >= 3:
                    n_vars = int(toks[2])
                continue
            toks = [t for t in s.split() if t != "0"]
            if not toks:
                continue
            n_raw += 1
            if len(toks) == 1:
                vs, _ = _parse_lineral_token(toks[0])
                if not vs:
                    continue
                m = _vars_to_mask(vs, var_to_bit)
                lin_to_vars[m] = vs
                basis.add(m)
                if len(vs) >= 2:
                    raw_xors.append((m, vs))
                    for v in vs:
                        var_xor_cnt[v] += 1
            else:
                parsed: List[Tuple[int, int]] = []
                is_bin = len(toks) == 2
                for tk in toks:
                    vs, neg = _parse_lineral_token(tk)
                    if not vs:
                        continue
                    m = _vars_to_mask(vs, var_to_bit)
                    lin_to_vars[m] = vs
                    parsed.append((m, neg))
                    if neg:
                        neg_cnt[m] += 1
                    else:
                        pos_cnt[m] += 1
                    if is_bin:
                        bin_cnt[m] += 1
                    for v in vs:
                        var_nl_cnt[v] += 1
                if parsed:
                    nl_clauses.append(parsed)

    bit_to_var = [0] * len(var_to_bit)
    for v, b in var_to_bit.items():
        bit_to_var[b] = v

    # Rank single variables by public nonlinear + XOR incidence (strictly independent of L_0)
    kv = key_var_set or set()
    all_single_vars = sorted(
        var_to_bit.keys(),
        key=lambda v: -(var_nl_cnt[v] * 2 + var_xor_cnt[v] + (5 if v in kv else 0)),
    )
    cand_single: List[int] = []
    for v in all_single_vars:
        m = 1 << var_to_bit[v]
        if not basis.is_determined(m):
            cand_single.append(m)
            if len(cand_single) >= max_single:
                break

    # Rank multi-variable linerals by paired forcing potential: min(c+, c-)*(c+ + c-) + bin_cnt
    all_multi_masks = [m for m in lin_to_vars.keys() if m.bit_count() >= 2]
    all_multi_masks.sort(
        key=lambda m: -(
            min(pos_cnt[m], neg_cnt[m]) * (pos_cnt[m] + neg_cnt[m]) * 4
            + bin_cnt[m] * 2
            + (pos_cnt[m] + neg_cnt[m])
        )
    )
    cand_multi: List[int] = []
    seen_red: Set[int] = set()
    for m in all_multi_masks:
        r = basis.reduce(m)
        if r != 0 and r not in seen_red:
            seen_red.add(r)
            cand_multi.append(m)
            if len(cand_multi) >= max_multi:
                break

    # Implicit 2-variable XOR-bridge lineral synthesis (e.g., for Benchmark B XNF-50):
    # Note: every XOR equation xm belongs to `basis` itself (since xm = c is given),
    # so an XOR equation is ACTIVE iff >= 2 of its constituent variables remain undetermined!
    if len(cand_multi) < max_multi and raw_xors:
        pair_cnt: Dict[Tuple[int, int], int] = collections.Counter()
        for xm, vs in raw_xors:
            if 3 <= len(vs) <= 4:
                undet = [v for v in vs if not basis.is_determined(1 << var_to_bit[v])]
                if 2 <= len(undet) <= 4:
                    su = sorted(undet)
                    for i in range(len(su)):
                        for j in range(i + 1, len(su)):
                            pair_cnt[(su[i], su[j])] += 1
        ranked_pairs = sorted(
            pair_cnt.items(),
            key=lambda kv_pair: -(
                kv_pair[1] * 10
                + var_nl_cnt[kv_pair[0][0]]
                + var_nl_cnt[kv_pair[0][1]]
            ),
        )
        for (u, v), _ in ranked_pairs:
            m = (1 << var_to_bit[u]) | (1 << var_to_bit[v])
            r = basis.reduce(m)
            if r != 0 and r not in seen_red:
                seen_red.add(r)
                lin_to_vars[m] = (u, v)
                cand_multi.append(m)
                if len(cand_multi) >= max_multi:
                    break

    # Keep only non-redundant XORs with len >= 2 for fast residual updates (cap at 6000 for speed)
    return XNFSnapshot(
        n_vars=n_vars,
        n_clauses_raw=n_raw,
        initial_basis=basis,
        unit_xors=raw_xors[:6000],
        nl_clauses=nl_clauses,
        lin_to_vars=lin_to_vars,
        var_to_bit=var_to_bit,
        bit_to_var=bit_to_var,
        cand_single=cand_single,
        cand_multi=cand_multi,
        parse_time_s=time.perf_counter() - t0,
        key_var_set=kv,
    )


def _compute_residual_features(
    snap: XNFSnapshot,
    cands: List[int],
    basis: GF2Basis,
    active_clauses: List[List[Tuple[int, int]]],
    active_xors: List[Tuple[int, Tuple[int, ...]]],
    det_cache: Dict[int, bool],
) -> Tuple[np.ndarray, Dict[int, float]]:
    """Compute (M, 14) dynamic residual features strictly on (L_t, Q_t)."""
    m_cands = len(cands)
    if m_cands == 0:
        return np.zeros((0, len(CASCADE_FEATURE_NAMES)), dtype=np.float32), {}

    cand_set = set(cands)
    pos_c: Dict[int, int] = collections.Counter()
    neg_c: Dict[int, int] = collections.Counter()
    bin_c: Dict[int, int] = collections.Counter()
    sat_sum: Dict[int, float] = collections.defaultdict(float)
    sat_cnt: Dict[int, int] = collections.Counter()
    collapse_c: Dict[int, int] = collections.Counter()
    neighbors: Dict[int, List[int]] = collections.defaultdict(list)

    # Scan residual nonlinear clauses
    for cl in active_clauses:
        cl_len = len(cl)
        if cl_len == 0:
            continue
        det_here = 0
        rem_lits: List[int] = []
        for lm, neg in cl:
            d = det_cache.get(lm)
            if d is None:
                d = basis.is_determined(lm)
                det_cache[lm] = d
            if d:
                det_here += 1
            else:
                rem_lits.append(lm)
                if neg:
                    neg_c[lm] += 1
                else:
                    pos_c[lm] += 1
        rem_len = len(rem_lits)
        if rem_len == 0:
            continue
        sat_frac = det_here / cl_len
        is_bin = rem_len == 2
        for lm in rem_lits:
            if lm in cand_set:
                if is_bin:
                    bin_c[lm] += 1
                    collapse_c[lm] += 2  # fixing lm collapses binary clause to unit lineral!
                elif rem_len == 1:
                    collapse_c[lm] += 3
                else:
                    collapse_c[lm] += 1
                sat_sum[lm] += sat_frac
                sat_cnt[lm] += 1
                if rem_len <= 4:
                    for nb in rem_lits:
                        if nb != lm:
                            neighbors[lm].append(nb)

    # Build variable-to-candidate lookup for fast XOR incidence (supports single + multi-var linerals)
    lin_deg: Dict[int, int] = collections.Counter()
    lin_len_sum: Dict[int, float] = collections.defaultdict(float)
    lin_len_min: Dict[int, float] = {}
    gf2_piv: Dict[int, float] = collections.defaultdict(float)
    equiv_c: Dict[int, int] = collections.Counter()

    # Map each var_id -> list of candidate masks containing it
    var_to_cands: Dict[int, List[int]] = collections.defaultdict(list)
    for cm in cands:
        for v in snap.lin_to_vars.get(cm, ()):
            var_to_cands[v].append(cm)

    for xm, vs in active_xors:
        # Count undetermined constituent variables (an XOR xm=c is active iff >= 2 vars remain free!)
        free_vs = []
        for v in vs:
            vb = snap.var_to_bit.get(v)
            if vb is None:
                continue
            vm = 1 << vb
            d = det_cache.get(vm)
            if d is None:
                d = basis.is_determined(vm)
                det_cache[vm] = d
            if not d:
                free_vs.append(v)
        k = len(free_vs)
        if k < 2:
            continue
        inv_k = 1.0 / k
        hit_cands: Set[int] = set()
        for v in free_vs:
            lst = var_to_cands.get(v)
            if lst:
                hit_cands.update(lst)
        for cm in hit_cands:
            lin_deg[cm] += 1
            lin_len_sum[cm] += k
            prev_min = lin_len_min.get(cm, 999.0)
            if k < prev_min:
                lin_len_min[cm] = k
            gf2_piv[cm] += inv_k
            if k <= 3:
                equiv_c[cm] += 1

    # Assemble raw (M, 14) matrix
    mat = np.zeros((m_cands, len(CASCADE_FEATURE_NAMES)), dtype=np.float32)
    pol_hints: Dict[int, float] = {}
    kv = snap.key_var_set
    for i, cm in enumerate(cands):
        pc = pos_c[cm]
        nc = neg_c[cm]
        nld = pc + nc
        pf = min(pc, nc)
        ld = lin_deg[cm]
        vs = snap.lin_to_vars.get(cm, ())
        hw = len(vs)
        nb_list = neighbors.get(cm)
        if nb_list:
            two_hop = float(np.mean([pos_c[nb] + neg_c[nb] for nb in nb_list[:12]]))
        else:
            two_hop = 0.0

        mat[i, 0] = float(ld)
        mat[i, 1] = float(lin_len_sum[cm] / ld) if ld > 0 else 0.0
        mat[i, 2] = float(lin_len_min.get(cm, 0.0)) if ld > 0 else 0.0
        mat[i, 3] = float(nld)
        mat[i, 4] = float(bin_c[cm])
        mat[i, 5] = float(pf)
        mat[i, 6] = abs(pc - nc) / (nld + 1.0)
        mat[i, 7] = float(gf2_piv[cm])
        mat[i, 8] = math.log1p(hw)
        mat[i, 9] = float(collapse_c[cm])
        mat[i, 10] = float(equiv_c[cm])
        mat[i, 11] = float(sat_sum[cm] / sat_cnt[cm]) if sat_cnt[cm] > 0 else 0.0
        mat[i, 12] = two_hop
        mat[i, 13] = 1.0 if (hw == 1 and vs[0] in kv) else 0.0
        pol_hints[cm] = 1.0 if pc >= nc else -1.0

    # Robust per-instance column normalization to [0, 1]
    for j in range(mat.shape[1]):
        if j in (6, 11, 13):
            continue
        mx = float(np.max(np.abs(mat[:, j])))
        if mx > 1e-9:
            mat[:, j] /= mx
    return np.nan_to_num(mat, nan=0.0, posinf=1.0, neginf=-1.0), pol_hints


def simulate_cascade_gp(
    snap: XNFSnapshot,
    score_tree,
    pol_tree,
    gp_len: int = 8,
    pool_mode: str = "lineral",   # "single" | "lineral" | "static_single"
    allowed_max_pool: int = 96,
) -> Tuple[List[str], Dict]:
    """Generate a guessing path using Value-Independent F2-Linearization Cascade.

    Returns (gp_lineral_strings, stats_dict).
    """
    t0 = time.perf_counter()
    if gp_len <= 0:
        return [], {"exact_yield": 0.0, "n_multi": 0, "n_redundant_skipped": 0, "n_redundant_emitted": 0, "redundancy_rate": 0.0, "rank_gain": 0, "sim_time_s": 0.0}

    if pool_mode in ("single", "static_single"):
        cands = list(snap.cand_single[:allowed_max_pool])
    else:
        # Interleave top single variables and top multi-variable paired linerals!
        n_m = min(len(snap.cand_multi), allowed_max_pool // 2)
        n_s = min(len(snap.cand_single), allowed_max_pool - n_m)
        cands = list(snap.cand_single[:n_s]) + list(snap.cand_multi[:n_m])

    if not cands:
        return [], {"exact_yield": 0.0, "n_multi": 0, "n_redundant_skipped": 0, "n_redundant_emitted": 0, "redundancy_rate": 0.0, "rank_gain": 0, "sim_time_s": 0.0}

    basis = snap.initial_basis.copy()
    det_cache: Dict[int, bool] = {}

    # Pre-filter clauses and XORs once to those actually touching the candidate pool (10x speedup!)
    cand_vars_set: Set[int] = set()
    for cm in cands:
        cand_vars_set.update(snap.lin_to_vars.get(cm, ()))
    cand_mask_set = set(cands)
    rel_clauses = [cl for cl in snap.nl_clauses if any(lm in cand_mask_set for lm, _ in cl)]
    rel_xors = [(xm, vs) for xm, vs in snap.unit_xors if any(v in cand_vars_set for v in vs)]

    if pool_mode == "static_single":
        # Static one-shot baseline (NO residual state update & NO F2 independence pruning!)
        X, _ = _compute_residual_features(snap, cands, basis, rel_clauses, rel_xors, det_cache)
        scores = score_tree.evaluate(X)
        pols = pol_tree.evaluate(X)
        order = np.argsort(-scores, kind="mergesort")[: min(gp_len, len(cands))]
        gp_strs = []
        n_red = 0
        for idx in order:
            cm = cands[int(idx)]
            if basis.is_determined(cm):
                n_red += 1
            else:
                basis.add(cm)
            is_neg = float(pols[int(idx)]) < 0.0
            gp_strs.append(format_lineral(snap.lin_to_vars[cm], is_neg))
        return gp_strs, {
            "exact_yield": 0.0,
            "n_multi": 0,
            "n_redundant_skipped": 0,
            "n_redundant_emitted": n_red,
            "redundancy_rate": n_red / max(1, len(gp_strs)),
            "rank_gain": basis.rank() - snap.initial_basis.rank(),
            "sim_time_s": time.perf_counter() - t0,
        }

    # Stateful F2-Linearization-Cascade loop (Theorem 1: strictly full-rank!)
    chosen: List[str] = []
    n_multi = 0
    n_red_skipped = 0
    total_pair_force = 0.0
    total_collapse = 0.0
    total_equiv = 0.0
    remaining = list(cands)

    # Pre-filter active clauses referencing any candidate var (speeds up residual recompute massively)
    for step in range(gp_len):
        # Drop any candidate that became F2-linearly-dependent on prior guesses + L_0!
        fresh: List[int] = []
        for cm in remaining:
            if basis.is_determined(cm):
                n_red_skipped += 1
            else:
                fresh.append(cm)
        remaining = fresh
        if not remaining:
            break

        X, _ = _compute_residual_features(snap, remaining, basis, rel_clauses, rel_xors, det_cache)
        scores = score_tree.evaluate(X)
        pols = pol_tree.evaluate(X)
        best_idx = int(np.argmax(scores))
        cm = remaining.pop(best_idx)

        # Record value-independent exact yield metrics before basis update
        total_pair_force += float(X[best_idx, 5])
        total_collapse += float(X[best_idx, 9])
        total_equiv += float(X[best_idx, 10])

        added, _ = basis.add(cm)
        if not added:
            n_red_skipped += 1
            continue
        det_cache.clear()  # invalidate determination memo after basis rank increases by 1!
        vs = snap.lin_to_vars[cm]
        if len(vs) >= 2:
            n_multi += 1
        is_neg = float(pols[best_idx]) < 0.0
        chosen.append(format_lineral(vs, is_neg))

    return chosen, {
        "exact_yield": round(total_pair_force * 2.0 + total_collapse + total_equiv * 0.5, 4),
        "total_pair_force": round(total_pair_force, 4),
        "total_collapse": round(total_collapse, 4),
        "total_equiv": round(total_equiv, 4),
        "n_multi": n_multi,
        "n_redundant_skipped": n_red_skipped,
        "n_redundant_emitted": 0,  # Guaranteed 0 by Theorem 1!
        "redundancy_rate": 0.0,
        "rank_gain": basis.rank() - snap.initial_basis.rank(),
        "sim_time_s": time.perf_counter() - t0,
    }


def measure_static_redundancy(snap: XNFSnapshot, gp_strs: Sequence[str]) -> Dict:
    """Audit exact F2 linear redundancy of ANY external guessing path relative to L_0."""
    basis = snap.initial_basis.copy()
    n_red = 0
    for s in gp_strs:
        vs, _ = _parse_lineral_token(s)
        if not vs:
            n_red += 1
            continue
        m = 0
        unknown = False
        for v in vs:
            b = snap.var_to_bit.get(v)
            if b is None:
                unknown = True
                break
            m |= 1 << b
        if unknown:
            continue
        added, _ = basis.add(m)
        if not added:
            n_red += 1
    n = len(gp_strs)
    return {
        "n_guesses": n,
        "n_redundant": n_red,
        "redundancy_rate": round(n_red / max(1, n), 4),
        "rank_gain": basis.rank() - snap.initial_basis.rank(),
    }


def static_features_from_snapshot(snap: XNFSnapshot, max_pool: int = 120) -> Tuple[np.ndarray, List[int]]:
    """Return static single-var feature matrix (M, 14) and original var IDs for compatibility baselines."""
    cands = list(snap.cand_single[:max_pool])
    X, _ = _compute_residual_features(snap, cands, snap.initial_basis, snap.nl_clauses, snap.unit_xors, {})
    return X, [snap.bit_to_var[m.bit_length() - 1] for m in cands]
