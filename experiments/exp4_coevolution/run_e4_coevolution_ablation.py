"""Experiment E4: 8-Variant Co-Evolution & Ablation Suite on Identical test_locked Instances.

Reuses EXACT E2-B locked evaluations for variants 1 (Base), 2 (StaticOneShot), and 4 (LinCascade-GP),
and evolves the 5 single-factor ablations cleanly on `train` -> `val` -> ALL 44 locked instances (T_cap=12s).
"""

from __future__ import annotations

import json
import random
import sys
import time
from pathlib import Path
from typing import Dict, List

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "experiments" / "exp2_gp_sat_policy_synthesis"))

from evondab.gp.features import ALL_INDICES, NO_ROLE_INDICES
from evondab.gp.gp_sat import PolicyGenome, run_cegis_nsga2_gp
from evondab.gp.grammar import mutate_tree
from evondab.solvers.base import PersistentDockerSolver
from evondab.statistics.rigor import bootstrap_ci, holm_bonferroni, par2_score, summary_stats, wilcoxon_paired
from run_e2_gp_sat import (
    T_CAP, _load_manifest_ids, _make_cascade_xnf_eval_fn,
    _make_prescreen_fn, _precompute_all, _select_hard_subset,
)

T_TRAIN_CAP = 3
N_SEEDS = 1
POP_SIZE = 4
GENS = 2
SUBSET_PER_GEN = 3


