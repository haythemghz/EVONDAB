"""Prospective Fresh-Key Validation (n = 50 brand-new, key-disjoint NIST SP 800-232 AEAD instances).

Strictly confirms the exploratory Benchmark B CNF-CnC findings under pre-locked parameters:
  - Degree-CnC-k4 (k=4, pilot=2000, exact measured selection overhead)
  - Manual-KeyBit-CnC-Deg (k=4, pilot=2000, exact measured selection overhead)
  - Frozen EvoCNF-GP-NoRole (RNG 501 from Benchmark B)
  - Frozen EvoCNF-GP-WithKeyRole (RNG 602 from Benchmark B)
  - CaDiCaL-3.0.0-Default (unified in-process, 180k conflict budget, T_cap = 12s)
  - Kissat-4.0.2-Default (native Linux Docker, 3 disjoint pinned cores, T_cap = 12s)

ZERO key overlap with all 96 Benchmark B keys (enforced via SHA-256 key_id_hash assertion).
"""

from __future__ import annotations

import concurrent.futures as cf
import hashlib
import json
import random
import subprocess
import sys
import time
from pathlib import Path
from typing import Dict, List, Sequence, Set, Tuple

import numpy as np
from pysat.solvers import Solver
from scipy import stats

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from evondab.encodings.circuit import encode_ascon_aead_sp800_232
from evondab.gp.features import extract_features_from_clauses_and_xors
from evondab.gp.gp_sat import PolicyGenome
from evondab.instances.factory import sha256_file
from evondab.solvers.base import solve_cadical_cnc
from evondab.statistics.rigor import bootstrap_ci, cactus_points, holm_bonferroni, par2_score, wilcoxon_paired

T_CAP = 12.0
CONF_BUDGET = 180_000
PILOT_BUDGET = 2_000
MASTER_SEED = 202699
BIN_DIR = (ROOT / "third_party" / "bin").resolve()
XORR_IMG = "jdanner/xorricane:latest"
CORES = ("0", "2", "4")


def _generate_fresh_50() -> List[Dict]:
    out_dir = ROOT / "data" / "test_fresh"
    man_p = ROOT / "benchmarks" / "benchmark_metadata" / "benchmark_b_fresh_manifest.json"
    if man_p.exists():
        rows = json.loads(man_p.read_text(encoding="utf-8"))
        if len(rows) == 50 and all((out_dir / f"{r['instance_id']}.cnf").exists() for r in rows):
            return rows

    old_b = json.loads((ROOT / "benchmarks" / "benchmark_metadata" / "benchmark_b_manifest.json").read_text())
    used_hashes: Set[str] = {r["key_id_hash"] for r in old_b}

    specs = [
        (1, 1, 80,  7),
        (1, 1, 96,  9),
        (1, 1, 104, 7),
        (2, 1, 32,  7),
        (2, 2, 24,  7),
        (3, 1, 16,  7),
        (3, 2, 12,  6),
    ]
    rng = random.Random(MASTER_SEED)
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for a, b, ku, cnt in specs:
        for i in range(cnt):
            while True:
                key = rng.randbytes(16)
                kh = hashlib.sha256(key).hexdigest()[:12]
                if kh not in used_hashes:
                    used_hashes.add(kh)
                    break
            nonce = rng.randbytes(16)
            pt = rng.randbytes(16)
            iid = f"f_a{a}_b{b}_k{ku}_fresh_{i}"
            enc = encode_ascon_aead_sp800_232(
                instance_id=iid, key=key, queries=[(nonce, b"", pt)],
                a_rounds=a, b_rounds=b, n_unknown=ku,
                observe_rate_ct=True, mask_seed=rng.randint(0, 10**9),
                threat_label="NR-CPA-16B",
            )
            paths = enc.write_files(out_dir / iid)
            rows.append({
                "instance_id": iid, "split": "test_fresh",
                "a_rounds": a, "b_rounds": b, "n_unknown": ku,
                "n_vars": enc.n_vars, "n_cnf_clauses": len(enc.cnf_clauses),
                "n_xors": len(enc.xor_constraints),
                "cnf_sha256": sha256_file(paths["cnf"]),
                "xnf_sha256": sha256_file(paths["xnf"]),
                "key_id_hash": kh,
            })
    assert len(rows) == 50
    old_hashes = {r["key_id_hash"] for r in old_b}
    assert all(r["key_id_hash"] not in old_hashes for r in rows), "Key overlap detected!"
    man_p.write_text(json.dumps(rows, indent=2), encoding="utf-8")
    return rows


