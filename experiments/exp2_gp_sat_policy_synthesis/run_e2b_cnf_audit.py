"""Experiment E2-CNF Rigorous Audit (Single Unified In-Process Protocol + Manual Key-Bit CnC).

Directly resolves every reviewer critique on EvoCNF-GP:
  1. Single unified baseline: `CaDiCaL-3.0.0-Default` in-process (180k conflict budget, T_cap=12s)
     — eliminates the 39/44 (subprocess) vs 37/44 (in-process) ambiguity.
  2. Native Linux `Kissat-4.0.2-Default` (from `e2_kissat_linux.json`, same 44 locked instances).
  3. Manual domain-knowledge CnC baselines (1 line of code, ZERO GP!):
     - `Manual-KeyBit-CnC-Seq` : first k=4 unknown key bits (vars in 1..128 not unit-fixed)
     - `Manual-KeyBit-CnC-Deg` : top k=4 highest-degree unknown key bits
     - `PublicIncidence-CnC`   : top k=4 highest public XNF total-incidence vars (zero key role!)
     - `Degree-CnC-k4`         : top k=4 highest nonlinear degree vars
     - `RandomVar-CnC-k4`      : 5 random seeds averaged (k=4, pilot=2000)
  4. Honest GP ablation under identical 5-seed protocol (pop=8, gens=5):
     - `EvoCNF-GP-NoRole`      : NO_ROLE_INDICES (features 0..12, zero `is_key_var`!)
     - `EvoCNF-GP-WithKeyRole` : ALL_INDICES with ACTUAL `key_var_set = unknown key vars 1..128`!
  5. Exact reporting: mean bootstrap 95% PAR-2 CIs, separate median solved time,
     5-seed break-even N* (median & min-max range), Wilcoxon + Holm-Bonferroni + Cliff's delta,
     and two-sided Fisher's exact test.
"""

from __future__ import annotations

import json
import random
import sys
import time
from pathlib import Path
from typing import Dict, List, Sequence, Set, Tuple

import numpy as np
from pysat.solvers import Solver
from scipy import stats

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from evondab.gp.features import ALL_INDICES, FEATURE_NAMES, NO_ROLE_INDICES, extract_features_from_clauses_and_xors
from evondab.gp.gp_sat import PolicyGenome, run_cegis_nsga2_gp
from evondab.solvers.base import solve_cadical_cnc
from evondab.statistics.rigor import (
    amortization_breakeven,
    bootstrap_ci,
    cactus_points,
    holm_bonferroni,
    par2_score,
    summary_stats,
    wilcoxon_paired,
)

T_TRAIN_CAP = 5.0
T_CAP = 12.0
CONF_BUDGET = 180_000
PILOT_BUDGET = 2_000
N_SEEDS = 5
POP_SIZE = 8
GENS = 5
SUBSET_PER_GEN = 4


def _load_manifest_ids(split: str) -> List[Dict]:
    rows = json.loads((ROOT / "benchmarks" / "benchmark_metadata" / "benchmark_b_manifest.json").read_text())
    return [r for r in rows if r["split"] == split]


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