def main() -> None:
    t0 = time.perf_counter()
    e2 = json.loads((ROOT / "results" / "raw_json" / "e2_gp_sat.json").read_text(encoding="utf-8"))
    dc = json.loads((ROOT / "results" / "checkpoints" / "e2b_defaults.json").read_text(encoding="utf-8"))
    tr_rows = _select_hard_subset(_load_manifest_ids("train"), 14)
    va_rows = _select_hard_subset(_load_manifest_ids("validation"), 10)
    te_rows = _load_manifest_ids("test_locked")
    all_rows = tr_rows + va_rows + te_rows

    work_dir = ROOT / "results" / "solver_logs" / "e2b_work"
    snaps, fcache = _precompute_all(all_rows, work_dir)
    tr_ids = [r["instance_id"] for r in tr_rows]
    va_ids = [r["instance_id"] for r in va_rows]
    te_ids = [r["instance_id"] for r in te_rows]
    base_tr, base_te = dc["xnf_def_tr"], dc["xnf_def_te"]

    xorr = PersistentDockerSolver("jdanner/xorricane:latest", "/xorricane/build/xorricane", "evondab-xorricane-e4", work_dir, "Xorricane-v0.4.2.11")
    try:
        train_eval_fn = _make_cascade_xnf_eval_fn(xorr, snaps, fcache, timeout_s=T_TRAIN_CAP)
        eval_fn = _make_cascade_xnf_eval_fn(xorr, snaps, fcache, timeout_s=T_CAP)
        tr_set = set(tr_ids)

        def _dispatch(g: PolicyGenome, ids) -> Dict:
            return train_eval_fn(g, ids) if all(i in tr_set for i in ids) else eval_fn(g, ids)

        prescreen_fn = _make_prescreen_fn(snaps)
        variants: Dict[str, Dict] = {}
        pen_map: Dict[str, List[float]] = {}

        def _rec(name: str, ev: Dict, extra: Dict = None) -> None:
            ts = [ev["times_by_id"][i] for i in te_ids]
            ok = [ev["solved_by_id"][i] for i in te_ids]
            pen = [t if o else 2.0 * T_CAP for t, o in zip(ts, ok)]
            pen_map[name] = pen
            variants[name] = {
                "n_instances": len(te_ids), "n_solved": int(sum(ok)), "solve_rate": round(sum(ok) / len(te_ids), 4),
                "par2": round(par2_score(ts, ok, float(T_CAP)), 4),
                "par2_ci95": [round(x, 4) for x in bootstrap_ci(pen)],
                "med_conflicts": ev["med_conflicts"],
                "mean_redundancy": round(ev.get("mean_redundancy", 0.0), 4),
                "mean_n_multi": round(ev.get("mean_n_multi", 0.0), 2),
                "mean_overhead_s": round(ev.get("mean_overhead_s", 0.0), 4),
                "time_stats_solved": summary_stats([t for t, o in zip(ts, ok) if o]),
                **(extra or {}),
            }
            print(f"  [{name:26s}] solved={sum(ok):2d}/{len(te_ids)}  PAR-2={variants[name]['par2']:6.3f}s  confl={ev['med_conflicts']:6.0f}  multi={variants[name]['mean_n_multi']:.1f}")

        print("[E4] Running 8-Variant Co-Evolution & Ablation Suite on test_locked (44 inst)...")
        _rec("1_Base_Xorricane", base_te)

        # Reuse exact E2-B test_locked results for StaticOneShot-GP and LinCascade-GP-Full
        g_static = PolicyGenome.from_dict(e2["xnf"]["static_gp_best_genome"])
        _rec("2_Static_OneShot_GP", eval_fn(g_static, te_ids), {"expr": g_static.expr_str(), "complexity": g_static.complexity()})

        def _run_ablation(label: str, pool_mode: str, use_cegis: bool, use_nsga2: bool, use_pars: bool, use_pheno: bool, feats, base_seed: int) -> None:
            r = run_cegis_nsga2_gp(
                mode="xnf", train_ids=tr_ids, eval_fn=_dispatch, val_ids=va_ids,
                pop_size=POP_SIZE, generations=GENS, seed=base_seed,
                use_cegis=use_cegis, use_nsga2=use_nsga2, use_parsimony=use_pars,
                use_pheno_dedup=use_pheno, prescreen_fn=(prescreen_fn if use_pheno else None), prescreen_k=3,
                allowed_feats=feats, pool_mode=pool_mode, subset_per_gen=SUBSET_PER_GEN,
                baseline_times_by_id=base_tr["times_by_id"],
            )
            bg = PolicyGenome.from_dict(r["best_genome"])
            _rec(label, eval_fn(bg, te_ids), {"expr": bg.expr_str(), "complexity": bg.complexity(), "pheno_cache_hits": r["pheno_cache_hits"]})

        _run_ablation("3_ReLin_SingleVar_GP", "relin_single", True, True, True, True, ALL_INDICES, 350)

        best_r4 = next(x for x in e2["xnf"]["runs"] if x["seed"] == e2["xnf"]["best_val_seed"])
        _rec("4_LinCascade_GP_Full", {
            "times_by_id": dict(zip(te_ids, best_r4["test_locked_times"])),
            "solved_by_id": dict(zip(te_ids, best_r4["test_locked_solved"])),
            "med_conflicts": best_r4["test_locked"]["med_conflicts"],
            "mean_redundancy": best_r4["test_locked"].get("mean_redundancy", 0.0),
            "mean_n_multi": best_r4["test_locked"].get("mean_n_multi", 0.0),
            "mean_overhead_s": best_r4["test_locked"].get("mean_overhead_s", 0.0),
        }, {"expr": best_r4["best_genome"]["score_expr"], "complexity": best_r4["best_genome"]["complexity"]})

        # 5. Co-Evolution (alternating refinement starting from best active seed)
        rng_co = random.Random(505)
        r5 = run_cegis_nsga2_gp(
            mode="xnf", train_ids=tr_ids, eval_fn=_dispatch, val_ids=va_ids,
            pop_size=POP_SIZE, generations=GENS, seed=500,
            use_cegis=True, use_nsga2=True, use_parsimony=True,
            use_pheno_dedup=True, prescreen_fn=prescreen_fn, prescreen_k=3,
            allowed_feats=ALL_INDICES, pool_mode="lincascade",
            subset_per_gen=SUBSET_PER_GEN, baseline_times_by_id=base_tr["times_by_id"],
        )
        g_cur = PolicyGenome.from_dict(r5["best_genome"])
        cur_v = r5["val_metrics"]["par2"]
        for _ in range(2):
            cand_sym = mutate_tree(rng_co, g_cur.score_tree, NO_ROLE_INDICES, 4, 16)
            g_cand = PolicyGenome(mode="xnf", score_tree=cand_sym, pol_tree=g_cur.pol_tree, pool_mode="lincascade", gp_len=g_cur.gp_len, dh=g_cur.dh, pp=g_cur.pp, ip=g_cur.ip, po=g_cur.po, rh=g_cur.rh, use_lgj=g_cur.use_lgj)
            ev_v = eval_fn(g_cand, va_ids)
            if ev_v["par2"] < cur_v:
                g_cur, cur_v = g_cand, ev_v["par2"]
        _rec("5_Full_CoEvolution", eval_fn(g_cur, te_ids), {"expr": g_cur.expr_str(), "complexity": g_cur.complexity()})

        _run_ablation("6_Abl_No_CEGIS", "lincascade", False, True, True, True, ALL_INDICES, 600)
        _run_ablation("7_Abl_Scalar_NoParsimony", "lincascade", True, False, False, True, ALL_INDICES, 700)
        _run_ablation("8_Abl_No_Role_Feature", "lincascade", True, True, True, True, NO_ROLE_INDICES, 800)
    finally:
        xorr.stop()

    ref_pen = pen_map["4_LinCascade_GP_Full"]
    others = [k for k in variants.keys() if k != "4_LinCascade_GP_Full"]
    stats_vs_lc, pvs = {}, []
    for k in others:
        wt = wilcoxon_paired(ref_pen, pen_map[k])
        stats_vs_lc[k] = wt; pvs.append(wt["p_value"])
    for k, ap in zip(others, holm_bonferroni(pvs)):
        stats_vs_lc[k]["p_adj_holm"] = round(ap, 6)

    out = {"experiment": "e4_coevolution_and_ablation", "t_cap_s": T_CAP, "n_test_locked": len(te_ids), "variants": variants, "wilcoxon_vs_lincascade": stats_vs_lc, "elapsed_s": round(time.perf_counter() - t0, 2)}
    out_p = ROOT / "results" / "raw_json" / "e4_coevolution_ablation.json"
    out_p.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"[E4] DONE in {out['elapsed_s']}s -> {out_p}")


if __name__ == "__main__":
    main()
