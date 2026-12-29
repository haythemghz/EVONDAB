"""Checkpointed E2-Long runner: Native C++17 LinCascade Scorer + T_cap = 60s on Hard Instances.

Runs 3 strictly isolated single-core Docker containers pinned to disjoint physical cores
(--cpuset-cpus=0, 2, 4 on i7-12700H) so every solver stays 100% single-core with zero contention.
Saves every solver row immediately to `results/checkpoints/e2long_*.json`.
"""

from __future__ import annotations

import concurrent.futures as cf
import json
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
from scipy import stats

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from evondab.gp.gp_sat import PolicyGenome, fixed_pair_force_genome
from evondab.statistics.rigor import bootstrap_ci, cactus_points, holm_bonferroni, par2_score, wilcoxon_paired

BIN_DIR = (ROOT / "third_party" / "bin").resolve()
CKPT_DIR = ROOT / "results" / "checkpoints" / "e2long_rows"
CKPT_DIR.mkdir(parents=True, exist_ok=True)
XORR_IMG = "jdanner/xorricane:latest"
XORN_IMG = "jdanner/2xornado:latest"
XORR_BIN = "/xorricane/build/xorricane"
XORN_BIN = "/2xornado/2xornado"
CORES = ("0", "2", "4")


def _start_c(name: str, image: str, cpuset: str, work_dir: Path, extra_mounts: Optional[List[str]] = None) -> None:
    last_err = ""
    for attempt in range(4):
        subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=20)
        cmd = ["docker", "run", "-d", "--name", name, f"--cpuset-cpus={cpuset}", "--entrypoint", "sleep", "-v", f"{work_dir.resolve()}:/work"]
        if extra_mounts:
            cmd.extend(extra_mounts)
        cmd.extend([image, "infinity"])
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=40)
        if r.returncode == 0:
            return
        last_err = r.stderr
        time.sleep(6.0 * (attempt + 1))
    raise RuntimeError(f"Failed to start {name}: {last_err}")


def _parse_xnf_out(out: str, wall_fallback: float, t_cap: float) -> Tuple[str, float, Optional[int]]:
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
    return st, min(wall, t_cap), (int(m.group(1)) if m else None)


def _run_xnf_row(key: str, files: List[Path], genome_name: Optional[str], gp_len: int, pool_mode: str,
                 extra_args: List[str], t_cap: int, solver_img: str, solver_bin: str, g_dir: Path) -> List[Dict]:
    cp = CKPT_DIR / f"{key}.json"
    if cp.exists():
        return json.loads(cp.read_text(encoding="utf-8"))
    work_dir = files[0].parent.resolve()
    mounts = ["-v", f"{BIN_DIR}:/bin2", "-v", f"{g_dir.resolve()}:/genomes"]
    cnames = [f"evondab-l2-{i}" for i in range(len(CORES))]
    for cn, cs in zip(cnames, CORES):
        _start_c(cn, solver_img, cs, work_dir, mounts)
    results: List[Optional[Dict]] = [None] * len(files)
    try:
        def _job(idx_p):
            idx, p = idx_p
            cn = cnames[idx % len(cnames)]
            ovh_s, n_multi, red_rate = 0.0, 0, 0.0
            gp_host = None
            cmd = ["docker", "exec", cn, solver_bin, "-t", str(t_cap)]
            if genome_name and gp_len > 0:
                sr = subprocess.run(
                    ["docker", "exec", cn, "/bin2/lincascade_scorer", f"/work/{p.name}", f"/genomes/{genome_name}", str(gp_len), pool_mode, "80"],
                    capture_output=True, text=True, timeout=30,
                )
                if sr.returncode == 0 and sr.stdout.strip().startswith("{"):
                    sc = json.loads(sr.stdout.strip())
                    ovh_s = float(sc["total_ms"]) / 1000.0
                    n_multi = int(sc["n_multi"])
                    red_rate = float(sc["redundancy_rate"])
                    if sc["gp"]:
                        gpn = f"gp_l2_{key}_{idx}.txt"
                        gp_host = work_dir / gpn
                        gp_host.write_bytes(("\n".join(sc["gp"]) + "\n").encode("ascii"))
                        cmd.extend(["-gp", f"/work/{gpn}"])
            cmd.extend(extra_args)
            cmd.append(f"/work/{p.name}")
            t0 = time.perf_counter()
            try:
                r = subprocess.run(cmd, capture_output=True, text=True, timeout=t_cap + 12)
                wall_ext = time.perf_counter() - t0
                st, wall_in, confl = _parse_xnf_out((r.stdout or "") + "\n" + (r.stderr or ""), wall_ext, float(t_cap))
            except subprocess.TimeoutExpired:
                st, wall_in, confl = "TIMEOUT", float(t_cap), None
            finally:
                if gp_host and gp_host.exists():
                    gp_host.unlink(missing_ok=True)
            ok = st in ("SAT", "UNSAT")
            tot_s = min(float(t_cap), wall_in + ovh_s) if ok else float(t_cap)
            return idx, {"id": p.stem, "status": st, "solved": ok, "solver_s": round(wall_in, 5), "cpp_ovh_ms": round(ovh_s * 1000.0, 3), "total_s": round(tot_s, 5), "conflicts": confl, "n_multi": n_multi, "redundancy_rate": red_rate}

        with cf.ThreadPoolExecutor(max_workers=len(CORES)) as ex:
            for idx, row in ex.map(_job, list(enumerate(files))):
                results[idx] = row
    finally:
        subprocess.run(["docker", "rm", "-f", *cnames], capture_output=True, timeout=20)
    cp.write_text(json.dumps(results, indent=2), encoding="utf-8")
    return results


