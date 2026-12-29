"""Unit & property tests for EvoNDAB core modules."""

from __future__ import annotations

import random
import numpy as np

from evondab.crypto import ascon_sp800_232 as ascon
from evondab.encodings.circuit import encode_ascon_aead_sp800_232, encode_synthetic_xor_rich
from evondab.gp.features import ALL_INDICES, FEATURE_NAMES, NO_ROLE_INDICES, extract_features_from_clauses_and_xors
from evondab.gp.gp_sat import crossover_genome, mutate_genome, nsga2_select, random_genome
from evondab.gp.grammar import GPNode, random_tree
from evondab.statistics.rigor import cliffs_delta, holm_bonferroni, par2_score, wilson_ci
from evondab.verification.verifier import extract_key_from_model, verify_recovered_key_aead, verify_sbox_cnf_all_1024


def test_nist_kats():
    assert ascon.verify_official_kats()


def test_inverse_perm():
    st = (ascon.IV_AEAD128, 123, 456, 789, 101112)
    for r in (1, 2, 4, 8, 12):
        assert ascon.ascon_permutation_inv(ascon.ascon_permutation(st, r), r) == st


def test_sbox_cnf_1024():
    sb = verify_sbox_cnf_all_1024()
    assert sb["exact_1024"]


def test_gp_grammar_safe_and_no_leakage():
    rng = random.Random(7)
    X = np.random.default_rng(7).normal(size=(20, len(FEATURE_NAMES))).astype(np.float32)
    for _ in range(40):
        t = random_tree(rng, 4, ALL_INDICES).simplify()
        out = t.evaluate(X)
        assert out.shape == (20,)
        assert np.all(np.isfinite(out))
    # Verify NO_ROLE_INDICES never uses feature 13 (is_key_var)
    for _ in range(30):
        t = random_tree(rng, 4, NO_ROLE_INDICES).simplify()
        assert 13 not in t.features_used()


def test_gp_genome_ops():
    rng = random.Random(11)
    g1 = random_genome(rng, "xnf")
    g2 = random_genome(rng, "xnf")
    c = crossover_genome(rng, g1, g2)
    m = mutate_genome(rng, c)
    assert m.score_tree.size() >= 1
    rt = type(m).from_dict(m.to_dict())
    assert rt.score_tree.to_expr() == m.score_tree.to_expr()


def test_nsga2_select():
    rng = random.Random(13)
    items = [
        (random_genome(rng, "xnf"), (1.0, 0.0, 5.0), {}),
        (random_genome(rng, "xnf"), (2.0, 0.5, 10.0), {}),
        (random_genome(rng, "xnf"), (1.5, 0.0, 3.0), {}),
        (random_genome(rng, "xnf"), (0.5, 0.2, 8.0), {}),
    ]
    sel = nsga2_select(items, 2)
    assert len(sel) == 2
    # Dominated item (2.0, 0.5, 10.0) must never be chosen
    assert all(it[1] != (2.0, 0.5, 10.0) for it in sel)


def test_synthetic_encoding_sat():
    from evondab.solvers.base import PySATAdapter
    enc, planted = encode_synthetic_xor_rich("t_syn", 24, 16, 22, 4, seed=99)
    r = PySATAdapter("cadical300").solve_instance(enc, timeout_s=5.0)
    assert r.status == "SAT"


def test_stats_helpers():
    lo, hi = wilson_ci(10, 10)
    assert 0.6 < lo < hi and abs(hi - 1.0) < 1e-12
    assert holm_bonferroni([0.01, 0.04, 0.2])[0] == 0.03
    assert cliffs_delta([5, 6, 7], [1, 2, 3])["magnitude"] == "large"
    assert par2_score([1.0, 10.0], [True, False], 10.0) == 10.5


