"""Independent NIST SP 800-232 (August 2025) Ascon-AEAD128 reference implementation.

Also provides the initialization-only permutation model used by published XNF
benchmarks (Andraschko, Danner & Kreuzer 2024; Danner & Kreuzer 2026), keeping
Ascon v1.2 (big-endian historical) and NIST SP 800-232 (little-endian final)
explicitly separated.
"""

from __future__ import annotations

import struct
from typing import List, Tuple

import numpy as np

MASK64 = (1 << 64) - 1

# NIST SP 800-232 Table 12 (little-endian 64-bit IV words)
IV_AEAD128 = 0x00001000808C0001
IV_ASCON_V12_BE = 0x80400C0600000000  # Ascon v1.2 historical IV (for reference)
DOMAIN_SEP_BIT = 0x8000000000000000

# 16 round constants (last r entries used for p^r)
ROUND_CONSTANTS_16: Tuple[int, ...] = (
    0x3C, 0x2D, 0x1E, 0x0F,
    0xF0, 0xE1, 0xD2, 0xC3,
    0xB4, 0xA5, 0x96, 0x87,
    0x78, 0x69, 0x5A, 0x4B,
)

# 5-bit Ascon S-box LUT (x0 is MSB bit 4, x4 is LSB bit 0)
SBOX_LUT: Tuple[int, ...] = (
    0x04, 0x0B, 0x1F, 0x14, 0x1A, 0x15, 0x09, 0x02,
    0x1B, 0x05, 0x08, 0x12, 0x1D, 0x03, 0x06, 0x1C,
    0x1E, 0x13, 0x07, 0x0E, 0x00, 0x0D, 0x11, 0x18,
    0x10, 0x0C, 0x01, 0x19, 0x16, 0x0A, 0x0F, 0x17,
)
SBOX_INV_LUT: Tuple[int, ...] = tuple(SBOX_LUT.index(y) for y in range(32))

# Right circular rotation offsets (r1, r2) per state word S_i
LINEAR_ROTATIONS: Tuple[Tuple[int, int], ...] = (
    (19, 28),
    (61, 39),
    (1, 6),
    (10, 17),
    (7, 41),
)

# Official NIST SP 800-232 AEAD128 Known-Answer Tests (Count=1, Count=2)
OFFICIAL_KATS = (
    {
        "name": "KAT_Count1_EmptyAD_EmptyPT",
        "key": bytes.fromhex("000102030405060708090a0b0c0d0e0f"),
        "nonce": bytes.fromhex("101112131415161718191a1b1c1d1e1f"),
        "ad": b"",
        "pt": b"",
        "ct": b"",
        "tag": bytes.fromhex("4f9c278211bec9316bf68f46ee8b2ec6"),
    },
    {
        "name": "KAT_Count2_1BAD_EmptyPT",
        "key": bytes.fromhex("000102030405060708090a0b0c0d0e0f"),
        "nonce": bytes.fromhex("101112131415161718191a1b1c1d1e1f"),
        "ad": bytes.fromhex("30"),
        "pt": b"",
        "ct": b"",
        "tag": bytes.fromhex("cccb674fe18a09a285d6ab11b35675c0"),
    },
)


def rotr64(x: int, r: int) -> int:
    x &= MASK64
    return ((x >> r) | (x << (64 - r))) & MASK64


def _compute_inv_linear_taps(r1: int, r2: int) -> Tuple[int, ...]:
    """Compute exact right-rotation taps for Sigma_i^{-1} over GF(2)[x]/(x^64-1)."""
    mat = [[(1 << k) | (1 << ((k + r1) % 64)) | (1 << ((k + r2) % 64)), 1 << k] for k in range(64)]
    for col in range(64):
        piv = next(r for r in range(col, 64) if (mat[r][0] >> col) & 1)
        mat[col], mat[piv] = mat[piv], mat[col]
        for r in range(64):
            if r != col and ((mat[r][0] >> col) & 1):
                mat[r][0] ^= mat[col][0]
                mat[r][1] ^= mat[col][1]
    inv_mask = mat[0][1]
    return tuple(k for k in range(64) if (inv_mask >> k) & 1)


INV_LINEAR_TAPS: Tuple[Tuple[int, ...], ...] = tuple(_compute_inv_linear_taps(r1, r2) for r1, r2 in LINEAR_ROTATIONS)


def sbox_layer(s: List[int]) -> None:
    """In-place bit-sliced 5-bit Ascon S-box across all 64 lanes."""
    x0, x1, x2, x3, x4 = s[0], s[1], s[2], s[3], s[4]
    x0 ^= x4; x4 ^= x3; x2 ^= x1
    t0 = (~x0) & x1
    t1 = (~x1) & x2
    t2 = (~x2) & x3
    t3 = (~x3) & x4
    t4 = (~x4) & x0
    x0 ^= t1; x1 ^= t2; x2 ^= t3; x3 ^= t4; x4 ^= t0
    x1 ^= x0; x0 ^= x4; x3 ^= x2; x2 = (~x2) & MASK64
    s[0], s[1], s[2], s[3], s[4] = x0 & MASK64, x1 & MASK64, x2, x3 & MASK64, x4 & MASK64