def _load_inst(iid: str) -> Dict:
    cnf_p = ROOT / "data" / "test_fresh" / f"{iid}.cnf"
    xnf_p = ROOT / "data" / "test_fresh" / f"{iid}.xnf"
    clauses: List[List[int]] = []
    n_vars = 0
    for ln in cnf_p.read_text(encoding="ascii", errors="ignore").splitlines():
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

    t0 = time.perf_counter()
    cd: Dict[int, int] = {}
    for cl in clauses:
        for l in cl:
            v = abs(l)
            cd[v] = cd.get(v, 0) + 1
    top_deg = sorted(cd.keys(), key=lambda v: (-cd[v], v))[:4]
    deg_ovh_s = time.perf_counter() - t0

    t0 = time.perf_counter()
    uf: Set[int] = set()
    kd: Dict[int, int] = {}
    for cl in clauses:
        if len(cl) == 1:
            uf.add(abs(cl[0]))
        for l in cl:
            v = abs(l)
            if 1 <= v <= 128:
                kd[v] = kd.get(v, 0) + 1
    unk_deg = sorted((v for v in range(1, 129) if v not in uf), key=lambda v: (-kd.get(v, 0), v))[:4]
    kdeg_ovh_s = time.perf_counter() - t0

    t0 = time.perf_counter()
    hyb, xors, ac, uf2 = [], [], {}, set()
    for ln in xnf_p.read_text(encoding="ascii", errors="ignore").splitlines():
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
            xors.append((vs, rhs))
            for v in vs:
                ac[v] = ac.get(v, 0) + 1
        else:
            cl = []
            for tk in toks:
                if "+" in tk:
                    for p in tk.split("+"):
                        if p:
                            lit = int(p); cl.append(lit); ac[abs(lit)] = ac.get(abs(lit), 0) + 1
                else:
                    lit = int(tk); cl.append(lit); ac[abs(lit)] = ac.get(abs(lit), 0) + 1
            if cl:
                if len(cl) == 1:
                    uf2.add(abs(cl[0]))
                hyb.append(cl)
    top_inc = sorted(ac.keys(), key=lambda v: -ac[v])[:120]
    unk_set = {v for v in range(1, 129) if v not in uf2}
    X, cands, _, _ = extract_features_from_clauses_and_xors(n_vars, hyb, xors, top_inc, clauses, unk_set, use_up_probe=False)
    feat_s = time.perf_counter() - t0

    return {"clauses": clauses, "top_deg": top_deg, "deg_ovh_s": deg_ovh_s, "unk_deg": unk_deg, "kdeg_ovh_s": kdeg_ovh_s, "X": X, "cands": cands, "feat_s": feat_s}


def _run_kissat_fresh(ids: List[str]) -> Tuple[List[float], List[bool]]:
    work_dir = (ROOT / "data" / "test_fresh").resolve()
    cnames = [f"evondab-fk-{i}" for i in range(len(CORES))]
    for cn, cs in zip(cnames, CORES):
        for attempt in range(4):
            subprocess.run(["docker", "rm", "-f", cn], capture_output=True, timeout=20)
            r = subprocess.run(["docker", "run", "-d", "--name", cn, f"--cpuset-cpus={cs}", "--entrypoint", "sleep", "-v", f"{BIN_DIR}:/bin2", "-v", f"{work_dir}:/work", XORR_IMG, "infinity"], capture_output=True, text=True, timeout=40)
            if r.returncode == 0:
                break
            time.sleep(5.0 * (attempt + 1))
    res: List[Tuple[float, bool]] = [(T_CAP, False)] * len(ids)
    try:
        def _job(idx_id):
            idx, iid = idx_id
            cn = cnames[idx % len(cnames)]
            t0 = time.perf_counter()
            try:
                r = subprocess.run(["docker", "exec", cn, "/bin2/kissat", f"--time={int(T_CAP)}", "-n", f"/work/{iid}.cnf"], capture_output=True, text=True, timeout=int(T_CAP) + 12)
                wall = time.perf_counter() - t0
                out = (r.stdout or "") + "\n" + (r.stderr or "")
                ok = ("s SATISFIABLE" in out or r.returncode == 10 or "s UNSATISFIABLE" in out or r.returncode == 20)
                return idx, (min(wall, T_CAP) if ok else T_CAP), ok
            except subprocess.TimeoutExpired:
                return idx, T_CAP, False
        with cf.ThreadPoolExecutor(max_workers=len(CORES)) as ex:
            for idx, w, ok in ex.map(_job, list(enumerate(ids))):
                res[idx] = (w, ok)
    finally:
        subprocess.run(["docker", "rm", "-f", *cnames], capture_output=True, timeout=20)
    return [x[0] for x in res], [x[1] for x in res]


