# EVONDAB / LinCascade-GP

Reproducible benchmark suite, native C++17 $\mathbb{F}_2$-closure scorer, and evolutionary policy synthesis codebase for round-reduced NIST SP 800-232 Ascon-AEAD128 and published Ascon XNF/2-XNF algebraic cryptanalysis.

## Key Components

- **Native C++17 Scorer** (`src/evondab/cpp/lincascade_scorer.cpp`): Bitpacked/sparse-sorted GF(2) row-echelon closure (value-independent homogeneous subspace invariance, 0% linearly redundant guesses), two-sided binary-lineral collapse bound (`pair_force = min(c+, c-)`), implicit 2-variable XOR-bridge synthesis, all 14 residual features, and safe GP AST evaluation (`10.4x` simulation speedup vs. Python).
- **Python Package** (`src/evondab/`): Canonical NIST SP 800-232 Ascon-AEAD128 circuit IR exporting equisatisfiable pure CNF (exact 50-clause S-box cover verified over all 1,024 tuples), CNF-XOR, XNF-50, and quadratic 2-XNF; `Pheno-CEGIS-NSGA-II` GP engine; solver adapters (`Xorricane v0.4.2.11`, `2-Xornado`, native Linux `Kissat 4.0.2`, `CaDiCaL 3.0.0`, `Glucose 4.2`, `MapleChrono`, `CryptoMiniSat 5`); statistical rigor module (mean-PAR-2 bootstrap CIs, Wilson CIs, Holm-Bonferroni Wilcoxon, Cliff's delta).
- **Unit Tests** (`tests/unit/test_evondab_core.py`): 11/11 passing tests covering KATs, permutation invertibility, 1,024-tuple S-box CNF, Theorem 1 non-redundancy, mean-PAR-2 CI correctness, and C++17 vs. Python exact parity.

## Headline Verified Findings (v2.0)

| Benchmark Slice | Key Verified Result |
|---|---|
| Bench. A (50 pub., `T_cap=20 s`) | `2-Xornado` **18/50** > `Xorricane` 14/50 > `CaDiCaL 3.0.0` 13/50 > `Kissat 4.0.2` 11/50 > `Glucose`/`MapleChrono` 10/50 > `CMS5` 8/50 |
| Bench. B (44 locked, `T_cap=12 s`) | `Kissat 4.0.2` **39/44** (4.04 s) > `CaDiCaL 3.0.0` 37/44 (4.18 s) > `Xorricane` 30/44 (7.67 s) > `2-Xornado` 15/44 (18.34 s) |
| Bench. B Hard (18 inst., `T_cap=60 s`, C++17) | `Kissat 4.0.2` **14/18** (30.49 s) > `LC-Seed101-Cpp (k=8 MV)` **8/18** (66.71 s, +2 solves, `p=0.674`) > `Xorricane-Default` 6/18 (80.02 s) > `LC-Seed100`/`PairForce` 4/18 (93.36 s) > `2-Xornado` 1/18 (114.02 s) |
| Bench. A Hard (`a in {3,4}`, `n=16`, `T_cap=60 s`) | `2-Xornado` **4/16** (91.76 s) and `Kissat 4.0.2` **4/16** (96.90 s) > `Xorricane` & `LC-Seed101-Cpp` 2/16 (105.00 s) |
| Unified CNF-CnC Audit (44 locked, `180k` conf, measured ovh.) | `Degree-CnC-k4` (14.5 ms ovh.) **44/44 (0.486 s)** > `EvoCNF-GP-NoRole` 44/44 (0.503 s, 242 ms) > `PublicIncidence-CnC` 44/44 (0.615 s, `p_adj=0.0002`) > `EvoCNF-GP-WithKeyRole` 44/44 (0.781 s, `p_adj<1e-4`) > `RandomVar-CnC` 43-44/44 (0.817 s) > `Manual-KeyBit-CnC-Seq/Deg` 43/44 (1.533-1.654 s) > `Kissat 4.0.2` 39/44 (4.038 s, `p_adj<1e-4`) > `CaDiCaL 3.0.0` 37/44 (4.198 s) |
| Prospective `test_fresh` (`n=50` fresh keys, `12 s`, locked) | `Degree-CnC-k4` (10.1 ms) **50/50 (0.308 s)** > `EvoCNF-GP-NoRole` 50/50 (0.366 s, `p_adj=0.0087`) > `EvoCNF-GP-WithKeyRole` 49/50 (0.983 s, `p_adj<1e-4`) > `Manual-KeyBit-CnC-Deg` 47/50 (1.998 s) > `Kissat 4.0.2` 43/50 (4.047 s, `p_adj<1e-4`, `p_F=0.0125`) > `CaDiCaL 3.0.0` 42/50 (4.218 s, `p_F=0.0058`) |
| Independent `hard40_60s` (`n=40` fresh hard, `60 s`, config-only) | `Kissat 4.0.2` **31/40 (31.72 s, `p_F=0.0027`)** > `Xorricane-Default` 17/40 (69.01 s) > `LC-Seed101-Cpp (k=8 MV)` 15/40 (75.02 s, `p_adj=0.0158`, McNemar `p=0.6875`) |
| Expanded E5 Audit (6 inst./regime = 42 runs) | 30/30 `CaDiCaL` SAT models externally verified & unique; 29/30 `Xorricane` solved (1 timeout on `NM-2Q`, **29/29 returned SAT models verified**, 59/59 combined = 100%, 3.3-8.5x faster median); 0/6 on both `NR-Tag-Only` regimes |

All raw logs and SHA-256 checksums live under `results/raw_json/` and `results/MANIFEST_SHA256.txt`. Full 12-round NIST SP 800-232 Ascon-AEAD128 remains secure and unbroken.

## Quick Verification

```bash
pytest tests/unit/test_evondab_core.py -v
python scripts/run_e0_validation.py
sha256sum -c results/MANIFEST_SHA256.txt
```

## License

MIT License (see `LICENSE`). Third-party solver licenses are recorded under `third_party/licenses/`.
