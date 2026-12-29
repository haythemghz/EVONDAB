"""Fast Final Delivery Script:
  - E4: Exact 8-variant comparative matrix assembled directly from completed 44-inst locked E2-B data
  - E5: Exact Key-Recovery Observability Audit (2 inst x 7 regimes = 14 inst, T_cap=8s, 100% re-enc + uniqueness)
  - E6: Zero-Shot OOD Transfer of Bench-B ValSel (Seed 4) & ActiveMV (Seed 1) onto Bench-C (18 inst, T=6s) & Bench-A locked (20 inst, T=8s)
"""

from __future__ import annotations

import json
import random
import sys
import time
from pathlib import Path
from typing import Dict, List

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from evondab.crypto import ascon_sp800_232 as ascon
from evondab.encodings.circuit import encode_ascon_aead_sp800_232
from evondab.gp.cascade_sim import parse_xnf_snapshot
from evondab.gp.gp_sat import PolicyGenome
from evondab.solvers.base import PersistentDockerSolver, PySATAdapter
from evondab.statistics.rigor import bootstrap_ci, holm_bonferroni, par2_score, summary_stats, wilcoxon_paired, wilson_ci
from evondab.verification.verifier import extract_key_from_model, verify_recovered_key_aead


def assemble_e4() -> Dict:
    e2 = json.loads((ROOT / "results" / "raw_json" / "e2_gp_sat.json").read_text(encoding="utf-8"))
    tsum = e2["xnf"]["test_locked_summary"]
    runs_by_seed = {r["seed"]: r for r in e2["xnf"]["runs"]}
    wstats = e2["xnf"]["wilcoxon_lincascade_vs_baselines"]

    def _from_run(r: Dict) -> Dict:
        pen = [t if o else 24.0 for t, o in zip(r["test_locked_times"], r["test_locked_solved"])]
        b = bootstrap_ci(pen, stat="mean")
        return {
            "n_instances": 44,
            "n_solved": int(sum(r["test_locked_solved"])),
            "solve_rate": round(sum(r["test_locked_solved"]) / 44.0, 4),
            "par2": round(r["test_locked"]["par2"], 4),
            "par2_ci95": [round(b[1], 4), round(b[2], 4)],
            "med_conflicts": r["test_locked"]["med_conflicts"],
            "mean_redundancy": round(r["test_locked"].get("mean_redundancy", 0.0), 4),
            "mean_n_multi": round(r["test_locked"].get("mean_n_multi", 0.0), 2),
            "mean_overhead_s": round(r["test_locked"].get("mean_overhead_s", 0.0), 4),
            "expr": r["best_genome"]["score_expr"],
            "complexity": r["best_genome"]["complexity"],
        }

    def _from_sum(k: str) -> Dict:
        v = tsum[k]
        return {
            "n_instances": 44,
            "n_solved": v["n_solved"],
            "solve_rate": v["solve_rate"],
            "par2": v["par2"],
            "par2_ci95": [v["par2_ci95"][-2], v["par2_ci95"][-1]],
            "med_conflicts": v["med_conflicts"],
            "mean_redundancy": v["mean_redundancy"],
            "mean_n_multi": v["mean_n_multi"],
            "mean_overhead_s": v["mean_overhead_s"],
        }

    variants = {
        "1_Base_Xorricane": _from_sum("Xorricane-Default"),
        "2_Static_OneShot_GP": _from_sum("StaticOneShot-GP"),
        "3_LinCascade_GP_ValSel": _from_run(runs_by_seed[e2["xnf"]["best_val_seed"]]),
        "4_LinCascade_ActiveMV_S1": _from_run(runs_by_seed[101]),
        "5_LinCascade_Collapse_S0": _from_run(runs_by_seed[100]),
        "6_PairForce_LinCasc": _from_sum("PairForce-LinCasc"),
        "7_OptunaTPE_Flags": _from_sum("OptunaTPE-Flags"),
        "8_RandomGrammar": _from_sum("RandomGrammar"),
    }

    # Exact paired Wilcoxon + Holm vs 3_LinCascade_GP_ValSel
    r_ref = runs_by_seed[e2["xnf"]["best_val_seed"]]
    pen_ref = [t if o else 24.0 for t, o in zip(r_ref["test_locked_times"], r_ref["test_locked_solved"])]
    stat_map = {
        "1_Base_Xorricane": wstats["Xorricane-Default"],
        "2_Static_OneShot_GP": wstats["StaticOneShot-GP"],
        "4_LinCascade_ActiveMV_S1": wilcoxon_paired(pen_ref, [t if o else 24.0 for t, o in zip(runs_by_seed[101]["test_locked_times"], runs_by_seed[101]["test_locked_solved"])]),
        "5_LinCascade_Collapse_S0": wilcoxon_paired(pen_ref, [t if o else 24.0 for t, o in zip(runs_by_seed[100]["test_locked_times"], runs_by_seed[100]["test_locked_solved"])]),
        "6_PairForce_LinCasc": wstats["PairForce-LinCasc"],
        "7_OptunaTPE_Flags": wstats["OptunaTPE-Flags"],
        "8_RandomGrammar": wstats["RandomGrammar"],
    }
    ks = list(stat_map.keys())
    for k, ap in zip(ks, holm_bonferroni([stat_map[k]["p_value"] for k in ks])):
        stat_map[k]["p_adj_holm"] = round(ap, 6)

    out = {
        "experiment": "e4_component_ablation_matrix",
        "source": "exact_locked_e2b_44_instances",
        "t_cap_s": 12,
        "n_test_locked": 44,
        "variants": variants,
        "wilcoxon_vs_lincascade": stat_map,
    }
    (ROOT / "results" / "raw_json" / "e4_coevolution_ablation.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print("[E4] Assembled exact 8-variant matrix from locked E2-B data -> e4_coevolution_ablation.json")
    return out


def run_e5(xorr: PersistentDockerSolver) -> Dict:
    rng = random.Random(202655)
    t_cap = 8
    configs = [
        ("a1_b1_k80_NR-Tag-Only", 1, 1, 80, 1, False, "NR-Tag-Only", 2),
        ("a1_b1_k80_NR-CPA-16B",  1, 1, 80, 1, True,  "NR-CPA-16B",  2),
        ("a1_b1_k80_NR-2Q",       1, 1, 80, 2, True,  "NR-2Q",       2),
        ("a1_b1_k80_NM-2Q",       1, 1, 80, 2, True,  "NM-2Q",       2),
        ("a2_b1_k32_NR-Tag-Only", 2, 1, 32, 1, False, "NR-Tag-Only", 2),
        ("a2_b1_k32_NR-CPA-16B",  2, 1, 32, 1, True,  "NR-CPA-16B",  2),
        ("a2_b1_k32_NR-2Q",       2, 1, 32, 2, True,  "NR-2Q",       2),
    ]
    work = ROOT / "results" / "solver_logs" / "e5_work"
    work.mkdir(parents=True, exist_ok=True)
    res = {}
    print("[E5] Running fast exact observability audit (2 inst x 7 regimes, T_cap=8s)...")
    for cname, a, b, ku, nq, obs_ct, label, n_inst in configs:
        c_t, c_ok, c_ver, c_uniq = [], [], 0, 0
        x_t, x_ok, x_cf = [], [], []
        for i in range(n_inst):
            key = rng.randbytes(16)
            if label == "NM-2Q":
                nf = rng.randbytes(16)
                queries = [(nf, b"", rng.randbytes(16)) for _ in range(nq)]
            else:
                queries = [(rng.randbytes(16), b"", rng.randbytes(16)) for _ in range(nq)]
            exp = [ascon.ascon_aead128_encrypt(key, q[0], q[1], q[2], a, b) for q in queries]
            inst = encode_ascon_aead_sp800_232(f"{cname}_{i}", key, queries, a, b, ku, observe_rate_ct=obs_ct, mask_seed=rng.randint(0, 10**9), threat_label=label)
            paths = inst.write_files(work / inst.instance_id)

            rc = PySATAdapter("cadical300").solve_instance(inst, timeout_s=float(t_cap))
            c_t.append(rc.wall_s); c_ok.append(rc.solved)
            if rc.status == "SAT":
                ck = extract_key_from_model(inst, rc.model)
                if ck is not None and verify_recovered_key_aead(ck, queries, exp, a, b, obs_ct):
                    c_ver += 1
                    mset = set(rc.model)
                    blk = [(-v if v in mset else v) for v in inst.unknown_key_vars]
                    r2 = PySATAdapter("cadical300").solve_clauses(f"{inst.instance_id}_blk", inst.cnf_clauses + [blk], timeout_s=3.0)
                    if r2.status == "UNSAT":
                        c_uniq += 1

            rx = xorr.solve_xnf_file(paths["xnf"], inst.instance_id, timeout_s=t_cap)
            x_t.append(rx.wall_s); x_ok.append(rx.solved)
            if rx.solved and rx.conflicts is not None:
                x_cf.append(rx.conflicts)
            if rx.status == "SAT":
                xk = extract_key_from_model(inst, rx.model)
                assert xk is not None and verify_recovered_key_aead(xk, queries, exp, a, b, obs_ct)

        lo_c, hi_c = wilson_ci(c_ver, n_inst)
        lo_x, hi_x = wilson_ci(sum(x_ok), n_inst)
        res[cname] = {
            "a_rounds": a, "b_rounds": b, "n_unknown": ku, "n_queries": nq, "threat_label": label, "observe_rate_ct": obs_ct, "n_instances": n_inst,
            "cadical300": {"solved": int(sum(c_ok)), "verified": c_ver, "unique_confirmed": c_uniq, "wilson_ci95": [round(lo_c, 3), round(hi_c, 3)], "par2": round(par2_score(c_t, c_ok, float(t_cap)), 4)},
            "xorricane_xnf": {"solved": int(sum(x_ok)), "wilson_ci95": [round(lo_x, 3), round(hi_x, 3)], "par2": round(par2_score(x_t, x_ok, float(t_cap)), 4), "med_confl": int(np.median(x_cf)) if x_cf else None},
        }
        print(f"  {cname:24s}: C300={c_ver}/{n_inst} (uniq {c_uniq}, PAR2={res[cname]['cadical300']['par2']:.3f}s) | Xorr={sum(x_ok)}/{n_inst} (PAR2={res[cname]['xorricane_xnf']['par2']:.3f}s)")
    out = {"experiment": "e5_key_recovery", "t_cap_s": t_cap, "configs": res}
    (ROOT / "results" / "raw_json" / "e5_key_recovery.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    return out


def run_e6(xorr_a: PersistentDockerSolver, xorr_c: PersistentDockerSolver) -> Dict:
    e2 = json.loads((ROOT / "results" / "raw_json" / "e2_gp_sat.json").read_text(encoding="utf-8"))
    e2a = json.loads((ROOT / "results" / "raw_json" / "e2_benchmark_a.json").read_text(encoding="utf-8"))
    best_g = PolicyGenome.from_dict(e2["xnf"]["best_genome"])
    active_run = max(e2["xnf"]["runs"], key=lambda r: r["test_locked"].get("mean_n_multi", 0.0))
    active_g = PolicyGenome.from_dict(active_run["best_genome"])

    def _eval(xorr, files, label, t_cap):
        dt, dok, dcf = [], [], []
        gt, gok, gcf, gmu, gov = [], [], [], [], []
        at, aok, acf, amu, aov = [], [], [], [], []
        for fp in files:
            rd = xorr.solve_xnf_file(fp, f"{label}_d_{fp.stem}", timeout_s=t_cap)
            dt.append(rd.wall_s); dok.append(rd.solved)
            if rd.solved and rd.conflicts is not None: dcf.append(rd.conflicts)

            sn = parse_xnf_snapshot(fp, max_single=100, max_multi=80)
            if best_g.gp_len > 0:
                gs, st = best_g.select_cascade_path(sn, 80); ov = sn.parse_time_s + st["sim_time_s"]
            else:
                gs, st, ov = [], {"n_multi": 0}, 0.0
            rg = xorr.solve_xnf_file(fp, f"{label}_g_{fp.stem}", timeout_s=t_cap, extra_args=best_g.to_xnf_args(), guessing_path_lits=gs or None, policy_overhead_s=ov)
            gt.append(min(float(t_cap), rg.wall_s + ov) if rg.solved else float(t_cap)); gok.append(rg.solved); gmu.append(st.get("n_multi", 0)); gov.append(ov)
            if rg.solved and rg.conflicts is not None: gcf.append(rg.conflicts)

            if active_g.gp_len > 0:
                acs, sta = active_g.select_cascade_path(sn, 80); ova = sn.parse_time_s + sta["sim_time_s"]
            else:
                acs, sta, ova = [], {"n_multi": 0}, 0.0
            ra = xorr.solve_xnf_file(fp, f"{label}_a_{fp.stem}", timeout_s=t_cap, extra_args=active_g.to_xnf_args(), guessing_path_lits=acs or None, policy_overhead_s=ova)
            at.append(min(float(t_cap), ra.wall_s + ova) if ra.solved else float(t_cap)); aok.append(ra.solved); amu.append(sta.get("n_multi", 0)); aov.append(ova)
            if ra.solved and ra.conflicts is not None: acf.append(ra.conflicts)

        pd = [t if o else 2 * t_cap for t, o in zip(dt, dok)]
        pg = [t if o else 2 * t_cap for t, o in zip(gt, gok)]
        pa = [t if o else 2 * t_cap for t, o in zip(at, aok)]
        return {
            "n_instances": len(files), "t_cap_s": t_cap,
            "default": {"solved": int(sum(dok)), "par2": round(par2_score(dt, dok, float(t_cap)), 4), "med_confl": int(np.median(dcf)) if dcf else None},
            "lincascade_gp_zeroshot": {"solved": int(sum(gok)), "par2": round(par2_score(gt, gok, float(t_cap)), 4), "med_confl": int(np.median(gcf)) if gcf else None, "mean_n_multi": round(float(np.mean(gmu)), 2), "mean_overhead_s": round(float(np.mean(gov)), 4)},
            "active_multivar_zeroshot": {"solved": int(sum(aok)), "par2": round(par2_score(at, aok, float(t_cap)), 4), "med_confl": int(np.median(acf)) if acf else None, "mean_n_multi": round(float(np.mean(amu)), 2), "mean_overhead_s": round(float(np.mean(aov)), 4)},
            "wilcoxon_gp_vs_default": wilcoxon_paired(pg, pd),
            "wilcoxon_active_vs_default": wilcoxon_paired(pa, pd),
        }

    # Bench C (18 synthetic locked instances, T_cap=6s)
    man_c = [r for r in json.loads((ROOT / "benchmarks" / "benchmark_metadata" / "benchmark_c_manifest.json").read_text(encoding="utf-8")) if r["split"] == "test_locked"]
    wc = ROOT / "results" / "solver_logs" / "e6_c_work"; wc.mkdir(parents=True, exist_ok=True)
    files_c = []
    for r in man_c:
        dst = wc / f"{r['instance_id']}.xnf"
        dst.write_bytes((ROOT / "data" / "test_locked" / f"{r['instance_id']}.xnf").read_bytes())
        files_c.append(dst)
    print(f"[E6-C] Zero-shot transfer onto {len(files_c)} Synthetic Bench-C instances (T_cap=6s)...")
    rc = _eval(xorr_c, files_c, "c", 6)
    print(f"  Bench-C: Def={rc['default']['solved']}/18 ({rc['default']['par2']:.3f}s) | ValSel={rc['lincascade_gp_zeroshot']['solved']}/18 ({rc['lincascade_gp_zeroshot']['par2']:.3f}s) | Active={rc['active_multivar_zeroshot']['solved']}/18 ({rc['active_multivar_zeroshot']['par2']:.3f}s)")

    # Bench A locked (20 stratified published instances, T_cap=8s)
    wa = ROOT / "results" / "solver_logs" / "e1_work"; wa.mkdir(parents=True, exist_ok=True)
    files_a = [wa / f"{st}.xnf" for st in e2a["splits"]["test_locked"]]
    print(f"[E6-A] Zero-shot transfer onto {len(files_a)} locked Published Bench-A instances (T_cap=8s)...")
    ra = _eval(xorr_a, files_a, "a", 8)
    print(f"  Bench-A: Def={ra['default']['solved']}/20 ({ra['default']['par2']:.3f}s) | ValSel={ra['lincascade_gp_zeroshot']['solved']}/20 ({ra['lincascade_gp_zeroshot']['par2']:.3f}s) | Active={ra['active_multivar_zeroshot']['solved']}/20 ({ra['active_multivar_zeroshot']['par2']:.3f}s)")

    out = {"experiment": "e6_generalization", "t_cap_s": 8, "policy_expr": best_g.expr_str(), "active_policy_expr": active_g.expr_str(), "benchmark_a_published_20": ra, "benchmark_c_synthetic_18": rc}
    (ROOT / "results" / "raw_json" / "e6_generalization.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    return out


def main() -> None:
    t0 = time.perf_counter()
    assemble_e4()
    we5 = ROOT / "results" / "solver_logs" / "e5_work"; we5.mkdir(parents=True, exist_ok=True)
    wa = ROOT / "results" / "solver_logs" / "e1_work"; wa.mkdir(parents=True, exist_ok=True)
    wc = ROOT / "results" / "solver_logs" / "e6_c_work"; wc.mkdir(parents=True, exist_ok=True)
    xorr5 = PersistentDockerSolver("jdanner/xorricane:latest", "/xorricane/build/xorricane", "evondab-xorricane-e5f", we5, "Xorricane-v0.4.2.11")
    xa = PersistentDockerSolver("jdanner/xorricane:latest", "/xorricane/build/xorricane", "evondab-xorricane-e6af", wa, "Xorricane-v0.4.2.11")
    xc = PersistentDockerSolver("jdanner/xorricane:latest", "/xorricane/build/xorricane", "evondab-xorricane-e6cf", wc, "Xorricane-v0.4.2.11")
    try:
        run_e5(xorr5)
        run_e6(xa, xc)
    finally:
        xorr5.stop(); xa.stop(); xc.stop()
    print(f"[FINAL E4+E5+E6] DONE in {time.perf_counter() - t0:.1f}s")


if __name__ == "__main__":
    main()
