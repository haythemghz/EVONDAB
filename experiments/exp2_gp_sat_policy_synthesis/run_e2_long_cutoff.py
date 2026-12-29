"""Experiment E2-Long: Native C++17 LinCascade Scorer + Long-Cutoff (T_cap = 60s) Evaluation.

Directly resolves two key reviewer questions without speculation:
  - Part A (Benchmark B, 44 locked, T_cap = 12s): Does replacing the Python scorer (~310 ms)
    with the native C++17 scorer (< 25 ms bind-mounted / < 4 ms simulation) recover PAR-2
    for active LinCascade-GP policies (Seeds 100, 101, 103, PairForce-LinCasc)?
  - Part B (Benchmark B hard locked subset: all 14 unresolved + 4 hardest solved = 18 inst,
    T_cap = 60s): Do the 13-41% conflict reductions from active F2-lineral guessing paths
    translate into wall-clock speedups or additional solves at longer cutoffs?
  - Part C (Benchmark A hard locked subset: all a in {3, 4} test-split instances, T_cap = 60s):
    Same test against 2-Xornado-Default, Xorricane-Default, and Kissat-4.0.2-CNF.

All Docker runs execute strictly single-core (--cpuset-cpus=0 or --cpuset-cpus=2) with zero
cross-container contention. All PAR-2 95% bootstrap CIs use stat="mean" (2,000 resamples).
"""

from __future__ import annotations

import concurrent.futures as cf
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
from scipy import stats

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from evondab.gp.gp_sat import PolicyGenome, fixed_pair_force_genome
from evondab.statistics.rigor import (
    bootstrap_ci,
    cactus_points,
    holm_bonferroni,
    par2_score,
    wilcoxon_paired,
)

BIN_DIR = (ROOT / "third_party" / "bin").resolve()
XORR_IMG = "jdanner/xorricane:latest"
XORN_IMG = "jdanner/2xornado:latest"
XORR_BIN = "/xorricane/build/xorricane"
XORN_BIN = "/2xornado/2xornado"


def _start_c(name: str, image: str, cpuset: str, work_dir: Path, extra_mounts: Optional[List[str]] = None) -> None:
    subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=15)
    cmd = ["docker", "run", "-d", "--name", name, f"--cpuset-cpus={cpuset}", "--entrypoint", "sleep", "-v", f"{work_dir.resolve()}:/work"]
    if extra_mounts:
        cmd.extend(extra_mounts)
    cmd.extend([image, "infinity"])
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    if r.returncode != 0:
        raise RuntimeError(f"Failed to start {name}: {r.stderr}")


def _parse_xnf_out(out: str, wall_fallback: float, t_cap: float) -> Tuple[str, float, Optional[int]]:
    import re
    st = "TIMEOUT"
    if re.search(r"^s SATISFIABLE", out, re.M):
        st = "SAT"
    elif re.search(r"^s UNSATISFIABLE", out, re.M):
        st = "UNSAT"
    wall = wall_fallback
    tm = re.search(r"(?:total time|solving time|time\s*[:=])\s*([0-9]+\.?[0-9]*)\s*s?", out, re.I)
    if tm:
        try:
            wall = float(tm.group(1))
        except ValueError:
            pass
    if st == "TIMEOUT":
        wall = t_cap
    m = re.search(r"(?:^c\s+#?conflicts?\s*[:=\s]+|conflicts?\s*[:=]\s*)(\d+)", out, re.I | re.M)
    confl = int(m.group(1)) if m else None
    return st, min(wall, t_cap), confl


def _score_cpp_in_container(cname: str, xnf_name: str, genome_name: str, gp_len: int, pool_mode: str = "lineral", max_pool: int = 80) -> Dict:
    r = subprocess.run(
        ["docker", "exec", cname, "/bin2/lincascade_scorer", f"/work/{xnf_name}", f"/genomes/{genome_name}", str(gp_len), pool_mode, str(max_pool)],
        capture_output=True, text=True, timeout=30,
    )
    if r.returncode != 0:
        raise RuntimeError(f"C++ scorer failed on {xnf_name}: {r.stderr}")
    return json.loads(r.stdout.strip())