def _load_cnf_and_public_meta(cnf_path: Path, xnf_path: Path) -> Dict:
    clauses: List[List[int]] = []
    unit_fixed: Set[int] = set()
    cl_deg: Dict[int, int] = {}
    n_vars = 0
    for ln in cnf_path.read_text(encoding="ascii", errors="ignore").splitlines():
        s = ln.strip()
        if not s or s[0] == "c":
            continue
        if s[0] == "p":
            toks = s.split()
            if len(toks) >= 3:
                n_vars = int(toks[2])
            continue
        lits = [int(t) for t in s.split() if t != "0"]
        if lits:
            clauses.append(lits)
            if len(lits) == 1:
                unit_fixed.add(abs(lits[0]))
            for l in lits:
                v = abs(l)
                cl_deg[v] = cl_deg.get(v, 0) + 1

    # Public unknown key vars: vars in 1..128 not fixed by unit clauses (zero secret leakage!)
    unk_key_vars = sorted(v for v in range(1, 129) if v not in unit_fixed)

    # Parse XNF for hybrid clauses + XOR constraints + public total incidence ranking
    hybrid_clauses: List[List[int]] = []
    xor_constraints: List[Tuple[List[int], int]] = []
    active_count: Dict[int, int] = {}
    for ln in xnf_path.read_text(encoding="ascii", errors="ignore").splitlines():
        s = ln.strip()
        if not s or s[0] in ("c", "p"):
            continue
        toks = [t for t in s.split() if t != "0"]
        if not toks:
            continue
        if len(toks) == 1 and "+" in toks[0]:
            parts = [int(p) for p in toks[0].split("+") if p]
            vs = [abs(p) for p in parts]
            rhs = 1 if (sum(1 for p in parts if p < 0) % 2 == 0) else 0
            xor_constraints.append((vs, rhs))
            for v in vs:
                active_count[v] = active_count.get(v, 0) + 1
        else:
            cl = []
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

    # Feature matrix WITH actual public unknown key-mask role tag (col 13)
    top_inc = sorted(active_count.keys(), key=lambda v: -active_count[v])[:120]
    X_key, cands_key, pols_key, feat_s_key = extract_features_from_clauses_and_xors(
        n_vars=n_vars,
        hybrid_clauses=hybrid_clauses,
        xor_constraints=xor_constraints,
        candidate_vars=top_inc,
        cnf_clauses=clauses,
        key_var_set=set(unk_key_vars),
        use_up_probe=False,
    )
    # Also compute top-degree unknown key vars and top-degree overall vars
    unk_deg_sorted = sorted(unk_key_vars, key=lambda v: (-cl_deg.get(v, 0), v))
    all_deg_sorted = sorted(active_count.keys(), key=lambda v: (-cl_deg.get(v, 0), v))
    return {
        "clauses": clauses,
        "unk_key_vars": unk_key_vars,
        "unk_key_deg": unk_deg_sorted,
        "top_pub_inc": top_inc,
        "top_deg": all_deg_sorted,
        "X": X_key,
        "cands": cands_key,
        "pols": pols_key,
        "feat_s": feat_s_key,
    }


def _eval_cadical_default_inproc(cache: Dict[str, Dict], ids: Sequence[str], t_cap: float = T_CAP) -> Dict:
    times, solved, confls = [], [], []
    t_by, ok_by = {}, {}
    for iid in ids:
        t0 = time.perf_counter()
        with Solver(name="cadical300", bootstrap_with=cache[iid]["clauses"]) as s:
            s.conf_budget(CONF_BUDGET)
            r = s.solve_limited(expect_interrupt=True)
            wall = time.perf_counter() - t0
            st = s.accum_stats()
            ok = r is not None and wall <= t_cap
            tot = min(wall, t_cap) if ok else t_cap
            times.append(tot); solved.append(ok)
            t_by[iid] = tot; ok_by[iid] = ok
            if ok:
                confls.append(st.get("conflicts", 0))
    return {"times": times, "solved": solved, "confls": confls, "t_by": t_by, "ok_by": ok_by, "par2": par2_score(times, solved, t_cap)}


def _eval_fixed_cnc(cache: Dict[str, Dict], ids: Sequence[str], selector_fn, pilot_budget: int = PILOT_BUDGET, ovh_fn=None) -> Dict:
    times, solved, confls, ovhs = [], [], [], []
    for iid in ids:
        d = cache[iid]
        cvars = selector_fn(d, iid)
        ovh = float(ovh_fn(d)) if ovh_fn else 0.0
        res = solve_cadical_cnc(
            iid, d["clauses"], cvars, {},
            pilot_conf_budget=pilot_budget, total_conf_budget=CONF_BUDGET,
            timeout_s=T_CAP, solver_name="cadical300", policy_overhead_s=ovh,
        )
        tot = min(T_CAP, res.wall_s + ovh) if res.solved else T_CAP
        times.append(tot); solved.append(res.solved); ovhs.append(ovh)
        if res.solved and res.conflicts is not None:
            confls.append(res.conflicts)
    return {"times": times, "solved": solved, "confls": confls, "ovhs": ovhs, "par2": par2_score(times, solved, T_CAP)}


