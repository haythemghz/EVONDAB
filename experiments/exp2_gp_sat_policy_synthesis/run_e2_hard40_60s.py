"""Scaled 60-s Hard Benchmark (n = 40 brand-new, key-disjoint SP 800-232 AEAD instances).

Pre-specified strictly by configuration (zero solver-outcome filtering!):
  - (1, 1, 96):  16 instances
  - (1, 1, 104): 16 instances
  - (1, 1, 80):   8 instances
Zero key overlap with Benchmark B (96 keys) or test_fresh (50 keys).

Compares strictly single-core on 3 disjoint pinned physical cores (--cpuset-cpus=0, 2, 4), T_cap = 60s:
  1. Xorricane-Default
  2. Frozen LC-Seed101-Cpp (k=8, multi-variable XOR-bridge linerals, native C++17 scorer)
  3. Kissat-4.0.2-CNF (native Linux Docker)

Checkpointed per solver row in `results/checkpoints/hard40_rows/`.
Reports PAR-2 w/ 95% mean bootstrap CI, paired Wilcoxon, Cliff's delta, Fisher, and exact McNemar!
"""

from __future__ import annotations

import concurrent.futures as cf
import hashlib
import json
import random
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

import numpy as np
from scipy import stats

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from evondab.encodings.circuit import encode_ascon_aead_sp800_232
from evondab.instances.factory import sha256_file
from evondab.statistics.rigor import bootstrap_ci, cactus_points, holm_bonferroni, par2_score, wilcoxon_paired

T_CAP = 60
MASTER_SEED = 202701
BIN_DIR = (ROOT / "third_party" / "bin").resolve()
CKPT_DIR = ROOT / "results" / "checkpoints" / "hard40_rows"
CKPT_DIR.mkdir(parents=True, exist_ok=True)
XORR_IMG = "jdanner/xorricane:latest"
XORR_BIN = "/xorricane/build/xorricane"
CORES = ("0", "2", "4")


def _generate_hard40() -> List[Dict]:
    out_dir = ROOT / "data" / "hard40_60s"
    man_p = ROOT / "benchmarks" / "benchmark_metadata" / "benchmark_hard40_manifest.json"
    if man_p.exists():
        rows = json.loads(man_p.read_text(encoding="utf-8"))
        if len(rows) == 40 and all((out_dir / f"{r['instance_id']}.xnf").exists() for r in rows):
            return rows

    used: Set[str] = set()
    for mp in ("benchmark_b_manifest.json", "benchmark_b_fresh_manifest.json"):
        p = ROOT / "benchmarks" / "benchmark_metadata" / mp
        if p.exists():
            used.update(r["key_id_hash"] for r in json.loads(p.read_text()))

    specs = [(1, 1, 96, 16), (1, 1, 104, 16), (1, 1, 80, 8)]
    rng = random.Random(MASTER_SEED)
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for a, b, ku, cnt in specs:
        for i in range(cnt):
            while True:
                key = rng.randbytes(16)
                kh = hashlib.sha256(key).hexdigest()[:12]
                if kh not in used:
                    used.add(kh)
                    break
            nonce = rng.randbytes(16)
            pt = rng.randbytes(16)
            iid = f"h40_a{a}_b{b}_k{ku}_{i:02d}"
            enc = encode_ascon_aead_sp800_232(
                instance_id=iid, key=key, queries=[(nonce, b"", pt)],
                a_rounds=a, b_rounds=b, n_unknown=ku,
                observe_rate_ct=True, mask_seed=rng.randint(0, 10**9),
                threat_label="NR-CPA-16B",
            )
            paths = enc.write_files(out_dir / iid)
            rows.append({
                "instance_id": iid, "split": "hard40_60s",
                "a_rounds": a, "b_rounds": b, "n_unknown": ku,
                "n_vars": enc.n_vars, "n_cnf_clauses": len(enc.cnf_clauses),
                "n_xors": len(enc.xor_constraints),
                "cnf_sha256": sha256_file(paths["cnf"]),
                "xnf_sha256": sha256_file(paths["xnf"]),
                "key_id_hash": kh,
            })
    assert len(rows) == 40
    man_p.write_text(json.dumps(rows, indent=2), encoding="utf-8")
    return rows