def _run_xnf_policy_batch(
    files: List[Path],
    genome_path_name: Optional[str],
    gp_len: int,
    pool_mode: str,
    extra_args: List[str],
    t_cap: int,
    label: str,
    solver_image: str = XORR_IMG,
    solver_bin: str = XORR_BIN,
    genomes_dir: Optional[Path] = None,
) -> List[Dict]:
    work_dir = files[0].parent.resolve()
    mounts = ["-v", f"{BIN_DIR}:/bin2"]
    if genomes_dir is not None:
        mounts.extend(["-v", f"{genomes_dir.resolve()}:/genomes"])
    c0, c1 = f"evondab-el-{label}-0", f"evondab-el-{label}-1"
    _start_c(c0, solver_image, "0", work_dir, mounts)
    _start_c(c1, solver_image, "2", work_dir, mounts)
    results: List[Optional[Dict]] = [None] * len(files)
    try:
        def _job(idx_p):
            idx, p = idx_p
            cn = c0 if (idx % 2 == 0) else c1
            ovh_s = 0.0
            n_multi = 0
            red_rate = 0.0
            gp_file_host = None
            cmd = ["docker", "exec", cn, solver_bin, "-t", str(t_cap)]
            if genome_path_name and gp_len > 0:
                sc = _score_cpp_in_container(cn, p.name, genome_path_name, gp_len, pool_mode, 80)
                ovh_s = float(sc["total_ms"]) / 1000.0
                n_multi = int(sc["n_multi"])
                red_rate = float(sc["redundancy_rate"])
                if sc["gp"]:
                    gp_name = f"gp_cpp_{label}_{idx}.txt"
                    gp_file_host = work_dir / gp_name
                    gp_file_host.write_bytes(("\n".join(sc["gp"]) + "\n").encode("ascii"))
                    cmd.extend(["-gp", f"/work/{gp_name}"])
            cmd.extend(extra_args)
            cmd.append(f"/work/{p.name}")
            t0 = time.perf_counter()
            try:
                r = subprocess.run(cmd, capture_output=True, text=True, timeout=t_cap + 10)
                wall_ext = time.perf_counter() - t0
                st, wall_in, confl = _parse_xnf_out((r.stdout or "") + "\n" + (r.stderr or ""), wall_ext, float(t_cap))
            except subprocess.TimeoutExpired:
                st, wall_in, confl = "TIMEOUT", float(t_cap), None
            finally:
                if gp_file_host and gp_file_host.exists():
                    gp_file_host.unlink(missing_ok=True)
            solved = st in ("SAT", "UNSAT")
            tot_s = min(float(t_cap), wall_in + ovh_s) if solved else float(t_cap)
            return idx, {
                "id": p.stem,
                "status": st,
                "solved": solved,
                "solver_s": round(wall_in, 5),
                "cpp_ovh_ms": round(ovh_s * 1000.0, 3),
                "total_s": round(tot_s, 5),
                "conflicts": confl,
                "n_multi": n_multi,
                "redundancy_rate": red_rate,
            }

        with cf.ThreadPoolExecutor(max_workers=2) as ex:
            for idx, row in ex.map(_job, list(enumerate(files))):
                results[idx] = row
    finally:
        subprocess.run(["docker", "rm", "-f", c0, c1], capture_output=True, timeout=15)
    return results


def _run_kissat_batch(files: List[Path], t_cap: int, label: str) -> List[Dict]:
    work_dir = files[0].parent.resolve()
    mounts = ["-v", f"{BIN_DIR}:/bin2"]
    c0, c1 = f"evondab-el-kis-{label}-0", f"evondab-el-kis-{label}-1"
    _start_c(c0, XORR_IMG, "0", work_dir, mounts)
    _start_c(c1, XORR_IMG, "2", work_dir, mounts)
    results: List[Optional[Dict]] = [None] * len(files)
    try:
        def _job(idx_p):
            idx, p = idx_p
            cn = c0 if (idx % 2 == 0) else c1
            t0 = time.perf_counter()
            try:
                r = subprocess.run(
                    ["docker", "exec", cn, "/bin2/kissat", f"--time={t_cap}", "-n", f"/work/{p.name}"],
                    capture_output=True, text=True, timeout=t_cap + 10,
                )
                wall = time.perf_counter() - t0
                out = (r.stdout or "") + "\n" + (r.stderr or "")
                if "s SATISFIABLE" in out or r.returncode == 10:
                    st = "SAT"
                elif "s UNSATISFIABLE" in out or r.returncode == 20:
                    st = "UNSAT"
                else:
                    st = "TIMEOUT"
            except subprocess.TimeoutExpired:
                st, wall = "TIMEOUT", float(t_cap)
            solved = st in ("SAT", "UNSAT")
            tot_s = min(float(t_cap), wall) if solved else float(t_cap)
            return idx, {"id": p.stem, "status": st, "solved": solved, "solver_s": round(tot_s, 5), "cpp_ovh_ms": 0.0, "total_s": round(tot_s, 5), "conflicts": None, "n_multi": 0, "redundancy_rate": 0.0}

        with cf.ThreadPoolExecutor(max_workers=2) as ex:
            for idx, row in ex.map(_job, list(enumerate(files))):
                results[idx] = row
    finally:
        subprocess.run(["docker", "rm", "-f", c0, c1], capture_output=True, timeout=15)
    return results


