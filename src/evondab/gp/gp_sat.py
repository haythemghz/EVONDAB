"""Pheno-CEGIS-NSGA-II Genetic Programming engine for LinCascade-GP / ReLin-GP / EvoCNF-GP.

Key methodological & algorithmic innovations:
  1. **Value-Independent F2-Linearization-Cascade Policy Synthesis (`LinCascade-GP`)**:
     Evolves stateful symbolic scoring/polarity trees applied step-by-step on the
     bitpacked GF(2) residual state (L_t, Q_t), natively choosing BOTH single
     variables and multi-variable XOR linerals for Xorricane v0.4.2.11 (`-gp`)
     with 0% linearly-redundant guesses (Theorem 1).
  2. **Phenotypic Behavioral Deduplication**:
     Caches solver evaluations by `(solver_flags, exact_guessing_paths_on_batch)` so
     syntactically distinct ASTs producing identical behavior never waste solver time.
  3. **Algebraic Cascade Pre-Screening**:
     Pre-ranks candidate mutations in <2 ms using exact value-independent linearization
     yield before dispatching the most promising novel phenotype to the real CDXCL solver.
  4. **Native Support for Three Backends**:
     - `xnf`       : Xorricane v0.4.2.11 (`-gp` with single vars or F2 linerals + CDXCL flags)
     - `2xornado`  : 2-Xornado (`-gp` with single vars + IGS flags)
     - `cnf`       : CaDiCaL 3.0.0 pilot-filtered Cube-and-Conquer

STRICT ANTI-LEAKAGE INVARIANT:
  Features derive strictly from the public formula. Secret keys never enter features or fitness.
  Evolution touches ONLY `train`; `validation` selects the final knee-point policy;
  `test_locked` is NEVER read during evolution.
"""

from __future__ import annotations

import copy
import json
import random
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

from evondab.gp.cascade_sim import CASCADE_FEATURE_NAMES, XNFSnapshot, simulate_cascade_gp
from evondab.gp.features import ALL_INDICES, FEATURE_NAMES
from evondab.gp.grammar import GPNode, mutate_tree, random_tree, subtree_crossover

# Control-parameter discrete domains for native Xorricane CDXCL policies
XNF_DH_OPTS = ("vsids", "lwl", "swl")
XNF_PP_OPTS = ("fls_scc", "scc", "no")
XNF_IP_OPTS = ("no", "nbu", "full")
XNF_PO_OPTS = ("save", "save_inv")
XNF_RH_OPTS = ("lbd", "luby", "fixed")
XNF_GP_LENS = (0, 4, 8, 12, 16)

# Control-parameter discrete domains for native 2-Xornado policies
XORN_DH_OPTS = ("mp", "mr", "mbn", "fv")
XORN_PP_OPTS = ("fls_scc", "scc", "fls_scc_ee")
XORN_FLS_OPTS = ("no", "trivial", "full")
XORN_GP_LENS = (4, 8, 12, 16)


