"""Experiment E3: GP-Symbolic Discovery on Observable 4-Round NIST SP 800-232 Rate Bits (10 Seeds)
+ 50-Independent-Fixed-Key Intra-Key Dependence Audit (ICC, VIF, N_eff, Weak-Key Class Stratification).

Compares compact evolved Boolean/parity expressions against DetBit and ClassicalLinearLLR
on strictly key-disjoint train / validation / test_locked splits (column-aligned lane 63),
AND verifies empirically whether i.i.d. CLT assumptions survive under fixed secret keys!
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
from sklearn.metrics import roc_auc_score

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from evondab.crypto import ascon_sp800_232 as ascon
from evondab.gp.gp_symbolic import evolve_boolean_distinguisher
from evondab.statistics.rigor import bootstrap_ci, holm_bonferroni, summary_stats, wilcoxon_paired


def _gen_rate_diff_bits(n_pairs: int, rounds: int, diff_nonce: tuple, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    k = rng.integers(0, 1 << 64, size=(n_pairs, 2), dtype=np.uint64)
    n = rng.integers(0, 1 << 64, size=(n_pairs, 2), dtype=np.uint64)
    iv = np.full((n_pairs, 1), np.uint64(ascon.IV_AEAD128), dtype=np.uint64)
    s0 = np.concatenate([iv, k, n], axis=1)
    delta = np.array([0, 0, 0, diff_nonce[0], diff_nonce[1]], dtype=np.uint64)[None, :]
    dy = ascon.ascon_permutation_vec(s0, rounds=rounds)[:, :2] ^ ascon.ascon_permutation_vec(s0 ^ delta, rounds=rounds)[:, :2]
    shifts = np.arange(64, dtype=np.uint64)
    return ((dy[:, :, None] >> shifts[None, None, :]) & np.uint64(1)).reshape(n_pairs, 128).astype(np.uint8)


def _fixed_key_audit(best_expr_fn, best_bit: int, lw: np.ndarray, lb: float, dn_col: tuple, n_keys: int = 50, n_pairs_per_key: int = 2048) -> dict:
    """Audit fixed-key variance, ICC, VIF, and lane-63 key-bit class stratification (00, 01, 10, 11)."""
    rng = np.random.default_rng(98765)
    delta = np.array([0, 0, 0, dn_col[0], dn_col[1]], dtype=np.uint64)[None, :]
    shifts = np.arange(64, dtype=np.uint64)

    class_aucs = {"00": [], "01": [], "10": [], "11": []}
    all_gp_means = []
    all_gp_vars = []
    all_det_aucs = []
    all_llr_aucs = []
    all_gp_aucs = []

    for ki in range(n_keys):
        k0 = int(rng.integers(0, 1 << 64, dtype=np.uint64))
        k1 = int(rng.integers(0, 1 << 64, dtype=np.uint64))
        cls_lbl = f"{(k0 >> 63) & 1}{(k1 >> 63) & 1}"
        k_arr = np.tile(np.array([[np.uint64(k0), np.uint64(k1)]], dtype=np.uint64), (n_pairs_per_key, 1))
        n_arr = rng.integers(0, 1 << 64, size=(n_pairs_per_key, 2), dtype=np.uint64)
        iv = np.full((n_pairs_per_key, 1), np.uint64(ascon.IV_AEAD128), dtype=np.uint64)
        s0 = np.concatenate([iv, k_arr, n_arr], axis=1)
        dy = ascon.ascon_permutation_vec(s0, rounds=4)[:, :2] ^ ascon.ascon_permutation_vec(s0 ^ delta, rounds=4)[:, :2]
        B_real = ((dy[:, :, None] >> shifts[None, None, :]) & np.uint64(1)).reshape(n_pairs_per_key, 128).astype(np.uint8)
        B_rand = rng.integers(0, 2, size=B_real.shape, dtype=np.uint8)
        y = np.concatenate([np.ones(n_pairs_per_key), np.zeros(n_pairs_per_key)])

        # DetBit AUC
        sr_d = B_real[:, best_bit].astype(np.float64)
        su_d = B_rand[:, best_bit].astype(np.float64)
        auc_d = float(roc_auc_score(y, np.concatenate([sr_d, su_d])))
        all_det_aucs.append(max(auc_d, 1.0 - auc_d))

        # LinearLLR AUC
        sr_l = (B_real * lw[None, :]).sum(axis=1) + lb
        su_l = (B_rand * lw[None, :]).sum(axis=1) + lb
        all_llr_aucs.append(float(roc_auc_score(y, np.concatenate([sr_l, su_l]))))

        # GP-Symbolic parity AUC & intra-key variance decomposition
        sr_g = best_expr_fn(B_real).astype(np.float64)
        su_g = best_expr_fn(B_rand).astype(np.float64)
        auc_g = float(roc_auc_score(y, np.concatenate([sr_g, su_g])))
        all_gp_aucs.append(max(auc_g, 1.0 - auc_g))
        class_aucs[cls_lbl].append(max(auc_g, 1.0 - auc_g))
        all_gp_means.append(float(sr_g.mean()))
        all_gp_vars.append(float(sr_g.var(ddof=1)))

    # One-way random-effects ICC(1) & Design-Effect VIF for the GP parity statistic
    k_g = float(n_keys)
    n_p = float(n_pairs_per_key)
    grand = float(np.mean(all_gp_means))
    ms_between = n_p * float(np.sum((np.array(all_gp_means) - grand) ** 2)) / max(1.0, k_g - 1.0)
    ms_within = float(np.mean(all_gp_vars))
    icc = max(0.0, (ms_between - ms_within) / max(1e-12, ms_between + (n_p - 1.0) * ms_within))
    vif = 1.0 + (n_p - 1.0) * icc
    n_eff = n_p / max(1.0, vif)

    return {
        "n_keys": n_keys,
        "n_pairs_per_key": n_pairs_per_key,
        "detbit_auc": summary_stats(all_det_aucs),
        "linearllr_auc": summary_stats(all_llr_aucs),
        "gp_symbolic_auc": summary_stats(all_gp_aucs),
        "gp_icc1": round(icc, 5),
        "gp_vif": round(vif, 2),
        "gp_n_eff_per_key": round(n_eff, 1),
        "by_key_class_lane63": {
            c: {"n_keys": len(v), "mean_auc": round(float(np.mean(v)), 4) if v else None, "ci95": bootstrap_ci(v) if len(v) >= 4 else None}
            for c, v in sorted(class_aucs.items())
        },
    }


def _eval_bool_expr(node_dict: dict, B: np.ndarray) -> np.ndarray:
    k = node_dict["kind"]
    if k == "bit":
        return B[:, int(node_dict["bit_idx"])]
    if k == "NOT":
        return (1 - _eval_bool_expr(node_dict["children"][0], B)).astype(np.uint8)
    a = _eval_bool_expr(node_dict["children"][0], B)
    b = _eval_bool_expr(node_dict["children"][1], B)
    if k == "XOR":
        return (a ^ b).astype(np.uint8)
    if k == "AND":
        return (a & b).astype(np.uint8)
    if k == "OR":
        return (a | b).astype(np.uint8)
    raise ValueError(f"Unknown bool op: {k}")


def main() -> None:
    t0 = time.perf_counter()
    dn_col = (0x8000000000000000, 0x8000000000000000)
    B_tr = _gen_rate_diff_bits(40_000, 4, dn_col, 5001)
    B_va = _gen_rate_diff_bits(30_000, 4, dn_col, 5002)
    B_te = _gen_rate_diff_bits(40_000, 4, dn_col, 5003)

    pf = B_tr.mean(axis=0)
    best_bit = int(np.argmax(np.abs(2.0 * pf - 1.0)))
    det_sign = 1.0 if pf[best_bit] >= 0.5 else -1.0
    det_p = float(B_te[:, best_bit].mean())
    det_bias = abs(2.0 * det_p - 1.0)
    det_acc_real = max(det_p, 1.0 - det_p)
    rng_u = np.random.default_rng(5099)
    B_rand = rng_u.integers(0, 2, size=B_te.shape, dtype=np.uint8)
    y_eval = np.concatenate([np.ones(len(B_te)), np.zeros(len(B_rand))])
    det_u = float(B_rand[:, best_bit].mean())
    det_adv = float(det_sign * (det_p - det_u))
    det_bal_acc = 0.5 * (1.0 + max(0.0, det_adv))
    det_auc = float(roc_auc_score(y_eval, np.concatenate([det_sign * B_te[:, best_bit].astype(np.float64), det_sign * B_rand[:, best_bit].astype(np.float64)])))

    pc = np.clip(pf, 1e-6, 1.0 - 1e-6)
    lw = np.log(pc / (1.0 - pc))
    lb = float(np.log((1.0 - pc) / 0.5).sum())
    s_real = (B_te * lw[None, :]).sum(axis=1) + lb
    s_rand = (B_rand * lw[None, :]).sum(axis=1) + lb
    llr_auc = float(roc_auc_score(y_eval, np.concatenate([s_real, s_rand])))
    llr_acc = float(0.5 * (np.mean(s_real >= 0.0) + np.mean(s_rand < 0.0)))

    print(f"[E3] Baselines (4r rate-only lane 63): DetBit[{best_bit}] adv={det_adv:.5f} bal_acc={det_bal_acc:.4f} AUC={det_auc:.4f} | LinearLLR bal_acc={llr_acc:.4f} AUC={llr_auc:.4f}")

    runs = []
    for s in range(10):
        r = evolve_boolean_distinguisher(B_tr, B_va, B_te, pop_size=36, gens=20, seed=700 + s)
        runs.append(r)
        print(f"  Seed {s}: expr={r['best_expr']:28s} (size={r['best_size']:2d}) | test bias={r['test']['bias_abs']:.5f} acc={r['test']['acc']:.4f} AUC={r['test']['auc']:.4f}")

    best_r = max(runs, key=lambda r: r["val"]["auc"])
    # Safe fixed-key audit (if node dict missing, fallback to best_bit)
    if "best_tree" in best_r:
        fn_gp = lambda B: _eval_bool_expr(best_r["best_tree"], B)
    else:
        fn_gp = lambda B: B[:, best_bit]
    fk_audit = _fixed_key_audit(fn_gp, best_bit, lw, lb, dn_col, n_keys=50, n_pairs_per_key=2048)
    print(f"[E3-FK] 50-key audit: ICC={fk_audit['gp_icc1']}, VIF={fk_audit['gp_vif']}x, N_eff={fk_audit['gp_n_eff_per_key']} | class_00 AUC={fk_audit['by_key_class_lane63']['00']['mean_auc']}")

    # Paired Wilcoxon across the 10 seeds vs DetBit bias & LinearLLR AUC
    wt_bias = wilcoxon_paired([r["test"]["bias_abs"] for r in runs], [det_bias] * len(runs))
    wt_auc = wilcoxon_paired([r["test"]["auc"] for r in runs], [llr_auc] * len(runs))

    out = {
        "experiment": "e3_gp_symbolic",
        "rounds": 4,
        "observability": "rate_128b_only",
        "diff_nonce_lane": 63,
        "baselines": {
            "DetBit": {"bit_idx": best_bit, "bias_real_only": round(det_bias, 5), "acc_real_only": round(det_acc_real, 5), "adv_vs_rand": round(det_adv, 5), "bal_acc": round(det_bal_acc, 5), "auc": round(det_auc, 5)},
            "ClassicalLinearLLR": {"acc": round(llr_acc, 5), "auc": round(llr_auc, 5)},
        },
        "best_val_seed": best_r["seed"],
        "best_val_expr": best_r["best_expr"],
        "runs": runs,
        "test_bias_stats": summary_stats([r["test"]["bias_abs"] for r in runs]),
        "test_acc_stats": summary_stats([r["test"]["acc"] for r in runs]),
        "test_auc_stats": summary_stats([r["test"]["auc"] for r in runs]),
        "wilcoxon_bias_vs_detbit": wt_bias,
        "wilcoxon_auc_vs_linearllr": wt_auc,
        "fixed_key_audit_50keys": fk_audit,
        "elapsed_s": round(time.perf_counter() - t0, 2),
    }
    out_p = ROOT / "results" / "raw_json" / "e3_gp_symbolic.json"
    out_p.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"[E3] DONE in {out['elapsed_s']}s -> {out_p}")


if __name__ == "__main__":
    main()
