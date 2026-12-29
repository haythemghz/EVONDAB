"""Independent cryptographic and algebraic exactness checks (E0 Gate)."""

from __future__ import annotations

import struct
from typing import Dict, List, Optional, Tuple

from evondab.crypto import ascon_sp800_232 as ascon
from evondab.encodings.circuit import ASCON_SBOX_CNF_TEMPLATE, EncodedInstance


def verify_sbox_cnf_all_1024() -> Dict:
    """Exhaustively check ASCON_SBOX_CNF_TEMPLATE across all 2^10 = 1,024 (x, y) tuples."""
    valid_ok = 0
    invalid_rejected = 0
    for tup in range(1024):
        x = (tup >> 5) & 0x1F
        y = tup & 0x1F
        is_valid = (ascon.SBOX_LUT[x] == y)
        assign = {i + 1: ((tup >> (9 - i)) & 1) for i in range(10)}
        sat = True
        for cl in ASCON_SBOX_CNF_TEMPLATE:
            if not any((assign[abs(lit)] == 1) if lit > 0 else (assign[abs(lit)] == 0) for lit in cl):
                sat = False
                break
        if is_valid:
            assert sat, f"Valid S-box tuple rejected: x={x}, y={y}"
            valid_ok += 1
        else:
            assert not sat, f"Invalid S-box tuple accepted: x={x}, y={y}"
            invalid_rejected += 1
    return {
        "n_clauses": len(ASCON_SBOX_CNF_TEMPLATE),
        "valid_accepted": valid_ok,
        "invalid_rejected": invalid_rejected,
        "exact_1024": (valid_ok == 32 and invalid_rejected == 992),
    }


def extract_key_from_model(inst: EncodedInstance, model: List[int]) -> Optional[bytes]:
    if not model:
        return None
    mset = set(model)
    bits = []
    for v in inst.key_vars:
        if v in mset:
            bits.append(1)
        elif -v in mset:
            bits.append(0)
        elif v in inst.known_key_bits:
            bits.append(inst.known_key_bits[v])
        else:
            return None
    k0 = sum(bits[b] << b for b in range(64))
    k1 = sum(bits[64 + b] << b for b in range(64))
    return struct.pack("<QQ", k0, k1)


def verify_recovered_key_aead(
    key_bytes: bytes,
    queries: List[Tuple[bytes, bytes, bytes]],
    expected_outputs: List[Tuple[bytes, bytes]],
    a_rounds: int,
    b_rounds: int,
    observe_rate_ct: bool = True,
) -> bool:
    """Independently re-encrypt every query under candidate key on reference SP 800-232."""
    for (nonce, ad, pt), (exp_ct, exp_tag) in zip(queries, expected_outputs):
        ct, tag = ascon.ascon_aead128_encrypt(key_bytes, nonce, ad, pt, a_rounds=a_rounds, b_rounds=b_rounds)
        if tag != exp_tag:
            return False
        if observe_rate_ct and ct != exp_ct:
            return False
    return True


def verify_recovered_key_init_state(
    key_bytes: bytes,
    nonce: bytes,
    expected_state: Tuple[int, int, int, int, int],
    rounds: int,
) -> bool:
    k0, k1 = struct.unpack("<QQ", key_bytes)
    n0, n1 = struct.unpack("<QQ", nonce)
    got = ascon.ascon_permutation((ascon.IV_AEAD128, k0, k1, n0, n1), rounds)
    return got == expected_state