@dataclass
class PolicyGenome:
    mode: str  # "xnf", "2xornado", or "cnf"
    score_tree: GPNode
    pol_tree: GPNode
    # Guessing-path synthesis strategy: "static_single" | "relin_single" | "lincascade"
    pool_mode: str = "lincascade"
    gp_len: int = 8
    # Xorricane CDXCL control parameters
    dh: str = "vsids"
    pp: str = "fls_scc"
    ip: str = "no"
    po: str = "save"
    rh: str = "lbd"
    use_lgj: bool = True
    # 2-Xornado control parameters
    xorn_dh: str = "mp"
    xorn_pp: str = "fls_scc"
    xorn_fls: str = "no"
    xorn_score: bool = False
    # CNF Cube-and-Conquer control parameter
    pilot_budget: int = 8000

    def feature_names(self) -> Tuple[str, ...]:
        return CASCADE_FEATURE_NAMES if self.mode in ("xnf", "2xornado") else FEATURE_NAMES

    def complexity(self) -> int:
        return self.score_tree.size() + self.pol_tree.size()

    def to_xnf_args(self) -> List[str]:
        args = ["-dh", self.dh, "-pp", self.pp, "-ip", self.ip, "-po", self.po, "-rh", self.rh]
        if not self.use_lgj:
            args.append("-no-lgj")
        return args

    def to_2xornado_args(self) -> List[str]:
        args = ["-dh", self.xorn_dh, "-pp", self.xorn_pp, "-fls", self.xorn_fls]
        if self.xorn_score:
            args.append("-sc")
        return args

    def flags_key(self) -> Tuple:
        if self.mode == "xnf":
            return (self.mode, self.pool_mode, self.gp_len, self.dh, self.pp, self.ip, self.po, self.rh, self.use_lgj)
        if self.mode == "2xornado":
            return (self.mode, self.pool_mode, self.gp_len, self.xorn_dh, self.xorn_pp, self.xorn_fls, self.xorn_score)
        return (self.mode, self.pool_mode, self.gp_len, self.pilot_budget)

    def select_guessing_path(self, X: np.ndarray, cand_vars: Sequence[int]) -> List[int]:
        """Legacy static one-shot single-variable guessing path selector."""
        if len(cand_vars) == 0 or self.gp_len <= 0:
            return []
        scores = self.score_tree.evaluate(X)
        pols = self.pol_tree.evaluate(X)
        order = np.argsort(-scores, kind="mergesort")[: min(self.gp_len, len(cand_vars))]
        lits = []
        for idx in order:
            v = int(cand_vars[int(idx)])
            sign = 1 if float(pols[int(idx)]) >= 0.0 else -1
            lits.append(sign * v)
        return lits

    def select_cascade_path(self, snap: XNFSnapshot, allowed_max_pool: int = 96) -> Tuple[List[str], Dict]:
        """Synthesize F2-cascade guessing path (single vars or multi-var linerals) on XNFSnapshot."""
        eff_mode = self.pool_mode
        if self.mode == "2xornado" and eff_mode == "lincascade":
            eff_mode = "single"  # 2-Xornado -gp expects single variable IDs
        elif eff_mode == "lincascade":
            eff_mode = "lineral"
        elif eff_mode == "relin_single":
            eff_mode = "single"
        return simulate_cascade_gp(snap, self.score_tree, self.pol_tree, gp_len=self.gp_len, pool_mode=eff_mode, allowed_max_pool=allowed_max_pool)

    def expr_str(self) -> str:
        return self.score_tree.to_expr(self.feature_names())

    def pol_expr_str(self) -> str:
        return self.pol_tree.to_expr(self.feature_names())

    def to_dict(self) -> Dict:
        fn = self.feature_names()
        return {
            "mode": self.mode,
            "pool_mode": self.pool_mode,
            "score_expr": self.score_tree.to_expr(fn),
            "pol_expr": self.pol_tree.to_expr(fn),
            "complexity": self.complexity(),
            "score_tree": self.score_tree.to_dict(),
            "pol_tree": self.pol_tree.to_dict(),
            "gp_len": self.gp_len,
            "dh": self.dh,
            "pp": self.pp,
            "ip": self.ip,
            "po": self.po,
            "rh": self.rh,
            "use_lgj": self.use_lgj,
            "xorn_dh": self.xorn_dh,
            "xorn_pp": self.xorn_pp,
            "xorn_fls": self.xorn_fls,
            "xorn_score": self.xorn_score,
            "pilot_budget": self.pilot_budget,
        }

    @staticmethod
    def from_dict(d: Dict) -> "PolicyGenome":
        return PolicyGenome(
            mode=d["mode"],
            score_tree=GPNode.from_dict(d["score_tree"]),
            pol_tree=GPNode.from_dict(d["pol_tree"]),
            pool_mode=d.get("pool_mode", "lincascade"),
            gp_len=int(d.get("gp_len", 8)),
            dh=d.get("dh", "vsids"),
            pp=d.get("pp", "fls_scc"),
            ip=d.get("ip", "no"),
            po=d.get("po", "save"),
            rh=d.get("rh", "lbd"),
            use_lgj=bool(d.get("use_lgj", True)),
            xorn_dh=d.get("xorn_dh", "mp"),
            xorn_pp=d.get("xorn_pp", "fls_scc"),
            xorn_fls=d.get("xorn_fls", "no"),
            xorn_score=bool(d.get("xorn_score", False)),
            pilot_budget=int(d.get("pilot_budget", 8000)),
        )