def _run_kissat_row(key: str, files: List[Path], t_cap: int) -> List[Dict]:
    cp = CKPT_DIR / f"{key}.json"
    if cp.exists():
        return json.loads(cp.read_text(encoding="utf-8"))
    work_dir = files[0].parent.resolve()
    mounts = ["-v", f"{BIN_DIR}:/bin2"]
    cnames = [f"evondab-lk-{i}" for i in range(len(CORES))]
    for cn, cs in zip(cnames, CORES):
        _start_c(cn, XORR_IMG, cs, work_dir, mounts)
    results: List[Optional[Dict]] = [None] * len(files)
    try:
        def _job(idx_p):
            idx, p = idx_p
            cn = cnames[idx % len(cnames)]
            t0 = time.perf_counter()
            try:
                r = subprocess.run(["docker", "exec", cn, "/bin2/kissat", f"--time={t_cap}", "-n", f"/work/{p.name}"], capture_output=True, text=True, timeout=t_cap + 12)
                wall = time.perf_counter() - t0
                out = (r.stdout or "") + "\n" + (r.stderr or "")
                st = "SAT" if ("s SATISFIABLE" in out or r.returncode == 10) else ("UNSAT" if ("s UNSATISFIABLE" in out or r.returncode == 20) else "TIMEOUT")
            except subprocess.TimeoutExpired:
                st, wall = "TIMEOUT", float(t_cap)
            ok = st in ("SAT", "UNSAT")
            tot_s = min(float(t_cap), wall) if ok else float(t_cap)
            return idx, {"id": p.stem, "status": st, "solved": ok, "solver_s": round(tot_s, 5), "cpp_ovh_ms": 0.0, "total_s": round(tot_s, 5), "conflicts": None, "n_multi": 0, "redundancy_rate": 0.0}

        with cf.ThreadPoolExecutor(max_workers=len(CORES)) as ex:
            for idx, row in ex.map(_job, list(enumerate(files))):
                results[idx] = row
    finally:
        subprocess.run(["docker", "rm", "-f", *cnames], capture_output=True, timeout=20)
    cp.write_text(json.dumps(results, indent=2), encoding="utf-8")
    return results


