"""Experiment E5 (Exact Key-Recovery Audit Across Observability Regimes) &
Experiment E6 (Zero-Shot OOD Generalization of Benchmark B Policies onto
Published Benchmark A [50 inst] & Synthetic XOR-Rich Benchmark C [18 inst]).
"""

from __future__ import annotations

import json
import random
import sys
import time
from pathlib import Path
from typing import Dict

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from evondab.crypto import ascon_sp800_232 as ascon
from evondab.encodings.circuit import encode_ascon_aead_sp800_232
from evondab.gp.cascade_sim import parse_xnf_snapshot
from evondab.gp.gp_sat import PolicyGenome
from evondab.solvers.base import PersistentDockerSolver, PySATAdapter
from evondab.statistics.rigor import bootstrap_ci, par2_score, summary_stats, wilcoxon_paired, wilson_ci
from evondab.verification.verifier import extract_key_from_model, verify_recovered_key_aead

T_CAP = 10


def run_e5_key_recovery(xorr: PersistentDockerSolver) -> Dict:
    rng = random.Random(202655)
    configs = [
        ("a1_b1_k80_NR-Tag-Only",  1, 1, 80, 1, False, "NR-Tag-Only",  3),
        ("a1_b1_k80_NR-CPA-16B",   1, 1, 80, 1, True,  "NR-CPA-16B",   3),
        ("a1_b1_k80_NR-2Q",        1, 1, 80, 2, True,  "NR-2Q",        3),
        ("a1_b1_k80_NM-2Q",        1, 1, 80, 2, True,  "NM-2Q",        3),
        ("a2_b1_k32_NR-Tag-Only",  2, 1, 32, 1, False, "NR-Tag-Only",  3),
        ("a2_b1_k32_NR-CPA-16B",   2, 1, 32, 1, True,  "NR-CPA-16B",   3),
        ("a2_b1_k32_NR-2Q",        2, 1, 32, 2, True,  "NR-2Q",        3),
    ]
    work = ROOT / "results" / "solver_logs" / "e5_work"
    work.mkdir(parents=True, exist_ok=True)
    results = {}
    print("[E5] Running Exact Key-Recovery Audit (4 inst/config x 7 regimes, 100% re-enc + uniqueness)...")
    for cname, a, b, ku, nq, obs_ct, label, n_inst in configs:
        c_times, c_ok, c_ver, c_uniq = [], [], 0, 0
        x_times, x_ok, x_confl = [], [], []
        for i in range(n_inst):
            key = rng.randbytes(16)
            if label == "NM-2Q":
                n_fix = rng.randbytes(16)
                queries = [(n_fix, b"", rng.randbytes(16)) for _ in range(nq)]
            else:
                queries = [(rng.randbytes(16), b"", rng.randbytes(16)) for _ in range(nq)]
            exp_out = [ascon.ascon_aead128_encrypt(key, q[0], q[1], q[2], a, b) for q in queries]
            inst = encode_ascon_aead_sp800_232(f"{cname}_{i}", key, queries, a, b, ku, observe_rate_ct=obs_ct, mask_seed=rng.randint(0, 10**9), threat_label=label)
            paths = inst.write_files(work / inst.instance_id)

            rc = PySATAdapter("cadical300").solve_instance(inst, timeout_s=float(T_CAP))
            c_times.append(rc.wall_s); c_ok.append(rc.solved)
            if rc.status == "SAT":
                ck = extract_key_from_model(inst, rc.model)
                if ck is not None and verify_recovered_key_aead(ck, queries, exp_out, a, b, obs_ct):
                    c_ver += 1
                    mset = set(rc.model)
                    blk = [(-v if v in mset else v) for v in inst.unknown_key_vars]
                    r2 = PySATAdapter("cadical300").solve_clauses(f"{inst.instance_id}_blk", inst.cnf_clauses + [blk], timeout_s=5.0)
                    if r2.status == "UNSAT":
                        c_uniq += 1

            rx = xorr.solve_xnf_file(paths["xnf"], inst.instance_id, timeout_s=T_CAP)
            x_times.append(rx.wall_s); x_ok.append(rx.solved)
            if rx.solved and rx.conflicts is not None:
                x_confl.append(rx.conflicts)
            if rx.status == "SAT":
                xk = extract_key_from_model(inst, rx.model)
                assert xk is not None and verify_recovered_key_aead(xk, queries, exp_out, a, b, obs_ct), f"External re-enc failed on {inst.instance_id}"

        lo_c, hi_c = wilson_ci(c_ver, n_inst)
        lo_x, hi_x = wilson_ci(sum(x_ok), n_inst)
        results[cname] = {
            "a_rounds": a, "b_rounds": b, "n_unknown": ku, "n_queries": nq, "threat_label": label, "observe_rate_ct": obs_ct, "n_instances": n_inst,
            "cadical300": {"solved": int(sum(c_ok)), "verified": c_ver, "unique_confirmed": c_uniq, "wilson_ci95": [round(lo_c, 3), round(hi_c, 3)], "par2": round(par2_score(c_times, c_ok, float(T_CAP)), 4), "med_s": summary_stats([t for t, o in zip(c_times, c_ok) if o])["median"]},
            "xorricane_xnf": {"solved": int(sum(x_ok)), "wilson_ci95": [round(lo_x, 3), round(hi_x, 3)], "par2": round(par2_score(x_times, x_ok, float(T_CAP)), 4), "med_s": summary_stats([t for t, o in zip(x_times, x_ok) if o])["median"], "med_confl": int(np.median(x_confl)) if x_confl else None},
        }
        print(f"  {cname:24s}: C300={c_ver}/{n_inst} (uniq {c_uniq}, PAR2={results[cname]['cadical300']['par2']:.3f}s) | Xorr={sum(x_ok)}/{n_inst} (PAR2={results[cname]['xorricane_xnf']['par2']:.3f}s)")
    return results


