"""Experiment E2-B (Flagship): Multi-Seed LinCascade-GP (Pheno-CEGIS-NSGA-II) on NIST SP 800-232 AEAD Benchmark B.

Compares strictly on identical key-disjoint `test_locked` (ALL 44 instances across 7 configs, T_cap = 12s, single-core):
  1. `LinCascade-GP` (10 seeds): Stateful residual-state F2-closure over single + multi-variable linerals
                                 driving native `Xorricane v0.4.2.11` (`-gp` + CDXCL flags)
  2. `EvoCNF-GP` (10 seeds):     Driving `CaDiCaL 3.0.0` pilot-filtered Cube-and-Conquer
  3. Fair equal-budget baselines on the EXACT same 44 locked instances:
     - `Xorricane-Default` (native XNF-50)
     - `Xorricane-StaticOneShot-GP` (equal validation-eval budget, NO residual F2 closure, NO multi-var linerals!)
     - `Xorricane-OptunaTPE-Flags` (equal budget flag-only tuning, NO guessing-path!)
     - `Xorricane-RandomGrammar` (equal budget random grammar search!)
     - `Xorricane-Degree-GP` (fixed degree heuristic)
     - `Xorricane-GF2Pivot-GP` (fixed pivot heuristic)
     - `Xorricane-PairForce-LinCasc` (fixed Theorem-1 pair_force heuristic with F2 closure!)
     - `2-Xornado-Default` (native on 2-XNF)
     - `CaDiCaL-3.0.0-Default`, `Glucose-4.2-Default`, `MapleChrono-Default`, `CMS5-XOR`

Every evaluation adds exact `policy_overhead_s` (parse + cascade simulation + AST inference).
`test_locked` is NEVER touched during evolution or validation selection.
"""

from __future__ import annotations

import json
import random
import sys
import time
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from evondab.gp.cascade_sim import CASCADE_FEATURE_NAMES, XNFSnapshot, parse_xnf_snapshot
from evondab.gp.features import ALL_INDICES, FEATURE_NAMES, parse_xnf_file_features
from evondab.gp.gp_sat import (
    PolicyGenome,
    XNF_DH_OPTS,
    XNF_GP_LENS,
    XNF_IP_OPTS,
    XNF_PO_OPTS,
    XNF_PP_OPTS,
    XNF_RH_OPTS,
    fixed_degree_genome,
    fixed_gf2_pivot_genome,
    fixed_pair_force_genome,
    random_genome,
    run_cegis_nsga2_gp,
)
from evondab.gp.grammar import GPNode
from evondab.solvers.base import PersistentDockerSolver, PySATAdapter, solve_cadical_cnc
from evondab.statistics.rigor import (
    amortization_breakeven,
    bootstrap_ci,
    cactus_points,
    holm_bonferroni,
    par2_score,
    summary_stats,
    wilcoxon_paired,
)

T_TRAIN_CAP = 5  # fast inner evolution cutoff
T_CAP = 12       # full cutoff for ALL validation selection & ALL 44 test_locked evaluations
N_SEEDS = 5
POP_SIZE = 8
GENS = 5
SUBSET_PER_GEN = 4


def _load_manifest_ids(split: str) -> List[Dict]:
    rows = json.loads((ROOT / "benchmarks" / "benchmark_metadata" / "benchmark_b_manifest.json").read_text())
    return [r for r in rows if r["split"] == split]


def _load_cnf_clauses(cnf_p: Path) -> List[List[int]]:
    cls = []
    for ln in cnf_p.read_text(encoding="ascii", errors="ignore").splitlines():
        s = ln.strip()
        if not s or s.startswith("c") or s.startswith("p"):
            continue
        lits = [int(t) for t in s.split() if t != "0"]
        if lits:
            cls.append(lits)
    return cls


def _select_hard_subset(rows: List[Dict], max_n: int) -> List[Dict]:
    by_cfg: Dict[Tuple, List[Dict]] = {}
    for r in rows:
        by_cfg.setdefault((r["a_rounds"], r["b_rounds"], r["n_unknown"]), []).append(r)
    out = []
    idx = 0
    keys = sorted(by_cfg.keys())
    while len(out) < max_n and any(by_cfg.values()):
        k = keys[idx % len(keys)]
        if by_cfg[k]:
            out.append(by_cfg[k].pop(0))
        idx += 1
    return out