def _summarize(rows: List[Dict], t_cap: float) -> Dict:
    times = [r["total_s"] for r in rows]
    solved = [r["solved"] for r in rows]
    pen = [t if ok else 2.0 * t_cap for t, ok in zip(times, solved)]
    _, lo, hi = bootstrap_ci(pen, stat="mean", n_boot=2000, seed=42)
    sol_t = [t for t, ok in zip(times, solved) if ok]
    confls = [r["conflicts"] for r in rows if r["solved"] and r["conflicts"] is not None]
    return {
        "n_instances": len(rows),
        "n_solved": int(sum(solved)),
        "solve_rate": round(sum(solved) / max(1, len(solved)), 4),
        "par2": round(par2_score(times, solved, t_cap), 4),
        "par2_ci95_mean": [round(lo, 4), round(hi, 4)],
        "median_solved_s": round(float(np.median(sol_t)), 5) if sol_t else None,
        "med_conflicts": float(np.median(confls)) if confls else None,
        "mean_cpp_ovh_ms": round(float(np.mean([r["cpp_ovh_ms"] for r in rows])), 3),
        "mean_n_multi": round(float(np.mean([r["n_multi"] for r in rows])), 2),
        "mean_redundancy": round(float(np.mean([r["redundancy_rate"] for r in rows])), 4),
        "cactus": cactus_points(times, solved, t_cap),
        "_pen": pen,
    }


def _stats_vs_def(sum_map: Dict[str, Dict], def_key: str, n_inst: int) -> Dict:
    def_pen = sum_map[def_key]["_pen"]
    def_s = sum_map[def_key]["n_solved"]
    out, ks, pvs = {}, [], []
    for k, v in sum_map.items():
        if k == def_key:
            continue
        wt = wilcoxon_paired(v["_pen"], def_pen)
        wt["fisher_p"] = round(float(stats.fisher_exact([[v["n_solved"], n_inst - v["n_solved"]], [def_s, n_inst - def_s]], alternative="two-sided")[1]), 6)
        out[k] = wt; ks.append(k); pvs.append(wt["p_value"])
    for k, ap in zip(ks, holm_bonferroni(pvs)):
        out[k]["p_adj_holm"] = round(ap, 6)
    for v in sum_map.values():
        v.pop("_pen", None)
    return out


