"""Diagnostic Hypothesis Gate P0 (TRAIN-ONLY — zero test_locked touching!).

Tests our core hypotheses empirically BEFORE committing hours to E2/E4:
  H1 (Theorem 1): Does Static-OneShot suffer F2-linear redundancy while ReLin/LinCascade emit 0%?
  H2: Do multi-variable F2-linerals (`lincascade`) or residual single-var cascades (`relin_single`)
      meaningfully alter conflict count / PAR-2 / solve rate vs Default & Static-OneShot on
      BOTH Benchmark A (published 2-XNF) and Benchmark B (SP 800-232 AEAD XNF-50)?
  H3: How fast is bitpacked F2-cascade simulation (`sim_time_s`) relative to solver wall-clock time?
  H4: On Benchmark A and B, which Xorricane preprocessing/heuristic flags (`-pp`, `-dh`, `-ip`, `-gp`)
      shift the solve boundary most sharply?
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from evondab.gp.cascade_sim import (
    measure_static_redundancy,
    parse_xnf_snapshot,
    simulate_cascade_gp,
)
from evondab.gp.gp_sat import (
    PolicyGenome,
    fixed_degree_genome,
    fixed_gf2_pivot_genome,
    fixed_pair_force_genome,
)
from evondab.gp.grammar import GPNode
from evondab.solvers.base import PersistentDockerSolver
from evondab.statistics.rigor import par2_score


def main() -> None:
    t0 = time.perf_counter()
    T_CAP = 8

    # --- Select 4 borderline Bench-A train instances (a=3 kg=58,61,63,64) ---
    pub_dir = ROOT / "benchmarks" / "published_xnf_ascon"
    by_a = {2: [], 3: [], 4: []}
    for f in sorted(pub_dir.glob("*.xnf")):
        a = kg = None
        for ln in f.read_text(errors="ignore").splitlines()[:12]:
            if ln.startswith("c a ="): a = int(ln.split("=")[1])
            if ln.startswith("c key bits given:"): kg = int(ln.split(":")[1])
        if a in by_a:
            by_a[a].append((kg if kg is not None else 0, f))
    for a in by_a: by_a[a].sort()
    bench_a_train = [by_a[3][14][1], by_a[3][17][1], by_a[3][19][1], by_a[4][18][1]]

    # --- Select 4 borderline Bench-B train instances ---
    man_b = [r for r in json.loads((ROOT / "benchmarks" / "benchmark_metadata" / "benchmark_b_manifest.json").read_text()) if r["split"] == "train"]
    seen_cfg = set()
    bench_b_train = []
    for r in man_b:
        k = (r["a_rounds"], r["b_rounds"], r["n_unknown"])
        if k not in seen_cfg and k in ((1, 1, 80), (1, 1, 96), (2, 1, 32), (3, 1, 16)):
            seen_cfg.add(k)
            bench_b_train.append(ROOT / "data" / "train" / f"{r['instance_id']}.xnf")

    # Parse snapshots & check parse/sim latency
    snaps_a = {f.name: parse_xnf_snapshot(f) for f in bench_a_train}
    snaps_b = {f.name: parse_xnf_snapshot(f) for f in bench_b_train}
    print(f"[P0] Parsed 6 Bench-A snaps (mean {np.mean([s.parse_time_s for s in snaps_a.values()])*1000:.1f} ms) & 6 Bench-B snaps (mean {np.mean([s.parse_time_s for s in snaps_b.values()])*1000:.1f} ms)")
    for nm, s in list(snaps_a.items())[:2] + list(snaps_b.items())[:2]:
        print(f"  {nm:30s} vars={s.n_vars:4d} rank={s.initial_basis.rank():4d} nl={s.n_nl_clauses:5d} cand_s={len(s.cand_single):3d} cand_m={len(s.cand_multi):3d}")

    work_dir = ROOT / "results" / "solver_logs" / "p0_work"
    work_dir.mkdir(parents=True, exist_ok=True)
    for f in bench_a_train + bench_b_train:
        dst = work_dir / f.name
        if not dst.exists():
            dst.write_bytes(f.read_bytes())

    xorr = PersistentDockerSolver("jdanner/xorricane:latest", "/xorricane/build/xorricane", "evondab-xorricane-p0", work_dir, "Xorricane-v0.4.2.11")
    try:
        strategies = [
            ("Default",           None,                                                             []),
            ("Default_pp_scc",    None,                                                             ["-pp", "scc"]),
            ("Default_dh_lwl",    None,                                                             ["-dh", "lwl"]),
            ("Default_dh_swl",    None,                                                             ["-dh", "swl"]),
            ("Default_ip_full",   None,                                                             ["-ip", "full"]),
            ("Default_po_inv",    None,                                                             ["-po", "save_inv"]),
            ("Static_Deg_8",      fixed_degree_genome("xnf", 8, "static_single"),                   []),
            ("Static_Deg_16",     fixed_degree_genome("xnf", 16, "static_single"),                  []),
            ("ReLin_Pair_8",      fixed_pair_force_genome("xnf", 8, "relin_single"),                []),
            ("LinCasc_Pair_8",    fixed_pair_force_genome("xnf", 8, "lincascade"),                  []),
            ("LinCasc_Pair_16",   fixed_pair_force_genome("xnf", 16, "lincascade"),                 []),
            ("LinCasc_Piv_8",     fixed_gf2_pivot_genome("xnf", 8, "lincascade"),                   []),
            ("LinCasc_Sat_8",     PolicyGenome(mode="xnf", score_tree=GPNode("ADD", children=(GPNode("feat", feat_idx=5), GPNode("feat", feat_idx=11))), pol_tree=GPNode("feat", feat_idx=6), pool_mode="lincascade", gp_len=8), []),
        ]

        report = {"bench_a": {}, "bench_b": {}, "redundancy_audit": {}}
        for suite_name, files, snaps in [("bench_a", bench_a_train, snaps_a), ("bench_b", bench_b_train, snaps_b)]:
            print(f"\n[P0] === {suite_name.upper()} (6 train inst, T_cap={T_CAP}s) ===")
            for sname, genome, extra_args in strategies:
                times, solved, confls, sim_ms, reds = [], [], [], [], []
                for f in files:
                    sn = snaps[f.name]
                    gp_strs = None
                    ovh = 0.0
                    if genome is not None:
                        gp_strs, st = genome.select_cascade_path(sn)
                        ovh = sn.parse_time_s + st["sim_time_s"]
                        sim_ms.append(st["sim_time_s"] * 1000.0)
                        reds.append(st["redundancy_rate"])
                    res = xorr.solve_xnf_file(work_dir / f.name, f"p0_{suite_name}_{sname}_{f.stem}", timeout_s=T_CAP, extra_args=extra_args, guessing_path_lits=gp_strs, policy_overhead_s=ovh)
                    tot = min(float(T_CAP), res.wall_s + ovh) if res.solved else float(T_CAP)
                    times.append(tot); solved.append(res.solved)
                    if res.conflicts is not None:
                        confls.append(res.conflicts)
                p2 = par2_score(times, solved, float(T_CAP))
                mc = float(np.median(confls)) if confls else -1.0
                ms = float(np.mean(sim_ms)) if sim_ms else 0.0
                mr = float(np.mean(reds)) if reds else 0.0
                report[suite_name][sname] = {
                    "solved": int(sum(solved)), "n": len(files), "par2": round(p2, 4),
                    "med_confl": round(mc, 1), "mean_sim_ms": round(ms, 2), "mean_redundancy": round(mr, 4),
                }
                print(f"  {sname:18s}: solved={sum(solved)}/{len(files)}  PAR-2={p2:6.3f}s  med_confl={mc:7.0f}  sim={ms:5.1f}ms  red={mr*100:4.1f}%")
    finally:
        xorr.stop()

    out_p = ROOT / "results" / "raw_json" / "p0_hypothesis_gate.json"
    out_p.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"\n[P0] DONE in {time.perf_counter() - t0:.1f}s -> {out_p}")


if __name__ == "__main__":
    main()