def _pack(ts: Sequence[float], oks: Sequence[bool], ovhs: Sequence[float] = ()) -> Tuple[Dict, List[float]]:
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
        "mean_overhead_ms": round(float(np.mean(ovhs)) * 1000.0, 2) if ovhs else 0.0,
        "cactus": cactus_points(ts, oks, T_CAP),
    }, pen


def _fisher(s1: int, n1: int, s2: int, n2: int) -> float:
    return float(stats.fisher_exact([[s1, n1 - s1], [s2, n2 - s2]], alternative="two-sided")[1])


def main() -> None:
    t0 = time.perf_counter()
    rows = _generate_fresh_50()
    ids = [r["instance_id"] for r in rows]
    print(f"[Prospective Fresh-50] Generated/loaded {len(ids)} fresh key-disjoint AEAD instances (zero overlap w/ Bench B).", flush=True)

    cache = {iid: _load_inst(iid) for iid in ids}
    audit_old = json.loads((ROOT / "results" / "raw_json" / "e2b_cnf_rigorous_audit.json").read_text())

    summary, pens = {}, {}

    # 1. CaDiCaL-3.0.0-Default (unified in-process)
    tc, okc = [], []
    for iid in ids:
        s0 = time.perf_counter()
        with Solver(name="cadical300", bootstrap_with=cache[iid]["clauses"]) as s:
            s.conf_budget(CONF_BUDGET)
            r = s.solve_limited(expect_interrupt=True)
            w = time.perf_counter() - s0
            ok = r is not None and w <= T_CAP
            tc.append(min(w, T_CAP) if ok else T_CAP); okc.append(ok)
    summary["CaDiCaL-3.0.0-Default"], pens["CaDiCaL-3.0.0-Default"] = _pack(tc, okc)
    print(f"  CaDiCaL-3.0.0-Default : {summary['CaDiCaL-3.0.0-Default']['n_solved']}/50 | PAR-2={summary['CaDiCaL-3.0.0-Default']['par2']:.4f}s", flush=True)

    # 2. Degree-CnC-k4 & Manual-KeyBit-CnC-Deg (strictly locked k=4, pilot=2000, measured overhead)
    for name, cv_fn, ov_fn in [
        ("Degree-CnC-k4", lambda d: d["top_deg"], lambda d: d["deg_ovh_s"]),
        ("Manual-KeyBit-CnC-Deg", lambda d: d["unk_deg"], lambda d: d["kdeg_ovh_s"]),
    ]:
        ts, oks, ovs = [], [], []
        for iid in ids:
            d = cache[iid]; ov = float(ov_fn(d))
            r = solve_cadical_cnc(iid, d["clauses"], cv_fn(d), {}, pilot_conf_budget=PILOT_BUDGET, total_conf_budget=CONF_BUDGET, timeout_s=T_CAP, solver_name="cadical300", policy_overhead_s=ov)
            ts.append(min(T_CAP, r.wall_s + ov) if r.solved else T_CAP); oks.append(r.solved); ovs.append(ov)
        summary[name], pens[name] = _pack(ts, oks, ovs)
        print(f"  {name:22s}: {summary[name]['n_solved']}/50 | PAR-2={summary[name]['par2']:.4f}s | ovh={summary[name]['mean_overhead_ms']:.2f}ms", flush=True)

    # 3. Frozen Bench B EvoCNF-GP policies (RNG 501 NoRole & RNG 602 WithKeyRole)
    for gp_lbl in ("EvoCNF-GP-NoRole", "EvoCNF-GP-WithKeyRole"):
        bg = PolicyGenome.from_dict(audit_old["gp_runs"][gp_lbl]["best_genome"])
        ts, oks, ovs = [], [], []
        for iid in ids:
            d = cache[iid]; ov = float(d["feat_s"])
            sc = bg.score_tree.evaluate(d["X"]); po = bg.pol_tree.evaluate(d["X"])
            ord_i = np.argsort(-sc, kind="mergesort")[: min(bg.gp_len, len(d["cands"]))]
            cv = [int(d["cands"][int(i)]) for i in ord_i]
            fp = {int(d["cands"][int(i)]): (1 if float(po[int(i)]) >= 0 else -1) for i in ord_i}
            r = solve_cadical_cnc(iid, d["clauses"], cv, fp, pilot_conf_budget=bg.pilot_budget, total_conf_budget=CONF_BUDGET, timeout_s=T_CAP, solver_name="cadical300", policy_overhead_s=ov)
            ts.append(min(T_CAP, r.wall_s + ov) if r.solved else T_CAP); oks.append(r.solved); ovs.append(ov)
        summary[gp_lbl], pens[gp_lbl] = _pack(ts, oks, ovs)
        print(f"  {gp_lbl:22s}: {summary[gp_lbl]['n_solved']}/50 | PAR-2={summary[gp_lbl]['par2']:.4f}s | ovh={summary[gp_lbl]['mean_overhead_ms']:.1f}ms", flush=True)

    # 4. Native Linux Kissat-4.0.2-Default (3 pinned cores)
    tk, okk = _run_kissat_fresh(ids)
    summary["Kissat-4.0.2-Default"], pens["Kissat-4.0.2-Default"] = _pack(tk, okk)
    print(f"  Kissat-4.0.2-Default  : {summary['Kissat-4.0.2-Default']['n_solved']}/50 | PAR-2={summary['Kissat-4.0.2-Default']['par2']:.4f}s", flush=True)

    # Pairwise stats vs CaDiCaL & directly vs Degree-CnC-k4
    stats_c300, ks, pvs = {}, [], []
    cs = summary["CaDiCaL-3.0.0-Default"]["n_solved"]
    for k in summary:
        if k == "CaDiCaL-3.0.0-Default":
            continue
        wt = wilcoxon_paired(pens[k], pens["CaDiCaL-3.0.0-Default"])
        wt["fisher_p"] = round(_fisher(summary[k]["n_solved"], 50, cs, 50), 6)
        stats_c300[k] = wt; ks.append(k); pvs.append(wt["p_value"])
    for k, ap in zip(ks, holm_bonferroni(pvs)):
        stats_c300[k]["p_adj_holm"] = round(ap, 6)

    stats_deg, kd, pvd = {}, [], []
    ds = summary["Degree-CnC-k4"]["n_solved"]
    for k in summary:
        if k == "Degree-CnC-k4":
            continue
        wt = wilcoxon_paired(pens["Degree-CnC-k4"], pens[k])
        wt["fisher_p"] = round(_fisher(ds, 50, summary[k]["n_solved"], 50), 6)
        stats_deg[k] = wt; kd.append(k); pvd.append(wt["p_value"])
    for k, ap in zip(kd, holm_bonferroni(pvd)):
        stats_deg[k]["p_adj_holm"] = round(ap, 6)

    out = {
        "experiment": "e2_prospective_fresh_50_cnf",
        "protocol": "Strictly pre-locked prospective confirmation on 50 brand-new key-disjoint SP 800-232 AEAD instances (master_seed=202699, zero overlap with all 96 Bench B keys). All parameters (k=4, pilot=2000) and frozen GP genomes locked prior to generation.",
        "t_cap_s": T_CAP, "conf_budget": CONF_BUDGET, "n_instances": 50,
        "summary": summary,
        "stats_vs_cadical_default": stats_c300,
        "stats_vs_degree_cnc": stats_deg,
        "elapsed_s": round(time.perf_counter() - t0, 2),
    }
    out_p = ROOT / "results" / "raw_json" / "e2_prospective_fresh.json"
    out_p.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"[Prospective Fresh-50] DONE in {out['elapsed_s']}s -> {out_p}", flush=True)


if __name__ == "__main__":
    main()