def _start_c(name: str, cpuset: str, work_dir: Path, g_dir: Path) -> None:
    last_err = ""
    for attempt in range(4):
        subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=20)
        r = subprocess.run([
            "docker", "run", "-d", "--name", name, f"--cpuset-cpus={cpuset}",
            "--entrypoint", "sleep",
            "-v", f"{work_dir}:/work", "-v", f"{BIN_DIR}:/bin2", "-v", f"{g_dir}:/genomes",
            XORR_IMG, "infinity",
        ], capture_output=True, text=True, timeout=40)
        if r.returncode == 0:
            return
        last_err = r.stderr
        time.sleep(6.0 * (attempt + 1))
    raise RuntimeError(f"Failed to start {name}: {last_err}")


def _parse_xnf(out: str, wall_fb: float) -> Tuple[str, float, Optional[int]]:
    st = "SAT" if re.search(r"^s SATISFIABLE", out, re.M) else ("UNSAT" if re.search(r"^s UNSATISFIABLE", out, re.M) else "TIMEOUT")
    wall = wall_fb
    tm = re.search(r"(?:total time|solving time|time\s*[:=])\s*([0-9]+\.?[0-9]*)\s*s?", out, re.I)
    if tm:
        try:
            wall = float(tm.group(1))
        except ValueError:
            pass
    if st == "TIMEOUT":
        wall = float(T_CAP)
    m = re.search(r"(?:^c\s+#?conflicts?\s*[:=\s]+|conflicts?\s*[:=]\s*)(\d+)", out, re.I | re.M)
    return st, min(wall, float(T_CAP)), (int(m.group(1)) if m else None)


def _run_xnf_row(key: str, ids: List[str], work_dir: Path, g_dir: Path, genome_fn: Optional[str], gp_len: int, extra_args: List[str]) -> List[Dict]:
    cp = CKPT_DIR / f"{key}.json"
    if cp.exists():
        return json.loads(cp.read_text(encoding="utf-8"))
    cnames = [f"evondab-h40-{i}" for i in range(len(CORES))]
    for cn, cs in zip(cnames, CORES):
        _start_c(cn, cs, work_dir, g_dir)
    out: List[Optional[Dict]] = [None] * len(ids)
    try:
        def _job(idx_id):
            idx, iid = idx_id
            cn = cnames[idx % len(cnames)]
            ovh_s, n_multi, red = 0.0, 0, 0.0
            gp_host = None
            cmd = ["docker", "exec", cn, XORR_BIN, "-t", str(T_CAP)]
            if genome_fn and gp_len > 0:
                sr = subprocess.run(["docker", "exec", cn, "/bin2/lincascade_scorer", f"/work/{iid}.xnf", f"/genomes/{genome_fn}", str(gp_len), "lineral", "80"], capture_output=True, text=True, timeout=30)
                if sr.returncode == 0 and sr.stdout.strip().startswith("{"):
                    sc = json.loads(sr.stdout.strip())
                    ovh_s = float(sc["total_ms"]) / 1000.0
                    n_multi = int(sc["n_multi"])
                    red = float(sc["redundancy_rate"])
                    if sc["gp"]:
                        gpn = f"gp_h40_{key}_{idx}.txt"
                        gp_host = work_dir / gpn
                        gp_host.write_bytes(("\n".join(sc["gp"]) + "\n").encode("ascii"))
                        cmd.extend(["-gp", f"/work/{gpn}"])
            cmd.extend(extra_args)
            cmd.append(f"/work/{iid}.xnf")
            t0 = time.perf_counter()
            try:
                r = subprocess.run(cmd, capture_output=True, text=True, timeout=T_CAP + 12)
                st, wi, cf_n = _parse_xnf((r.stdout or "") + "\n" + (r.stderr or ""), time.perf_counter() - t0)
            except subprocess.TimeoutExpired:
                st, wi, cf_n = "TIMEOUT", float(T_CAP), None
            finally:
                if gp_host and gp_host.exists():
                    gp_host.unlink(missing_ok=True)
            ok = st in ("SAT", "UNSAT")
            tot = min(float(T_CAP), wi + ovh_s) if ok else float(T_CAP)
            return idx, {"id": iid, "status": st, "solved": ok, "solver_s": round(wi, 5), "cpp_ovh_ms": round(ovh_s * 1000.0, 3), "total_s": round(tot, 5), "conflicts": cf_n, "n_multi": n_multi, "redundancy_rate": red}

        with cf.ThreadPoolExecutor(max_workers=len(CORES)) as ex:
            for idx, row in ex.map(_job, list(enumerate(ids))):
                out[idx] = row
    finally:
        subprocess.run(["docker", "rm", "-f", *cnames], capture_output=True, timeout=20)
    cp.write_text(json.dumps(out, indent=2), encoding="utf-8")
    return out