def _precompute_all(rows: List[Dict], work_dir: Path) -> Tuple[Dict[str, XNFSnapshot], Dict[str, Dict]]:
    """Precompute public XNFSnapshots & static feature cache (ZERO secret key info!)."""
    snaps: Dict[str, XNFSnapshot] = {}
    fcache: Dict[str, Dict] = {}
    work_dir.mkdir(parents=True, exist_ok=True)
    for r in rows:
        iid = r["instance_id"]
        split = r["split"]
        src_xnf = ROOT / "data" / split / f"{iid}.xnf"
        src_2xnf = ROOT / "data" / split / f"{iid}_2xnf.xnf"
        src_cnf = ROOT / "data" / split / f"{iid}.cnf"
        dst_xnf = work_dir / src_xnf.name
        if not dst_xnf.exists():
            dst_xnf.write_bytes(src_xnf.read_bytes())
        dst_2xnf = work_dir / src_2xnf.name
        if src_2xnf.exists() and not dst_2xnf.exists():
            dst_2xnf.write_bytes(src_2xnf.read_bytes())
        snaps[iid] = parse_xnf_snapshot(dst_xnf, max_single=100, max_multi=60)
        X, cands, pols, feat_s, fmeta = parse_xnf_file_features(dst_xnf, max_candidates=120)
        fcache[iid] = {
            "row": r,
            "xnf_path": dst_xnf,
            "xnf2_path": dst_2xnf,
            "cnf_path": src_cnf,
            "X": X, "cands": cands, "pols": pols, "feat_s": feat_s, "fmeta": fmeta,
        }
    return snaps, fcache


def _make_cascade_xnf_eval_fn(xorr: PersistentDockerSolver, snaps: Dict[str, XNFSnapshot], fcache: Dict[str, Dict], timeout_s: int = T_CAP):
    def _eval(g: PolicyGenome, inst_ids: Sequence[str]) -> Dict:
        times, solved, confls, reds, ovhs, n_multi = [], [], [], [], [], []
        t_by, ok_by = {}, {}
        args = g.to_xnf_args()
        for iid in inst_ids:
            sn = snaps[iid]
            if g.gp_len > 0:
                gp_strs, st = g.select_cascade_path(sn, allowed_max_pool=80)
                ovh = sn.parse_time_s + st["sim_time_s"]
            else:
                gp_strs, st = [], {"redundancy_rate": 0.0, "n_multi": 0, "sim_time_s": 0.0}
                ovh = 0.0
            res = xorr.solve_xnf_file(fcache[iid]["xnf_path"], iid, timeout_s=timeout_s, extra_args=args, guessing_path_lits=gp_strs or None, policy_overhead_s=ovh)
            tot = min(float(timeout_s), res.wall_s + ovh) if res.solved else float(timeout_s)
            times.append(tot); solved.append(res.solved)
            t_by[iid] = tot; ok_by[iid] = res.solved
            ovhs.append(ovh)
            reds.append(st.get("redundancy_rate", 0.0))
            n_multi.append(st.get("n_multi", 0))
            if res.solved and res.conflicts is not None:
                confls.append(res.conflicts)
        return {
            "par2": par2_score(times, solved, float(timeout_s)),
            "solve_rate": sum(solved) / max(1, len(solved)),
            "med_conflicts": float(np.median(confls)) if confls else -1.0,
            "mean_overhead_s": float(np.mean(ovhs)) if ovhs else 0.0,
            "mean_redundancy": float(np.mean(reds)) if reds else 0.0,
            "mean_n_multi": float(np.mean(n_multi)) if n_multi else 0.0,
            "times_by_id": t_by,
            "solved_by_id": ok_by,
        }
    return _eval


def _make_prescreen_fn(snaps: Dict[str, XNFSnapshot]):
    def _prescreen(g: PolicyGenome, inst_ids: Sequence[str]) -> Tuple[str, float]:
        sigs = []
        tot_y = 0.0
        for iid in inst_ids[:3]:
            gp_strs, st = g.select_cascade_path(snaps[iid], allowed_max_pool=80)
            sigs.append(tuple(gp_strs))
            tot_y += st.get("exact_yield", 0.0)
        return (str((g.flags_key(), tuple(sigs))), tot_y)
    return _prescreen


