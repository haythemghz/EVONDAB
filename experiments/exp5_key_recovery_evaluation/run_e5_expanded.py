"""Expanded Experiment E5: Exact Key-Recovery Audit Across 7 Observability Regimes (6 inst/regime = 42 runs)."""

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
from evondab.solvers.base import PersistentDockerSolver, PySATAdapter
from evondab.statistics.rigor import bootstrap_ci, par2_score, wilson_ci
from evondab.verification.verifier import extract_key_from_model, verify_recovered_key_aead

T_CAP = 8
N_PER_REGIME = 6


def main() -> None:
    t0 = time.perf_counter()
    rng = random.Random(202656)
    configs = [
        ("a1_b1_k80_NR-Tag-Only",  1, 1, 80, 1, False, "NR-Tag-Only"),
        ("a1_b1_k80_NR-CPA-16B",   1, 1, 80, 1, True,  "NR-CPA-16B"),
        ("a1_b1_k80_NR-2Q",        1, 1, 80, 2, True,  "NR-2Q"),
        ("a1_b1_k80_NM-2Q",        1, 1, 80, 2, True,  "NM-2Q"),
        ("a2_b1_k32_NR-Tag-Only",  2, 1, 32, 1, False, "NR-Tag-Only"),
        ("a2_b1_k32_NR-CPA-16B",   2, 1, 32, 1, True,  "NR-CPA-16B"),
        ("a2_b1_k32_NR-2Q",        2, 1, 32, 2, True,  "NR-2Q"),
    ]
    work = ROOT / "results" / "solver_logs" / "e5_work"
    work.mkdir(parents=True, exist_ok=True)
    xorr = PersistentDockerSolver("jdanner/xorricane:latest", "/xorricane/build/xorricane", "evondab-xorricane-e5", work, "Xorricane-v0.4.2.11")
    results: Dict[str, Dict] = {}
    try:
        print(f"[E5 Expanded] {N_PER_REGIME} inst/regime x 7 regimes = {7*N_PER_REGIME} instances (T_cap={T_CAP}s)...")
        for cname, a, b, ku, nq, obs_ct, label in configs:
            c_times, c_ok, c_ver, c_uniq = [], [], 0, 0
            x_times, x_ok, x_ver, x_confl = [], [], 0, []
            for i in range(N_PER_REGIME):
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
                c_times.append(min(rc.wall_s, float(T_CAP)) if rc.solved else float(T_CAP))
                c_ok.append(rc.solved)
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
                x_times.append(min(rx.wall_s, float(T_CAP)) if rx.solved else float(T_CAP))
                x_ok.append(rx.solved)
                if rx.solved and rx.conflicts is not None:
                    x_confl.append(rx.conflicts)
                if rx.status == "SAT":
                    xk = extract_key_from_model(inst, rx.model)
                    if xk is not None and verify_recovered_key_aead(xk, queries, exp_out, a, b, obs_ct):
                        x_ver += 1

            lo_c, hi_c = wilson_ci(c_ver, N_PER_REGIME)
            lo_x, hi_x = wilson_ci(x_ver, N_PER_REGIME)
            c_pen = [t if o else 2.0 * T_CAP for t, o in zip(c_times, c_ok)]
            x_pen = [t if o else 2.0 * T_CAP for t, o in zip(x_times, x_ok)]
            c_sol_t = [t for t, o in zip(c_times, c_ok) if o]
            x_sol_t = [t for t, o in zip(x_times, x_ok) if o]
            results[cname] = {
                "a_rounds": a, "b_rounds": b, "n_unknown": ku, "n_queries": nq, "threat_label": label, "observe_rate_ct": obs_ct, "n_instances": N_PER_REGIME,
                "cadical300": {
                    "solved": int(sum(c_ok)), "verified": c_ver, "unique_confirmed": c_uniq,
                    "wilson_ci95": [round(lo_c, 3), round(hi_c, 3)],
                    "par2": round(par2_score(c_times, c_ok, float(T_CAP)), 4),
                    "par2_ci95_mean": [round(x, 4) for x in bootstrap_ci(c_pen, stat="mean")[1:]],
                    "median_solved_s": round(float(np.median(c_sol_t)), 4) if c_sol_t else None,
                },
                "xorricane_xnf": {
                    "solved": int(sum(x_ok)), "verified": x_ver,
                    "wilson_ci95": [round(lo_x, 3), round(hi_x, 3)],
                    "par2": round(par2_score(x_times, x_ok, float(T_CAP)), 4),
                    "par2_ci95_mean": [round(x, 4) for x in bootstrap_ci(x_pen, stat="mean")[1:]],
                    "median_solved_s": round(float(np.median(x_sol_t)), 4) if x_sol_t else None,
                    "med_confl": int(np.median(x_confl)) if x_confl else None,
                },
            }
            print(f"  {cname:24s}: C300={c_ver}/{N_PER_REGIME} (uniq {c_uniq}, med={results[cname]['cadical300']['median_solved_s']}s) | Xorr={x_ver}/{N_PER_REGIME} (med={results[cname]['xorricane_xnf']['median_solved_s']}s)", flush=True)
    finally:
        xorr.stop()

    out = {"experiment": "e5_key_recovery_observability_audit", "t_cap_s": T_CAP, "n_per_regime": N_PER_REGIME, "regimes": results, "elapsed_s": round(time.perf_counter() - t0, 2)}
    out_p = ROOT / "results" / "raw_json" / "e5_key_recovery.json"
    out_p.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"[E5 Expanded] DONE in {out['elapsed_s']}s -> {out_p}")


if __name__ == "__main__":
    main()