def run_e6_generalization(xorr_a: PersistentDockerSolver, xorr_c: PersistentDockerSolver) -> Dict:
    """Zero-shot transfer of BOTH Bench-B val-selected policy AND best active multi-var policy (Seed 1)."""
    e2 = json.loads((ROOT / "results" / "raw_json" / "e2_gp_sat.json").read_text(encoding="utf-8"))
    best_g = PolicyGenome.from_dict(e2["xnf"]["best_genome"])
    active_run = max(e2["xnf"]["runs"], key=lambda r: r["test_locked"].get("mean_n_multi", 0.0))
    active_g = PolicyGenome.from_dict(active_run["best_genome"])

    out = {
        "policy_source": "Benchmark B val-selected LinCascade-GP",
        "policy_expr": best_g.expr_str(),
        "policy_flags": best_g.to_xnf_args(),
        "gp_len": best_g.gp_len,
        "active_policy_seed": active_run["seed"],
        "active_policy_expr": active_g.expr_str(),
        "active_policy_gp_len": active_g.gp_len,
    }

    def _eval_suite(xorr: PersistentDockerSolver, files: list, label: str) -> Dict:
        def_t, def_ok, def_cf = [], [], []
        gp_t, gp_ok, gp_cf, gp_multi, gp_ovh = [], [], [], [], []
        ac_t, ac_ok, ac_cf, ac_multi, ac_ovh = [], [], [], [], []
        args_gp = best_g.to_xnf_args()
        args_ac = active_g.to_xnf_args()
        for xnf_p in files:
            rd = xorr.solve_xnf_file(xnf_p, f"{label}_def_{xnf_p.stem}", timeout_s=T_CAP)
            def_t.append(rd.wall_s); def_ok.append(rd.solved)
            if rd.solved and rd.conflicts is not None: def_cf.append(rd.conflicts)

            sn = parse_xnf_snapshot(xnf_p, max_single=100, max_multi=80)
            if best_g.gp_len > 0:
                gp_strs, st = best_g.select_cascade_path(sn, allowed_max_pool=80)
                ovh = sn.parse_time_s + st["sim_time_s"]
            else:
                gp_strs, st, ovh = [], {"n_multi": 0}, 0.0
            rg = xorr.solve_xnf_file(xnf_p, f"{label}_gp_{xnf_p.stem}", timeout_s=T_CAP, extra_args=args_gp, guessing_path_lits=gp_strs or None, policy_overhead_s=ovh)
            gp_t.append(min(float(T_CAP), rg.wall_s + ovh) if rg.solved else float(T_CAP))
            gp_ok.append(rg.solved); gp_multi.append(st.get("n_multi", 0)); gp_ovh.append(ovh)
            if rg.solved and rg.conflicts is not None: gp_cf.append(rg.conflicts)

            if active_g.gp_len > 0:
                ac_strs, st_a = active_g.select_cascade_path(sn, allowed_max_pool=80)
                ovh_a = sn.parse_time_s + st_a["sim_time_s"]
            else:
                ac_strs, st_a, ovh_a = [], {"n_multi": 0}, 0.0
            ra = xorr.solve_xnf_file(xnf_p, f"{label}_ac_{xnf_p.stem}", timeout_s=T_CAP, extra_args=args_ac, guessing_path_lits=ac_strs or None, policy_overhead_s=ovh_a)
            ac_t.append(min(float(T_CAP), ra.wall_s + ovh_a) if ra.solved else float(T_CAP))
            ac_ok.append(ra.solved); ac_multi.append(st_a.get("n_multi", 0)); ac_ovh.append(ovh_a)
            if ra.solved and ra.conflicts is not None: ac_cf.append(ra.conflicts)

        pd = [t if o else 2 * T_CAP for t, o in zip(def_t, def_ok)]
        pg = [t if o else 2 * T_CAP for t, o in zip(gp_t, gp_ok)]
        pa = [t if o else 2 * T_CAP for t, o in zip(ac_t, ac_ok)]
        return {
            "n_instances": len(files),
            "default": {"solved": int(sum(def_ok)), "par2": round(par2_score(def_t, def_ok, float(T_CAP)), 4), "par2_ci95": [round(x, 4) for x in bootstrap_ci(pd)], "med_confl": int(np.median(def_cf)) if def_cf else None},
            "lincascade_gp_zeroshot": {"solved": int(sum(gp_ok)), "par2": round(par2_score(gp_t, gp_ok, float(T_CAP)), 4), "par2_ci95": [round(x, 4) for x in bootstrap_ci(pg)], "med_confl": int(np.median(gp_cf)) if gp_cf else None, "mean_n_multi": round(float(np.mean(gp_multi)), 2), "mean_overhead_s": round(float(np.mean(gp_ovh)), 4)},
            "active_multivar_zeroshot": {"solved": int(sum(ac_ok)), "par2": round(par2_score(ac_t, ac_ok, float(T_CAP)), 4), "par2_ci95": [round(x, 4) for x in bootstrap_ci(pa)], "med_confl": int(np.median(ac_cf)) if ac_cf else None, "mean_n_multi": round(float(np.mean(ac_multi)), 2), "mean_overhead_s": round(float(np.mean(ac_ovh)), 4)},
            "wilcoxon_gp_vs_default": wilcoxon_paired(pg, pd),
            "wilcoxon_active_vs_default": wilcoxon_paired(pa, pd),
        }

    pub_dir = ROOT / "benchmarks" / "published_xnf_ascon"
    manifest_a = json.loads((ROOT / "benchmarks" / "benchmark_metadata" / "published_ascon_manifest.json").read_text(encoding="utf-8"))
    work_a = ROOT / "results" / "solver_logs" / "e1_work"
    work_a.mkdir(parents=True, exist_ok=True)
    files_a = []
    for row in manifest_a["instances"]:
        dst = work_a / f"{row['stem']}.xnf"
        if not dst.exists():
            dst.write_bytes((pub_dir / f"{row['stem']}.xnf").read_bytes())
        files_a.append(dst)
    print(f"[E6-A] Zero-shot transfer onto ALL {len(files_a)} official published Benchmark A instances...")
    out["benchmark_a_published_50"] = _eval_suite(xorr_a, files_a, "a")
    print(f"  Bench-A: Def={out['benchmark_a_published_50']['default']['solved']}/50 ({out['benchmark_a_published_50']['default']['par2']:.3f}s) | ValSel={out['benchmark_a_published_50']['lincascade_gp_zeroshot']['solved']}/50 ({out['benchmark_a_published_50']['lincascade_gp_zeroshot']['par2']:.3f}s) | Active={out['benchmark_a_published_50']['active_multivar_zeroshot']['solved']}/50 ({out['benchmark_a_published_50']['active_multivar_zeroshot']['par2']:.3f}s)")

    man_c = [r for r in json.loads((ROOT / "benchmarks" / "benchmark_metadata" / "benchmark_c_manifest.json").read_text(encoding="utf-8")) if r["split"] == "test_locked"]
    work_c = ROOT / "results" / "solver_logs" / "e6_c_work"
    work_c.mkdir(parents=True, exist_ok=True)
    files_c = []
    for row in man_c:
        dst = work_c / f"{row['instance_id']}.xnf"
        dst.write_bytes((ROOT / "data" / "test_locked" / f"{row['instance_id']}.xnf").read_bytes())
        files_c.append(dst)
    print(f"[E6-C] Zero-shot transfer onto {len(files_c)} Synthetic XOR-Rich Benchmark C instances...")
    out["benchmark_c_synthetic_18"] = _eval_suite(xorr_c, files_c, "c")
    print(f"  Bench-C: Def={out['benchmark_c_synthetic_18']['default']['solved']}/{len(files_c)} ({out['benchmark_c_synthetic_18']['default']['par2']:.3f}s) | ValSel={out['benchmark_c_synthetic_18']['lincascade_gp_zeroshot']['solved']}/{len(files_c)} ({out['benchmark_c_synthetic_18']['lincascade_gp_zeroshot']['par2']:.3f}s) | Active={out['benchmark_c_synthetic_18']['active_multivar_zeroshot']['solved']}/{len(files_c)} ({out['benchmark_c_synthetic_18']['active_multivar_zeroshot']['par2']:.3f}s)")
    return out


