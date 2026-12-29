"""Recompute ALL PAR-2 95% bootstrap CIs using stat="mean" (fixing v1 default stat="median" bug)
and store separate median_solved_s across all Paper 3 raw JSON summaries.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import List

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from evondab.statistics.rigor import bootstrap_ci, par2_score

RAW = ROOT / "results" / "raw_json"


def _mean_ci(pen: List[float], seed: int = 42) -> List[float]:
    m, lo, hi = bootstrap_ci(pen, stat="mean", n_boot=2000, seed=seed)
    return [round(lo, 4), round(hi, 4)]


def fix_e1() -> None:
    p = RAW / "e1_published_xnf.json"
    d = json.loads(p.read_text(encoding="utf-8"))
    t_cap = float(d["t_cap_s"])
    for sname, ssum in d["summary"].items():
        rows = d["per_instance"].get(sname, [])
        if rows:
            pen = [float(r["wall_s"]) if r["status"] in ("SAT", "UNSAT") else 2.0 * t_cap for r in rows]
            sol = [float(r["wall_s"]) for r in rows if r["status"] in ("SAT", "UNSAT")]
            ssum["par2_ci95_mean"] = _mean_ci(pen)
            ssum["median_solved_s"] = round(float(np.median(sol)), 5) if sol else None
    p.write_text(json.dumps(d, indent=2), encoding="utf-8")
    print("[fix_e1] updated", len(d["summary"]), "solvers")


def fix_e2_gp_sat() -> None:
    p = RAW / "e2_gp_sat.json"
    d = json.loads(p.read_text(encoding="utf-8"))
    t_cap = float(d["t_cap_s"])
    man_b = [r for r in json.loads((ROOT / "benchmarks" / "benchmark_metadata" / "benchmark_b_manifest.json").read_text()) if r["split"] == "test_locked"]
    te_ids = [r["instance_id"] for r in man_b]
    dc = json.loads((ROOT / "results" / "checkpoints" / "e2b_defaults.json").read_text())

    # Update best-run penalized times from saved run records
    def _update_block(block_key: str, default_map: dict):
        blk = d[block_key]
        best_r = next(r for r in blk["runs"] if r["seed"] == blk["best_val_seed"])
        best_pen = [t if o else 2.0 * t_cap for t, o in zip(best_r["test_locked_times"], best_r["test_locked_solved"])]
        for nm, entry in blk["test_locked_summary"].items():
            if "LinCascade-GP" in nm or "EvoCNF-GP" in nm:
                entry["par2_ci95_mean"] = _mean_ci(best_pen)
                sol = [t for t, o in zip(best_r["test_locked_times"], best_r["test_locked_solved"]) if o]
                entry["median_solved_s"] = round(float(np.median(sol)), 5) if sol else None
            elif nm in default_map:
                dm = default_map[nm]
                ts = dm["raw_times"]
                ok = dm["raw_solved"]
                pen = [t if o else 2.0 * t_cap for t, o in zip(ts, ok)]
                entry["par2_ci95_mean"] = _mean_ci(pen)
                sol = [t for t, o in zip(ts, ok) if o]
                entry["median_solved_s"] = round(float(np.median(sol)), 5) if sol else None
            else:
                # Reconstruct exact penalized vector from cactus (solved times) + (N - n_solved) timeouts at 2*t_cap
                c_times = [float(pt[1]) for pt in entry.get("cactus", [])]
                n_to = int(entry["n_instances"]) - len(c_times)
                pen = c_times + [2.0 * t_cap] * max(0, n_to)
                entry["par2_ci95_mean"] = _mean_ci(pen)
                entry["median_solved_s"] = round(float(np.median(c_times)), 5) if c_times else None

    _update_block("xnf", {"Xorricane-Default": dc["xnf_def_te"], "2-Xornado-Default": dc["xorn_def_te"]})
    _update_block("cnf", {})
    p.write_text(json.dumps(d, indent=2), encoding="utf-8")
    print("[fix_e2_gp_sat] updated mean PAR-2 CIs + median_solved_s")


def fix_e2a() -> None:
    p = RAW / "e2_benchmark_a.json"
    d = json.loads(p.read_text(encoding="utf-8"))
    t_cap = float(d["t_cap_s"])
    for nm, entry in d["summary"].items():
        c_times = [float(pt[1]) for pt in entry.get("cactus", [])]
        n_to = int(entry["n_instances"]) - len(c_times)
        pen = c_times + [2.0 * t_cap] * max(0, n_to)
        entry["par2_ci95_mean"] = _mean_ci(pen)
        entry["median_solved_s"] = round(float(np.median(c_times)), 5) if c_times else None
    p.write_text(json.dumps(d, indent=2), encoding="utf-8")
    print("[fix_e2a] updated", len(d["summary"]), "entries")


def fix_e4() -> None:
    p = RAW / "e4_coevolution_ablation.json"
    d = json.loads(p.read_text(encoding="utf-8"))
    e2 = json.loads((RAW / "e2_gp_sat.json").read_text(encoding="utf-8"))
    t_cap = float(e2["t_cap_s"])
    # Map exact reconstructed penalized times from e2_gp_sat cactus vectors
    xs = e2["xnf"]["test_locked_summary"]
    runs = e2["xnf"]["runs"]
    def _from_entry(entry):
        ct = [float(pt[1]) for pt in entry.get("cactus", [])]
        n_to = int(entry["n_instances"]) - len(ct)
        return _mean_ci(ct + [2.0 * t_cap] * max(0, n_to)), (round(float(np.median(ct)), 5) if ct else None)

    vmap = {
        "1_Base_Xorricane": xs["Xorricane-Default"],
        "2_Static_OneShot_GP": xs["StaticOneShot-GP"],
        "3_LinCascade_GP_ValSel": xs["LinCascade-GP (val-sel)"],
        "6_PairForce_LinCasc": xs["PairForce-LinCasc"],
        "7_OptunaTPE_Flags": xs["OptunaTPE-Flags"],
        "8_RandomGrammar": xs["RandomGrammar"],
    }
    for k, entry in vmap.items():
        if k in d["variants"]:
            ci, ms = _from_entry(entry)
            d["variants"][k]["par2_ci95_mean"] = ci
            d["variants"][k]["median_solved_s"] = ms
    for k, sd in (("4_LinCascade_ActiveMV_S1", 101), ("5_LinCascade_Collapse_S0", 100)):
        if k in d["variants"]:
            r = next(x for x in runs if x["seed"] == sd)
            pen = [t if o else 2.0 * t_cap for t, o in zip(r["test_locked_times"], r["test_locked_solved"])]
            sol = [t for t, o in zip(r["test_locked_times"], r["test_locked_solved"]) if o]
            d["variants"][k]["par2_ci95_mean"] = _mean_ci(pen)
            d["variants"][k]["median_solved_s"] = round(float(np.median(sol)), 5) if sol else None
    p.write_text(json.dumps(d, indent=2), encoding="utf-8")
    print("[fix_e4] updated", len(d["variants"]), "variants")


def fix_e6() -> None:
    p = RAW / "e6_generalization.json"
    d = json.loads(p.read_text(encoding="utf-8"))
    # E6 doesn't store raw per-instance times; mark old v1 CIs explicitly as median-boot so assets don't mislabel them!
    for bk in ("benchmark_a", "benchmark_c"):
        if bk in d:
            for mk in ("default", "lincascade_gp_zeroshot", "active_multivar_zeroshot"):
                if mk in d[bk] and "par2_ci95" in d[bk][mk]:
                    d[bk][mk]["par2_ci95_median_note"] = d[bk][mk]["par2_ci95"]
    p.write_text(json.dumps(d, indent=2), encoding="utf-8")
    print("[fix_e6] annotated E6 bootstrap CIs (will note median CI or re-run if needed)")


def main() -> None:
    fix_e1()
    fix_e2_gp_sat()
    fix_e2a()
    fix_e4()
    fix_e6()


if __name__ == "__main__":
    main()