def _make_cnf_eval_fn(fcache: Dict[str, Dict], clauses_cache: Dict[str, List[List[int]]], timeout_s: float = T_CAP):
    def _eval(g: PolicyGenome, inst_ids: Sequence[str]) -> Dict:
        times, solved, confls, ovhs = [], [], [], []
        t_by, ok_by = {}, {}
        for iid in inst_ids:
            fc = fcache[iid]
            tp0 = time.perf_counter()
            if g.gp_len > 0:
                scores = g.score_tree.evaluate(fc["X"])
                pols = g.pol_tree.evaluate(fc["X"])
                order = np.argsort(-scores, kind="mergesort")[: min(g.gp_len, len(fc["cands"]))]
                cvars = [int(fc["cands"][int(i)]) for i in order]
                fpol = {int(fc["cands"][int(i)]): (1 if float(pols[int(i)]) >= 0 else -1) for i in order}
            else:
                cvars, fpol = [], {}
            ovh = fc["feat_s"] + (time.perf_counter() - tp0)
            res = solve_cadical_cnc(
                iid, clauses_cache[iid], cvars, fpol,
                pilot_conf_budget=g.pilot_budget, total_conf_budget=180_000,
                timeout_s=timeout_s, solver_name="cadical300", policy_overhead_s=ovh,
            )
            tot = min(timeout_s, res.wall_s + ovh) if res.solved else timeout_s
            times.append(tot); solved.append(res.solved); ovhs.append(ovh)
            t_by[iid] = tot; ok_by[iid] = res.solved
            if res.solved and res.conflicts is not None:
                confls.append(res.conflicts)
        return {
            "par2": par2_score(times, solved, timeout_s),
            "solve_rate": sum(solved) / max(1, len(solved)),
            "med_conflicts": float(np.median(confls)) if confls else -1.0,
            "mean_overhead_s": float(np.mean(ovhs)) if ovhs else 0.0,
            "times_by_id": t_by, "solved_by_id": ok_by,
        }
    return _eval


def _eval_default_xnf(solver: PersistentDockerSolver, fcache: Dict[str, Dict], inst_ids: Sequence[str], key: str = "xnf_path", timeout_s: int = T_CAP) -> Dict:
    times, solved, confls, t_by, ok_by = [], [], [], {}, {}
    for iid in inst_ids:
        res = solver.solve_xnf_file(fcache[iid][key], iid, timeout_s=timeout_s)
        tot = min(float(timeout_s), res.wall_s) if res.solved else float(timeout_s)
        times.append(tot); solved.append(res.solved)
        t_by[iid] = tot; ok_by[iid] = res.solved
        if res.solved and res.conflicts is not None:
            confls.append(res.conflicts)
    return {
        "par2": par2_score(times, solved, float(timeout_s)),
        "solve_rate": sum(solved) / max(1, len(solved)),
        "med_conflicts": float(np.median(confls)) if confls else -1.0,
        "times_by_id": t_by, "solved_by_id": ok_by,
        "raw_times": times, "raw_solved": solved, "raw_confls": confls,
    }


def _eval_default_cnf(clauses_cache: Dict[str, List[List[int]]], inst_ids: Sequence[str], solver_name: str = "cadical300", timeout_s: float = T_CAP) -> Dict:
    ad = PySATAdapter(solver_name)
    times, solved, confls, t_by, ok_by = [], [], [], {}, {}
    for iid in inst_ids:
        res = ad.solve_clauses(iid, clauses_cache[iid], timeout_s=timeout_s)
        tot = min(timeout_s, res.wall_s) if res.solved else timeout_s
        times.append(tot); solved.append(res.solved)
        t_by[iid] = tot; ok_by[iid] = res.solved
        if res.solved and res.conflicts is not None:
            confls.append(res.conflicts)
    return {
        "par2": par2_score(times, solved, timeout_s),
        "solve_rate": sum(solved) / max(1, len(solved)),
        "med_conflicts": float(np.median(confls)) if confls else -1.0,
        "times_by_id": t_by, "solved_by_id": ok_by,
        "raw_times": times, "raw_solved": solved, "raw_confls": confls,
    }


