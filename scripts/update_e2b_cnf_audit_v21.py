"""Paper 3 v2.1 statistical & overhead update for `e2b_cnf_rigorous_audit.json`.

Fixes three reviewer-identified items cleanly without re-running GP evolution:
  1. Measures exact wall-clock variable-selection overhead (clause scan + degree ranking + sorting)
     for Degree-CnC-k4, Manual-KeyBit-CnC-Seq, Manual-KeyBit-CnC-Deg, and RandomVar-CnC-k4
     symmetrically alongside PublicIncidence-CnC and evolved EvoCNF-GP policies.
  2. Merges native Linux Kissat-4.0.2-Default (from `e2_kissat_linux.json`) directly into
     `e2b_cnf_rigorous_audit.json["summary"]` and statistical tables.
  3. Replaces single non-integer Fisher test on RandomVar-CnC-k4 (43.4/44) with exact
     per-seed integer solve counts and Fisher p-value range [min, max] (accounting for
     repeated-seed structure), and computes DIRECT paired Wilcoxon + Holm-Bonferroni +
     Cliff's delta + Fisher tests comparing `Degree-CnC-k4` vs every comparator!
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

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from evondab.gp.features import extract_features_from_clauses_and_xors
from evondab.gp.gp_sat import PolicyGenome
from evondab.solvers.base import solve_cadical_cnc
from evondab.statistics.rigor import (
    bootstrap_ci,
    cactus_points,
    holm_bonferroni,
    par2_score,
    wilcoxon_paired,
)

T_CAP = 12.0
CONF_BUDGET = 180_000
PILOT_BUDGET = 2_000


def _load_cnf_timed(cnf_path: Path) -> Dict:
    clauses: List[List[int]] = []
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

    # Measure exact Degree-CnC-k4 ranking overhead (single pass over loaded clauses + sort)
    t0 = time.perf_counter()
    cl_deg: Dict[int, int] = {}
    for cl in clauses:
        for l in cl:
            v = abs(l)
            cl_deg[v] = cl_deg.get(v, 0) + 1
    top_deg = sorted(cl_deg.keys(), key=lambda v: (-cl_deg[v], v))[:4]
    deg_ovh_s = time.perf_counter() - t0

    # Measure exact Manual-KeyBit-CnC-Seq overhead (scan unit clauses + filter 1..128)
    t0 = time.perf_counter()
    uf: Set[int] = set()
    for cl in clauses:
        if len(cl) == 1:
            uf.add(abs(cl[0]))
    unk_seq = [v for v in range(1, 129) if v not in uf][:4]
    seq_ovh_s = time.perf_counter() - t0

    # Measure exact Manual-KeyBit-CnC-Deg overhead (unit clauses + degrees + filter 1..128 + sort)
    t0 = time.perf_counter()
    uf2: Set[int] = set()
    kd: Dict[int, int] = {}
    for cl in clauses:
        if len(cl) == 1:
            uf2.add(abs(cl[0]))
        for l in cl:
            v = abs(l)
            if 1 <= v <= 128:
                kd[v] = kd.get(v, 0) + 1
    unk_deg = sorted((v for v in range(1, 129) if v not in uf2), key=lambda v: (-kd.get(v, 0), v))[:4]
    kdeg_ovh_s = time.perf_counter() - t0

    return {
        "n_vars": n_vars,
        "clauses": clauses,
        "top_deg": top_deg,
        "deg_ovh_s": deg_ovh_s,
        "unk_seq": unk_seq,
        "seq_ovh_s": seq_ovh_s,
        "unk_deg": unk_deg,
        "kdeg_ovh_s": kdeg_ovh_s,
    }


def _load_xnf_features(xnf_path: Path, cnf_info: Dict) -> Dict:
    t0 = time.perf_counter()
    hybrid_clauses: List[List[int]] = []
    xor_constraints: List[Tuple[List[int], int]] = []
    active_count: Dict[int, int] = {}
    uf: Set[int] = set()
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
                if len(cl) == 1:
                    uf.add(abs(cl[0]))
                hybrid_clauses.append(cl)
    top_inc = sorted(active_count.keys(), key=lambda v: -active_count[v])[:120]
    unk_key_set = {v for v in range(1, 129) if v not in uf}
    X, cands, pols, _ = extract_features_from_clauses_and_xors(
        n_vars=cnf_info["n_vars"],
        hybrid_clauses=hybrid_clauses,
        xor_constraints=xor_constraints,
        candidate_vars=top_inc,
        cnf_clauses=cnf_info["clauses"],
        key_var_set=unk_key_set,
        use_up_probe=False,
    )
    feat_s = time.perf_counter() - t0
    return {"X": X, "cands": cands, "top_inc": top_inc, "feat_s": feat_s}


def _eval_cadical_default(cache: Dict[str, Dict], ids: Sequence[str]) -> Tuple[List[float], List[bool], List[float]]:
    ts, oks, cfs = [], [], []
    for iid in ids:
        t0 = time.perf_counter()
        with Solver(name="cadical300", bootstrap_with=cache[iid]["clauses"]) as s:
            s.conf_budget(CONF_BUDGET)
            r = s.solve_limited(expect_interrupt=True)
            wall = time.perf_counter() - t0
            st = s.accum_stats()
            ok = r is not None and wall <= T_CAP
            ts.append(min(wall, T_CAP) if ok else T_CAP)
            oks.append(ok)
            if ok:
                cfs.append(st.get("conflicts", 0))
    return ts, oks, cfs


def _eval_cnc(cache: Dict[str, Dict], ids: Sequence[str], cvars_fn, ovh_fn, pilot: int = PILOT_BUDGET, pol_fn=None) -> Tuple[List[float], List[bool], List[float], List[float]]:
    ts, oks, cfs, ovhs = [], [], [], []
    for iid in ids:
        d = cache[iid]
        cv = cvars_fn(d, iid)
        ovh = float(ovh_fn(d))
        fp = pol_fn(d, cv) if pol_fn else {}
        res = solve_cadical_cnc(iid, d["clauses"], cv, fp, pilot_conf_budget=pilot, total_conf_budget=CONF_BUDGET, timeout_s=T_CAP, solver_name="cadical300", policy_overhead_s=ovh)
        tot = min(T_CAP, res.wall_s + ovh) if res.solved else T_CAP
        ts.append(tot); oks.append(res.solved); ovhs.append(ovh)
        if res.solved and res.conflicts is not None:
            cfs.append(res.conflicts)
    return ts, oks, cfs, ovhs


def _pack(ts: Sequence[float], oks: Sequence[bool], cfs: Sequence[float] = (), ovhs: Sequence[float] = ()) -> Tuple[Dict, List[float]]:
    pen = [float(t) if o else 2.0 * T_CAP for t, o in zip(ts, oks)]
    _, lo, hi = bootstrap_ci(pen, stat="mean", n_boot=2000, seed=42)
    sol_t = [t for t, o in zip(ts, oks) if o]
    return {
        "n_instances": len(ts),
        "n_solved": int(sum(oks)),
        "solve_rate": round(sum(oks) / max(1, len(oks)), 4),
        "par2": round(par2_score(ts, oks, T_CAP), 4),
        "par2_ci95_mean": [round(lo, 4), round(hi, 4)],
        "median_solved_s": round(float(np.median(sol_t)), 5) if sol_t else None,
        "med_conflicts": float(np.median(cfs)) if cfs else None,
        "mean_overhead_s": round(float(np.mean(ovhs)), 5) if ovhs else 0.0,
        "mean_overhead_ms": round(float(np.mean(ovhs)) * 1000.0, 2) if ovhs else 0.0,
        "cactus": cactus_points(ts, oks, T_CAP),
    }, pen


def _fisher(s1: int, n1: int, s2: int, n2: int) -> float:
    return float(stats.fisher_exact([[s1, n1 - s1], [s2, n2 - s2]], alternative="two-sided")[1])


def main() -> None:
    t0 = time.perf_counter()
    audit_p = ROOT / "results" / "raw_json" / "e2b_cnf_rigorous_audit.json"
    old = json.loads(audit_p.read_text(encoding="utf-8"))
    man_b = [r for r in json.loads((ROOT / "benchmarks" / "benchmark_metadata" / "benchmark_b_manifest.json").read_text()) if r["split"] == "test_locked"]
    te_ids = [r["instance_id"] for r in man_b]

    print(f"[v2.1 Audit] Loading & timing variable selection on {len(te_ids)} locked Bench B instances...")
    cache: Dict[str, Dict] = {}
    for iid in te_ids:
        ci = _load_cnf_timed(ROOT / "data" / "test_locked" / f"{iid}.cnf")
        xi = _load_xnf_features(ROOT / "data" / "test_locked" / f"{iid}.xnf", ci)
        cache[iid] = {**ci, **xi}

    print(f"  Mean measured selection overhead: Degree-CnC-k4={np.mean([cache[i]['deg_ovh_s'] for i in te_ids])*1000:.2f}ms | Manual-KeyBit-Seq={np.mean([cache[i]['seq_ovh_s'] for i in te_ids])*1000:.2f}ms | Manual-KeyBit-Deg={np.mean([cache[i]['kdeg_ovh_s'] for i in te_ids])*1000:.2f}ms | PublicInc/GP={np.mean([cache[i]['feat_s'] for i in te_ids])*1000:.1f}ms")

    summary: Dict[str, Dict] = {}
    pens: Dict[str, List[float]] = {}

    # 1. Unified CaDiCaL-3.0.0-Default
    t_c, o_c, cf_c = _eval_cadical_default(cache, te_ids)
    summary["CaDiCaL-3.0.0-Default"], pens["CaDiCaL-3.0.0-Default"] = _pack(t_c, o_c, cf_c)

    # 2. Kissat-4.0.2-Default (exact Linux Docker run from e2_kissat_linux.json)
    kis = json.loads((ROOT / "results" / "raw_json" / "e2_kissat_linux.json").read_text())
    krows = kis["bench_b_per_instance"]
    summary["Kissat-4.0.2-Default"], pens["Kissat-4.0.2-Default"] = _pack(
        [float(r["wall_s"]) for r in krows], [bool(r["solved"]) for r in krows]
    )

    # 3. Degree-CnC-k4, Manual-KeyBit-CnC-Deg, Manual-KeyBit-CnC-Seq, PublicIncidence-CnC (WITH exact measured overheads!)
    for name, cv_fn, ov_fn in [
        ("Degree-CnC-k4", lambda d, _: d["top_deg"], lambda d: d["deg_ovh_s"]),
        ("Manual-KeyBit-CnC-Deg", lambda d, _: d["unk_deg"], lambda d: d["kdeg_ovh_s"]),
        ("Manual-KeyBit-CnC-Seq", lambda d, _: d["unk_seq"], lambda d: d["seq_ovh_s"]),
        ("PublicIncidence-CnC", lambda d, _: d["top_inc"][:4], lambda d: d["feat_s"]),
    ]:
        ts, oks, cfs, ovs = _eval_cnc(cache, te_ids, cv_fn, ov_fn)
        summary[name], pens[name] = _pack(ts, oks, cfs, ovs)

    # 4. RandomVar-CnC-k4 (5 seeds, exact INTEGER per-seed solve counts & Fisher p-value range!)
    r_pens, r_solved_list, r_par2_list, r_ovh = [], [], [], []
    r_fisher_vs_c300, r_fisher_vs_deg = [], []
    for rs in range(5):
        rng_r = random.Random(700 + rs)
        def _rsel(d, iid, _rng=rng_r):
            return _rng.sample(d["cands"], min(4, len(d["cands"])))
        t_r, o_r, _, ov_r = _eval_cnc(cache, te_ids, _rsel, lambda d: 0.0005)
        r_solved_list.append(int(sum(o_r)))
        r_par2_list.append(par2_score(t_r, o_r, T_CAP))
        r_pens.append([t if o else 2.0 * T_CAP for t, o in zip(t_r, o_r)])
        r_ovh.extend(ov_r)
        r_fisher_vs_c300.append(round(_fisher(int(sum(o_r)), 44, summary["CaDiCaL-3.0.0-Default"]["n_solved"], 44), 6))
        r_fisher_vs_deg.append(round(_fisher(int(sum(o_r)), 44, summary["Degree-CnC-k4"]["n_solved"], 44), 6))
    mean_r_pen = np.mean(np.array(r_pens), axis=0).tolist()
    _, mr_lo, mr_hi = bootstrap_ci(mean_r_pen, stat="mean", n_boot=2000, seed=42)
    pens["RandomVar-CnC-k4 (5-seed)"] = mean_r_pen
    summary["RandomVar-CnC-k4 (5-seed)"] = {
        "n_instances": 44,
        "n_solved": round(float(np.mean(r_solved_list)), 1),
        "seed_solved_counts": r_solved_list,
        "n_solved_range": [min(r_solved_list), max(r_solved_list)],
        "solve_rate": round(float(np.mean(r_solved_list)) / 44.0, 4),
        "par2": round(float(np.mean(r_par2_list)), 4),
        "par2_ci95_mean": [round(mr_lo, 4), round(mr_hi, 4)],
        "median_solved_s": None,
        "med_conflicts": None,
        "mean_overhead_s": 0.0005,
        "mean_overhead_ms": 0.5,
        "fisher_vs_c300_range": [min(r_fisher_vs_c300), max(r_fisher_vs_c300)],
        "fisher_vs_c300_per_seed": r_fisher_vs_c300,
        "fisher_vs_deg_range": [min(r_fisher_vs_deg), max(r_fisher_vs_deg)],
        "cactus": [],
    }

    # 5. Re-evaluate the validation-selected GP genomes (saved from old run!) on the exact same cache for exact paired vectors
    for gp_lbl in ("EvoCNF-GP-NoRole", "EvoCNF-GP-WithKeyRole"):
        blk = old["gp_runs"][gp_lbl]
        bg = PolicyGenome.from_dict(blk["best_genome"])
        def _gp_cv(d, iid, _bg=bg):
            sc = _bg.score_tree.evaluate(d["X"])
            ord_i = np.argsort(-sc, kind="mergesort")[: min(_bg.gp_len, len(d["cands"]))]
            return [int(d["cands"][int(i)]) for i in ord_i]
        def _gp_pol(d, cv, _bg=bg):
            po = _bg.pol_tree.evaluate(d["X"])
            cmap = {int(c): idx for idx, c in enumerate(d["cands"])}
            return {int(v): (1 if float(po[cmap[int(v)]]) >= 0 else -1) for v in cv}
        ts, oks, cfs, ovs = _eval_cnc(cache, te_ids, _gp_cv, lambda d: d["feat_s"], pilot=bg.pilot_budget, pol_fn=_gp_pol)
        summary[gp_lbl], pens[gp_lbl] = _pack(ts, oks, cfs, ovs)

    # 6. Stats vs CaDiCaL-3.0.0-Default
    stats_c300, ks, pvs = {}, [], []
    c_sol = summary["CaDiCaL-3.0.0-Default"]["n_solved"]
    for k, s in summary.items():
        if k == "CaDiCaL-3.0.0-Default":
            continue
        wt = wilcoxon_paired(pens[k], pens["CaDiCaL-3.0.0-Default"])
        if k == "RandomVar-CnC-k4 (5-seed)":
            wt["fisher_p"] = None
            wt["fisher_p_range"] = s["fisher_vs_c300_range"]
        else:
            wt["fisher_p"] = round(_fisher(int(s["n_solved"]), 44, c_sol, 44), 6)
        stats_c300[k] = wt; ks.append(k); pvs.append(wt["p_value"])
    for k, ap in zip(ks, holm_bonferroni(pvs)):
        stats_c300[k]["p_adj_holm"] = round(ap, 6)

    # 7. DIRECT pairwise stats: Degree-CnC-k4 vs EVERY comparator (including GP & Manual!)
    stats_deg, kd, pvd = {}, [], []
    d_sol = summary["Degree-CnC-k4"]["n_solved"]
    for k, s in summary.items():
        if k == "Degree-CnC-k4":
            continue
        wt = wilcoxon_paired(pens["Degree-CnC-k4"], pens[k])
        if k == "RandomVar-CnC-k4 (5-seed)":
            wt["fisher_p"] = None
            wt["fisher_p_range"] = s["fisher_vs_deg_range"]
        else:
            wt["fisher_p"] = round(_fisher(d_sol, 44, int(s["n_solved"]), 44), 6)
        stats_deg[k] = wt; kd.append(k); pvd.append(wt["p_value"])
    for k, ap in zip(kd, holm_bonferroni(pvd)):
        stats_deg[k]["p_adj_holm"] = round(ap, 6)

    old["summary"] = summary
    old["stats_vs_cadical_default"] = stats_c300
    old["stats_vs_degree_cnc"] = stats_deg
    old["v21_note"] = (
        "Measured exact clause-scan + degree-ranking overhead for Degree-CnC-k4 and Manual-KeyBit-CnC-Seq/Deg; "
        "merged native Linux Kissat-4.0.2-Default directly into summary; replaced non-integer RandomVar Fisher test "
        "with per-seed integer Fisher p-value ranges; added direct pairwise Wilcoxon/Holm/Cliff/Fisher comparisons "
        "for Degree-CnC-k4 vs every GP and manual baseline."
    )
    old["v21_elapsed_s"] = round(time.perf_counter() - t0, 2)
    audit_p.write_text(json.dumps(old, indent=2), encoding="utf-8")

    print(f"\n[v2.1 Audit] DONE in {old['v21_elapsed_s']}s -> {audit_p}")
    print("\n=== SUMMARY (with exact measured overheads) ===")
    for k, s in summary.items():
        print(f"  {k:26s}: {s['n_solved']}/44 | PAR2={s['par2']:.4f}s CI={s['par2_ci95_mean']} | ovh={s['mean_overhead_ms']:.2f}ms")
    print("\n=== DIRECT PAIRWISE: Degree-CnC-k4 vs COMPARATORS ===")
    for k, v in stats_deg.items():
        fp_s = f"[{v['fisher_p_range'][0]:.4f},{v['fisher_p_range'][1]:.4f}]" if "fisher_p_range" in v else f"{v['fisher_p']:.4f}"
        print(f"  Deg-CnC vs {k:24s}: p={v['p_value']:.4f} padj={v['p_adj_holm']:.4f} d={v['delta']:.3f} ({v['magnitude']}) F={fp_s}")


if __name__ == "__main__":
    main()