def _run_kissat_row(key: str, ids: List[str], work_dir: Path, g_dir: Path) -> List[Dict]:
    cp = CKPT_DIR / f"{key}.json"
    if cp.exists():
        return json.loads(cp.read_text(encoding="utf-8"))
    cnames = [f"evondab-h40k-{i}" for i in range(len(CORES))]
    for cn, cs in zip(cnames, CORES):
        _start_c(cn, cs, work_dir, g_dir)
    out: List[Optional[Dict]] = [None] * len(ids)
    try:
        def _job(idx_id):
            idx, iid = idx_id
            cn = cnames[idx % len(cnames)]
            t0 = time.perf_counter()
            try:
                r = subprocess.run(["docker", "exec", cn, "/bin2/kissat", f"--time={T_CAP}", "-n", f"/work/{iid}.cnf"], capture_output=True, text=True, timeout=T_CAP + 12)
                w = time.perf_counter() - t0
                tx = (r.stdout or "") + "\n" + (r.stderr or "")
                st = "SAT" if ("s SATISFIABLE" in tx or r.returncode == 10) else ("UNSAT" if ("s UNSATISFIABLE" in tx or r.returncode == 20) else "TIMEOUT")
            except subprocess.TimeoutExpired:
                st, w = "TIMEOUT", float(T_CAP)
            ok = st in ("SAT", "UNSAT")
            tot = min(float(T_CAP), w) if ok else float(T_CAP)
            return idx, {"id": iid, "status": st, "solved": ok, "solver_s": round(tot, 5), "cpp_ovh_ms": 0.0, "total_s": round(tot, 5), "conflicts": None, "n_multi": 0, "redundancy_rate": 0.0}

        with cf.ThreadPoolExecutor(max_workers=len(CORES)) as ex:
            for idx, row in ex.map(_job, list(enumerate(ids))):
                out[idx] = row
    finally:
        subprocess.run(["docker", "rm", "-f", *cnames], capture_output=True, timeout=20)
    cp.write_text(json.dumps(out, indent=2), encoding="utf-8")
    return out


def _summarize(rows: List[Dict]) -> Tuple[Dict, List[float]]:
    ts = [r["total_s"] for r in rows]
    oks = [r["solved"] for r in rows]
    pen = [t if ok else 2.0 * T_CAP for t, ok in zip(ts, oks)]
    _, lo, hi = bootstrap_ci(pen, stat="mean", n_boot=2000, seed=42)
    sol_t = [t for t, ok in zip(ts, oks) if ok]
    cfs = [r["conflicts"] for r in rows if r["solved"] and r["conflicts"] is not None]
    return {
        "n_instances": len(rows), "n_solved": int(sum(oks)),
        "solve_rate": round(sum(oks) / len(rows), 4),
        "par2": round(par2_score(ts, oks, float(T_CAP)), 4),
        "par2_ci95_mean": [round(lo, 4), round(hi, 4)],
        "median_solved_s": round(float(np.median(sol_t)), 5) if sol_t else None,
        "med_conflicts": float(np.median(cfs)) if cfs else None,
        "mean_cpp_ovh_ms": round(float(np.mean([r["cpp_ovh_ms"] for r in rows])), 2),
        "mean_n_multi": round(float(np.mean([r["n_multi"] for r in rows])), 2),
        "cactus": cactus_points(ts, oks, float(T_CAP)),
    }, pen


