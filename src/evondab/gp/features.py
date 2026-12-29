"""Public algebraic, XNF, CNF, GF(2)-incidence, and UP-lookahead feature extractor.

STRICT SECURITY INVARIANT:
  No secret key value, reference witness, or oracle answer ever enters this module.
  All 14 features derive exclusively from the public formula (clauses / XORs / optional
  structural role tag `is_key_var`, which is explicitly ablated in E4).
"""

from __future__ import annotations

import time
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

FEATURE_NAMES: Tuple[str, ...] = (
    "lin_deg",          # 0: # XOR/linear constraints containing v
    "lin_len_mean",     # 1: mean length of XOR constraints containing v
    "lin_len_min",      # 2: min length of XOR constraints containing v
    "nl_deg",           # 3: # nonlinear clauses containing v
    "bin_deg",          # 4: # binary (width-2) clauses containing v
    "clause_deg",       # 5: total clause occurrences in CNF
    "pol_balance",      # 6: |pos - neg| / (pos + neg + 1)
    "gf2_pivot_score",  # 7: heuristic inverse-length weighted linear centrality
    "up_pos",           # 8: log1p(|UP(+v)|) via CaDiCaL propagate
    "up_neg",           # 9: log1p(|UP(-v)|) via CaDiCaL propagate
    "up_prod",          # 10: log1p(|UP(+v)| * |UP(-v)|)
    "up_min",           # 11: min(up_pos, up_neg)
    "neighbor_nl_deg",  # 12: mean nonlinear degree of variables co-occurring with v
    "is_key_var",       # 13: structural role tag (1.0 if variable is a key-mask bit, else 0.0; ablated in E4!)
)

NO_ROLE_INDICES: Tuple[int, ...] = tuple(range(13))
ALL_INDICES: Tuple[int, ...] = tuple(range(14))


def _normalize_cols(mat: np.ndarray) -> np.ndarray:
    """Robustly normalize columns to roughly [0, 1] without leaking across instances."""
    out = mat.copy()
    for j in range(out.shape[1]):
        if j in (6, 13):
            continue  # already in [0, 1]
        col = out[:, j]
        mx = float(np.max(np.abs(col)))
        if mx > 1e-9:
            out[:, j] = col / mx
    return np.nan_to_num(out, nan=0.0, posinf=1.0, neginf=-1.0)