def random_genome(
    rng: random.Random,
    mode: str,
    allowed_feats: Sequence[int] = ALL_INDICES,
    max_depth: int = 4,
    pool_mode: str = "lincascade",
    gp_len_opts: Optional[Sequence[int]] = None,
) -> PolicyGenome:
    grow = rng.random() < 0.65
    d = rng.randint(1, max_depth)
    st = random_tree(rng, d, allowed_feats, grow=grow).simplify()
    pt = random_tree(rng, min(3, d), allowed_feats, grow=grow).simplify()
    if mode == "xnf":
        lens = gp_len_opts if gp_len_opts else XNF_GP_LENS
        return PolicyGenome(
            mode="xnf",
            score_tree=st,
            pol_tree=pt,
            pool_mode=pool_mode,
            gp_len=rng.choice(list(lens)),
            dh=rng.choice(XNF_DH_OPTS),
            pp=rng.choice(XNF_PP_OPTS),
            ip=rng.choice(XNF_IP_OPTS),
            po=rng.choice(XNF_PO_OPTS),
            rh=rng.choice(XNF_RH_OPTS),
            use_lgj=rng.random() < 0.85,
        )
    if mode == "2xornado":
        lens = gp_len_opts if gp_len_opts else XORN_GP_LENS
        return PolicyGenome(
            mode="2xornado",
            score_tree=st,
            pol_tree=pt,
            pool_mode="relin_single",
            gp_len=rng.choice(list(lens)),
            xorn_dh=rng.choice(XORN_DH_OPTS),
            xorn_pp=rng.choice(XORN_PP_OPTS),
            xorn_fls=rng.choice(XORN_FLS_OPTS),
            xorn_score=rng.random() < 0.5,
        )
    return PolicyGenome(
        mode="cnf",
        score_tree=st,
        pol_tree=pt,
        pool_mode="static_single",
        gp_len=rng.choice([0, 1, 2, 3, 4]),
        pilot_budget=rng.choice([2000, 5000, 10000, 20000]),
    )


