# Threat Models & Observability Separation — Paper 3

We strictly enforce separation between five non-interchangeable cryptanalytic settings (never pooling metrics across regimes):

1. **Benchmark A (`INTERNAL_STATE_INIT` — Danner & Kreuzer JAIR 2026):** Known IV, nonce, partial key bits (`key_given` in 45..64 for $a=3$, 81..100 for $a=4$), and full 320-bit post-initialization internal state. Strictly an algebraic benchmark for comparing solver formulations—NOT a black-box AEAD attack.
2. **Benchmark B / E5 `NR-Tag-Only`:** Exact NIST SP 800-232 AEAD128, single query, empty AD, empty PT, unique nonce, only the 128-bit tag observed; partial key bits assumed known for tractability.
3. **Benchmark B / E5 `NR-CPA-16B`:** Exact NIST SP 800-232 AEAD128, single query, empty AD, full 16-byte PT block (with intermediate $p^b$ and trailing `0x01` padding block), unique nonce, 128-bit ciphertext + 128-bit tag observed.
4. **Benchmark B / E5 `NR-2Q`:** Two nonce-respecting queries under the same secret key with distinct random nonces.
5. **Benchmark B / E5 `NM-2Q`:** Two nonce-misuse queries sharing a fixed nonce under the same secret key (explicitly labeled as a stronger misuse adversary).

**Anti-Leakage Invariants:**
- All `.xnf`/`.2xnf` comment lines (`c ...`, including `c K = ...` and `c S = ...` in published files) are unconditionally discarded by `parse_xnf_snapshot()`.
- Secret keys, reference witnesses, and oracle answers never enter any feature, fitness function, or pre-screening step.
- Key-disjoint `train` / `validation` / `test_locked` splits are locked before evolution begins; `test_locked` is never read during evolution or model selection.
- Full 12-round NIST SP 800-232 Ascon-AEAD128 remains completely unbroken by all methods studied here.