def sbox_inv_layer(s: List[int]) -> None:
    """In-place inverse bit-sliced 5-bit Ascon S-box across all 64 lanes."""
    out = [0, 0, 0, 0, 0]
    for b in range(64):
        y = sum((((s[w] >> b) & 1) << (4 - w)) for w in range(5))
        x = SBOX_INV_LUT[y]
        for w in range(5):
            out[w] |= ((x >> (4 - w)) & 1) << b
    s[:] = out


def linear_layer(s: List[int]) -> None:
    for i, (r1, r2) in enumerate(LINEAR_ROTATIONS):
        v = s[i]
        s[i] = (v ^ rotr64(v, r1) ^ rotr64(v, r2)) & MASK64


def linear_inv_layer(s: List[int]) -> None:
    for i, taps in enumerate(INV_LINEAR_TAPS):
        v = s[i]
        acc = 0
        for t in taps:
            acc ^= rotr64(v, t)
        s[i] = acc & MASK64


def ascon_permutation(state: Tuple[int, int, int, int, int], rounds: int) -> Tuple[int, int, int, int, int]:
    """Exact NIST SP 800-232 p^rounds (uses the last `rounds` entries of ROUND_CONSTANTS_16)."""
    if not (0 <= rounds <= 16):
        raise ValueError(f"rounds must be in 0..16, got {rounds}")
    s = [w & MASK64 for w in state]
    for c in ROUND_CONSTANTS_16[16 - rounds :]:
        s[2] ^= c
        sbox_layer(s)
        linear_layer(s)
    return (s[0], s[1], s[2], s[3], s[4])


def ascon_permutation_inv(state: Tuple[int, int, int, int, int], rounds: int) -> Tuple[int, int, int, int, int]:
    """Exact inverse p^{-rounds}."""
    s = [w & MASK64 for w in state]
    for c in reversed(ROUND_CONSTANTS_16[16 - rounds :]):
        linear_inv_layer(s)
        sbox_inv_layer(s)
        s[2] ^= c
    return (s[0], s[1], s[2], s[3], s[4])


def ascon_permutation_vec(states: np.ndarray, rounds: int) -> np.ndarray:
    """Vectorized NumPy permutation over shape (N, 5) uint64 array."""
    s = states.astype(np.uint64, copy=True)
    m64 = np.uint64(64)
    for c in ROUND_CONSTANTS_16[16 - rounds :]:
        s[:, 2] ^= np.uint64(c)
        x0, x1, x2, x3, x4 = s[:, 0], s[:, 1], s[:, 2], s[:, 3], s[:, 4]
        x0 = x0 ^ x4; x4 = x4 ^ x3; x2 = x2 ^ x1
        t0 = (~x0) & x1; t1 = (~x1) & x2; t2 = (~x2) & x3; t3 = (~x3) & x4; t4 = (~x4) & x0
        x0 = x0 ^ t1; x1 = x1 ^ t2; x2 = x2 ^ t3; x3 = x3 ^ t4; x4 = x4 ^ t0
        x1 = x1 ^ x0; x0 = x0 ^ x4; x3 = x3 ^ x2; x2 = ~x2
        words = [x0, x1, x2, x3, x4]
        for i, (r1, r2) in enumerate(LINEAR_ROTATIONS):
            v = words[i]
            sr1 = np.uint64(r1); sl1 = m64 - sr1
            sr2 = np.uint64(r2); sl2 = m64 - sr2
            s[:, i] = v ^ ((v >> sr1) | (v << sl1)) ^ ((v >> sr2) | (v << sl2))
    return s


def bytes_to_le_words64(data: bytes) -> List[int]:
    if len(data) % 8 != 0:
        data = data + b"\x00" * (8 - len(data) % 8)
    return list(struct.unpack(f"<{len(data)//8}Q", data))


def le_words64_to_bytes(words: Tuple[int, ...]) -> bytes:
    return struct.pack(f"<{len(words)}Q", *[w & MASK64 for w in words])


def _pad_bytes_le(block: bytes) -> bytes:
    assert len(block) < 16
    return block + b"\x01" + b"\x00" * (15 - len(block))