def _summarize(rows: List[Dict], t_cap: float) -> Dict:
    times = [r["total_s"] for r in rows]
    solved = [r["solved"] for r in rows]
    pen = [t if ok else 2.0 * t_cap for t, ok in zip(times, solved)]
    p2_m, p2_lo, p2_hi = bootstrap_ci(pen, stat="mean", n_boot=2000, seed=42)
    solved_t = [t for t, ok in zip(times, solved) if ok]
    confls = [r["conflicts"] for r in rows if r["solved"] and r["conflicts"] is not None]
    ovhs = [r["cpp_ovh_ms"] for r in rows]
    return {
        "n_instances": len(rows),
        "n_solved": int(sum(solved)),
        "solve_rate": round(sum(solved) / max(1, len(solved)), 4),
        "par2": round(par2_score(times, solved, t_cap), 4),
        "par2_ci95_mean": [round(p2_lo, 4), round(p2_hi, 4)],
        "median_solved_s": round(float(np.median(solved_t)), 5) if solved_t else None,
        "med_conflicts": float(np.median(confls)) if confls else None,
        "mean_cpp_ovh_ms": round(float(np.mean(ovhs)), 3),
        "mean_n_multi": round(float(np.mean([r["n_multi"] for r in rows])), 2),
        "mean_redundancy": round(float(np.mean([r["redundancy_rate"] for r in rows])), 4),
        "cactus": cactus_points(times, solved, t_cap),
        "pen_times": [round(x, 5) for x in pen],
    }


def _fisher_two_sided(s1: int, n1: int, s2: int, n2: int) -> float:
    return float(stats.fisher_exact([[s1, n1 - s1], [s2, n2 - s2]], alternative="two-sided")[1])