def main() -> None:
    t0 = time.perf_counter()
    work_e5 = ROOT / "results" / "solver_logs" / "e5_work"
    work_e5.mkdir(parents=True, exist_ok=True)
    xorr = PersistentDockerSolver("jdanner/xorricane:latest", "/xorricane/build/xorricane", "evondab-xorricane-e5", work_e5, "Xorricane-v0.4.2.11")
    try:
        e5 = run_e5_key_recovery(xorr)
        (ROOT / "results" / "raw_json" / "e5_key_recovery.json").write_text(json.dumps({"experiment": "e5_key_recovery", "t_cap_s": T_CAP, "configs": e5}, indent=2), encoding="utf-8")
    finally:
        xorr.stop()

    work_a = ROOT / "results" / "solver_logs" / "e1_work"
    work_c = ROOT / "results" / "solver_logs" / "e6_c_work"
    work_a.mkdir(parents=True, exist_ok=True)
    work_c.mkdir(parents=True, exist_ok=True)
    xa = PersistentDockerSolver("jdanner/xorricane:latest", "/xorricane/build/xorricane", "evondab-xorricane-e6a", work_a, "Xorricane-v0.4.2.11")
    xc = PersistentDockerSolver("jdanner/xorricane:latest", "/xorricane/build/xorricane", "evondab-xorricane-e6c", work_c, "Xorricane-v0.4.2.11")
    try:
        e6 = run_e6_generalization(xa, xc)
        (ROOT / "results" / "raw_json" / "e6_generalization.json").write_text(json.dumps({"experiment": "e6_generalization", "t_cap_s": T_CAP, **e6}, indent=2), encoding="utf-8")
    finally:
        xa.stop(); xc.stop()
    print(f"[E5+E6] DONE in {time.perf_counter() - t0:.1f}s")


if __name__ == "__main__":
    main()