def main() -> None:
    t0 = time.perf_counter()
    rows = _generate_hard40()
    ids = [r["instance_id"] for r in rows]
    work_dir = (ROOT / "data" / "hard40_60s").resolve()
    g_dir = (ROOT / "results" / "checkpoints" / "cpp_genomes").resolve()
    g_dir.mkdir(parents=True, exist_ok=True)
    e2 = json.loads((ROOT / "results" / "raw_json" / "e2_gp_sat.json").read_text())
    s101 = next(x for x in e2["xnf"]["runs"] if x["seed"] == 101)["best_genome"]
    (g_dir / "seed101.json").write_text(json.dumps(s101), encoding="utf-8")
    from evondab.gp.gp_sat import PolicyGenome
    s101_args = PolicyGenome.from_dict(s101).to_xnf_args()

    print(f"[Hard-40 @ 60s] Running {len(ids)} fresh key-disjoint instances on 3 pinned cores...", flush=True)
    raw_map, sum_map, pens = {}, {}, {}
    for key, label, gfn, gl, args in [
        ("h40_def", "Xorricane-Default", None, 0, []),
        ("h40_s101", "LC-Seed101-Cpp (k=8 MV)", "seed101.json", 8, s101_args),
    ]:
        rs = _run_xnf_row(key, ids, work_dir, g_dir, gfn, gl, args)
        raw_map[label] = rs; sum_map[label], pens[label] = _summarize(rs)
        s = sum_map[label]
        print(f"  {label:24s}: {s['n_solved']}/40 | PAR-2={s['par2']:.3f}s CI95={s['par2_ci95_mean']} | confl={s['med_conflicts']} | ovh={s['mean_cpp_ovh_ms']:.1f}ms | multi={s['mean_n_multi']}", flush=True)

    kr = _run_kissat_row("h40_kissat", ids, work_dir, g_dir)
    raw_map["Kissat-4.0.2-CNF"] = kr; sum_map["Kissat-4.0.2-CNF"], pens["Kissat-4.0.2-CNF"] = _summarize(kr)
    ks = sum_map["Kissat-4.0.2-CNF"]
    print(f"  {'Kissat-4.0.2-CNF':24s}: {ks['n_solved']}/40 | PAR-2={ks['par2']:.3f}s CI95={ks['par2_ci95_mean']}", flush=True)

    # Exact McNemar discordant pairs: LC-Seed101-Cpp vs Xorricane-Default
    ok_d = [r["solved"] for r in raw_map["Xorricane-Default"]]
    ok_l = [r["solved"] for r in raw_map["LC-Seed101-Cpp (k=8 MV)"]]
    both = sum(1 for a, b in zip(ok_d, ok_l) if a and b)
    lc_only = sum(1 for a, b in zip(ok_d, ok_l) if (not a) and b)
    def_only = sum(1 for a, b in zip(ok_d, ok_l) if a and (not b))
    neither = sum(1 for a, b in zip(ok_d, ok_l) if (not a) and (not b))
    mcnemar_p = float(stats.binomtest(lc_only, lc_only + def_only, 0.5).pvalue) if (lc_only + def_only) > 0 else 1.0

    stats_vs_def, ks_l, pvs = {}, [], []
    ds = sum_map["Xorricane-Default"]["n_solved"]
    for k in ("LC-Seed101-Cpp (k=8 MV)", "Kissat-4.0.2-CNF"):
        wt = wilcoxon_paired(pens[k], pens["Xorricane-Default"])
        wt["fisher_p"] = round(float(stats.fisher_exact([[sum_map[k]["n_solved"], 40 - sum_map[k]["n_solved"]], [ds, 40 - ds]], alternative="two-sided")[1]), 6)
        stats_vs_def[k] = wt; ks_l.append(k); pvs.append(wt["p_value"])
    for k, ap in zip(ks_l, holm_bonferroni(pvs)):
        stats_vs_def[k]["p_adj_holm"] = round(ap, 6)

    out = {
        "experiment": "e2_hard40_60s_confirmation",
        "protocol": "40 brand-new key-disjoint hard SP 800-232 AEAD instances (master_seed=202701; config-only selection: (1,1,96):16, (1,1,104):16, (1,1,80):8; zero solver-outcome filtering; zero key overlap w/ Bench B or test_fresh). T_cap=60s, 3 disjoint pinned physical cores.",
        "t_cap_s": T_CAP, "n_instances": 40,
        "summary": sum_map,
        "stats_vs_xorricane_default": stats_vs_def,
        "mcnemar_lc_vs_default": {"both_solved": both, "lc_only": lc_only, "default_only": def_only, "neither": neither, "exact_mcnemar_p": round(mcnemar_p, 6)},
        "per_instance": raw_map,
        "elapsed_s": round(time.perf_counter() - t0, 2),
    }
    out_p = ROOT / "results" / "raw_json" / "e2_hard40_60s.json"
    out_p.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"\n[Hard-40 @ 60s] McNemar: both={both}, lc_only={lc_only}, def_only={def_only}, neither={neither}, p={mcnemar_p:.4f}")
    print(f"[Hard-40 @ 60s] DONE in {out['elapsed_s']}s -> {out_p}", flush=True)


if __name__ == "__main__":
    main()
