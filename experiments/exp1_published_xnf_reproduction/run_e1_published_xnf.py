"""Experiment E1: Exact Reproduction of Published 50-Instance Ascon XNF Benchmark (Danner & Kreuzer, JAIR 2026)
plus Cross-Representation Benchmark (Pure CNF, CNF-XOR, XNF-50, 2-XNF) on NIST SP 800-232 AEAD (Benchmark B).
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Dict, List, Tuple

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from evondab.solvers.base import PersistentDockerSolver, PySATAdapter
from evondab.statistics.rigor import cactus_points, par2_score, summary_stats
from evondab.crypto import ascon_sp800_232 as ascon

T_CAP = 20  # uniform single-core cutoff (seconds)


def _cms5_xcnf_worker(path_s: str, out_json: str) -> None:
    from pycryptosat import Solver as CMSSolver
    t0 = time.perf_counter()
    try:
        s = CMSSolver(threads=1)
        for ln in Path(path_s).read_text(encoding="ascii", errors="ignore").splitlines():
            st = ln.strip()
            if not st or st.startswith("c") or st.startswith("p"):
                continue
            if st.startswith("x"):
                toks = [t for t in st[1:].split() if t != "0"]
                if not toks:
                    continue
                vs = []
                rhs = True
                for t in toks:
                    lit = int(t)
                    if lit < 0:
                        rhs = not rhs
                        vs.append(-lit)
                    else:
                        vs.append(lit)
                s.add_xor_clause(vs, rhs)
            else:
                lits = [int(t) for t in st.split() if t != "0"]
                if lits:
                    s.add_clause(lits)
        sat, _ = s.solve()
        status = "SAT" if sat is True else ("UNSAT" if sat is False else "TIMEOUT")
        Path(out_json).write_text(json.dumps({"status": status, "wall_s": time.perf_counter() - t0}), encoding="utf-8")
    except Exception:
        Path(out_json).write_text(json.dumps({"status": "ERROR", "wall_s": time.perf_counter() - t0}), encoding="utf-8")


def _solve_xcnf_cms5(xcnf_path: Path, timeout_s: float) -> Dict:
    """Solve published .xcnf (DIMACS-XOR) file using CryptoMiniSat 5 via temp-file IPC."""
    import multiprocessing as mp
    import tempfile

    with tempfile.TemporaryDirectory() as td:
        out_p = Path(td) / "out.json"
        p = mp.Process(target=_cms5_xcnf_worker, args=(str(xcnf_path), str(out_p)))
        p.start()
        p.join(timeout=timeout_s + 1.0)
        if p.is_alive():
            p.terminate(); p.join(timeout=2.0)
            if p.is_alive(): p.kill()
            return {"status": "TIMEOUT", "wall_s": timeout_s, "conflicts": None}
        if not out_p.exists():
            return {"status": "ERROR", "wall_s": timeout_s, "conflicts": None}
        d = json.loads(out_p.read_text(encoding="utf-8"))
        return {"status": d["status"], "wall_s": min(float(d["wall_s"]), timeout_s), "conflicts": None}


def run_published_50(max_instances: int = 50) -> Dict:
    pub_dir = ROOT / "benchmarks" / "published_xnf_ascon"
    manifest = json.loads((ROOT / "benchmarks" / "benchmark_metadata" / "published_ascon_manifest.json").read_text())
    insts = manifest["instances"][:max_instances]
    work_dir = ROOT / "results" / "solver_logs" / "e1_work"
    work_dir.mkdir(parents=True, exist_ok=True)

    # Copy needed xnf/2xnf into work_dir (flat mount for Docker speed)
    for row in insts:
        stem = row["stem"]
        for ext in ("xnf", "2xnf"):
            src = pub_dir / f"{stem}.{ext}"
            dst = work_dir / f"{stem}.{ext}"
            if src.exists() and not dst.exists():
                dst.write_bytes(src.read_bytes())

    xorr = PersistentDockerSolver("jdanner/xorricane:latest", "/xorricane/build/xorricane", "evondab-xorricane", work_dir, "Xorricane-v0.4.2.11")
    xorn = PersistentDockerSolver("jdanner/2xornado:latest", "/2xornado/2xornado", "evondab-2xornado", work_dir, "2-Xornado")

    solvers_list = [
        "Xorricane-XNF",
        "Xorricane-2XNF",
        "2-Xornado-2XNF",
        "MapleChrono-CNF",
        "CaDiCaL-3.0.0-CNF",
        "Glucose-4.2-CNF",
        "CMS5-XCNF",
    ]
    raw_results: Dict[str, List[Dict]] = {s: [] for s in solvers_list}

    print(f"[E1] Benchmarking {len(insts)} EXACT official published Ascon instances (T_cap={T_CAP}s)...")
    for idx, row in enumerate(insts):
        stem = row["stem"]
        p_xnf = work_dir / f"{stem}.xnf"
        p_2xnf = work_dir / f"{stem}.2xnf"
        p_cnf = pub_dir / f"{stem}.cnf"
        p_xcnf = pub_dir / f"{stem}.xcnf"

        r_x = xorr.solve_xnf_file(p_xnf, f"{stem}_x", timeout_s=T_CAP)
        raw_results["Xorricane-XNF"].append({"stem": stem, "status": r_x.status, "wall_s": round(r_x.wall_s, 5), "conflicts": r_x.conflicts})

        r_x2 = xorr.solve_xnf_file(p_2xnf, f"{stem}_x2", timeout_s=T_CAP)
        raw_results["Xorricane-2XNF"].append({"stem": stem, "status": r_x2.status, "wall_s": round(r_x2.wall_s, 5), "conflicts": r_x2.conflicts})

        r_2o = xorn.solve_xnf_file(p_2xnf, f"{stem}_2o", timeout_s=T_CAP)
        raw_results["2-Xornado-2XNF"].append({"stem": stem, "status": r_2o.status, "wall_s": round(r_2o.wall_s, 5), "conflicts": r_2o.conflicts})

        for lbl, pyname in (("MapleChrono-CNF", "maplechrono"), ("CaDiCaL-3.0.0-CNF", "cadical300"), ("Glucose-4.2-CNF", "glucose42")):
            rk = PySATAdapter(pyname).solve_cnf_file(p_cnf, timeout_s=float(T_CAP))
            raw_results[lbl].append({"stem": stem, "status": rk.status, "wall_s": round(rk.wall_s, 5), "conflicts": rk.conflicts})

        rc = _solve_xcnf_cms5(p_xcnf, timeout_s=float(T_CAP))
        raw_results["CMS5-XCNF"].append({"stem": stem, "status": rc["status"], "wall_s": round(rc["wall_s"], 5), "conflicts": None})

        if (idx + 1) % 10 == 0 or idx + 1 == len(insts):
            print(f"  Progress {idx + 1}/{len(insts)} done.")

    summary = {}
    for s in solvers_list:
        rs = raw_results[s]
        times = [r["wall_s"] for r in rs]
        solved = [r["status"] in ("SAT", "UNSAT") for r in rs]
        confls = [r["conflicts"] for r in rs if r["conflicts"] is not None and r["status"] in ("SAT", "UNSAT")]
        summary[s] = {
            "n_instances": len(rs),
            "n_solved": int(sum(solved)),
            "solve_rate": round(sum(solved) / max(1, len(rs)), 4),
            "par2": round(par2_score(times, solved, float(T_CAP)), 4),
            "time_stats_solved": summary_stats([t for t, ok in zip(times, solved) if ok]),
            "conflict_stats_solved": summary_stats(confls) if confls else None,
            "cactus": cactus_points(times, solved, float(T_CAP)),
        }
        print(f"  {s:20s}: solved={summary[s]['n_solved']:2d}/{len(rs)}  PAR-2={summary[s]['par2']:6.3f}s  med_solved={summary[s]['time_stats_solved']['median']:.4f}s")

    return {
        "reproduction_status": "EXACT_REPRODUCTION",
        "source": "j-danner/Xorricane-paper@benchmark_files/ascon.zip",
        "t_cap_s": T_CAP,
        "n_instances": len(insts),
        "summary": summary,
        "per_instance": raw_results,
    }


def main() -> None:
    t0 = time.perf_counter()
    res = run_published_50(max_instances=50)
    res["elapsed_s"] = round(time.perf_counter() - t0, 2)
    out = ROOT / "results" / "raw_json" / "e1_published_xnf.json"
    out.write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(f"[E1] DONE in {res['elapsed_s']}s -> {out}")


if __name__ == "__main__":
    main()