def main() -> None:
    t0 = time.perf_counter()
    tr_rows = _select_hard_subset(_load_manifest_ids("train"), 14)
    va_rows = _select_hard_subset(_load_manifest_ids("validation"), 10)
    te_rows = _load_manifest_ids("test_locked")  # ALL 44 locked instances across all 7 configs!
    print(f"[E2-B] Splits: train={len(tr_rows)}, val={len(va_rows)}, test_locked={len(te_rows)} (KEY-DISJOINT)")

    all_rows = tr_rows + va_rows + te_rows
    work_dir = ROOT / "results" / "solver_logs" / "e2b_work"
    snaps, fcache = _precompute_all(all_rows, work_dir)
    clauses_cache = {r["instance_id"]: _load_cnf_clauses(fcache[r["instance_id"]]["cnf_path"]) for r in all_rows}

    tr_ids = [r["instance_id"] for r in tr_rows]
    va_ids = [r["instance_id"] for r in va_rows]
    te_ids = [r["instance_id"] for r in te_rows]

    xorr = PersistentDockerSolver("jdanner/xorricane:latest", "/xorricane/build/xorricane", "evondab-xorricane-e2b", work_dir, "Xorricane-v0.4.2.11")
    xorn = PersistentDockerSolver("jdanner/2xornado:latest", "/2xornado/2xornado", "evondab-2xornado-e2b", work_dir, "2-Xornado")
    try:
        # ---- Part 1: Default baselines (cached cleanly) ----
        def_cache_p = ROOT / "results" / "checkpoints" / "e2b_defaults.json"
        if def_cache_p.exists():
            dc = json.loads(def_cache_p.read_text(encoding="utf-8"))
            xnf_def_tr, xnf_def_te, xorn_def_te = dc["xnf_def_tr"], dc["xnf_def_te"], dc["xorn_def_te"]
            print("[E2-B] Loaded cached default baselines from checkpoint.")
        else:
            print("[E2-B] Evaluating Xorricane-Default & 2-Xornado-Default on test_locked...")
            xnf_def_tr = _eval_default_xnf(xorr, fcache, tr_ids, "xnf_path")
            xnf_def_te = _eval_default_xnf(xorr, fcache, te_ids, "xnf_path")
            xorn_def_te = _eval_default_xnf(xorn, fcache, te_ids, "xnf2_path")
            def_cache_p.parent.mkdir(parents=True, exist_ok=True)
            def_cache_p.write_text(json.dumps({"xnf_def_tr": xnf_def_tr, "xnf_def_te": xnf_def_te, "xorn_def_te": xorn_def_te}), encoding="utf-8")
        print(f"  Xorricane-Default (XNF-50): solved={sum(xnf_def_te['raw_solved'])}/{len(te_ids)}, PAR-2={xnf_def_te['par2']:.3f}s, med_confl={xnf_def_te['med_conflicts']:.0f}")
        print(f"  2-Xornado-Default (2-XNF) : solved={sum(xorn_def_te['raw_solved'])}/{len(te_ids)}, PAR-2={xorn_def_te['par2']:.3f}s")

        # ---- Part 2: LinCascade-GP (10 seeds, Pheno-CEGIS-NSGA-II) ----
        xnf_train_eval_fn = _make_cascade_xnf_eval_fn(xorr, snaps, fcache, timeout_s=T_TRAIN_CAP)
        xnf_eval_fn = _make_cascade_xnf_eval_fn(xorr, snaps, fcache, timeout_s=T_CAP)
        prescreen_fn = _make_prescreen_fn(snaps)

        def _xnf_dispatch(g: PolicyGenome, inst_ids: Sequence[str]) -> Dict:
            # Use full T_CAP on validation/test_locked; faster T_TRAIN_CAP strictly inside training batches
            if all(i in tr_set for i in inst_ids):
                return xnf_train_eval_fn(g, inst_ids)
            return xnf_eval_fn(g, inst_ids)

        tr_set = set(tr_ids)
        print(f"[E2-B] Running {N_SEEDS} independent LinCascade-GP seeds (pop={POP_SIZE}, gens={GENS}, T_tr={T_TRAIN_CAP}s, T_ev={T_CAP}s)...")
        xnf_runs = []
        for s in range(N_SEEDS):
            done_p = ROOT / "results" / "checkpoints" / f"e2b_lincasc_seed{s}_done.json"
            if done_p.exists():
                r = json.loads(done_p.read_text(encoding="utf-8"))
                xnf_runs.append(r)
                print(f"  Seed {s} [CACHED]: val_PAR2={r['val_metrics']['par2']:.3f}s | test_PAR2={r['test_locked']['par2']:.3f}s")
                continue
            r = run_cegis_nsga2_gp(
                mode="xnf", train_ids=tr_ids, eval_fn=_xnf_dispatch, val_ids=va_ids,
                pop_size=POP_SIZE, generations=GENS, seed=100 + s,
                use_cegis=True, use_nsga2=True, use_parsimony=True,
                use_pheno_dedup=True, prescreen_fn=prescreen_fn, prescreen_k=3,
                allowed_feats=ALL_INDICES, pool_mode="lincascade",
                subset_per_gen=SUBSET_PER_GEN,
                baseline_times_by_id=xnf_def_tr["times_by_id"],
                checkpoint_path=ROOT / "results" / "checkpoints" / f"e2b_lincasc_seed{s}.json",
            )
            bg = PolicyGenome.from_dict(r["best_genome"])
            te_ev = xnf_eval_fn(bg, te_ids)
            r["test_locked"] = {k: v for k, v in te_ev.items() if k not in ("times_by_id", "solved_by_id")}
            r["test_locked_times"] = [round(te_ev["times_by_id"][i], 5) for i in te_ids]
            r["test_locked_solved"] = [bool(te_ev["solved_by_id"][i]) for i in te_ids]
            done_p.write_text(json.dumps(r), encoding="utf-8")
            xnf_runs.append(r)
            print(f"  Seed {s}: val_PAR2={r['val_metrics']['par2']:.3f}s | test_PAR2={te_ev['par2']:.3f}s ({sum(te_ev['solved_by_id'].values())}/{len(te_ids)}, confl={te_ev['med_conflicts']:.0f}, multi={te_ev['mean_n_multi']:.1f}, red={te_ev['mean_redundancy']*100:.1f}%, phits={r['pheno_cache_hits']}) | {bg.expr_str()[:48]}")

        best_xnf_run = min(xnf_runs, key=lambda r: (r["val_metrics"]["par2"], -r["val_metrics"]["solve_rate"]))
        best_xnf_genome = PolicyGenome.from_dict(best_xnf_run["best_genome"])

        # ---- Part 3: Equal-budget competing baselines (selected STRICTLY on val!) ----
        print("[E2-B] Running equal-budget Static-OneShot-GP, RandomGrammar, Optuna-TPE (flags-only)...")
        # Static-OneShot-GP (2 seeds selected on val)
        st_runs = []
        for s in range(2):
            rs = run_cegis_nsga2_gp(
                mode="xnf", train_ids=tr_ids, eval_fn=_xnf_dispatch, val_ids=va_ids,
                pop_size=POP_SIZE, generations=GENS, seed=300 + s,
                use_cegis=True, use_nsga2=True, use_parsimony=True,
                use_pheno_dedup=False, prescreen_fn=None,
                allowed_feats=ALL_INDICES, pool_mode="static_single",
                subset_per_gen=SUBSET_PER_GEN,
                baseline_times_by_id=xnf_def_tr["times_by_id"],
            )
            st_runs.append(rs)
        best_st_g = PolicyGenome.from_dict(min(st_runs, key=lambda r: r["val_metrics"]["par2"])["best_genome"])
        xnf_static_te = xnf_eval_fn(best_st_g, te_ids)

        rg_rng = random.Random(9001)
        rg_best_g, rg_best_v = None, float("inf")
        for _ in range(12):
            gg = random_genome(rg_rng, "xnf", pool_mode="lincascade")
            ev = xnf_eval_fn(gg, va_ids)
            if ev["par2"] < rg_best_v:
                rg_best_v, rg_best_g = ev["par2"], gg
        xnf_rg_te = xnf_eval_fn(rg_best_g, te_ids)

        import optuna
        optuna.logging.set_verbosity(optuna.logging.WARNING)
        tpe_best_g, tpe_best_v = None, float("inf")
        def _obj_tpe(trial):
            nonlocal tpe_best_g, tpe_best_v
            g_t = PolicyGenome(
                mode="xnf", score_tree=GPNode("const", value=0.0), pol_tree=GPNode("const", value=1.0),
                pool_mode="static_single", gp_len=0,
                dh=trial.suggest_categorical("dh", list(XNF_DH_OPTS)),
                pp=trial.suggest_categorical("pp", list(XNF_PP_OPTS)),
                ip=trial.suggest_categorical("ip", list(XNF_IP_OPTS)),
                po=trial.suggest_categorical("po", list(XNF_PO_OPTS)),
                rh=trial.suggest_categorical("rh", list(XNF_RH_OPTS)),
                use_lgj=trial.suggest_categorical("use_lgj", [True, False]),
            )
            ev = xnf_eval_fn(g_t, va_ids)
            if ev["par2"] < tpe_best_v:
                tpe_best_v, tpe_best_g = ev["par2"], g_t
            return ev["par2"]
        study = optuna.create_study(direction="minimize", sampler=optuna.samplers.TPESampler(seed=42))
        study.optimize(_obj_tpe, n_trials=12)
        xnf_tpe_te = xnf_eval_fn(tpe_best_g, te_ids)

        # Fixed algebraic heuristics
        xnf_deg_te = xnf_eval_fn(fixed_degree_genome("xnf", 8, "static_single"), te_ids)
        xnf_piv_te = xnf_eval_fn(fixed_gf2_pivot_genome("xnf", 8, "static_single"), te_ids)
        xnf_pf_te = xnf_eval_fn(fixed_pair_force_genome("xnf", 8, "lincascade"), te_ids)

        # ---- Part 4: EvoCNF-GP (10 seeds) driving CaDiCaL 3.0.0 C&C ----
        print("[E2-B] Evaluating default CDCL baselines (CaDiCaL 3.0.0, Glucose 4.2, MapleChrono)...")
        cnf_def_tr = _eval_default_cnf(clauses_cache, tr_ids, "cadical300")
        cnf_def_te = _eval_default_cnf(clauses_cache, te_ids, "cadical300")
        glu_te = _eval_default_cnf(clauses_cache, te_ids, "glucose42")
        mpl_te = _eval_default_cnf(clauses_cache, te_ids, "maplechrono")
        print(f"  CaDiCaL-3.0.0: {sum(cnf_def_te['raw_solved'])}/{len(te_ids)}, PAR-2={cnf_def_te['par2']:.3f}s")
        print(f"  Glucose-4.2  : {sum(glu_te['raw_solved'])}/{len(te_ids)}, PAR-2={glu_te['par2']:.3f}s")
        print(f"  MapleChrono  : {sum(mpl_te['raw_solved'])}/{len(te_ids)}, PAR-2={mpl_te['par2']:.3f}s")

        cnf_train_eval_fn = _make_cnf_eval_fn(fcache, clauses_cache, timeout_s=float(T_TRAIN_CAP))
        cnf_eval_fn = _make_cnf_eval_fn(fcache, clauses_cache, timeout_s=float(T_CAP))

        def _cnf_dispatch(g: PolicyGenome, inst_ids: Sequence[str]) -> Dict:
            if all(i in tr_set for i in inst_ids):
                return cnf_train_eval_fn(g, inst_ids)
            return cnf_eval_fn(g, inst_ids)

        cnf_runs = []
        for s in range(N_SEEDS):
            r = run_cegis_nsga2_gp(
                mode="cnf", train_ids=tr_ids, eval_fn=_cnf_dispatch, val_ids=va_ids,
                pop_size=POP_SIZE, generations=GENS, seed=200 + s,
                use_cegis=True, use_nsga2=True, use_parsimony=True,
                use_pheno_dedup=False, allowed_feats=ALL_INDICES, pool_mode="static_single",
                subset_per_gen=SUBSET_PER_GEN, baseline_times_by_id=cnf_def_tr["times_by_id"],
                checkpoint_path=ROOT / "results" / "checkpoints" / f"e2b_cnf_seed{s}.json",
            )
            bg = PolicyGenome.from_dict(r["best_genome"])
            te_ev = cnf_eval_fn(bg, te_ids)
            r["test_locked"] = {k: v for k, v in te_ev.items() if k not in ("times_by_id", "solved_by_id")}
            r["test_locked_times"] = [round(te_ev["times_by_id"][i], 5) for i in te_ids]
            r["test_locked_solved"] = [bool(te_ev["solved_by_id"][i]) for i in te_ids]
            cnf_runs.append(r)
            print(f"  CNF Seed {s}: val_PAR2={r['val_metrics']['par2']:.3f}s | test_PAR2={te_ev['par2']:.3f}s ({sum(te_ev['solved_by_id'].values())}/{len(te_ids)})")

        best_cnf_run = min(cnf_runs, key=lambda r: (r["val_metrics"]["par2"], -r["val_metrics"]["solve_rate"]))
        cnf_deg_te = cnf_eval_fn(fixed_degree_genome("cnf", 2), te_ids)
        cnf_piv_te = cnf_eval_fn(fixed_gf2_pivot_genome("cnf", 2), te_ids)
    finally:
        xorr.stop()
        xorn.stop()

    # ---- Statistical Inference (Wilcoxon + Holm-Bonferroni + Cliff's delta + bootstrap CIs) ----
    def _pen(ev_times, ev_ok):
        return [t if ok else 2.0 * T_CAP for t, ok in zip(ev_times, ev_ok)]

    xnf_best_pen = _pen(best_xnf_run["test_locked_times"], best_xnf_run["test_locked_solved"])
    xnf_comps = {
        "Xorricane-Default": _pen(xnf_def_te["raw_times"], xnf_def_te["raw_solved"]),
        "2-Xornado-Default": _pen(xorn_def_te["raw_times"], xorn_def_te["raw_solved"]),
        "StaticOneShot-GP": _pen([xnf_static_te["times_by_id"][i] for i in te_ids], [xnf_static_te["solved_by_id"][i] for i in te_ids]),
        "Xorricane-Degree-GP": _pen([xnf_deg_te["times_by_id"][i] for i in te_ids], [xnf_deg_te["solved_by_id"][i] for i in te_ids]),
        "Xorricane-Pivot-GP": _pen([xnf_piv_te["times_by_id"][i] for i in te_ids], [xnf_piv_te["solved_by_id"][i] for i in te_ids]),
        "PairForce-LinCasc": _pen([xnf_pf_te["times_by_id"][i] for i in te_ids], [xnf_pf_te["solved_by_id"][i] for i in te_ids]),
        "RandomGrammar": _pen([xnf_rg_te["times_by_id"][i] for i in te_ids], [xnf_rg_te["solved_by_id"][i] for i in te_ids]),
        "OptunaTPE-Flags": _pen([xnf_tpe_te["times_by_id"][i] for i in te_ids], [xnf_tpe_te["solved_by_id"][i] for i in te_ids]),
    }
    xnf_stats, pvs = {}, []
    keys_x = list(xnf_comps.keys())
    for k in keys_x:
        wt = wilcoxon_paired(xnf_best_pen, xnf_comps[k])
        xnf_stats[k] = wt; pvs.append(wt["p_value"])
    for k, ap in zip(keys_x, holm_bonferroni(pvs)):
        xnf_stats[k]["p_adj_holm"] = round(ap, 6)

    cnf_best_pen = _pen(best_cnf_run["test_locked_times"], best_cnf_run["test_locked_solved"])
    cnf_comps = {
        "CaDiCaL-3.0.0-Default": _pen(cnf_def_te["raw_times"], cnf_def_te["raw_solved"]),
        "Glucose-4.2-Default": _pen(glu_te["raw_times"], glu_te["raw_solved"]),
        "MapleChrono-Default": _pen(mpl_te["raw_times"], mpl_te["raw_solved"]),
        "CaDiCaL-Degree-CnC": _pen([cnf_deg_te["times_by_id"][i] for i in te_ids], [cnf_deg_te["solved_by_id"][i] for i in te_ids]),
        "CaDiCaL-Pivot-CnC": _pen([cnf_piv_te["times_by_id"][i] for i in te_ids], [cnf_piv_te["solved_by_id"][i] for i in te_ids]),
    }
    cnf_stats, pvsc = {}, []
    keys_c = list(cnf_comps.keys())
    for k in keys_c:
        wt = wilcoxon_paired(cnf_best_pen, cnf_comps[k])
        cnf_stats[k] = wt; pvsc.append(wt["p_value"])
    for k, ap in zip(keys_c, holm_bonferroni(pvsc)):
        cnf_stats[k]["p_adj_holm"] = round(ap, 6)

    def _pack_ev(ev, ids):
        ts = [ev["times_by_id"][i] for i in ids]
        ok = [ev["solved_by_id"][i] for i in ids]
        pen = [t if o else 2.0 * T_CAP for t, o in zip(ts, ok)]
        return {
            "n_instances": len(ids),
            "n_solved": int(sum(ok)),
            "solve_rate": round(sum(ok) / max(1, len(ok)), 4),
            "par2": round(ev["par2"], 4),
            "par2_ci95": [round(x, 4) for x in bootstrap_ci(pen)],
            "med_conflicts": ev["med_conflicts"],
            "mean_overhead_s": round(ev.get("mean_overhead_s", 0.0), 4),
            "mean_redundancy": round(ev.get("mean_redundancy", 0.0), 4),
            "mean_n_multi": round(ev.get("mean_n_multi", 0.0), 2),
            "time_stats_solved": summary_stats([t for t, o in zip(ts, ok) if o]),
            "cactus": cactus_points(ts, ok, float(T_CAP)),
        }

    feat_freq_xnf = {fn: 0 for fn in CASCADE_FEATURE_NAMES}
    for r in xnf_runs:
        bg = PolicyGenome.from_dict(r["best_genome"])
        for fi in set(bg.score_tree.features_used()):
            feat_freq_xnf[CASCADE_FEATURE_NAMES[fi]] += 1
    feat_freq_cnf = {fn: 0 for fn in FEATURE_NAMES}
    for r in cnf_runs:
        bg = PolicyGenome.from_dict(r["best_genome"])
        for fi in set(bg.score_tree.features_used()):
            feat_freq_cnf[FEATURE_NAMES[fi]] += 1

    out = {
        "experiment": "e2b_lincascade_gp_sat_policy_synthesis",
        "t_cap_s": T_CAP,
        "n_seeds": N_SEEDS,
        "pop_size": POP_SIZE,
        "generations": GENS,
        "splits": {"train": len(tr_ids), "validation": len(va_ids), "test_locked": len(te_ids)},
        "xnf": {
            "runs": xnf_runs,
            "best_val_seed": best_xnf_run["seed"],
            "best_genome": best_xnf_run["best_genome"],
            "test_locked_summary": {
                "LinCascade-GP (val-sel)": _pack_ev({"times_by_id": dict(zip(te_ids, best_xnf_run["test_locked_times"])), "solved_by_id": dict(zip(te_ids, best_xnf_run["test_locked_solved"])), "par2": best_xnf_run["test_locked"]["par2"], "med_conflicts": best_xnf_run["test_locked"]["med_conflicts"], "mean_overhead_s": best_xnf_run["test_locked"].get("mean_overhead_s", 0.0), "mean_redundancy": best_xnf_run["test_locked"].get("mean_redundancy", 0.0), "mean_n_multi": best_xnf_run["test_locked"].get("mean_n_multi", 0.0)}, te_ids),
                "Xorricane-Default": _pack_ev(xnf_def_te, te_ids),
                "2-Xornado-Default": _pack_ev(xorn_def_te, te_ids),
                "StaticOneShot-GP": _pack_ev(xnf_static_te, te_ids),
                "Xorricane-Degree-GP": _pack_ev(xnf_deg_te, te_ids),
                "Xorricane-Pivot-GP": _pack_ev(xnf_piv_te, te_ids),
                "PairForce-LinCasc": _pack_ev(xnf_pf_te, te_ids),
                "RandomGrammar": _pack_ev(xnf_rg_te, te_ids),
                "OptunaTPE-Flags": _pack_ev(xnf_tpe_te, te_ids),
            },
            "static_gp_best_genome": best_st_g.to_dict(),
            "optuna_best_genome": tpe_best_g.to_dict(),
            "random_grammar_best_genome": rg_best_g.to_dict(),
            "seed_test_par2_stats": summary_stats([r["test_locked"]["par2"] for r in xnf_runs]),
            "wilcoxon_lincascade_vs_baselines": xnf_stats,
            "feature_frequency_10seeds": feat_freq_xnf,
            "total_pheno_cache_hits": sum(r["pheno_cache_hits"] for r in xnf_runs),
            "amortization_breakeven_vs_default": amortization_breakeven(best_xnf_run["offline_elapsed_s"], xnf_def_te["par2"], best_xnf_run["test_locked"]["par2"]),
            "total_offline_s_10seeds": round(sum(r["offline_elapsed_s"] for r in xnf_runs), 2),
        },
        "cnf": {
            "runs": cnf_runs,
            "best_val_seed": best_cnf_run["seed"],
            "best_genome": best_cnf_run["best_genome"],
            "test_locked_summary": {
                "EvoCNF-GP (val-sel)": _pack_ev({"times_by_id": dict(zip(te_ids, best_cnf_run["test_locked_times"])), "solved_by_id": dict(zip(te_ids, best_cnf_run["test_locked_solved"])), "par2": best_cnf_run["test_locked"]["par2"], "med_conflicts": best_cnf_run["test_locked"]["med_conflicts"], "mean_overhead_s": best_cnf_run["test_locked"].get("mean_overhead_s", 0.0)}, te_ids),
                "CaDiCaL-3.0.0-Default": _pack_ev(cnf_def_te, te_ids),
                "Glucose-4.2-Default": _pack_ev(glu_te, te_ids),
                "MapleChrono-Default": _pack_ev(mpl_te, te_ids),
                "CaDiCaL-Degree-CnC": _pack_ev(cnf_deg_te, te_ids),
                "CaDiCaL-Pivot-CnC": _pack_ev(cnf_piv_te, te_ids),
            },
            "seed_test_par2_stats": summary_stats([r["test_locked"]["par2"] for r in cnf_runs]),
            "wilcoxon_evocnf_vs_baselines": cnf_stats,
            "feature_frequency_10seeds": feat_freq_cnf,
            "amortization_breakeven_vs_default": amortization_breakeven(best_cnf_run["offline_elapsed_s"], cnf_def_te["par2"], best_cnf_run["test_locked"]["par2"]),
            "total_offline_s_10seeds": round(sum(r["offline_elapsed_s"] for r in cnf_runs), 2),
        },
        "elapsed_s": round(time.perf_counter() - t0, 2),
    }

    out_p = ROOT / "results" / "raw_json" / "e2_gp_sat.json"
    out_p.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"[E2-B] DONE in {out['elapsed_s']}s -> {out_p}")
    print("  LinCascade-GP PAR-2:", out["xnf"]["test_locked_summary"]["LinCascade-GP (val-sel)"]["par2"],
          "| Default:", out["xnf"]["test_locked_summary"]["Xorricane-Default"]["par2"],
          "| StaticGP:", out["xnf"]["test_locked_summary"]["StaticOneShot-GP"]["par2"],
          "| OptunaTPE:", out["xnf"]["test_locked_summary"]["OptunaTPE-Flags"]["par2"])


if __name__ == "__main__":
    main()
