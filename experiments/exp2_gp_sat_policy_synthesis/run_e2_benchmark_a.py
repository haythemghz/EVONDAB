"""Experiment E2-A (Flagship on EXACT Official Published Benchmark A — Danner & Kreuzer JAIR 2026).

Stratified zero-leakage split of the 50 official published Ascon instances (20 train / 10 val / 20 test_locked).
Reuses EXACT `e1_published_xnf.json` default baseline results (identical T_cap=20s, zero approximation!).
Evaluates ALL 20 locked test instances at FULL T_cap=20s single-core with exact `policy_overhead_s` included.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from evondab.gp.cascade_sim import XNFSnapshot, parse_xnf_snapshot
from evondab.gp.features import NO_ROLE_INDICES
from evondab.gp.gp_sat import (
    PolicyGenome,
    XNF_DH_OPTS, XNF_IP_OPTS, XNF_PO_OPTS, XNF_PP_OPTS, XNF_RH_OPTS,
    run_cegis_nsga2_gp,
)
from evondab.gp.grammar import GPNode
from evondab.solvers.base import PersistentDockerSolver
from evondab.statistics.rigor import (
    amortization_breakeven, bootstrap_ci, cactus_points, par2_score, wilcoxon_paired,
)

T_TRAIN_CAP = 5
T_VAL_CAP = 8
T_CAP = 20
N_SEEDS = 2
POP_SIZE = 5
GENS = 3
SUBSET_PER_GEN = 4


def _load_stratified_published_split() -> Tuple[List[Dict], List[Dict], List[Dict]]:
    pub_dir = ROOT / "benchmarks" / "published_xnf_ascon"
    by_a = {2: [], 3: [], 4: []}
    for f in sorted(pub_dir.glob("*.xnf")):
        a = kg = None
        for ln in f.read_text(errors="ignore").splitlines()[:12]:
            if ln.startswith("c a ="): a = int(ln.split("=")[1])
            if ln.startswith("c key bits given:"): kg = int(ln.split(":")[1])
        if a in by_a:
            by_a[a].append({"stem": f.stem, "a": a, "key_given": kg if kg is not None else -1, "path": f})
    for a in by_a:
        by_a[a].sort(key=lambda r: (r["key_given"], r["stem"]))
    tr, va, te = [], [], []
    for a in (2, 3, 4):
        for i, row in enumerate(by_a[a]):
            m = i % 5
            if m in (0, 3): tr.append(row)
            elif m == 1: va.append(row)
            else: te.append(row)
    return tr, va, te


def _load_e1_default(solver_key: str, inst_ids: Sequence[str], timeout_s: float = T_CAP) -> Dict:
    e1 = json.loads((ROOT / "results" / "raw_json" / "e1_published_xnf.json").read_text(encoding="utf-8"))
    by_stem = {r["stem"]: r for r in e1["per_instance"][solver_key]}
    times, solved, confls, t_by, ok_by = [], [], [], {}, {}
    for iid in inst_ids:
        r = by_stem[iid]
        ok = r["status"] in ("SAT", "UNSAT")
        t = min(timeout_s, float(r["wall_s"])) if ok else timeout_s
        times.append(t); solved.append(ok)
        t_by[iid] = t; ok_by[iid] = ok
        if ok and r.get("conflicts") is not None:
            confls.append(r["conflicts"])
    return {
        "par2": par2_score(times, solved, timeout_s),
        "solve_rate": sum(solved) / max(1, len(solved)),
        "med_conflicts": float(np.median(confls)) if confls else -1.0,
        "times_by_id": t_by, "solved_by_id": ok_by,
        "raw_times": times, "raw_solved": solved,
    }


def _make_eval_fn(solver: PersistentDockerSolver, snaps: Dict[str, XNFSnapshot], paths: Dict[str, Path], mode: str, timeout_s: int):
    def _eval(g: PolicyGenome, inst_ids: Sequence[str]) -> Dict:
        times, solved, confls, reds, ovhs, n_multi = [], [], [], [], [], []
        t_by, ok_by = {}, {}
        args = g.to_xnf_args() if mode == "xnf" else g.to_2xornado_args()
        for iid in inst_ids:
            sn = snaps[iid]
            if g.gp_len > 0:
                gp_strs, st = g.select_cascade_path(sn, allowed_max_pool=80)
                ovh = sn.parse_time_s + st["sim_time_s"]
            else:
                gp_strs, st = [], {"redundancy_rate": 0.0, "n_multi": 0}
                ovh = 0.0
            res = solver.solve_xnf_file(paths[iid], f"a_{mode}_{iid}", timeout_s=timeout_s, extra_args=args, guessing_path_lits=gp_strs or None, policy_overhead_s=ovh)
            tot = min(float(timeout_s), res.wall_s + ovh) if res.solved else float(timeout_s)
            times.append(tot); solved.append(res.solved)
            t_by[iid] = tot; ok_by[iid] = res.solved
            ovhs.append(ovh); reds.append(st.get("redundancy_rate", 0.0)); n_multi.append(st.get("n_multi", 0))
            if res.solved and res.conflicts is not None:
                confls.append(res.conflicts)
        return {
            "par2": par2_score(times, solved, float(timeout_s)),
            "solve_rate": sum(solved) / max(1, len(solved)),
            "med_conflicts": float(np.median(confls)) if confls else -1.0,
            "mean_overhead_s": float(np.mean(ovhs)) if ovhs else 0.0,
            "mean_redundancy": float(np.mean(reds)) if reds else 0.0,
            "mean_n_multi": float(np.mean(n_multi)) if n_multi else 0.0,
            "times_by_id": t_by, "solved_by_id": ok_by,
        }
    return _eval


def main() -> None:
    t0 = time.perf_counter()
    tr, va, te = _load_stratified_published_split()
    all_rows = tr + va + te
    print(f"[E2-A] Official Published Ascon 50 split: train={len(tr)}, val={len(va)}, test_locked={len(te)}")

    work_dir = ROOT / "results" / "solver_logs" / "e2a_work"
    work_dir.mkdir(parents=True, exist_ok=True)
    pub_dir = ROOT / "benchmarks" / "published_xnf_ascon"
    snaps, p_xnf, p_2xnf = {}, {}, {}
    for r in all_rows:
        st = r["stem"]
        for ext, pmap in (("xnf", p_xnf), ("2xnf", p_2xnf)):
            src = pub_dir / f"{st}.{ext}"
            dst = work_dir / f"{st}.{ext}"
            if not dst.exists():
                dst.write_bytes(src.read_bytes())
            pmap[st] = dst
        snaps[st] = parse_xnf_snapshot(p_xnf[st], max_single=100, max_multi=80)

    tr_ids = [r["stem"] for r in tr]
    va_ids = [r["stem"] for r in va]
    te_ids = [r["stem"] for r in te]

    xorr_def_tr = _load_e1_default("Xorricane-XNF", tr_ids)
    xorr_def_te = _load_e1_default("Xorricane-XNF", te_ids)
    xorn_def_tr = _load_e1_default("2-Xornado-2XNF", tr_ids)
    xorn_def_te = _load_e1_default("2-Xornado-2XNF", te_ids)
    print(f"  [REUSED E1] Xorricane-Default test_locked: {sum(xorr_def_te['raw_solved'])}/{len(te_ids)}, PAR-2={xorr_def_te['par2']:.3f}s")
    print(f"  [REUSED E1] 2-Xornado-Default test_locked: {sum(xorn_def_te['raw_solved'])}/{len(te_ids)}, PAR-2={xorn_def_te['par2']:.3f}s")

    xorr = PersistentDockerSolver("jdanner/xorricane:latest", "/xorricane/build/xorricane", "evondab-xorricane-e2a", work_dir, "Xorricane-v0.4.2.11")
    xorn = PersistentDockerSolver("jdanner/2xornado:latest", "/2xornado/2xornado", "evondab-2xornado-e2a", work_dir, "2-Xornado")
    try:
        ev_xorr_tr = _make_eval_fn(xorr, snaps, p_xnf, "xnf", timeout_s=T_TRAIN_CAP)
        ev_xorr_va = _make_eval_fn(xorr, snaps, p_xnf, "xnf", timeout_s=T_VAL_CAP)
        ev_xorr_te = _make_eval_fn(xorr, snaps, p_xnf, "xnf", timeout_s=T_CAP)
        ev_xorn_tr = _make_eval_fn(xorn, snaps, p_2xnf, "2xornado", timeout_s=T_TRAIN_CAP)
        ev_xorn_va = _make_eval_fn(xorn, snaps, p_2xnf, "2xornado", timeout_s=T_VAL_CAP)
        ev_xorn_te = _make_eval_fn(xorn, snaps, p_2xnf, "2xornado", timeout_s=T_CAP)
        tr_set = set(tr_ids)

        def _xorr_dispatch(g: PolicyGenome, ids: Sequence[str]) -> Dict:
            return ev_xorr_tr(g, ids) if all(i in tr_set for i in ids) else ev_xorr_va(g, ids)

        def _xorn_dispatch(g: PolicyGenome, ids: Sequence[str]) -> Dict:
            return ev_xorn_tr(g, ids) if all(i in tr_set for i in ids) else ev_xorn_va(g, ids)

        def _prescreen(g: PolicyGenome, ids: Sequence[str]) -> Tuple[str, float]:
            sigs, ty = [], 0.0
            for iid in ids[:3]:
                gs, st = g.select_cascade_path(snaps[iid], allowed_max_pool=80)
                sigs.append(tuple(gs)); ty += st.get("exact_yield", 0.0)
            return (str((g.flags_key(), tuple(sigs))), ty)

        print(f"[E2-A] Running {N_SEEDS} seeds LinCascade-GP on Xorricane (NO_ROLE_INDICES)...")
        xorr_runs = []
        for s in range(N_SEEDS):
            r = run_cegis_nsga2_gp(
                mode="xnf", train_ids=tr_ids, eval_fn=_xorr_dispatch, val_ids=va_ids,
                pop_size=POP_SIZE, generations=GENS, seed=1100 + s,
                use_cegis=True, use_nsga2=True, use_parsimony=True,
                use_pheno_dedup=True, prescreen_fn=_prescreen, prescreen_k=3,
                allowed_feats=NO_ROLE_INDICES, pool_mode="lincascade",
                subset_per_gen=SUBSET_PER_GEN, baseline_times_by_id=xorr_def_tr["times_by_id"],
            )
            bg = PolicyGenome.from_dict(r["best_genome"])
            te_ev = ev_xorr_te(bg, te_ids)
            r["test_locked"] = {k: v for k, v in te_ev.items() if k not in ("times_by_id", "solved_by_id")}
            r["test_locked_times"] = [round(te_ev["times_by_id"][i], 5) for i in te_ids]
            r["test_locked_solved"] = [bool(te_ev["solved_by_id"][i]) for i in te_ids]
            xorr_runs.append(r)
            print(f"  Xorr Seed {s}: val={r['val_metrics']['par2']:.3f}s | test={te_ev['par2']:.3f}s ({sum(te_ev['solved_by_id'].values())}/{len(te_ids)}, confl={te_ev['med_conflicts']:.0f}, multi={te_ev['mean_n_multi']:.1f})")

        best_xorr = min(xorr_runs, key=lambda r: (r["val_metrics"]["par2"], -r["val_metrics"]["solve_rate"]))

        print(f"[E2-A] Running {N_SEEDS} seeds ReLin-SingleVar-GP on 2-Xornado...")
        xorn_runs = []
        for s in range(N_SEEDS):
            r = run_cegis_nsga2_gp(
                mode="2xornado", train_ids=tr_ids, eval_fn=_xorn_dispatch, val_ids=va_ids,
                pop_size=POP_SIZE, generations=GENS, seed=1200 + s,
                use_cegis=True, use_nsga2=True, use_parsimony=True,
                use_pheno_dedup=True, prescreen_fn=_prescreen, prescreen_k=3,
                allowed_feats=NO_ROLE_INDICES, pool_mode="relin_single",
                subset_per_gen=SUBSET_PER_GEN, baseline_times_by_id=xorn_def_tr["times_by_id"],
            )
            bg = PolicyGenome.from_dict(r["best_genome"])
            te_ev = ev_xorn_te(bg, te_ids)
            r["test_locked"] = {k: v for k, v in te_ev.items() if k not in ("times_by_id", "solved_by_id")}
            r["test_locked_times"] = [round(te_ev["times_by_id"][i], 5) for i in te_ids]
            r["test_locked_solved"] = [bool(te_ev["solved_by_id"][i]) for i in te_ids]
            xorn_runs.append(r)
            print(f"  2Xorn Seed {s}: val={r['val_metrics']['par2']:.3f}s | test={te_ev['par2']:.3f}s ({sum(te_ev['solved_by_id'].values())}/{len(te_ids)}, confl={te_ev['med_conflicts']:.0f})")

        best_xorn = min(xorn_runs, key=lambda r: (r["val_metrics"]["par2"], -r["val_metrics"]["solve_rate"]))

        import optuna
        optuna.logging.set_verbosity(optuna.logging.WARNING)
        tpe_g, tpe_v = None, float("inf")
        def _obj(trial):
            nonlocal tpe_g, tpe_v
            gt = PolicyGenome(
                mode="xnf", score_tree=GPNode("const", value=0.0), pol_tree=GPNode("const", value=1.0),
                pool_mode="static_single", gp_len=0,
                dh=trial.suggest_categorical("dh", list(XNF_DH_OPTS)),
                pp=trial.suggest_categorical("pp", list(XNF_PP_OPTS)),
                ip=trial.suggest_categorical("ip", list(XNF_IP_OPTS)),
                po=trial.suggest_categorical("po", list(XNF_PO_OPTS)),
                rh=trial.suggest_categorical("rh", list(XNF_RH_OPTS)),
                use_lgj=trial.suggest_categorical("use_lgj", [True, False]),
            )
            ev = ev_xorr_va(gt, va_ids)
            if ev["par2"] < tpe_v:
                tpe_v, tpe_g = ev["par2"], gt
            return ev["par2"]
        optuna.create_study(direction="minimize", sampler=optuna.samplers.TPESampler(seed=77)).optimize(_obj, n_trials=6)
        xorr_tpe_te = ev_xorr_te(tpe_g, te_ids)
    finally:
        xorr.stop()
        xorn.stop()

    def _pen(ts, oks): return [t if o else 2.0 * T_CAP for t, o in zip(ts, oks)]
    wt_xorr = wilcoxon_paired(_pen(best_xorr["test_locked_times"], best_xorr["test_locked_solved"]), _pen(xorr_def_te["raw_times"], xorr_def_te["raw_solved"]))
    wt_tpe = wilcoxon_paired(_pen(best_xorr["test_locked_times"], best_xorr["test_locked_solved"]), _pen([xorr_tpe_te["times_by_id"][i] for i in te_ids], [xorr_tpe_te["solved_by_id"][i] for i in te_ids]))
    wt_xorn = wilcoxon_paired(_pen(best_xorn["test_locked_times"], best_xorn["test_locked_solved"]), _pen(xorn_def_te["raw_times"], xorn_def_te["raw_solved"]))

    def _pack(ev, ids):
        ts = [ev["times_by_id"][i] for i in ids]; ok = [ev["solved_by_id"][i] for i in ids]
        return {
            "n_instances": len(ids), "n_solved": int(sum(ok)), "solve_rate": round(sum(ok)/len(ids), 4),
            "par2": round(ev["par2"], 4), "par2_ci95": [round(x, 4) for x in bootstrap_ci(_pen(ts, ok))],
            "med_conflicts": ev["med_conflicts"], "mean_overhead_s": round(ev.get("mean_overhead_s", 0.0), 4),
            "mean_n_multi": round(ev.get("mean_n_multi", 0.0), 2),
            "cactus": cactus_points(ts, ok, float(T_CAP)),
        }

    out = {
        "experiment": "e2a_published_benchmark_a_lincascade",
        "t_cap_s": T_CAP,
        "splits": {"train": tr_ids, "validation": va_ids, "test_locked": te_ids},
        "summary": {
            "Xorricane-Default": _pack(xorr_def_te, te_ids),
            "Xorricane-OptunaTPE-Flags": _pack(xorr_tpe_te, te_ids),
            "LinCascade-GP-Xorricane": _pack({"times_by_id": dict(zip(te_ids, best_xorr["test_locked_times"])), "solved_by_id": dict(zip(te_ids, best_xorr["test_locked_solved"])), "par2": best_xorr["test_locked"]["par2"], "med_conflicts": best_xorr["test_locked"]["med_conflicts"], "mean_overhead_s": best_xorr["test_locked"]["mean_overhead_s"], "mean_n_multi": best_xorr["test_locked"]["mean_n_multi"]}, te_ids),
            "2-Xornado-Default": _pack(xorn_def_te, te_ids),
            "ReLin-GP-2Xornado": _pack({"times_by_id": dict(zip(te_ids, best_xorn["test_locked_times"])), "solved_by_id": dict(zip(te_ids, best_xorn["test_locked_solved"])), "par2": best_xorn["test_locked"]["par2"], "med_conflicts": best_xorn["test_locked"]["med_conflicts"], "mean_overhead_s": best_xorn["test_locked"]["mean_overhead_s"], "mean_n_multi": 0.0}, te_ids),
        },
        "xorr_runs": xorr_runs,
        "xorn_runs": xorn_runs,
        "best_xorr_genome": best_xorr["best_genome"],
        "best_xorn_genome": best_xorn["best_genome"],
        "optuna_best_genome": tpe_g.to_dict(),
        "stats": {"lincascade_vs_xorr_default": wt_xorr, "lincascade_vs_optuna_tpe": wt_tpe, "relin_vs_2xornado_default": wt_xorn},
        "amortization_xorr": amortization_breakeven(best_xorr["offline_elapsed_s"], xorr_def_te["par2"], best_xorr["test_locked"]["par2"]),
        "amortization_xorn": amortization_breakeven(best_xorn["offline_elapsed_s"], xorn_def_te["par2"], best_xorn["test_locked"]["par2"]),
        "elapsed_s": round(time.perf_counter() - t0, 2),
    }
    out_p = ROOT / "results" / "raw_json" / "e2_benchmark_a.json"
    out_p.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"[E2-A] DONE in {out['elapsed_s']}s -> {out_p}")


if __name__ == "__main__":
    main()