def main() -> None:
    t0 = time.perf_counter()
    e2 = json.loads((ROOT / "results" / "raw_json" / "e2_gp_sat.json").read_text())
    e2a = json.loads((ROOT / "results" / "raw_json" / "e2_benchmark_a.json").read_text())
    def_b_te = json.loads((ROOT / "results" / "checkpoints" / "e2b_defaults.json").read_text())["xnf_def_te"]

    g_dir = (ROOT / "results" / "checkpoints" / "cpp_genomes").resolve()
    g_dir.mkdir(parents=True, exist_ok=True)
    genomes: Dict[str, Tuple[str, PolicyGenome]] = {}
    for sd in (100, 101, 103):
        r = next(x for x in e2["xnf"]["runs"] if x["seed"] == sd)
        pg = PolicyGenome.from_dict(r["best_genome"])
        fn = f"seed{sd}.json"
        (g_dir / fn).write_text(json.dumps(r["best_genome"]), encoding="utf-8")
        genomes[f"seed{sd}"] = (fn, pg)
    pf_g = fixed_pair_force_genome("xnf", 8, "lincascade")
    (g_dir / "pairforce.json").write_text(json.dumps(pf_g.to_dict()), encoding="utf-8")
    genomes["pairforce"] = ("pairforce.json", pf_g)

    # Also save Bench A active policy
    man_b = [r for r in json.loads((ROOT / "benchmarks" / "benchmark_metadata" / "benchmark_b_manifest.json").read_text()) if r["split"] == "test_locked"]
    all_b_files = [ROOT / "data" / "test_locked" / f"{r['instance_id']}.xnf" for r in man_b]

    # ---------- PART A: Benchmark B 44 locked @ 12s with C++17 scorer ----------
    print("[E2-Long Part A] Bench B 44 locked @ 12s with native C++17 scorer...")
    part_a_raw: Dict[str, List[Dict]] = {}
    part_a_sum: Dict[str, Dict] = {}
    # Fresh default baseline inside same Docker pinning for exact parity
    specs_a = [
        ("Xorricane-Default", None, 0, "lineral", []),
        ("LC-Seed100-Cpp (k=4)", genomes["seed100"][0], genomes["seed100"][1].gp_len, "lineral", genomes["seed100"][1].to_xnf_args()),
        ("LC-Seed101-Cpp (k=8 MV)", genomes["seed101"][0], genomes["seed101"][1].gp_len, "lineral", genomes["seed101"][1].to_xnf_args()),
        ("LC-Seed103-Cpp (k=4)", genomes["seed103"][0], genomes["seed103"][1].gp_len, "lineral", genomes["seed103"][1].to_xnf_args()),
        ("PairForce-Cpp (k=8)", genomes["pairforce"][0], 8, "lineral", []),
    ]
    for name, gf, glen, pm, args in specs_a:
        rows = _run_xnf_policy_batch(all_b_files, gf, glen, pm, args, 12, f"pa_{abs(hash(name))%10000}", XORR_IMG, XORR_BIN, g_dir)
        s = _summarize(rows, 12.0)
        part_a_raw[name] = rows
        part_a_sum[name] = {k: v for k, v in s.items() if k != "pen_times"}
        part_a_sum[name]["_pen"] = s["pen_times"]
        print(f"  {name:26s}: {s['n_solved']:2d}/44 | PAR-2={s['par2']:.3f}s CI95={s['par2_ci95_mean']} | confl={s['med_conflicts']} | ovh={s['mean_cpp_ovh_ms']:.1f}ms | multi={s['mean_n_multi']}", flush=True)

    # Stats for Part A vs Xorricane-Default
    def_pa = part_a_sum["Xorricane-Default"]["_pen"]
    stats_a, keys_a, pvs_a = {}, [], []
    for k in part_a_sum:
        if k == "Xorricane-Default":
            continue
        wt = wilcoxon_paired(part_a_sum[k]["_pen"], def_pa)
        wt["fisher_p"] = round(_fisher_two_sided(part_a_sum[k]["n_solved"], 44, part_a_sum["Xorricane-Default"]["n_solved"], 44), 6)
        stats_a[k] = wt; keys_a.append(k); pvs_a.append(wt["p_value"])
    for k, ap in zip(keys_a, holm_bonferroni(pvs_a)):
        stats_a[k]["p_adj_holm"] = round(ap, 6)
    for v in part_a_sum.values():
        v.pop("_pen", None)

    # ---------- PART B: Benchmark B HARD locked (14 unsolved + 4 hardest solved = 18 inst) @ 60s ----------
    ok_by = def_b_te["solved_by_id"]
    t_by = def_b_te["times_by_id"]
    unsolved_b = [r["instance_id"] for r in man_b if not ok_by[r["instance_id"]]]
    hard4_b = sorted([r["instance_id"] for r in man_b if ok_by[r["instance_id"]]], key=lambda x: -t_by[x])[:4]
    hard_b_ids = unsolved_b + hard4_b
    hard_b_xnf = [ROOT / "data" / "test_locked" / f"{iid}.xnf" for iid in hard_b_ids]
    hard_b_2xnf = [ROOT / "data" / "test_locked" / f"{iid}_2xnf.xnf" for iid in hard_b_ids]
    hard_b_cnf = [ROOT / "data" / "test_locked" / f"{iid}.cnf" for iid in hard_b_ids]
    print(f"\n[E2-Long Part B] Bench B HARD locked ({len(hard_b_ids)} inst: {len(unsolved_b)} unsolved + 4 slow) @ T_cap=60s...")

    part_b_sum: Dict[str, Dict] = {}
    part_b_raw: Dict[str, List[Dict]] = {}
    specs_b = [
        ("Xorricane-Default", hard_b_xnf, None, 0, "lineral", [], XORR_IMG, XORR_BIN),
        ("LC-Seed100-Cpp (k=4)", hard_b_xnf, genomes["seed100"][0], 4, "lineral", genomes["seed100"][1].to_xnf_args(), XORR_IMG, XORR_BIN),
        ("LC-Seed101-Cpp (k=8 MV)", hard_b_xnf, genomes["seed101"][0], 8, "lineral", genomes["seed101"][1].to_xnf_args(), XORR_IMG, XORR_BIN),
        ("PairForce-Cpp (k=8)", hard_b_xnf, genomes["pairforce"][0], 8, "lineral", [], XORR_IMG, XORR_BIN),
        ("2-Xornado-Default", hard_b_2xnf, None, 0, "single", [], XORN_IMG, XORN_BIN),
    ]
    for name, fs, gf, glen, pm, args, img, bn in specs_b:
        rows = _run_xnf_policy_batch(fs, gf, glen, pm, args, 60, f"pb_{abs(hash(name))%10000}", img, bn, g_dir)
        s = _summarize(rows, 60.0)
        part_b_raw[name] = rows
        part_b_sum[name] = {k: v for k, v in s.items() if k != "pen_times"}
        part_b_sum[name]["_pen"] = s["pen_times"]
        print(f"  {name:26s}: {s['n_solved']:2d}/{len(hard_b_ids)} | PAR-2={s['par2']:.3f}s CI95={s['par2_ci95_mean']} | confl={s['med_conflicts']} | ovh={s['mean_cpp_ovh_ms']:.1f}ms", flush=True)

    kis_b_rows = _run_kissat_batch(hard_b_cnf, 60, "pb")
    kis_bs = _summarize(kis_b_rows, 60.0)
    part_b_raw["Kissat-4.0.2-CNF"] = kis_b_rows
    part_b_sum["Kissat-4.0.2-CNF"] = {k: v for k, v in kis_bs.items() if k != "pen_times"}
    part_b_sum["Kissat-4.0.2-CNF"]["_pen"] = kis_bs["pen_times"]
    print(f"  {'Kissat-4.0.2-CNF':26s}: {kis_bs['n_solved']:2d}/{len(hard_b_ids)} | PAR-2={kis_bs['par2']:.3f}s CI95={kis_bs['par2_ci95_mean']}", flush=True)

    def_pb = part_b_sum["Xorricane-Default"]["_pen"]
    stats_b, keys_b, pvs_b = {}, [], []
    for k in part_b_sum:
        if k == "Xorricane-Default":
            continue
        wt = wilcoxon_paired(part_b_sum[k]["_pen"], def_pb)
        wt["fisher_p"] = round(_fisher_two_sided(part_b_sum[k]["n_solved"], len(hard_b_ids), part_b_sum["Xorricane-Default"]["n_solved"], len(hard_b_ids)), 6)
        stats_b[k] = wt; keys_b.append(k); pvs_b.append(wt["p_value"])
    for k, ap in zip(keys_b, holm_bonferroni(pvs_b)):
        stats_b[k]["p_adj_holm"] = round(ap, 6)
    for v in part_b_sum.values():
        v.pop("_pen", None)

    # ---------- PART C: Benchmark A HARD locked test split (a in {3, 4}) @ 60s ----------
    man_a = json.loads((ROOT / "benchmarks" / "benchmark_metadata" / "published_ascon_manifest.json").read_text())["instances"]
    te_a_stems = set(e2a["splits"]["test_locked"])
    hard_a_rows = [r for r in man_a if r["stem"] in te_a_stems and r.get("a_rounds", r.get("rounds", 3)) in (3, 4)]
    if not hard_a_rows:
        hard_a_rows = [r for r in man_a if r["stem"] in te_a_stems]
    pub_dir = ROOT / "benchmarks" / "published_xnf_ascon"
    hard_a_xnf = [pub_dir / f"{r['stem']}.xnf" for r in hard_a_rows]
    hard_a_2xnf = [pub_dir / f"{r['stem']}.2xnf" if (pub_dir / f"{r['stem']}.2xnf").exists() else pub_dir / f"{r['stem']}.xnf" for r in hard_a_rows]
    hard_a_cnf = [pub_dir / f"{r['stem']}.cnf" for r in hard_a_rows]
    print(f"\n[E2-Long Part C] Bench A HARD locked ({len(hard_a_rows)} inst) @ T_cap=60s...")

    part_c_sum: Dict[str, Dict] = {}
    part_c_raw: Dict[str, List[Dict]] = {}
    specs_c = [
        ("2-Xornado-Default", hard_a_2xnf, None, 0, "single", [], XORN_IMG, XORN_BIN),
        ("Xorricane-Default", hard_a_xnf, None, 0, "lineral", [], XORR_IMG, XORR_BIN),
        ("LC-Seed101-Cpp (k=8 MV)", hard_a_xnf, genomes["seed101"][0], 8, "lineral", [], XORR_IMG, XORR_BIN),
        ("PairForce-Cpp (k=8)", hard_a_xnf, genomes["pairforce"][0], 8, "lineral", [], XORR_IMG, XORR_BIN),
    ]
    for name, fs, gf, glen, pm, args, img, bn in specs_c:
        rows = _run_xnf_policy_batch(fs, gf, glen, pm, args, 60, f"pc_{abs(hash(name))%10000}", img, bn, g_dir)
        s = _summarize(rows, 60.0)
        part_c_raw[name] = rows
        part_c_sum[name] = {k: v for k, v in s.items() if k != "pen_times"}
        part_c_sum[name]["_pen"] = s["pen_times"]
        print(f"  {name:26s}: {s['n_solved']:2d}/{len(hard_a_rows)} | PAR-2={s['par2']:.3f}s CI95={s['par2_ci95_mean']} | confl={s['med_conflicts']} | ovh={s['mean_cpp_ovh_ms']:.1f}ms | multi={s['mean_n_multi']}", flush=True)

    kis_c_rows = _run_kissat_batch(hard_a_cnf, 60, "pc")
    kis_cs = _summarize(kis_c_rows, 60.0)
    part_c_raw["Kissat-4.0.2-CNF"] = kis_c_rows
    part_c_sum["Kissat-4.0.2-CNF"] = {k: v for k, v in kis_cs.items() if k != "pen_times"}
    part_c_sum["Kissat-4.0.2-CNF"]["_pen"] = kis_cs["pen_times"]
    print(f"  {'Kissat-4.0.2-CNF':26s}: {kis_cs['n_solved']:2d}/{len(hard_a_rows)} | PAR-2={kis_cs['par2']:.3f}s CI95={kis_cs['par2_ci95_mean']}", flush=True)

    def_pc = part_c_sum["Xorricane-Default"]["_pen"]
    stats_c, keys_c, pvs_c = {}, [], []
    for k in part_c_sum:
        if k == "Xorricane-Default":
            continue
        wt = wilcoxon_paired(part_c_sum[k]["_pen"], def_pc)
        wt["fisher_p"] = round(_fisher_two_sided(part_c_sum[k]["n_solved"], len(hard_a_rows), part_c_sum["Xorricane-Default"]["n_solved"], len(hard_a_rows)), 6)
        stats_c[k] = wt; keys_c.append(k); pvs_c.append(wt["p_value"])
    for k, ap in zip(keys_c, holm_bonferroni(pvs_c)):
        stats_c[k]["p_adj_holm"] = round(ap, 6)
    for v in part_c_sum.values():
        v.pop("_pen", None)

    out = {
        "experiment": "e2_long_cutoff_cpp_scorer",
        "scorer_binary": "lincascade_scorer (g++ 15.1.1 -O3 -std=c++17, Linux Docker)",
        "part_a_bench_b_44_12s": {"t_cap_s": 12, "n_instances": 44, "summary": part_a_sum, "stats_vs_xorricane_default": stats_a, "per_instance": part_a_raw},
        "part_b_bench_b_hard_60s": {"t_cap_s": 60, "n_instances": len(hard_b_ids), "instance_ids": hard_b_ids, "summary": part_b_sum, "stats_vs_xorricane_default": stats_b, "per_instance": part_b_raw},
        "part_c_bench_a_hard_60s": {"t_cap_s": 60, "n_instances": len(hard_a_rows), "stems": [r["stem"] for r in hard_a_rows], "summary": part_c_sum, "stats_vs_xorricane_default": stats_c, "per_instance": part_c_raw},
        "elapsed_s": round(time.perf_counter() - t0, 2),
    }
    out_p = ROOT / "results" / "raw_json" / "e2_long_cutoff.json"
    out_p.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"\n[E2-Long] DONE in {out['elapsed_s']}s -> {out_p}")


if __name__ == "__main__":
    main()
