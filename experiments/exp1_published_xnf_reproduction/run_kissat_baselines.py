"""Run native Linux Kissat 4.0.2 (Docker, single-core pinned) on:
  - All 50 published Benchmark A instances (T_cap = 20s) -> merged into e1_published_xnf.json
  - All 44 locked Benchmark B instances (T_cap = 12s) -> saved to e2_kissat_linux.json

Uses 2 strictly separate physical-core-pinned containers (--cpuset-cpus=0 and --cpuset-cpus=2)
so every solver invocation executes on a single dedicated core with zero contention.
"""

from __future__ import annotations

import concurrent.futures as cf
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from evondab.statistics.rigor import bootstrap_ci, cactus_points, par2_score, summary_stats

BIN_DIR = (ROOT / "third_party" / "bin").resolve()
IMAGE = "jdanner/xorricane:latest"


def _start_container(name: str, cpuset: str, work_dir: Path) -> None:
    subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=15)
    r = subprocess.run(
        [
            "docker", "run", "-d", "--name", name,
            f"--cpuset-cpus={cpuset}",
            "--entrypoint", "sleep",
            "-v", f"{BIN_DIR}:/bin2",
            "-v", f"{work_dir.resolve()}:/work",
            IMAGE, "infinity",
        ],
        capture_output=True, text=True, timeout=30,
    )
    if r.returncode != 0:
        raise RuntimeError(f"Failed to start {name}: {r.stderr}")


def _solve_one(cname: str, fname: str, timeout_s: int) -> Tuple[str, float, int]:
    t0 = time.perf_counter()
    try:
        r = subprocess.run(
            ["docker", "exec", cname, "/bin2/kissat", f"--time={timeout_s}", "-n", f"/work/{fname}"],
            capture_output=True, text=True, timeout=timeout_s + 8,
        )
        wall = time.perf_counter() - t0
        out = (r.stdout or "") + "\n" + (r.stderr or "")
        if "s SATISFIABLE" in out or r.returncode == 10:
            return "SAT", min(wall, float(timeout_s)), r.returncode
        if "s UNSATISFIABLE" in out or r.returncode == 20:
            return "UNSAT", min(wall, float(timeout_s)), r.returncode
        return "TIMEOUT", float(timeout_s), r.returncode
    except subprocess.TimeoutExpired:
        return "TIMEOUT", float(timeout_s), -1


def _run_batch(files: List[Path], timeout_s: int, label: str) -> List[Dict]:
    work_dir = files[0].parent.resolve()
    c0, c1 = f"evondab-kissat-{label}-0", f"evondab-kissat-{label}-1"
    _start_container(c0, "0", work_dir)
    _start_container(c1, "2", work_dir)
    results: List[Optional[Dict]] = [None] * len(files)
    try:
        def _job(idx_path):
            idx, p = idx_path
            cn = c0 if (idx % 2 == 0) else c1
            st, wall, rc = _solve_one(cn, p.name, timeout_s)
            return idx, {"stem": p.stem, "status": st, "solved": st in ("SAT", "UNSAT"), "wall_s": round(wall, 5), "rc": rc}

        with cf.ThreadPoolExecutor(max_workers=2) as ex:
            for done, (idx, row) in enumerate(ex.map(_job, list(enumerate(files))), 1):
                results[idx] = row
                if done % 10 == 0 or done == len(files):
                    ns = sum(1 for x in results if x and x["solved"])
                    print(f"  [{label}] {done}/{len(files)} done | solved so far={ns}", flush=True)
    finally:
        subprocess.run(["docker", "rm", "-f", c0, c1], capture_output=True, timeout=15)
    return results