def extract_features_from_clauses_and_xors(
    n_vars: int,
    hybrid_clauses: Sequence[Sequence[int]],
    xor_constraints: Sequence[Tuple[Sequence[int], int]],
    candidate_vars: Sequence[int],
    cnf_clauses: Optional[Sequence[Sequence[int]]] = None,
    key_var_set: Optional[set] = None,
    use_up_probe: bool = True,
    max_up_vars: int = 128,
) -> Tuple[np.ndarray, List[int], Dict[int, float], float]:
    """Extract (M, 14) normalized public feature matrix for candidate_vars.

    Returns (features_matrix, ordered_candidate_vars, forced_polarities, elapsed_s).
    Note: `forced_polarities[v]` = +1/-1 if one sign caused immediate UP conflict, else sign from UP strength.
    """
    t0 = time.perf_counter()
    cands = list(candidate_vars)
    m = len(cands)
    if m == 0:
        return np.zeros((0, len(FEATURE_NAMES)), dtype=np.float32), [], {}, 0.0

    lin_deg = np.zeros(n_vars + 1, dtype=np.float32)
    lin_len_sum = np.zeros(n_vars + 1, dtype=np.float32)
    lin_len_min = np.full(n_vars + 1, 999.0, dtype=np.float32)
    gf2_piv = np.zeros(n_vars + 1, dtype=np.float32)
    for vs, _ in xor_constraints:
        k = len(vs)
        if k == 0:
            continue
        inv_k = 1.0 / k
        for v in vs:
            if 1 <= v <= n_vars:
                lin_deg[v] += 1.0
                lin_len_sum[v] += k
                if k < lin_len_min[v]:
                    lin_len_min[v] = k
                gf2_piv[v] += inv_k
    lin_len_mean = np.where(lin_deg > 0, lin_len_sum / np.maximum(1.0, lin_deg), 0.0)
    lin_len_min = np.where(lin_deg > 0, lin_len_min, 0.0)

    nl_deg = np.zeros(n_vars + 1, dtype=np.float32)
    bin_deg = np.zeros(n_vars + 1, dtype=np.float32)
    pos_cnt = np.zeros(n_vars + 1, dtype=np.float32)
    neg_cnt = np.zeros(n_vars + 1, dtype=np.float32)
    cl_deg = np.zeros(n_vars + 1, dtype=np.float32)
    adj_nl_sum = np.zeros(n_vars + 1, dtype=np.float32)
    adj_cnt = np.zeros(n_vars + 1, dtype=np.float32)

    for cl in hybrid_clauses:
        cl_len = len(cl)
        for lit in cl:
            v = abs(lit)
            if 1 <= v <= n_vars:
                nl_deg[v] += 1.0
                if cl_len == 2:
                    bin_deg[v] += 1.0
                if lit > 0:
                    pos_cnt[v] += 1.0
                else:
                    neg_cnt[v] += 1.0

    src_cl = cnf_clauses if cnf_clauses is not None else hybrid_clauses
    for cl in src_cl:
        for lit in cl:
            v = abs(lit)
            if 1 <= v <= n_vars:
                cl_deg[v] += 1.0
                if cnf_clauses is not None:
                    if len(cl) == 2:
                        bin_deg[v] += 0.5
                    if lit > 0:
                        pos_cnt[v] += 0.25
                    else:
                        neg_cnt[v] += 0.25

    # One-hop nonlinear neighbor centrality over hybrid clauses (fast)
    for cl in hybrid_clauses:
        if 2 <= len(cl) <= 6:
            vs = [abs(l) for l in cl if 1 <= abs(l) <= n_vars]
            for v in vs:
                for u in vs:
                    if u != v:
                        adj_nl_sum[v] += nl_deg[u]
                        adj_cnt[v] += 1.0
    neighbor_nl = np.where(adj_cnt > 0, adj_nl_sum / np.maximum(1.0, adj_cnt), 0.0)

    up_pos = np.zeros(m, dtype=np.float32)
    up_neg = np.zeros(m, dtype=np.float32)
    up_prod = np.zeros(m, dtype=np.float32)
    up_min = np.zeros(m, dtype=np.float32)
    polarities: Dict[int, float] = {}

    if use_up_probe and cnf_clauses is not None and len(cnf_clauses) <= 60_000:
        from pysat.solvers import Solver
        try:
            with Solver(name="cadical300", bootstrap_with=cnf_clauses) as s:
                ok_base, base_props = s.propagate(assumptions=[])
                base_n = len(base_props) if ok_base else 0
                probe_list = cands[:max_up_vars]
                for i, v in enumerate(probe_list):
                    ok_p, pp = s.propagate(assumptions=[v])
                    ok_n, pn = s.propagate(assumptions=[-v])
                    cp = max(0, (len(pp) - base_n)) if ok_p else 256
                    cn = max(0, (len(pn) - base_n)) if ok_n else 256
                    up_pos[i] = float(np.log1p(cp))
                    up_neg[i] = float(np.log1p(cn))
                    up_prod[i] = float(np.log1p(cp * cn))
                    up_min[i] = float(min(up_pos[i], up_neg[i]))
                    if ok_p and not ok_n:
                        polarities[v] = 1.0
                    elif ok_n and not ok_p:
                        polarities[v] = -1.0
                    else:
                        polarities[v] = 1.0 if cp >= cn else -1.0
        except Exception:
            for v in cands:
                polarities[v] = 1.0 if pos_cnt[v] >= neg_cnt[v] else -1.0
    else:
        for v in cands:
            polarities[v] = 1.0 if pos_cnt[v] >= neg_cnt[v] else -1.0

    mat = np.zeros((m, len(FEATURE_NAMES)), dtype=np.float32)
    kv = key_var_set or set()
    for i, v in enumerate(cands):
        mat[i, 0] = lin_deg[v]
        mat[i, 1] = lin_len_mean[v]
        mat[i, 2] = lin_len_min[v]
        mat[i, 3] = nl_deg[v]
        mat[i, 4] = bin_deg[v]
        mat[i, 5] = cl_deg[v]
        mat[i, 6] = abs(pos_cnt[v] - neg_cnt[v]) / (pos_cnt[v] + neg_cnt[v] + 1.0)
        mat[i, 7] = gf2_piv[v]
        mat[i, 8] = up_pos[i]
        mat[i, 9] = up_neg[i]
        mat[i, 10] = up_prod[i]
        mat[i, 11] = up_min[i]
        mat[i, 12] = neighbor_nl[v]
        mat[i, 13] = 1.0 if v in kv else 0.0

    return _normalize_cols(mat), cands, polarities, time.perf_counter() - t0