def ascon_aead128_encrypt(
    key: bytes,
    nonce: bytes,
    ad: bytes,
    pt: bytes,
    a_rounds: int = 12,
    b_rounds: int = 8,
) -> Tuple[bytes, bytes]:
    """Exact NIST SP 800-232 Ascon-AEAD128 encryption (supports reduced a_rounds, b_rounds)."""
    if len(key) != 16 or len(nonce) != 16:
        raise ValueError("key and nonce must be 16 bytes")
    k0, k1 = struct.unpack("<QQ", key)
    n0, n1 = struct.unpack("<QQ", nonce)

    # Initialization
    s0, s1, s2, s3, s4 = ascon_permutation((IV_AEAD128, k0, k1, n0, n1), a_rounds)
    s3 ^= k0
    s4 ^= k1

    # Associated Data
    if len(ad) > 0:
        offset = 0
        while offset + 16 <= len(ad):
            a0, a1 = struct.unpack("<QQ", ad[offset : offset + 16])
            s0 ^= a0; s1 ^= a1
            s0, s1, s2, s3, s4 = ascon_permutation((s0, s1, s2, s3, s4), b_rounds)
            offset += 16
        rem = ad[offset:]
        p0, p1 = struct.unpack("<QQ", _pad_bytes_le(rem))
        s0 ^= p0; s1 ^= p1
        s0, s1, s2, s3, s4 = ascon_permutation((s0, s1, s2, s3, s4), b_rounds)
    s4 ^= DOMAIN_SEP_BIT

    # Plaintext
    ct_chunks: List[bytes] = []
    offset = 0
    while offset + 16 <= len(pt):
        m0, m1 = struct.unpack("<QQ", pt[offset : offset + 16])
        s0 ^= m0; s1 ^= m1
        ct_chunks.append(struct.pack("<QQ", s0, s1))
        s0, s1, s2, s3, s4 = ascon_permutation((s0, s1, s2, s3, s4), b_rounds)
        offset += 16
    rem_pt = pt[offset:]
    p0, p1 = struct.unpack("<QQ", _pad_bytes_le(rem_pt))
    s0 ^= p0; s1 ^= p1
    last_ct = struct.pack("<QQ", s0, s1)[: len(rem_pt)]
    ct_chunks.append(last_ct)

    # Finalization
    s2 ^= k0
    s3 ^= k1
    s0, s1, s2, s3, s4 = ascon_permutation((s0, s1, s2, s3, s4), a_rounds)
    t0 = (s3 ^ k0) & MASK64
    t1 = (s4 ^ k1) & MASK64
    return b"".join(ct_chunks), struct.pack("<QQ", t0, t1)


def ascon_aead128_decrypt(
    key: bytes,
    nonce: bytes,
    ad: bytes,
    ct: bytes,
    tag: bytes,
    a_rounds: int = 12,
    b_rounds: int = 8,
) -> bytes | None:
    """Exact NIST SP 800-232 Ascon-AEAD128 authenticated decryption (None on tag mismatch)."""
    if len(key) != 16 or len(nonce) != 16 or len(tag) != 16:
        raise ValueError("key, nonce, and tag must be 16 bytes")
    k0, k1 = struct.unpack("<QQ", key)
    n0, n1 = struct.unpack("<QQ", nonce)

    s0, s1, s2, s3, s4 = ascon_permutation((IV_AEAD128, k0, k1, n0, n1), a_rounds)
    s3 ^= k0
    s4 ^= k1

    if len(ad) > 0:
        offset = 0
        while offset + 16 <= len(ad):
            a0, a1 = struct.unpack("<QQ", ad[offset : offset + 16])
            s0 ^= a0; s1 ^= a1
            s0, s1, s2, s3, s4 = ascon_permutation((s0, s1, s2, s3, s4), b_rounds)
            offset += 16
        p0, p1 = struct.unpack("<QQ", _pad_bytes_le(ad[offset:]))
        s0 ^= p0; s1 ^= p1
        s0, s1, s2, s3, s4 = ascon_permutation((s0, s1, s2, s3, s4), b_rounds)
    s4 ^= DOMAIN_SEP_BIT

    pt_chunks: List[bytes] = []
    offset = 0
    while offset + 16 <= len(ct):
        c0, c1 = struct.unpack("<QQ", ct[offset : offset + 16])
        pt_chunks.append(struct.pack("<QQ", s0 ^ c0, s1 ^ c1))
        s0, s1 = c0, c1
        s0, s1, s2, s3, s4 = ascon_permutation((s0, s1, s2, s3, s4), b_rounds)
        offset += 16
    rem_ct = ct[offset:]
    c_len = len(rem_ct)
    s_bytes = bytearray(struct.pack("<QQ", s0, s1))
    p_last = bytes(s_bytes[i] ^ rem_ct[i] for i in range(c_len))
    pt_chunks.append(p_last)
    for i in range(c_len):
        s_bytes[i] = rem_ct[i]
    s_bytes[c_len] ^= 0x01
    s0, s1 = struct.unpack("<QQ", bytes(s_bytes))

    s2 ^= k0
    s3 ^= k1
    s0, s1, s2, s3, s4 = ascon_permutation((s0, s1, s2, s3, s4), a_rounds)
    exp_tag = struct.pack("<QQ", (s3 ^ k0) & MASK64, (s4 ^ k1) & MASK64)
    if exp_tag != tag:
        return None
    return b"".join(pt_chunks)


def verify_official_kats() -> bool:
    for kat in OFFICIAL_KATS:
        ct, tag = ascon_aead128_encrypt(kat["key"], kat["nonce"], kat["ad"], kat["pt"])
        assert ct == kat["ct"] and tag == kat["tag"], f"KAT failed: {kat['name']}"
        pt = ascon_aead128_decrypt(kat["key"], kat["nonce"], kat["ad"], ct, tag)
        assert pt == kat["pt"], f"KAT decrypt failed: {kat['name']}"
    return True
