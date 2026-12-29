# EVONDAB / LinCascade-GP

Algebraic-structure-aware genetic programming in $\mathbb{F}_2$-lineral space for native XNF/CDXCL (`Xorricane`, `2-Xornado`) and CNF Cube-and-Conquer (`CaDiCaL 3.0.0`) cryptanalytic solving on NIST SP 800-232 Ascon-AEAD128 and published internal-state benchmarks.

## Key Highlights
- **Formal $\mathbb{F}_2$-Closure (Theorem 1 & Proposition 1):** Bitpacked GF(2) row-echelon basis guaranteeing 0% linearly-redundant guesses and exact two-sided unit-lineral forcing counts (`pair_force = min(c+, c-)`) over both single variables and multi-variable XOR linerals (including implicit 2-variable XOR-bridge cuts).
- **Exact Reproduction of All 50 Official Published Ascon Instances** (`Danner & Kreuzer, JAIR 2026`, `ascon.zip`, single-core, `T_cap = 20s`): `2-Xornado` 18/50, `Xorricane` 14/50, `CaDiCaL 3.0.0` 13/50, `Glucose 4.2` 10/50, `MapleChrono` 10/50, `CryptoMiniSat 5` 8/50.
- **Cross-Benchmark Solver Inversion:** On exact NIST SP 800-232 AEAD128 (44 locked instances, `T_cap = 12s`), `Xorricane` (30/44, PAR-2 `7.661s`) beats `2-Xornado` (15/44, PAR-2 `18.343s`) by 2x.
- **In-Process Verified `EvoCNF-GP` Speedup:** Identical `Solver(name="cadical300")` objects, 180k conflict budget, zero subprocess gap: `EvoCNF-GP` (`abs(is_key_var), gp_len=4, pilot=2000`) solves **44/44 (100%)** vs `CaDiCaL 3.0.0` **37/44 (84.1%)** — **7.9x lower PAR-2 (`0.5217s` vs `4.1307s`)**, two-sided Fisher exact `p = 0.0121`, break-even amortization `N* ≈ 27` instances (in-process; `33.8` vs original subprocess baseline).
- **Honest XNF Findings & Anti-Tautology Symbolic Audit:** Active `LinCascade-GP` seeds cut `Xorricane` median conflicts by 13–41% (Seed 1 using 4.6 multi-var XOR-bridge linerals/path), while validation autonomously selects `gp_len=0, -pp no` (`30/44, 7.662s`, beating `Optuna TPE` `26/44, 9.844s`, `p_adj = 0.0030`). Anti-tautology GP-Symbolic rediscovers `~dR[14]` in 9/10 seeds with 50-key fixed-key audit (`ICC = 0.01293, VIF = 27.47x`).

> **Security Note:** All experiments target round-reduced configurations. Full 12-round NIST SP 800-232 Ascon-AEAD128 remains completely unbroken.

## Structure
- `src/evondab/` — independent SP 800-232 cipher, 50-clause S-box CNF/XNF/2-XNF encoders, solver adapters, bitpacked `cascade_sim.py`, `Pheno-CEGIS-NSGA-II` GP engine, verifier, and statistical tools.
- `experiments/` — reproducible scripts for `E1`–`E6`.
- `benchmarks/` — manifests and metadata (official `ascon.zip` downloaded from `j-danner/Xorricane-paper`).
- `results/raw_json/` — complete raw JSON outputs + `MANIFEST_SHA256.txt`.
- `tests/unit/` — 9/9 unit & Theorem 1 property checks.
- `docs/` — research questions, novelty, threat models, protocol, limitations, reproducibility.
- `references/` — verified BibTeX (`20` DOIs/entries), literature matrix, and claim-evidence matrix.

## Quick Start
See [docs/reproducibility.md](docs/reproducibility.md) for isolated `.venv`, Docker images (`jdanner/xorricane:latest`, `jdanner/2xornado:latest`), and exact reproduction commands.

## Citation & License
MIT License. Authors: Houcemeddine Hermassi (ORCID `0000-0002-4681-4312`) and Haythem Ghazouani* (ORCID `0000-0002-6521-5024`). See `CITATION.cff`.