def parse_xnf_file_features(
    xnf_path,
    max_candidates: int = 256,
    max_up_vars: int = 96,
) -> Tuple[np.ndarray, List[int], Dict[int, float], float, Dict]:
    """Extract public algebraic/XNF features directly from ANY `.xnf` file (e.g., published Benchmark A)."""
    t0 = time.perf_counter()
    n_vars = 0
    hybrid_clauses: List[List[int]] = []
    xor_constraints: List[Tuple[List[int], int]] = []
    active_count: Dict[int, int] = {}

    for ln in xnf_path.read_text(encoding="ascii", errors="ignore").splitlines():
        s = ln.strip()
        if not s or s.startswith("c"):
            continue
        if s.startswith("p"):
            toks = s.split()
            if len(toks) >= 3:
                n_vars = int(toks[2])
            continue
        toks = [t for t in s.split() if t != "0"]
        if not toks:
            continue
        if len(toks) == 1 and "+" in toks[0]:
            # Single lineral (XOR parity equation)
            parts = [int(p) for p in toks[0].split("+") if p]
            vs = [abs(p) for p in parts]
            rhs = 1 if (sum(1 for p in parts if p < 0) % 2 == 0) else 0
            xor_constraints.append((vs, rhs))
            for v in vs:
                active_count[v] = active_count.get(v, 0) + 1
        else:
            cl: List[int] = []
            for tk in toks:
                if "+" in tk:
                    for p in tk.split("+"):
                        if p:
                            lit = int(p)
                            cl.append(lit)
                            active_count[abs(lit)] = active_count.get(abs(lit), 0) + 1
                else:
                    lit = int(tk)
                    cl.append(lit)
                    active_count[abs(lit)] = active_count.get(abs(lit), 0) + 1
            if cl:
                hybrid_clauses.append(cl)

    if n_vars == 0 and active_count:
        n_vars = max(active_count.keys())

    # Rank candidate variables by total public incidence (no secret info!)
    ordered = sorted(active_count.keys(), key=lambda v: -active_count[v])[:max_candidates]
    mat, cands, pols, _ = extract_features_from_clauses_and_xors(
        n_vars=n_vars,
        hybrid_clauses=hybrid_clauses,
        xor_constraints=xor_constraints,
        candidate_vars=ordered,
        cnf_clauses=None,
        key_var_set=None,
        use_up_probe=False,
        max_up_vars=max_up_vars,
    )
    meta = {
        "n_vars": n_vars,
        "n_xnf_clauses": len(hybrid_clauses),
        "n_xors": len(xor_constraints),
        "n_active_vars": len(active_count),
    }
    return mat, cands, pols, time.perf_counter() - t0, meta
