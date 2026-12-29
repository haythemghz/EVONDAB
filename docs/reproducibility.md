# Reproducibility Guide — `EVONDAB` (`LinCascade-GP`)

## Environment Setup
1. Create an isolated Python 3.11+ virtual environment inside `Paper3_EvoNDAB_Future/.venv`.
2. Install editable: `pip install --no-build-isolation --no-deps -e .` (requires `numpy`, `scipy`, `scikit-learn`, `matplotlib`, `optuna`, `python-sat`, `pycryptosat`, `pytest`).
3. Pull official Docker images:
   - `docker pull jdanner/xorricane:latest` (`Xorricane v0.4.2.11`)
   - `docker pull jdanner/2xornado:latest` (`2-Xornado`)
4. Download official Benchmark A (`j-danner/Xorricane-paper` release `benchmark_files/ascon.zip`) into `data/raw/` and extract to `benchmarks/published_xnf_ascon/`.

## Exact Reproduction Pipeline
```powershell
# 1. Hard correctness gate (KATs, p^-1, 50-clause S-box, cross-encoding SAT/UNSAT)
.venv\Scripts\python.exe scripts\run_e0_validation.py

# 2. Unit & Theorem 1 property checks (9/9)
.venv\Scripts\python.exe -m pytest tests\unit\test_evondab_core.py -v

# 3. Diagnostic Hypothesis Gate P0 (train-only)
.venv\Scripts\python.exe scripts\run_p0_hypothesis_gate.py

# 4. E1: Exact 50-instance published Ascon XNF reproduction
.venv\Scripts\python.exe experiments\exp1_published_xnf_reproduction\run_e1_published_xnf.py

# 5. E3: Anti-tautology GP-Symbolic + 50-key fixed-key audit
.venv\Scripts\python.exe experiments\exp3_gp_symbolic\run_e3_gp_symbolic.py

# 6. E2-B: LinCascade-GP vs equal-budget baselines on Benchmark B (44 locked inst)
.venv\Scripts\python.exe experiments\exp2_gp_sat_policy_synthesis\run_e2_gp_sat.py

# 7. E2-A: LinCascade-GP & ReLin-2Xornado on Benchmark A (20 locked inst)
.venv\Scripts\python.exe experiments\exp2_gp_sat_policy_synthesis\run_e2_benchmark_a.py

# 8. E4: 8-variant co-evolution & ablation matrix (44 locked inst)
.venv\Scripts\python.exe experiments\exp4_coevolution\run_e4_coevolution_ablation.py

# 9. E5 & E6: Observability audit + zero-shot OOD transfer (Bench A 50 + Bench C 18)
.venv\Scripts\python.exe experiments\exp5_key_recovery_evaluation\run_e5_e6.py

# 10. Deterministic figures/tables from raw JSON
.venv\Scripts\python.exe scripts\generate_paper_assets.py
```

All raw JSON outputs are archived under `results/raw_json/` and checksummed in `results/MANIFEST_SHA256.txt`.