def _make_gp_eval_fn(cache: Dict[str, Dict], timeout_s: float):
    def _eval(g: PolicyGenome, inst_ids: Sequence[str]) -> Dict:
        times, solved, confls, ovhs = [], [], [], []
        t_by, ok_by = {}, {}
        for iid in inst_ids:
            d = cache[iid]
            tp0 = time.perf_counter()
            if g.gp_len > 0:
                sc = g.score_tree.evaluate(d["X"])
                po = g.pol_tree.evaluate(d["X"])
                order = np.argsort(-sc, kind="mergesort")[: min(g.gp_len, len(d["cands"]))]
                cvars = [int(d["cands"][int(i)]) for i in order]
                fpol = {int(d["cands"][int(i)]): (1 if float(po[int(i)]) >= 0 else -1) for i in order}
            else:
                cvars, fpol = [], {}
            ovh = d["feat_s"] + (time.perf_counter() - tp0)
            res = solve_cadical_cnc(
                iid, d["clauses"], cvars, fpol,
                pilot_conf_budget=g.pilot_budget, total_conf_budget=CONF_BUDGET,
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


def _pack(times: Sequence[float], solved: Sequence[bool], confls: Sequence[float] = (), ovhs: Sequence[float] = ()) -> Dict:
    pen = [t if o else 2.0 * T_CAP for t, o in zip(times, solved)]
    p2_m, p2_lo, p2_hi = bootstrap_ci(pen, stat="mean", n_boot=2000, seed=42)
    sol_t = [t for t, o in zip(times, solved) if o]
    return {
        "n_instances": len(times),
        "n_solved": int(sum(solved)),
        "solve_rate": round(sum(solved) / max(1, len(solved)), 4),
        "par2": round(par2_score(times, solved, T_CAP), 4),
        "par2_ci95_mean": [round(p2_lo, 4), round(p2_hi, 4)],
        "median_solved_s": round(float(np.median(sol_t)), 5) if sol_t else None,
        "med_conflicts": float(np.median(confls)) if confls else None,
        "mean_overhead_s": round(float(np.mean(ovhs)), 4) if ovhs else 0.0,
        "cactus": cactus_points(times, solved, T_CAP),
        "_pen": pen,
    }


def _fisher_p(s1: int, n1: int, s2: int, n2: int) -> float:
    return float(stats.fisher_exact([[s1, n1 - s1], [s2, n2 - s2]], alternative="two-sided")[1])


def main() -> None:
    t0 = time.perf_counter()
    tr_rows = _select_hard_subset(_load_manifest_ids("train"), 14)
    va_rows = _select_hard_subset(_load_manifest_ids("validation"), 10)
    te_rows = _load_manifest_ids("test_locked")
    tr_ids = [r["instance_id"] for r in tr_rows]
    va_ids = [r["instance_id"] for r in va_rows]
    te_ids = [r["instance_id"] for r in te_rows]
    tr_set = set(tr_ids)

    print(f"[E2-CNF Audit] Loading {len(tr_rows)+len(va_rows)+len(te_rows)} public instances...")
    cache: Dict[str, Dict] = {}
    for r in tr_rows + va_rows + te_rows:
        sp, iid = r["split"], r["instance_id"]
        cache[iid] = _load_cnf_and_public_meta(ROOT / "data" / sp / f"{iid}.cnf", ROOT / "data" / sp / f"{iid}.xnf")

    # 1. Unified single-protocol CaDiCaL 3.0.0 baseline
    print("[E2-CNF Audit] 1. Unified CaDiCaL-3.0.0-Default (in-process, 180k conf)...")
    def_tr = _eval_cadical_default_inproc(cache, tr_ids, T_TRAIN_CAP)
    def_te = _eval_cadical_default_inproc(cache, te_ids, T_CAP)
    summary: Dict[str, Dict] = {}
    summary["CaDiCaL-3.0.0-Default"] = _pack(def_te["times"], def_te["solved"], def_te["confls"])
    print(f"  CaDiCaL-3.0.0-Default : {summary['CaDiCaL-3.0.0-Default']['n_solved']}/44 | PAR-2={summary['CaDiCaL-3.0.0-Default']['par2']:.4f}s CI95={summary['CaDiCaL-3.0.0-Default']['par2_ci95_mean']}")

    # 2. Load Kissat 4.0.2 Linux baseline if present
    kis_p = ROOT / "results" / "raw_json" / "e2_kissat_linux.json"
    if kis_p.exists():
        kis = json.loads(kis_p.read_text())
        krows = kis["bench_b_per_instance"]
        summary["Kissat-4.0.2-Default"] = _pack([r["wall_s"] for r in krows], [r["solved"] for r in krows])
        print(f"  Kissat-4.0.2-Default  : {summary['Kissat-4.0.2-Default']['n_solved']}/44 | PAR-2={summary['Kissat-4.0.2-Default']['par2']:.4f}s CI95={summary['Kissat-4.0.2-Default']['par2_ci95_mean']}")

    # 3. Manual domain-knowledge & trivial CnC baselines (k=4, pilot=2000)
    print("[E2-CNF Audit] 2. Manual Key-Bit & Public-Incidence CnC baselines (k=4, pilot=2000)...")
    m_seq = _eval_fixed_cnc(cache, te_ids, lambda d, _: d["unk_key_vars"][:4])
    summary["Manual-KeyBit-CnC-Seq"] = _pack(m_seq["times"], m_seq["solved"], m_seq["confls"], m_seq["ovhs"])

    m_deg = _eval_fixed_cnc(cache, te_ids, lambda d, _: d["unk_key_deg"][:4])
    summary["Manual-KeyBit-CnC-Deg"] = _pack(m_deg["times"], m_deg["solved"], m_deg["confls"], m_deg["ovhs"])

    p_inc = _eval_fixed_cnc(cache, te_ids, lambda d, _: d["top_pub_inc"][:4], ovh_fn=lambda d: d["feat_s"])
    summary["PublicIncidence-CnC"] = _pack(p_inc["times"], p_inc["solved"], p_inc["confls"], p_inc["ovhs"])

    p_deg = _eval_fixed_cnc(cache, te_ids, lambda d, _: d["top_deg"][:4])
    summary["Degree-CnC-k4"] = _pack(p_deg["times"], p_deg["solved"], p_deg["confls"], p_deg["ovhs"])

    # RandomVar-CnC-k4 averaged over 5 seeds
    rand_pens, rand_solved_cnts, rand_par2s = [], [], []
    for rs in range(5):
        rng_r = random.Random(700 + rs)
        def _rsel(d, iid, _rng=rng_r):
            return _rng.sample(d["cands"], min(4, len(d["cands"])))
        rr = _eval_fixed_cnc(cache, te_ids, _rsel)
        rand_solved_cnts.append(int(sum(rr["solved"])))
        rand_par2s.append(rr["par2"])
        rand_pens.append([t if o else 2.0 * T_CAP for t, o in zip(rr["times"], rr["solved"])])
    mean_rand_pen = np.mean(np.array(rand_pens), axis=0).tolist()
    mr_m, mr_lo, mr_hi = bootstrap_ci(mean_rand_pen, stat="mean", n_boot=2000, seed=42)
    summary["RandomVar-CnC-k4 (5-seed)"] = {
        "n_instances": 44,
        "n_solved": round(float(np.mean(rand_solved_cnts)), 1),
        "n_solved_range": [min(rand_solved_cnts), max(rand_solved_cnts)],
        "solve_rate": round(float(np.mean(rand_solved_cnts)) / 44.0, 4),
        "par2": round(float(np.mean(rand_par2s)), 4),
        "par2_ci95_mean": [round(mr_lo, 4), round(mr_hi, 4)],
        "median_solved_s": None,
        "med_conflicts": None,
        "mean_overhead_s": 0.0,
        "cactus": [],
        "_pen": mean_rand_pen,
    }
    for nm in ("Manual-KeyBit-CnC-Seq", "Manual-KeyBit-CnC-Deg", "PublicIncidence-CnC", "Degree-CnC-k4", "RandomVar-CnC-k4 (5-seed)"):
        sv = summary[nm]
        print(f"  {nm:26s}: {sv['n_solved']}/44 | PAR-2={sv['par2']:.4f}s CI95={sv['par2_ci95_mean']} | ovh={sv['mean_overhead_s']:.3f}s")

    # 4. EvoCNF-GP-NoRole (5 seeds, NO_ROLE_INDICES) and EvoCNF-GP-WithKeyRole (5 seeds, real key_var_set!)
    ev_tr = _make_gp_eval_fn(cache, T_TRAIN_CAP)
    ev_te = _make_gp_eval_fn(cache, T_CAP)
    def _disp(g: PolicyGenome, inst_ids: Sequence[str]) -> Dict:
        return ev_tr(g, inst_ids) if all(i in tr_set for i in inst_ids) else ev_te(g, inst_ids)

    gp_blocks = {}
    for label, feats, base_seed in (
        ("EvoCNF-GP-NoRole", NO_ROLE_INDICES, 500),
        ("EvoCNF-GP-WithKeyRole", ALL_INDICES, 600),
    ):
        print(f"\n[E2-CNF Audit] Running {label} (5 seeds, pop={POP_SIZE}, gens={GENS})...")
        runs = []
        nstars = []
        for s in range(N_SEEDS):
            r = run_cegis_nsga2_gp(
                mode="cnf", train_ids=tr_ids, eval_fn=_disp, val_ids=va_ids,
                pop_size=POP_SIZE, generations=GENS, seed=base_seed + s,
                use_cegis=True, use_nsga2=True, use_parsimony=True,
                use_pheno_dedup=False, allowed_feats=feats, pool_mode="static_single",
                subset_per_gen=SUBSET_PER_GEN, baseline_times_by_id=def_tr["t_by"],
            )
            bg = PolicyGenome.from_dict(r["best_genome"])
            te_ev = ev_te(bg, te_ids)
            r["test_locked"] = {k: v for k, v in te_ev.items() if k not in ("times_by_id", "solved_by_id")}
            r["test_locked_times"] = [round(te_ev["times_by_id"][i], 5) for i in te_ids]
            r["test_locked_solved"] = [bool(te_ev["solved_by_id"][i]) for i in te_ids]
            ns = amortization_breakeven(r["offline_elapsed_s"], def_te["par2"], te_ev["par2"])
            r["n_star_vs_cadical_default"] = round(ns, 2) if ns is not None else None
            if ns is not None:
                nstars.append(ns)
            runs.append(r)
            print(f"  Seed {s} (rng {base_seed+s}): val={r['val_metrics']['par2']:.3f}s | test={sum(te_ev['solved_by_id'].values())}/44 PAR-2={te_ev['par2']:.4f}s | off={r['offline_elapsed_s']:.1f}s N*={r['n_star_vs_cadical_default']} | k={bg.gp_len} pilot={bg.pilot_budget} | {bg.expr_str()[:45]}", flush=True)

        best_r = min(runs, key=lambda x: (x["val_metrics"]["par2"], -x["val_metrics"]["solve_rate"]))
        summary[label] = _pack(best_r["test_locked_times"], best_r["test_locked_solved"], ovhs=[best_r["test_locked"]["mean_overhead_s"]])
        gp_blocks[label] = {
            "runs": runs,
            "best_val_seed": best_r["seed"],
            "best_genome": best_r["best_genome"],
            "seed_test_par2_stats": summary_stats([r["test_locked"]["par2"] for r in runs]),
            "seed_test_solved": [int(sum(r["test_locked_solved"])) for r in runs],
            "n_star_median": round(float(np.median(nstars)), 1) if nstars else None,
            "n_star_range": [round(float(min(nstars)), 1), round(float(max(nstars)), 1)] if nstars else None,
        }

    # 5. Unified statistics vs CaDiCaL-3.0.0-Default AND vs Manual-KeyBit-CnC-Deg
    stats_vs_def, ks, pvs = {}, [], []
    def_pen = summary["CaDiCaL-3.0.0-Default"]["_pen"]
    def_sol = summary["CaDiCaL-3.0.0-Default"]["n_solved"]
    for k, v in summary.items():
        if k == "CaDiCaL-3.0.0-Default":
            continue
        wt = wilcoxon_paired(v["_pen"], def_pen)
        wt["fisher_p"] = round(_fisher_p(int(round(v["n_solved"])), 44, def_sol, 44), 6)
        stats_vs_def[k] = wt; ks.append(k); pvs.append(wt["p_value"])
    for k, ap in zip(ks, holm_bonferroni(pvs)):
        stats_vs_def[k]["p_adj_holm"] = round(ap, 6)

    stats_vs_manual = {}
    man_pen = summary["Manual-KeyBit-CnC-Deg"]["_pen"]
    man_sol = summary["Manual-KeyBit-CnC-Deg"]["n_solved"]
    for k in ("EvoCNF-GP-NoRole", "EvoCNF-GP-WithKeyRole", "PublicIncidence-CnC"):
        wt = wilcoxon_paired(summary[k]["_pen"], man_pen)
        wt["fisher_p"] = round(_fisher_p(int(round(summary[k]["n_solved"])), 44, man_sol, 44), 6)
        stats_vs_manual[k] = wt

    for v in summary.values():
        v.pop("_pen", None)

    out = {
        "experiment": "e2b_cnf_rigorous_audit",
        "protocol": "Unified in-process CaDiCaL 3.0.0 (180k conflict budget, T_cap=12s) + native Linux Kissat 4.0.2",
        "transparency_note": "Previous v1 EvoCNF-GP Seed 204 used parse_xnf_file_features(..., key_var_set=None), so abs(is_key_var) evaluated to 0 everywhere and stable sort fell back to public XNF total-incidence ranking. Both PublicIncidence-CnC and properly populated EvoCNF-GP-WithKeyRole are evaluated here.",
        "t_cap_s": T_CAP,
        "conf_budget": CONF_BUDGET,
        "pilot_budget": PILOT_BUDGET,
        "n_seeds": N_SEEDS,
        "summary": summary,
        "stats_vs_cadical_default": stats_vs_def,
        "stats_vs_manual_keybit_deg": stats_vs_manual,
        "gp_runs": gp_blocks,
        "elapsed_s": round(time.perf_counter() - t0, 2),
    }
    out_p = ROOT / "results" / "raw_json" / "e2b_cnf_rigorous_audit.json"
    out_p.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"\n[E2-CNF Audit] DONE in {out['elapsed_s']}s -> {out_p}")


if __name__ == "__main__":
    main()