def _summarize(rows: List[Dict], t_cap: float) -> Dict:
    times = [r["wall_s"] for r in rows]
    solved = [r["solved"] for r in rows]
    pen = [t if ok else 2.0 * t_cap for t, ok in zip(times, solved)]
    p2, p2_lo, p2_hi = bootstrap_ci(pen, stat="mean", n_boot=2000, seed=42)
    solved_t = [t for t, ok in zip(times, solved) if ok]
    return {
        "n_instances": len(rows),
        "n_solved": int(sum(solved)),
        "solve_rate": round(sum(solved) / max(1, len(solved)), 4),
        "par2": round(par2_score(times, solved, t_cap), 4),
        "par2_ci95_mean": [round(p2_lo, 4), round(p2_hi, 4)],
        "median_solved_s": round(float(np.median(solved_t)), 5) if solved_t else None,
        "time_stats_solved": summary_stats(solved_t),
        "cactus": cactus_points(times, solved, t_cap),
    }


def main() -> None:
    t0 = time.perf_counter()

    # 1. Benchmark A (50 published Ascon instances, T_cap = 20s)
    man_a = json.loads((ROOT / "benchmarks" / "benchmark_metadata" / "published_ascon_manifest.json").read_text())
    pub_dir = ROOT / "benchmarks" / "published_xnf_ascon"
    files_a = [pub_dir / f"{r['stem']}.cnf" for r in man_a["instances"]]
    print(f"[Kissat 4.0.2] Running Benchmark A ({len(files_a)} instances, T_cap=20s)...")
    rows_a = _run_batch(files_a, 20, "bencha")
    sum_a = _summarize(rows_a, 20.0)
    print(f"  => Kissat-4.0.2-CNF Bench A: {sum_a['n_solved']}/50 | PAR-2={sum_a['par2']:.3f}s CI95={sum_a['par2_ci95_mean']} | med_solved={sum_a['median_solved_s']}s")

    # Merge cleanly into e1_published_xnf.json
    e1_p = ROOT / "results" / "raw_json" / "e1_published_xnf.json"
    e1 = json.loads(e1_p.read_text(encoding="utf-8"))
    e1["summary"]["Kissat-4.0.2-CNF"] = sum_a
    e1["per_instance"]["Kissat-4.0.2-CNF"] = [
        {"stem": r["stem"], "status": r["status"], "wall_s": r["wall_s"], "conflicts": None}
        for r in rows_a
    ]
    e1["kissat_note"] = "Kissat 4.0.2 (rel-4.0.2, commit f7e5776) compiled natively in Linux Docker (GCC 15.1.1 -O3 -DNDEBUG -DQUIET), pinned single-core (--cpuset-cpus=0/2), T_cap=20s."
    e1_p.write_text(json.dumps(e1, indent=2), encoding="utf-8")

    # 2. Benchmark B (44 locked SP 800-232 instances, T_cap = 12s)
    man_b = [r for r in json.loads((ROOT / "benchmarks" / "benchmark_metadata" / "benchmark_b_manifest.json").read_text()) if r["split"] == "test_locked"]
    files_b = [ROOT / "data" / "test_locked" / f"{r['instance_id']}.cnf" for r in man_b]
    print(f"[Kissat 4.0.2] Running Benchmark B test_locked ({len(files_b)} instances, T_cap=12s)...")
    rows_b = _run_batch(files_b, 12, "benchb")
    sum_b = _summarize(rows_b, 12.0)
    print(f"  => Kissat-4.0.2-CNF Bench B: {sum_b['n_solved']}/44 | PAR-2={sum_b['par2']:.3f}s CI95={sum_b['par2_ci95_mean']} | med_solved={sum_b['median_solved_s']}s")

    out_b = {
        "solver": "Kissat-4.0.2-CNF",
        "commit": "f7e57764c19cf35198830575492dc9d80e872b55",
        "t_cap_s": 12,
        "bench_a_summary": sum_a,
        "bench_b_summary": sum_b,
        "bench_b_per_instance": rows_b,
        "bench_a_per_instance": rows_a,
        "elapsed_s": round(time.perf_counter() - t0, 2),
    }
    out_p = ROOT / "results" / "raw_json" / "e2_kissat_linux.json"
    out_p.write_text(json.dumps(out_b, indent=2), encoding="utf-8")
    print(f"[Kissat 4.0.2] DONE in {out_b['elapsed_s']}s -> {out_p}")


if __name__ == "__main__":
    main()