def main() -> None:
    t0 = time.perf_counter()
    e2 = json.loads((ROOT / "results" / "raw_json" / "e2_gp_sat.json").read_text())
    e2a = json.loads((ROOT / "results" / "raw_json" / "e2_benchmark_a.json").read_text())
    def_b_te = json.loads((ROOT / "results" / "checkpoints" / "e2b_defaults.json").read_text())["xnf_def_te"]
    g_dir = (ROOT / "results" / "checkpoints" / "cpp_genomes").resolve()
    g_dir.mkdir(parents=True, exist_ok=True)
    genomes = {}
    for sd in (100, 101, 103):
        r = next(x for x in e2["xnf"]["runs"] if x["seed"] == sd)
        pg = PolicyGenome.from_dict(r["best_genome"])
        fn = f"seed{sd}.json"
        (g_dir / fn).write_text(json.dumps(r["best_genome"]), encoding="utf-8")
        genomes[f"seed{sd}"] = (fn, pg)
    pf_g = fixed_pair_force_genome("xnf", 8, "lincascade")
    (g_dir / "pairforce.json").write_text(json.dumps(pf_g.to_dict()), encoding="utf-8")
    genomes["pairforce"] = ("pairforce.json", pf_g)

    man_b = [r for r in json.loads((ROOT / "benchmarks" / "benchmark_metadata" / "benchmark_b_manifest.json").read_text()) if r["split"] == "test_locked"]
    all_b_xnf = [ROOT / "data" / "test_locked" / f"{r['instance_id']}.xnf" for r in man_b]

    # PART A: Bench B 44 @ 12s with C++17 scorer
    print("[E2-Long A] Bench B 44 @ 12s (3 pinned cores)...", flush=True)
    pa_raw, pa_sum = {}, {}
    for key, name, gf, glen, args in [
        ("pa_def", "Xorricane-Default", None, 0, []),
        ("pa_s100", "LC-Seed100-Cpp (k=4)", genomes["seed100"][0], 4, genomes["seed100"][1].to_xnf_args()),
        ("pa_s101", "LC-Seed101-Cpp (k=8 MV)", genomes["seed101"][0], 8, genomes["seed101"][1].to_xnf_args()),
        ("pa_s103", "LC-Seed103-Cpp (k=4)", genomes["seed103"][0], 4, genomes["seed103"][1].to_xnf_args()),
        ("pa_pf", "PairForce-Cpp (k=8)", genomes["pairforce"][0], 8, []),
    ]:
        rows = _run_xnf_row(key, all_b_xnf, gf, glen, "lineral", args, 12, XORR_IMG, XORR_BIN, g_dir)
        s = _summarize(rows, 12.0)
        pa_raw[name] = rows; pa_sum[name] = s
        print(f"  {name:26s}: {s['n_solved']:2d}/44 | PAR-2={s['par2']:.3f}s CI95={s['par2_ci95_mean']} | confl={s['med_conflicts']} | ovh={s['mean_cpp_ovh_ms']:.1f}ms", flush=True)
    pa_stats = _stats_vs_def(pa_sum, "Xorricane-Default", 44)

    # PART B: Bench B HARD 18 @ 60s
    ok_by, t_by = def_b_te["solved_by_id"], def_b_te["times_by_id"]
    unsolved_b = [r["instance_id"] for r in man_b if not ok_by[r["instance_id"]]]
    hard4_b = sorted([r["instance_id"] for r in man_b if ok_by[r["instance_id"]]], key=lambda x: -t_by[x])[:4]
    hb_ids = unsolved_b + hard4_b
    hb_xnf = [ROOT / "data" / "test_locked" / f"{i}.xnf" for i in hb_ids]
    hb_2xnf = [ROOT / "data" / "test_locked" / f"{i}_2xnf.xnf" for i in hb_ids]
    hb_cnf = [ROOT / "data" / "test_locked" / f"{i}.cnf" for i in hb_ids]
    print(f"\n[E2-Long B] Bench B HARD {len(hb_ids)} @ 60s (3 pinned cores)...", flush=True)
    pb_raw, pb_sum = {}, {}
    for key, name, fs, gf, glen, args, img, bn in [
        ("pb_def", "Xorricane-Default", hb_xnf, None, 0, [], XORR_IMG, XORR_BIN),
        ("pb_s100", "LC-Seed100-Cpp (k=4)", hb_xnf, genomes["seed100"][0], 4, genomes["seed100"][1].to_xnf_args(), XORR_IMG, XORR_BIN),
        ("pb_s101", "LC-Seed101-Cpp (k=8 MV)", hb_xnf, genomes["seed101"][0], 8, genomes["seed101"][1].to_xnf_args(), XORR_IMG, XORR_BIN),
        ("pb_pf", "PairForce-Cpp (k=8)", hb_xnf, genomes["pairforce"][0], 8, [], XORR_IMG, XORR_BIN),
        ("pb_xorn", "2-Xornado-Default", hb_2xnf, None, 0, [], XORN_IMG, XORN_BIN),
    ]:
        rows = _run_xnf_row(key, fs, gf, glen, "lineral", args, 60, img, bn, g_dir)
        s = _summarize(rows, 60.0)
        pb_raw[name] = rows; pb_sum[name] = s
        print(f"  {name:26s}: {s['n_solved']:2d}/{len(hb_ids)} | PAR-2={s['par2']:.3f}s CI95={s['par2_ci95_mean']} | confl={s['med_conflicts']} | ovh={s['mean_cpp_ovh_ms']:.1f}ms", flush=True)
    kb_rows = _run_kissat_row("pb_kissat", hb_cnf, 60)
    kb_s = _summarize(kb_rows, 60.0)
    pb_raw["Kissat-4.0.2-CNF"] = kb_rows; pb_sum["Kissat-4.0.2-CNF"] = kb_s
    print(f"  {'Kissat-4.0.2-CNF':26s}: {kb_s['n_solved']:2d}/{len(hb_ids)} | PAR-2={kb_s['par2']:.3f}s CI95={kb_s['par2_ci95_mean']}", flush=True)
    pb_stats = _stats_vs_def(pb_sum, "Xorricane-Default", len(hb_ids))

    # PART C: Bench A HARD (a in {3, 4} in 20-inst locked test split) @ 60s
    pub_dir = ROOT / "benchmarks" / "published_xnf_ascon"
    te_a_stems = set(e2a["splits"]["test_locked"])
    ha_stems = []
    for st in sorted(te_a_stems):
        xp = pub_dir / f"{st}.xnf"
        a_val = 0
        for ln in xp.read_text(errors="ignore").splitlines()[:10]:
            if ln.startswith("c a ="):
                a_val = int(ln.split("=")[1])
        if a_val in (3, 4):
            ha_stems.append(st)
    ha_xnf = [pub_dir / f"{st}.xnf" for st in ha_stems]
    ha_2xnf = [pub_dir / f"{st}.2xnf" if (pub_dir / f"{st}.2xnf").exists() else pub_dir / f"{st}.xnf" for st in ha_stems]
    ha_cnf = [pub_dir / f"{st}.cnf" for st in ha_stems]
    print(f"\n[E2-Long C] Bench A HARD (a in {{3,4}}, n={len(ha_stems)}) @ 60s (3 pinned cores)...", flush=True)
    pc_raw, pc_sum = {}, {}
    for key, name, fs, gf, glen, args, img, bn in [
        ("pc_xorn", "2-Xornado-Default", ha_2xnf, None, 0, [], XORN_IMG, XORN_BIN),
        ("pc_def", "Xorricane-Default", ha_xnf, None, 0, [], XORR_IMG, XORR_BIN),
        ("pc_s101", "LC-Seed101-Cpp (k=8 MV)", ha_xnf, genomes["seed101"][0], 8, [], XORR_IMG, XORR_BIN),
    ]:
        rows = _run_xnf_row(key, fs, gf, glen, "lineral", args, 60, img, bn, g_dir)
        s = _summarize(rows, 60.0)
        pc_raw[name] = rows; pc_sum[name] = s
        print(f"  {name:26s}: {s['n_solved']:2d}/{len(ha_stems)} | PAR-2={s['par2']:.3f}s CI95={s['par2_ci95_mean']} | confl={s['med_conflicts']} | ovh={s['mean_cpp_ovh_ms']:.1f}ms | multi={s['mean_n_multi']}", flush=True)
    kc_rows = _run_kissat_row("pc_kissat", ha_cnf, 60)
    kc_s = _summarize(kc_rows, 60.0)
    pc_raw["Kissat-4.0.2-CNF"] = kc_rows; pc_sum["Kissat-4.0.2-CNF"] = kc_s
    print(f"  {'Kissat-4.0.2-CNF':26s}: {kc_s['n_solved']:2d}/{len(ha_stems)} | PAR-2={kc_s['par2']:.3f}s CI95={kc_s['par2_ci95_mean']}", flush=True)
    pc_stats = _stats_vs_def(pc_sum, "Xorricane-Default", len(ha_stems))

    out = {
        "experiment": "e2_long_cutoff_cpp_scorer",
        "scorer_binary": "lincascade_scorer (g++ 15.1.1 -O3 -std=c++17, Linux Docker)",
        "part_a_bench_b_44_12s": {"t_cap_s": 12, "n_instances": 44, "summary": pa_sum, "stats_vs_xorricane_default": pa_stats, "per_instance": pa_raw},
        "part_b_bench_b_hard_60s": {"t_cap_s": 60, "n_instances": len(hb_ids), "instance_ids": hb_ids, "summary": pb_sum, "stats_vs_xorricane_default": pb_stats, "per_instance": pb_raw},
        "part_c_bench_a_hard_60s": {"t_cap_s": 60, "n_instances": len(ha_stems), "stems": ha_stems, "summary": pc_sum, "stats_vs_xorricane_default": pc_stats, "per_instance": pc_raw},
        "elapsed_s": round(time.perf_counter() - t0, 2),
    }
    out_p = ROOT / "results" / "raw_json" / "e2_long_cutoff.json"
    out_p.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"\n[E2-Long Complete] DONE in {out['elapsed_s']}s -> {out_p}", flush=True)


if __name__ == "__main__":
    main()
