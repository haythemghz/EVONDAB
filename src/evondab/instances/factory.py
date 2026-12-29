"""Key-disjoint train / validation / test_locked instance suite generator.

Secret reference keys are stored strictly in a verification-only sidecar channel
and NEVER passed to feature extractors or GP fitness functions.
"""

from __future__ import annotations

import hashlib
import json
import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Tuple

from evondab.crypto import ascon_sp800_232 as ascon
from evondab.encodings.circuit import (
    EncodedInstance,
    encode_ascon_aead_sp800_232,
    encode_synthetic_xor_rich,
)


@dataclass
class InstanceBundle:
    """Pairs an encoded instance with its isolated verification-only oracle data."""

    encoded: EncodedInstance
    split: str  # "train", "validation", "test_locked"
    verify_key_hex: str = ""
    verify_queries: List[Tuple[str, str, str]] = field(default_factory=list)  # hex (nonce, ad, pt)
    verify_outputs: List[Tuple[str, str]] = field(default_factory=list)       # hex (ct, tag)
    verify_planted: Optional[List[int]] = None


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def generate_benchmark_b_splits(
    base_dir: Path,
    master_seed: int = 202603,
) -> Dict[str, List[InstanceBundle]]:
    """Generate key-disjoint NIST SP 800-232 AEAD splits (Benchmark B).

    Configs chosen to span easy-to-hard partial-key-exposure regimes so both
    native XNF (Xorricane) and pure CNF (CaDiCaL/Kissat) show informative variance:
      - (1, 1, 80b), (1, 1, 96b), (1, 1, 104b)
      - (2, 1, 32b), (2, 2, 24b)
      - (3, 1, 16b), (3, 2, 12b), (3, 3, 12b)
    """
    specs = [
        # (a, b, k_unk, n_train, n_val, n_test)
        (1, 1, 80,  4, 3, 6),
        (1, 1, 96,  6, 4, 8),
        (1, 1, 104, 4, 3, 6),
        (2, 1, 32,  4, 3, 6),
        (2, 2, 24,  4, 3, 6),
        (3, 1, 16,  4, 3, 6),
        (3, 2, 12,  4, 3, 6),
    ]
    rng = random.Random(master_seed)
    splits: Dict[str, List[InstanceBundle]] = {"train": [], "validation": [], "test_locked": []}
    manifest_rows = []
    used_keys = set()

    def _fresh_key() -> bytes:
        while True:
            k = rng.randbytes(16)
            if k not in used_keys:
                used_keys.add(k)
                return k

    for a, b, ku, n_tr, n_va, n_te in specs:
        for split_name, cnt in (("train", n_tr), ("validation", n_va), ("test_locked", n_te)):
            for i in range(cnt):
                key = _fresh_key()
                nonce = rng.randbytes(16)
                pt = rng.randbytes(16)
                inst_id = f"b_a{a}_b{b}_k{ku}_{split_name}_{i}"
                enc = encode_ascon_aead_sp800_232(
                    instance_id=inst_id,
                    key=key,
                    queries=[(nonce, b"", pt)],
                    a_rounds=a,
                    b_rounds=b,
                    n_unknown=ku,
                    observe_rate_ct=True,
                    mask_seed=rng.randint(0, 10**9),
                    threat_label="NR-CPA-16B",
                )
                ct, tag = ascon.ascon_aead128_encrypt(key, nonce, b"", pt, a_rounds=a, b_rounds=b)
                out_dir = base_dir / split_name
                paths = enc.write_files(out_dir / inst_id)
                bundle = InstanceBundle(
                    encoded=enc,
                    split=split_name,
                    verify_key_hex=key.hex(),
                    verify_queries=[(nonce.hex(), "", pt.hex())],
                    verify_outputs=[(ct.hex(), tag.hex())],
                )
                splits[split_name].append(bundle)
                manifest_rows.append({
                    "instance_id": inst_id,
                    "split": split_name,
                    "a_rounds": a,
                    "b_rounds": b,
                    "n_unknown": ku,
                    "n_vars": enc.n_vars,
                    "n_cnf_clauses": len(enc.cnf_clauses),
                    "n_xors": len(enc.xor_constraints),
                    "cnf_sha256": sha256_file(paths["cnf"]),
                    "xnf_sha256": sha256_file(paths["xnf"]),
                    "xnf2_sha256": sha256_file(paths["2xnf"]),
                    "key_id_hash": hashlib.sha256(key).hexdigest()[:12],
                })

    meta_dir = base_dir.parent / "benchmarks" / "benchmark_metadata"
    meta_dir.mkdir(parents=True, exist_ok=True)
    (meta_dir / "benchmark_b_manifest.json").write_text(json.dumps(manifest_rows, indent=2), encoding="utf-8")
    return splits


def generate_benchmark_c_synthetic(
    base_dir: Path,
    master_seed: int = 202699,
) -> Dict[str, List[InstanceBundle]]:
    """Generate controlled synthetic XOR-rich algebraic instances (Benchmark C)."""
    specs = [
        # (n_vars, n_and_gates, n_xors, xor_len, n_train, n_val, n_test)
        (48, 36, 46, 5, 4, 2, 6),
        (64, 48, 62, 5, 4, 2, 6),
        (80, 60, 78, 6, 4, 2, 6),
    ]
    rng = random.Random(master_seed)
    splits: Dict[str, List[InstanceBundle]] = {"train": [], "validation": [], "test_locked": []}
    manifest_rows = []
    for nv, ng, nx, xl, n_tr, n_va, n_te in specs:
        for split_name, cnt in (("train", n_tr), ("validation", n_va), ("test_locked", n_te)):
            for i in range(cnt):
                sd = rng.randint(0, 10**9)
                inst_id = f"c_n{nv}_g{ng}_x{nx}_{split_name}_{i}"
                enc, planted = encode_synthetic_xor_rich(inst_id, nv, ng, nx, xl, sd)
                paths = enc.write_files(base_dir / split_name / inst_id)
                splits[split_name].append(InstanceBundle(encoded=enc, split=split_name, verify_planted=planted))
                manifest_rows.append({
                    "instance_id": inst_id,
                    "split": split_name,
                    "n_base_vars": nv,
                    "n_and_gates": ng,
                    "n_xors": nx,
                    "xor_len": xl,
                    "cnf_sha256": sha256_file(paths["cnf"]),
                    "xnf_sha256": sha256_file(paths["xnf"]),
                })
    meta_dir = base_dir.parent / "benchmarks" / "benchmark_metadata"
    meta_dir.mkdir(parents=True, exist_ok=True)
    (meta_dir / "benchmark_c_manifest.json").write_text(json.dumps(manifest_rows, indent=2), encoding="utf-8")
    return splits