def crossover_genome(rng: random.Random, g1: PolicyGenome, g2: PolicyGenome, max_depth: int = 5, max_nodes: int = 20) -> PolicyGenome:
    st = subtree_crossover(rng, g1.score_tree, g2.score_tree, max_depth, max_nodes)
    pt = subtree_crossover(rng, g1.pol_tree, g2.pol_tree, min(4, max_depth), max(10, max_nodes // 2))
    return PolicyGenome(
        mode=g1.mode,
        score_tree=st,
        pol_tree=pt,
        pool_mode=g1.pool_mode,
        gp_len=rng.choice([g1.gp_len, g2.gp_len]),
        dh=rng.choice([g1.dh, g2.dh]),
        pp=rng.choice([g1.pp, g2.pp]),
        ip=rng.choice([g1.ip, g2.ip]),
        po=rng.choice([g1.po, g2.po]),
        rh=rng.choice([g1.rh, g2.rh]),
        use_lgj=rng.choice([g1.use_lgj, g2.use_lgj]),
        xorn_dh=rng.choice([g1.xorn_dh, g2.xorn_dh]),
        xorn_pp=rng.choice([g1.xorn_pp, g2.xorn_pp]),
        xorn_fls=rng.choice([g1.xorn_fls, g2.xorn_fls]),
        xorn_score=rng.choice([g1.xorn_score, g2.xorn_score]),
        pilot_budget=rng.choice([g1.pilot_budget, g2.pilot_budget]),
    )


def mutate_genome(
    rng: random.Random,
    g: PolicyGenome,
    allowed_feats: Sequence[int] = ALL_INDICES,
    max_depth: int = 5,
    max_nodes: int = 20,
    gp_len_opts: Optional[Sequence[int]] = None,
) -> PolicyGenome:
    ng = copy.deepcopy(g)
    if rng.random() < 0.72:
        ng.score_tree = mutate_tree(rng, ng.score_tree, allowed_feats, max_depth, max_nodes)
    if rng.random() < 0.45:
        ng.pol_tree = mutate_tree(rng, ng.pol_tree, allowed_feats, min(4, max_depth), max(10, max_nodes // 2))
    if rng.random() < 0.55:
        if ng.mode == "xnf":
            lens = gp_len_opts if gp_len_opts else XNF_GP_LENS
            which = rng.choice(["gp_len", "dh", "pp", "ip", "po", "rh", "lgj"])
            if which == "gp_len": ng.gp_len = rng.choice(list(lens))
            elif which == "dh": ng.dh = rng.choice(XNF_DH_OPTS)
            elif which == "pp": ng.pp = rng.choice(XNF_PP_OPTS)
            elif which == "ip": ng.ip = rng.choice(XNF_IP_OPTS)
            elif which == "po": ng.po = rng.choice(XNF_PO_OPTS)
            elif which == "rh": ng.rh = rng.choice(XNF_RH_OPTS)
            elif which == "lgj": ng.use_lgj = not ng.use_lgj
        elif ng.mode == "2xornado":
            lens = gp_len_opts if gp_len_opts else XORN_GP_LENS
            which = rng.choice(["gp_len", "dh", "pp", "fls", "sc"])
            if which == "gp_len": ng.gp_len = rng.choice(list(lens))
            elif which == "dh": ng.xorn_dh = rng.choice(XORN_DH_OPTS)
            elif which == "pp": ng.xorn_pp = rng.choice(XORN_PP_OPTS)
            elif which == "fls": ng.xorn_fls = rng.choice(XORN_FLS_OPTS)
            elif which == "sc": ng.xorn_score = not ng.xorn_score
        else:
            if rng.random() < 0.5:
                ng.gp_len = rng.choice([0, 1, 2, 3, 4])
            else:
                ng.pilot_budget = rng.choice([2000, 5000, 10000, 20000])
    return ng


# Built-in fixed hand-crafted heuristic baselines (encoded in the exact same PolicyGenome interface!)
def fixed_degree_genome(mode: str, gp_len: int = 8, pool_mode: str = "static_single") -> PolicyGenome:
    idx = 3 if mode in ("xnf", "2xornado") else FEATURE_NAMES.index("clause_deg")  # nl_deg / clause_deg
    return PolicyGenome(mode=mode, score_tree=GPNode("feat", feat_idx=idx), pol_tree=GPNode("const", value=1.0), pool_mode=pool_mode, gp_len=gp_len)


def fixed_pair_force_genome(mode: str, gp_len: int = 8, pool_mode: str = "lincascade") -> PolicyGenome:
    return PolicyGenome(
        mode=mode,
        score_tree=GPNode("ADD", children=(GPNode("feat", feat_idx=5), GPNode("feat", feat_idx=9))),
        pol_tree=GPNode("const", value=1.0),
        pool_mode=pool_mode,
        gp_len=gp_len,
    )


def fixed_up_genome(mode: str, gp_len: int = 2) -> PolicyGenome:
    return PolicyGenome(
        mode=mode,
        score_tree=GPNode("feat", feat_idx=FEATURE_NAMES.index("up_prod")),
        pol_tree=GPNode("SUB", children=(GPNode("feat", feat_idx=FEATURE_NAMES.index("up_pos")), GPNode("feat", feat_idx=FEATURE_NAMES.index("up_neg")))),
        pool_mode="static_single",
        gp_len=gp_len,
    )


def fixed_gf2_pivot_genome(mode: str, gp_len: int = 8, pool_mode: str = "static_single") -> PolicyGenome:
    return PolicyGenome(
        mode=mode,
        score_tree=GPNode("ADD", children=(GPNode("feat", feat_idx=7), GPNode("feat", feat_idx=3))),
        pol_tree=GPNode("const", value=1.0),
        pool_mode=pool_mode,
        gp_len=gp_len,
    )


def _dominates(a: Tuple[float, ...], b: Tuple[float, ...]) -> bool:
    return all(x <= y for x, y in zip(a, b)) and any(x < y for x, y in zip(a, b))


def nsga2_select(items: List[Tuple[PolicyGenome, Tuple[float, ...], Dict]], k: int) -> List[Tuple[PolicyGenome, Tuple[float, ...], Dict]]:
    """Fast non-dominated sorting + crowding distance selection (Deb et al. 2002)."""
    n = len(items)
    if n <= k:
        return list(items)
    objs = [it[1] for it in items]
    S: List[List[int]] = [[] for _ in range(n)]
    n_dom = [0] * n
    fronts: List[List[int]] = [[]]
    for p in range(n):
        for q in range(n):
            if p == q:
                continue
            if _dominates(objs[p], objs[q]):
                S[p].append(q)
            elif _dominates(objs[q], objs[p]):
                n_dom[p] += 1
        if n_dom[p] == 0:
            fronts[0].append(p)
    i = 0
    while fronts[i]:
        nxt = []
        for p in fronts[i]:
            for q in S[p]:
                n_dom[q] -= 1
                if n_dom[q] == 0:
                    nxt.append(q)
        i += 1
        fronts.append(nxt)

    chosen: List[int] = []
    n_obj = len(objs[0])
    for fr in fronts:
        if not fr:
            continue
        if len(chosen) + len(fr) <= k:
            chosen.extend(fr)
        else:
            dist = {idx: 0.0 for idx in fr}
            for m in range(n_obj):
                sfr = sorted(fr, key=lambda idx: objs[idx][m])
                fmin, fmax = objs[sfr[0]][m], objs[sfr[-1]][m]
                dist[sfr[0]] = float("inf")
                dist[sfr[-1]] = float("inf")
                if fmax - fmin > 1e-12:
                    for j in range(1, len(sfr) - 1):
                        dist[sfr[j]] += (objs[sfr[j + 1]][m] - objs[sfr[j - 1]][m]) / (fmax - fmin)
            chosen.extend(sorted(fr, key=lambda idx: -dist[idx])[: k - len(chosen)])
            break
    return [items[idx] for idx in chosen]


def run_cegis_nsga2_gp(
    mode: str,
    train_ids: Sequence[str],
    eval_fn: Callable[[PolicyGenome, Sequence[str]], Dict],
    val_ids: Sequence[str],
    pop_size: int = 12,
    generations: int = 6,
    seed: int = 0,
    use_cegis: bool = True,
    use_nsga2: bool = True,
    use_parsimony: bool = True,
    use_pheno_dedup: bool = True,
    prescreen_fn: Optional[Callable[[PolicyGenome, Sequence[str]], Tuple[str, float]]] = None,
    prescreen_k: int = 3,
    allowed_feats: Sequence[int] = ALL_INDICES,
    pool_mode: str = "lincascade",
    gp_len_opts: Optional[Sequence[int]] = None,
    subset_per_gen: int = 5,
    baseline_times_by_id: Optional[Dict[str, float]] = None,
    checkpoint_path: Optional[Path] = None,
) -> Dict:
    """Run one seeded Pheno-CEGIS-NSGA-II GP evolution run.

    `prescreen_fn(genome, batch)` optionally returns `(phenotype_sig, symbolic_cascade_yield)`
    in <2 ms to deduplicate identical behaviors and pick the strongest algebraic candidate.
    """
    t0 = time.perf_counter()
    rng = random.Random(seed)
    geno_cache: Dict[Tuple[str, Tuple[str, ...]], Dict] = {}
    pheno_cache: Dict[Tuple[str, Tuple[str, ...]], Dict] = {}
    pheno_hits = 0
    geno_hits = 0
    hard_archive: Dict[str, float] = {iid: 1.0 for iid in train_ids}

    def _eval_cached(g: PolicyGenome, id_sub: Sequence[str]) -> Dict:
        nonlocal pheno_hits, geno_hits
        sub_key = tuple(sorted(id_sub))
        gk = (json.dumps(g.to_dict(), sort_keys=True), sub_key)
        if gk in geno_cache:
            geno_hits += 1
            return geno_cache[gk]
        pk = None
        if use_pheno_dedup and prescreen_fn is not None:
            psig, _ = prescreen_fn(g, sub_key)
            pk = (psig, sub_key)
            if pk in pheno_cache:
                pheno_hits += 1
                geno_cache[gk] = pheno_cache[pk]
                return pheno_cache[pk]
        ev = eval_fn(g, id_sub)
        geno_cache[gk] = ev
        if pk is not None:
            pheno_cache[pk] = ev
        return ev

    def _objs(g: PolicyGenome, ev: Dict) -> Tuple[float, ...]:
        comp = float(g.complexity()) if use_parsimony else 0.0
        if use_nsga2:
            # Minimize (PAR-2, 1 - solve_rate, AST complexity)
            return (float(ev["par2"]), float(1.0 - ev["solve_rate"]), comp)
        return (float(ev["par2"]) + (0.01 * comp if use_parsimony else 0.0),)

    # Seed population with diverse random trees + 1 domain-informed anchor
    pop: List[PolicyGenome] = [
        random_genome(rng, mode, allowed_feats, pool_mode=pool_mode, gp_len_opts=gp_len_opts)
        for _ in range(pop_size)
    ]
    if mode == "xnf":
        pop[0] = fixed_pair_force_genome("xnf", gp_len=8, pool_mode=pool_mode) if pool_mode == "lincascade" else fixed_degree_genome("xnf", gp_len=8, pool_mode=pool_mode)
    elif mode == "2xornado":
        pop[0] = fixed_pair_force_genome("2xornado", gp_len=8, pool_mode="relin_single")
    else:
        pop[0] = fixed_up_genome("cnf", gp_len=2)

    history = []
    elite_pool: List[Tuple[PolicyGenome, Tuple[float, ...], Dict]] = []
    seen_batch_phenos: set = set()

    for gen in range(generations):
        if len(train_ids) <= subset_per_gen:
            batch = list(train_ids)
        elif use_cegis:
            weights = [hard_archive[iid] for iid in train_ids]
            chosen = set(sorted(train_ids, key=lambda iid: -hard_archive[iid])[:2])
            while len(chosen) < subset_per_gen:
                chosen.add(rng.choices(list(train_ids), weights=weights, k=1)[0])
            batch = sorted(chosen)
        else:
            batch = sorted(rng.sample(list(train_ids), subset_per_gen))

        evaluated: List[Tuple[PolicyGenome, Tuple[float, ...], Dict]] = []
        for g in pop:
            ev = _eval_cached(g, batch)
            evaluated.append((g, _objs(g, ev), ev))

        best_gen = min(evaluated, key=lambda it: (it[1][0], it[1][1] if len(it[1]) > 1 else 0.0))
        if use_cegis:
            for iid in batch:
                t_g = best_gen[2]["times_by_id"].get(iid, 0.0)
                ok_g = best_gen[2]["solved_by_id"].get(iid, False)
                t_b = baseline_times_by_id.get(iid, t_g) if baseline_times_by_id else t_g
                if not ok_g:
                    hard_archive[iid] = min(10.0, hard_archive[iid] * 1.8)
                elif t_g > t_b * 1.05:
                    hard_archive[iid] = min(8.0, hard_archive[iid] * 1.35)
                else:
                    hard_archive[iid] = max(0.5, hard_archive[iid] * 0.90)

        history.append({
            "gen": gen,
            "best_par2": round(float(best_gen[2]["par2"]), 5),
            "best_solve_rate": round(float(best_gen[2]["solve_rate"]), 4),
            "best_complexity": int(best_gen[0].complexity()),
            "mean_par2": round(float(np.mean([it[2]["par2"] for it in evaluated])), 5),
            "batch": batch,
            "best_expr": best_gen[0].expr_str(),
            "pheno_hits_cum": pheno_hits,
        })

        if use_nsga2:
            survivors = nsga2_select(evaluated, max(4, pop_size // 2))
        else:
            survivors = sorted(evaluated, key=lambda it: it[1][0])[: max(4, pop_size // 2)]
        elite_pool = survivors

        # Generate next generation with optional algebraic cascade pre-screening!
        def _spawn_one() -> PolicyGenome:
            if rng.random() < 0.18:
                return random_genome(rng, mode, allowed_feats, pool_mode=pool_mode, gp_len_opts=gp_len_opts)
            if rng.random() < 0.55 and len(survivors) >= 2:
                p1 = min(rng.sample(survivors, min(3, len(survivors))), key=lambda it: it[1][0])[0]
                p2 = min(rng.sample(survivors, min(3, len(survivors))), key=lambda it: it[1][0])[0]
                return crossover_genome(rng, p1, p2)
            p1 = min(rng.sample(survivors, min(3, len(survivors))), key=lambda it: it[1][0])[0]
            return mutate_genome(rng, p1, allowed_feats, gp_len_opts=gp_len_opts)

        nxt: List[PolicyGenome] = [copy.deepcopy(survivors[0][0])]
        while len(nxt) < pop_size:
            if prescreen_fn is not None and prescreen_k > 1:
                cands = [_spawn_one() for _ in range(prescreen_k)]
                scored_cands = []
                for cc in cands:
                    psig, yld = prescreen_fn(cc, batch)
                    is_novel = 1.0 if psig not in seen_batch_phenos else 0.0
                    scored_cands.append((is_novel, yld, psig, cc))
                scored_cands.sort(key=lambda x: (-x[0], -x[1]))
                chosen_psig, chosen_g = scored_cands[0][2], scored_cands[0][3]
                seen_batch_phenos.add(chosen_psig)
                nxt.append(chosen_g)
            else:
                nxt.append(_spawn_one())
        pop = nxt

        if checkpoint_path is not None:
            tmp = checkpoint_path.with_suffix(".tmp")
            tmp.parent.mkdir(parents=True, exist_ok=True)
            tmp.write_text(json.dumps({"seed": seed, "gen": gen, "history": history, "elite": [s[0].to_dict() for s in elite_pool[:4]]}), encoding="utf-8")
            tmp.replace(checkpoint_path)

    # Final selection STRICTLY on validation split (never test_locked!)
    val_candidates = []
    for g, _, _ in elite_pool[: min(5, len(elite_pool))]:
        ev_v = _eval_cached(g, val_ids)
        val_candidates.append((g, ev_v))
    val_candidates.sort(key=lambda x: (x[1]["par2"], -x[1]["solve_rate"], x[0].complexity()))
    best_g, best_val_ev = val_candidates[0]

    return {
        "seed": seed,
        "mode": mode,
        "pool_mode": pool_mode,
        "config": {
            "pop_size": pop_size, "generations": generations,
            "use_cegis": use_cegis, "use_nsga2": use_nsga2, "use_parsimony": use_parsimony,
            "use_pheno_dedup": use_pheno_dedup, "prescreen_k": prescreen_k if prescreen_fn else 1,
            "n_allowed_feats": len(allowed_feats),
        },
        "offline_elapsed_s": round(time.perf_counter() - t0, 3),
        "n_unique_solver_evals": len(pheno_cache) if (use_pheno_dedup and prescreen_fn) else len(geno_cache),
        "geno_cache_hits": geno_hits,
        "pheno_cache_hits": pheno_hits,
        "history": history,
        "best_genome": best_g.to_dict(),
        "val_metrics": {k: v for k, v in best_val_ev.items() if k not in ("times_by_id", "solved_by_id")},
        "pareto_front_val": [
            {"par2": round(ev["par2"], 5), "solve_rate": round(ev["solve_rate"], 4), "complexity": g.complexity(), "expr": g.expr_str()}
            for g, ev in val_candidates
        ],
    }
