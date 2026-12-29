# Experiment Protocol — Paper 3 (`EvoNDAB` / `LinCascade-GP`)

- **Hardware / Single-Core Discipline:** Every solver invocation runs single-threaded (`threads=1` for CryptoMiniSat 5; single-process Docker `exec` for `Xorricane v0.4.2.11` and `2-Xornado`; single-process PySAT for `CaDiCaL 3.0.0`, `Glucose 4.2`, `MapleChrono`).
- **Timeouts & PAR-2:** Identical wall-clock cutoff $T_{\text{cap}}$ per experiment ($20\text{ s}$ for E1 & E2-A on official Benchmark A; $12\text{ s}$ for E2-B & E4 on Benchmark B; $15\text{ s}$ for E5 & E6). Unsolved instances receive the standard PAR-2 penalty $2 \times T_{\text{cap}}$.
- **Overhead Accounting:** For every learned/heuristic policy, `total_time_s = wall_s + parse_time_s + sim_time_s + infer_time_s` (capped at $T_{\text{cap}}$ if solved within cutoff; timeouts penalized at $2 \times T_{\text{cap}}$).
- **Zero-Leakage Splits:**
  - *Benchmark A (50 official published Ascon instances):* deterministic stratified 20/10/20 split (`train` / `validation` / `test_locked`) balancing $a \in \{2,3,4\}$ and `key_given`. Comment headers (`c K = ...`, `c S = ...`) are stripped unconditionally during parsing.
  - *Benchmark B (96 SP 800-232 AEAD instances):* key-disjoint 30/22/44 split (`train` / `validation` / `test_locked`) across 7 `(a, b, k_unk)` configs.
  - *Benchmark C (36 synthetic XOR-rich degree-2 instances):* disjoint 12/6/18 split (`test_locked` used strictly for E6 zero-shot transfer).
- **Known Environment Notes:**
  - `kissat404` crashes silently on Windows PySAT 1.9.dev28 and is explicitly replaced by `maplechrono` (documented in `environment/solver_versions.json`).
  - Our exact Quine-McCluskey + greedy set-cover S-box CNF has **50 clauses** (verified exact across all 1,024 10-bit tuples; 32 valid accepted, 992 invalid rejected).
- **Statistical Inference:** Non-parametric paired two-sided Wilcoxon signed-rank tests with Holm-Bonferroni FWER correction, Cliff's $\delta$ effect sizes, 2,000-resample bootstrap 95% CIs on PAR-2, Wilson 95% CIs on binary recovery rates, and ICC(1)/VIF/$N_{\text{eff}}$ random-effects clustering for fixed-key audits.