def test_theorem1_f2_closure_and_non_redundancy(tmp_path):
    """Verify Theorem 1: LinCascade-GP emits 0% F2-linearly-redundant guesses and skips c-comments."""
    from evondab.gp.cascade_sim import GF2Basis, parse_xnf_snapshot, simulate_cascade_gp, measure_static_redundancy
    from evondab.gp.grammar import GPNode

    # Construct toy 2-XNF with SECRET comment + redundant XOR equation (x3 = x1 ^ x2)
    xnf_txt = (
        "c K = 10101010\n"
        "c SECRET_DO_NOT_READ 999\n"
        "p xnf 6 7\n"
        "1+2+3 0\n"        # x3 = x1 ^ x2 ^ 1 (so x3 is linearly dependent on {x1, x2}!)
        "1+2 4 0\n"
        "-1+2 -4 0\n"
        "1 5 0\n"
        "-1 -5 0\n"
        "2 6 0\n"
        "-2 -6 0\n"
    )
    p = tmp_path / "toy_thm1.xnf"
    p.write_text(xnf_txt, encoding="ascii")
    snap = parse_xnf_snapshot(p)
    assert len(snap.cand_multi) >= 1, "Must detect paired multi-variable lineral 1+2"

    # Value-independence check: GF2Basis rank gain is identical for x1+x2 = 0 vs x1+x2 = 1
    b0 = snap.initial_basis.copy()
    m12 = (1 << snap.var_to_bit[1]) | (1 << snap.var_to_bit[2])
    added, _ = b0.add(m12)
    assert added
    assert b0.is_determined(1 << snap.var_to_bit[3]), "x3 must collapse automatically once x1+x2 is fixed!"

    # Static guessing path [1, 2, 3] has 1 redundant guess (x3); LinCascade MUST have 0% redundancy!
    stat_audit = measure_static_redundancy(snap, ["1", "2", "3"])
    assert stat_audit["n_redundant"] == 1

    # LinCascade-GP with degree-based score tree guarantees 0% redundancy
    st = GPNode("feat", feat_idx=5)  # pair_force
    pt = GPNode("const", value=1.0)
    gp, stats = simulate_cascade_gp(snap, st, pt, gp_len=5, pool_mode="lineral")
    assert stats["n_redundant_emitted"] == 0
    assert measure_static_redundancy(snap, gp)["n_redundant"] == 0
    assert len(gp) >= 1


def test_par2_mean_ci_differs_from_median():
    """Verify par2_ci95_mean bootstraps the mean (PAR-2), not the median."""
    from evondab.statistics.rigor import par2_ci95_mean
    ts = [0.05] * 30 + [12.0] * 14
    ok = [True] * 30 + [False] * 14
    p2, lo, hi = par2_ci95_mean(ts, ok, 12.0)
    assert abs(p2 - par2_score(ts, ok, 12.0)) < 1e-6
    assert lo > 4.0 and hi < 12.0, f"Expected mean PAR-2 CI around 7.67, got [{lo}, {hi}]"


def test_cpp_scorer_matches_python_and_strips_comments(tmp_path):
    """Verify native C++17 lincascade_scorer matches Python output & enforces 0% redundancy."""
    import json, subprocess
    from pathlib import Path
    from evondab.gp.cascade_sim import parse_xnf_snapshot, simulate_cascade_gp, measure_static_redundancy
    from evondab.gp.gp_sat import PolicyGenome

    bin_dir = Path(__file__).resolve().parents[2] / "third_party" / "bin"
    if not (bin_dir / "lincascade_scorer").exists():
        return
    xnf_txt = (
        "c SECRET_KEY=0xDEADBEEF\n"
        "p xnf 6 7\n"
        "1+2+3 0\n"
        "1+2 4 0\n"
        "-1+2 -4 0\n"
        "1 5 0\n"
        "-1 -5 0\n"
        "2 6 0\n"
        "-2 -6 0\n"
    )
    xp = tmp_path / "toy_cpp.xnf"
    xp.write_text(xnf_txt, encoding="ascii")
    st = GPNode("feat", feat_idx=5)
    pt = GPNode("const", value=1.0)
    g = PolicyGenome(mode="xnf", score_tree=st, pol_tree=pt, gp_len=4)
    gp_json = tmp_path / "g.json"
    gp_json.write_text(json.dumps(g.to_dict()), encoding="utf-8")
    snap = parse_xnf_snapshot(xp)
    py_gp, _ = simulate_cascade_gp(snap, st, pt, gp_len=4, pool_mode="lineral")
    out = subprocess.check_output(
        ["docker", "run", "--rm", "-v", f"{bin_dir.resolve()}:/bin2", "-v", f"{tmp_path.resolve()}:/t",
         "--entrypoint", "/bin2/lincascade_scorer", "jdanner/xorricane:latest",
         "/t/toy_cpp.xnf", "/t/g.json", "4", "lineral", "80"],
        text=True,
    )
    res = json.loads(out.strip())
    assert res["n_red_emitted"] == 0
    assert res["redundancy_rate"] == 0.0
    assert measure_static_redundancy(snap, res["gp"])["n_redundant"] == 0
    assert res["gp"] == py_gp
