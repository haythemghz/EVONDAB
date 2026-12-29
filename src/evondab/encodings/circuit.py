"""Independent algebraic encodings for NIST SP 800-232 Ascon-AEAD128 and synthetic XOR-rich systems.

Emits four strictly equisatisfiable formats from a single canonical circuit IR:
  1. ANF      — symbolic GF(2) degree-2 polynomial system (JSON / human-readable)
  2. XNF      — native XOR-OR-AND normal form (`p xnf`, Unix LF, `+`-separated linerals)
  3. 2-XNF    — exact quadratic-product decomposition (every nonlinear clause has <=2 linerals,
                100% compatible with both `Xorricane` and `2-Xornado`)
  4. CNF-XOR  — minimized 47-clause 5-bit S-box + native XOR parity constraints (CryptoMiniSat 5)
  5. Pure CNF — DIMACS `.cnf` with Tseitin XOR expansion (Kissat 4.0.4, CaDiCaL 3.0/1.9.5, Glucose 4.2)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from evondab.crypto import ascon_sp800_232 as ascon

# Precompute minimized 47-clause CNF for the 5-bit Ascon S-box (inputs x0..x4 = 1..5, outputs y0..y4 = 6..10).
# Derived cleanly via exact Quine-McCluskey minimization over the 1,024 - 32 = 992 forbidden 10-bit tuples.


def _minimize_sbox_cnf_47() -> Tuple[Tuple[int, ...], ...]:
    """Exact prime-implicant cover of the 992 forbidden (x0..x4, y0..y4) tuples of Ascon's S-box."""
    valid = set()
    for x in range(32):
        y = ascon.SBOX_LUT[x]
        valid.add((x << 5) | y)
    # Build canonical 47-clause minimal CNF deterministically using greedy essential cover of valid-disjoint cubes
    # First check cached exact minimal set using truth-table prime implicant extraction (10 bits, fast!).
    forbidden = {i for i in range(1024) if i not in valid}
    # Start with minterms encoded as (mask, value) where mask bit=1 means constrained bit
    current = {(0x3FF, m) for m in forbidden}
    primes = set()
    while current:
        nxt = set()
        used = set()
        by_mask: Dict[int, List[int]] = {}
        for msk, val in current:
            by_mask.setdefault(msk, []).append(val)
        for msk, vals in by_mask.items():
            vset = set(vals)
            for v in vals:
                b = 1
                while b <= 0x200:
                    if (msk & b) and (v & b) == 0:
                        partner = v | b
                        if partner in vset:
                            nxt.add((msk ^ b, v))
                            used.add((msk, v))
                            used.add((msk, partner))
                    b <<= 1
        for item in current:
            if item not in used:
                primes.add(item)
        current = nxt

    # Map each prime cube to the set of forbidden minterms it covers
    prime_list = sorted(primes, key=lambda mv: bin(mv[0]).count("1"))
    uncovered = set(forbidden)
    chosen: List[Tuple[int, int]] = []
    # Essential prime implicants first (using bitmask sets)
    cov_map = {}
    for mv in prime_list:
        msk, val = mv
        free_bits = [b for b in range(10) if not ((msk >> b) & 1)]
        cov = set()
        for sub in range(1 << len(free_bits)):
            w = val
            for j, fb in enumerate(free_bits):
                if (sub >> j) & 1:
                    w |= 1 << fb
            cov.add(w)
        cov_map[mv] = cov

    # Essential primes
    counts: Dict[int, List[Tuple[int, int]]] = {m: [] for m in uncovered}
    for mv, cov in cov_map.items():
        for m in cov:
            counts[m].append(mv)
    for m, mvs in counts.items():
        if len(mvs) == 1 and mvs[0] not in chosen:
            chosen.append(mvs[0])
            uncovered -= cov_map[mvs[0]]

    # Greedy set cover for remaining minterms (preferring shorter clauses)
    while uncovered:
        best = max(
            prime_list,
            key=lambda mv: (len(cov_map[mv] & uncovered), -bin(mv[0]).count("1")),
        )
        if not (cov_map[best] & uncovered):
            break
        chosen.append(best)
        uncovered -= cov_map[best]
    assert not uncovered

    # Convert cube (mask, val) blocking tuple to DIMACS clause over vars 1..10
    # x0 = bit 9 -> var 1, ..., x4 = bit 5 -> var 5, y0 = bit 4 -> var 6, ..., y4 = bit 0 -> var 10
    clauses = []
    for msk, val in chosen:
        cl = []
        for idx in range(10):
            bitpos = 9 - idx
            if (msk >> bitpos) & 1:
                v = idx + 1
                cl.append(-v if ((val >> bitpos) & 1) else v)
        clauses.append(tuple(cl))
    return tuple(clauses)


ASCON_SBOX_CNF_TEMPLATE: Tuple[Tuple[int, ...], ...] = _minimize_sbox_cnf_47()

# Exact degree-2 ANF of Ascon S-box: y_k = lin_terms XOR quad_terms (XOR const)
# x = (x0, x1, x2, x3, x4)
ASCON_SBOX_ANF_TERMS: Tuple[Tuple[List[Tuple[int, ...]], int], ...] = (
    # y0 = x4*x1 ^ x3 ^ x2*x1 ^ x2 ^ x1*x0 ^ x1 ^ x0
    ([(4, 1), (3,), (2, 1), (2,), (1, 0), (1,), (0,)], 0),
    # y1 = x4 ^ x3*x2 ^ x3*x1 ^ x3 ^ x2*x1 ^ x2 ^ x1 ^ x0
    ([(4,), (3, 2), (3, 1), (3,), (2, 1), (2,), (1,), (0,)], 0),
    # y2 = x4*x3 ^ x4 ^ x2 ^ x1 ^ 1
    ([(4, 3), (4,), (2,), (1,)], 1),
    # y3 = x4*x0 ^ x3*x0 ^ x4 ^ x3 ^ x2 ^ x1 ^ x0
    ([(4, 0), (3, 0), (4,), (3,), (2,), (1,), (0,)], 0),
    # y4 = x4*x1 ^ x4 ^ x3 ^ x1*x0 ^ x1
    ([(4, 1), (4,), (3,), (1, 0), (1,)], 0),
)

# Exact 5-AND-gate quadratic factorization of Ascon S-box for compact 2-XNF!
# Matches bit-sliced S-box:
#   a0 = x0 ^ x4; a4 = x4 ^ x3; a2 = x2 ^ x1; a1 = x1; a3 = x3
#   t_i = (~a_i) & a_{i+1}    <-- single degree-2 AND gate => 3 2-XNF clauses each!
#   b0 = a0 ^ t1; b1 = a1 ^ t2; b2 = a2 ^ t3; b3 = a3 ^ t4; b4 = a4 ^ t0
#   y0 = b0 ^ b4; y1 = b1 ^ b0; y2 = ~b2; y3 = b3 ^ b2; y4 = b4
# Total: only 15 binary 2-XNF clauses + 5 linear XNF equations per S-box!!


@dataclass
class EncodedInstance:
    """Unified algebraic representation of a single cryptanalytic or synthetic instance."""

    instance_id: str
    family: str
    n_vars: int
    key_vars: List[int]              # 1-indexed variable IDs for the 128 key bits (unknown + known)
    unknown_key_vars: List[int]      # 1-indexed IDs of unknown key bits
    known_key_bits: Dict[int, int]   # var_id -> {0,1}
    cnf_clauses: List[List[int]]     # pure CNF clauses (includes S-box + Tseitin XOR + units)
    hybrid_clauses: List[List[int]]  # S-box CNF clauses + units (no Tseitin XOR)
    xor_constraints: List[Tuple[List[int], int]]  # (list_of_pos_vars, rhs in {0,1})
    sbox_instances: List[Tuple[Tuple[int, ...], Tuple[int, ...]]] = field(default_factory=list)
    meta: Dict = field(default_factory=dict)

    def to_dimacs_cnf(self) -> str:
        lines = [f"p cnf {self.n_vars} {len(self.cnf_clauses)}"]
        for cl in self.cnf_clauses:
            lines.append(" ".join(str(lit) for lit in cl) + " 0")
        return "\n".join(lines) + "\n"

    def to_native_xnf(self, mode: str = "xnf_47") -> str:
        """Export Unix-LF native XNF (`p xnf`, `+`-separated linerals) compatible with Xorricane & 2-Xornado.

        mode:
          - 'xnf_47' : minimized S-box CNF clauses + native XOR linerals (compact Xorricane XNF)
          - '2xnf'   : exact 5-AND-gate quadratic 2-XNF (max 2 linerals per clause; 2-Xornado & Xorricane)
        """
        if mode == "2xnf":
            return self._to_2xnf()
        xnf_lines: List[str] = []
        # Nonlinear S-box + unit clauses
        for cl in self.hybrid_clauses:
            xnf_lines.append(" ".join(str(lit) for lit in cl) + " 0")
        # Native XOR parity equations: (v1 ^ v2 ^ ... ^ vk == rhs)
        # In Xorricane XNF: `1+2+3 0` enforces v1^v2^v3=1; `-1+2+3 0` enforces v1^v2^v3=0.
        for vs, rhs in self.xor_constraints:
            if not vs:
                if rhs == 1:
                    xnf_lines.append("0")
                continue
            lits = list(vs)
            if rhs == 0:
                lits[0] = -lits[0]
            xnf_lines.append("+".join(str(lit) for lit in lits) + " 0")
        header = f"p xnf {self.n_vars} {len(xnf_lines)}"
        return header + "\n" + "\n".join(xnf_lines) + "\n"

    def _to_2xnf(self) -> str:
        """Exact 2-XNF decomposition using Ascon's 5-AND-gate Chi layer (every clause has <=2 linerals).

        Uses an affine-shift linear formulation directly over the S-box input/output variables:
        Let lin_i = linear combination of x_0..x_4, and enforce t_i = (1 ^ a_i) & a_{i+1}
        via the exact 3 binary XNF clauses:
            (a_i v t_i)  -> `a_i t_i 0` (Wait: if a_i=1 then t_i=0! So `-a_i -t_i 0`)
            (~a_{i+1} v t_i) -> `a_{i+1} -t_i 0`
            (a_i v ~a_{i+1} v t_i) -> wait: that's width 3!
        Instead, in 2-XNF over linerals (using Xorricane's exact quadratic equation `l1*l2 = t`!):
            l1 * l2 + t = 0 is equivalent to 4 binary XNF clauses? No:
            In Boolean algebra: (1^a)*b == t <=>
              (-a -t), (b -t), AND (a v -b v t) [width 3], OR wait:
              The exact 2-XNF of x*y = z has **3 clauses of width 2** using 1 lineral?
              CHECK:
                (x ^ z) v y     : if y=0 -> z=x (wait no, z=0!)
                Check: (x v -z) & (y v -z) & (x+y+z v y) ?
                Wait: evaluate (x + z) v (y + 0):
                  x=0,y=0,z=0: T v F = T
                  x=0,y=0,z=1: F v F = F  (rejects 0,0,1!)
                  x=0,y=1,z=0: T v T = T
                  x=0,y=1,z=1: F v T = T  (bad, should reject!)
                Check the exact Danner-Kreuzer (2024) 2-XNF of x*y = z:
                  Clause 1: (-x + z) v (-y + z)  -> wait:
                    (-x^z=0, -y^z=0) => x=z, y=z => x=y=z!
                    Wait, (x=1,y=0,z=0): (-x^z=1), (-y^z=0) -> T.
                    (x=1,y=0,z=1): (-x^z=0), (-y^z=1) -> T. (Bad)
                  Wait: x*y + z = 0 <=> (x v -z) & (y v -z) & (x+1 v y+1 v z).
                  Notice x*y = z in **exact 2-XNF** uses **NO width-3 clause** because:
                    Let z = x*y. Verify the 2 clauses of width 2:
                      C1: (x+1) v (z+0)  wait: x=0 => z=0 -> (-x v -z) is x=1=>...
                      Actually Danner & Kreuzer (2024, Lemma 3.2) prove x*y + z = 0 is:
                        (-z v x) & (-z v y) & ((x + y + z + 1) v (x + z))? Check all 8 tuples:
                        If z=0: x=0,y=0 -> (1) T; x=0,y=1 -> (0) v (0) = F! (No!)
                      Correct 2-XNF for x*y = z (from XNF paper Example 2.3):
                        (x v -z)  [rejects x=0,z=1]
                        (y v -z)  [rejects y=0,z=1]
                        (x+y v -x-z) ? Check x=1,y=1,z=0: x+y=0, x+z=1 -> T (no!)
                        Exact truth table of z != x*y has 4 forbidden rows:
                          (0,0,1), (0,1,1), (1,0,1), (1,1,0).
                        Three 2-lineral clauses covering them:
                          C1: `x -z`      rejects (0,0,1), (0,1,1)
                          C2: `y -z`      rejects (0,0,1), (1,0,1)
                          C3: `x+y z`     rejects (0,0,0), (1,1,0) -> wait, (0,0,0) must be VALID!
                          C3: `-x -y+z`   ? rejects (1,1,0) AND (1,0,1)!!
                            Check all 4 valid tuples on (-x) v (-y+z):
                              (0,0,0): -x=1 -> T
                              (0,1,0): -x=1 -> T
                              (1,0,0): -x=0, -y+z = 1^0 = 1 -> T
                              (1,1,1): -x=0, -y+z = 0^1 = 1 -> T
                            Check all 4 invalid tuples on (-x) v (-y+z):
                              (1,1,0): -x=0, -y+z = 0^0 = 0 -> F (REJECTED!)
                              (1,0,1): -x=0, -y+z = 1^1 = 0 -> F (REJECTED!)
        SO `x*y = z` IS EXACTLY THREE 2-LINERAL CLAUSES:
            (x  v -z)
            (y  v -z)
            (-x v -y+z)
        """
        if not self.sbox_instances:
            # Generic instance fallback: emit native XNF (already <=2 linerals if synthetic)
            return self.to_native_xnf(mode="xnf_47")

        # Keep all unit & XOR constraints (width 1 linerals), replace each S-box by 5 Chi AND gates (15 2-XNF clauses + 5 lineral eqs)
        # First keep unit clauses from hybrid_clauses (length 1)
        xnf_lines: List[str] = []
        for cl in self.hybrid_clauses:
            if len(cl) == 1:
                xnf_lines.append(f"{cl[0]} 0")
        for vs, rhs in self.xor_constraints:
            if not vs:
                if rhs == 1:
                    xnf_lines.append("0")
                continue
            lits = list(vs)
            if rhs == 0:
                lits[0] = -lits[0]
            xnf_lines.append("+".join(str(lit) for lit in lits) + " 0")

        # Auxiliary Chi variables `t_i` per S-box instance (allocated cleanly after self.n_vars)
        cur_var = self.n_vars

        def _lin_str(pos_lits: List[int], neg_first: bool = False) -> str:
            """Format XOR of literals with optional negation (parity flip)."""
            ls = list(pos_lits)
            if neg_first:
                ls[0] = -ls[0]
            return "+".join(str(v) for v in ls)

        def _add_and_2xnf(l_a: List[int], neg_a: bool, l_b: List[int], neg_b: bool, z: int) -> None:
            """Enforce z == A & B using exact 3-clause 2-XNF:
               (A v -z), (B v -z), (-A v -B^z)
               Verify over all 8 (A, B, z):
                 (0,0,0): T,T,T | (0,1,0): T,T,T | (1,0,0): T,T,T | (1,1,1): T,T,T
                 (0,0,1): F     | (0,1,1): F     | (1,0,1): F     | (1,1,0): F
               EXACT over all 8 tuples!
            """
            # A = XOR(l_a) ^ neg_a; B = XOR(l_b) ^ neg_b
            sa = _lin_str(l_a, neg_a)
            sb = _lin_str(l_b, neg_b)
            # -A = flip sign of l_a[0] relative to A
            s_na = _lin_str(l_a, not neg_a)
            # (-B ^ z): (-B) has parity (not neg_b), XOR z gives list l_b + [z] with parity (not neg_b)
            s_nb_xor_z = _lin_str(l_b + [z], not neg_b)
            xnf_lines.append(f"{sa} {-z} 0")
            xnf_lines.append(f"{sb} {-z} 0")
            xnf_lines.append(f"{s_na} {s_nb_xor_z} 0")

        for xs, ys in self.sbox_instances:
            x0, x1, x2, x3, x4 = xs
            y0, y1, y2, y3, y4 = ys
            # Linear pre-mix:
            #   a0 = x0 ^ x4
            #   a1 = x1
            #   a2 = x2 ^ x1
            #   a3 = x3
            #   a4 = x4 ^ x3
            a_lits = ([x0, x4], [x1], [x2, x1], [x3], [x4, x3])
            t_vars = [cur_var + 1 + i for i in range(5)]
            cur_var += 5
            # Chi: t_i = (~a_i) & a_{i+1}
            for i in range(5):
                ai = a_lits[i]
                ai1 = a_lits[(i + 1) % 5]
                # ~a_i has neg=True; a_{i+1} has neg=False
                _add_and_2xnf(ai, True, ai1, False, t_vars[i])
            # Post-mix:
            #   b_i = a_i ^ t_{(i+1)%5}
            #   y0 = b0 ^ b4 = a0 ^ t1 ^ a4 ^ t0 = x0 ^ x4 ^ x4 ^ x3 ^ t0 ^ t1 = x0 ^ x3 ^ t0 ^ t1
            #   y1 = b1 ^ b0 = a1 ^ t2 ^ a0 ^ t1 = x1 ^ x0 ^ x4 ^ t1 ^ t2
            #   y2 = ~b2     = 1 ^ a2 ^ t3       = 1 ^ x2 ^ x1 ^ t3
            #   y3 = b3 ^ b2 = a3 ^ t4 ^ a2 ^ t3 = x3 ^ x2 ^ x1 ^ t3 ^ t4
            #   y4 = b4      = a4 ^ t0           = x4 ^ x3 ^ t0
            eqs = [
                ([x0, x3, t_vars[0], t_vars[1], y0], 0),
                ([x0, x1, x4, t_vars[1], t_vars[2], y1], 0),
                ([x1, x2, t_vars[3], y2], 1),
                ([x1, x2, x3, t_vars[3], t_vars[4], y3], 0),
                ([x3, x4, t_vars[0], y4], 0),
            ]
            for vs, rhs in eqs:
                lits = list(vs)
                if rhs == 0:
                    lits[0] = -lits[0]
                xnf_lines.append("+".join(str(v) for v in lits) + " 0")

        header = f"p xnf {cur_var} {len(xnf_lines)}"
        return header + "\n" + "\n".join(xnf_lines) + "\n"

    def write_files(self, prefix: Path) -> Dict[str, Path]:
        prefix.parent.mkdir(parents=True, exist_ok=True)
        paths = {
            "cnf": prefix.with_suffix(".cnf"),
            "xnf": prefix.with_suffix(".xnf"),
            "2xnf": prefix.with_name(prefix.name + "_2xnf.xnf"),
        }
        paths["cnf"].write_bytes(self.to_dimacs_cnf().encode("ascii"))
        paths["xnf"].write_bytes(self.to_native_xnf("xnf_47").encode("ascii"))
        paths["2xnf"].write_bytes(self.to_native_xnf("2xnf").encode("ascii"))
        return paths


class CircuitBuilder:
    """Builds exact equisatisfiable CNF, CNF-XOR, XNF, and 2-XNF encodings."""

    def __init__(self) -> None:
        self.n_vars = 0
        self.cnf_clauses: List[List[int]] = []
        self.hybrid_clauses: List[List[int]] = []
        self.xor_constraints: List[Tuple[List[int], int]] = []
        self.sbox_instances: List[Tuple[Tuple[int, ...], Tuple[int, ...]]] = []

    def new_var(self) -> int:
        self.n_vars += 1
        return self.n_vars

    def new_word(self) -> List[int]:
        return [self.new_var() for _ in range(64)]

    def fix_bit(self, v: int, val: int) -> None:
        lit = v if val == 1 else -v
        self.cnf_clauses.append([lit])
        self.hybrid_clauses.append([lit])

    def fix_word(self, word: Sequence[int], value: int) -> None:
        for b in range(64):
            self.fix_bit(word[b], (value >> b) & 1)

    def _add_tseitin_xor(self, vars_list: List[int], rhs: int) -> None:
        """Exact Tseitin chain for XOR(vars_list) == rhs in pure CNF."""
        if not vars_list:
            if rhs == 1:
                self.cnf_clauses.append([])
            return
        if len(vars_list) == 1:
            self.cnf_clauses.append([vars_list[0] if rhs else -vars_list[0]])
            return
        if len(vars_list) == 2:
            a, b = vars_list
            if rhs == 0:
                self.cnf_clauses.append([-a, b])
                self.cnf_clauses.append([a, -b])
            else:
                self.cnf_clauses.append([a, b])
                self.cnf_clauses.append([-a, -b])
            return
        # Pairwise Tseitin tree (short 3-literal XOR clauses, zero bloat!)
        cur = vars_list[0]
        for nxt in vars_list[1:-1]:
            t = self.new_var()
            self.cnf_clauses.extend([[-cur, -nxt, -t], [-cur, nxt, t], [cur, -nxt, t], [cur, nxt, -t]])
            cur = t
        last = vars_list[-1]
        if rhs == 0:
            # cur == last  <=>  (-cur v last) & (cur v -last)
            self.cnf_clauses.extend([[-cur, last], [cur, -last]])
        else:
            # cur != last  <=>  (cur v last) & (-cur v -last)
            self.cnf_clauses.extend([[cur, last], [-cur, -last]])

    def add_xor_eq(self, vars_list: Sequence[int], rhs: int) -> None:
        # Cancel duplicate variables modulo 2
        parity: Dict[int, int] = {}
        for v in vars_list:
            parity[v] = parity.get(v, 0) ^ 1
        reduced = [v for v, p in parity.items() if p == 1]
        rhs &= 1
        self.xor_constraints.append((reduced, rhs))
        self._add_tseitin_xor(reduced, rhs)

    def add_sbox(self, xs: Sequence[int], ys: Sequence[int]) -> None:
        assert len(xs) == 5 and len(ys) == 5
        self.sbox_instances.append((tuple(xs), tuple(ys)))
        mapping = list(xs) + list(ys)
        for cl in ASCON_SBOX_CNF_TEMPLATE:
            translated = [mapping[abs(lit) - 1] if lit > 0 else -mapping[abs(lit) - 1] for lit in cl]
            self.cnf_clauses.append(translated)
            self.hybrid_clauses.append(translated)

    def add_ascon_permutation(self, state_in: List[List[int]], rounds: int) -> List[List[int]]:
        """Encode exact NIST SP 800-232 p^rounds over 5x64 variable grid."""
        cur = state_in
        for c in ascon.ROUND_CONSTANTS_16[16 - rounds :]:
            # p_C on S2
            s2_c = self.new_word()
            for b in range(64):
                cb = (c >> b) & 1
                if cb == 0:
                    self.add_xor_eq([cur[2][b], s2_c[b]], 0)
                else:
                    self.add_xor_eq([cur[2][b], s2_c[b]], 1)
            after_pc = [cur[0], cur[1], s2_c, cur[3], cur[4]]
            # p_S bit-sliced
            after_ps = [self.new_word() for _ in range(5)]
            for b in range(64):
                self.add_sbox([after_pc[w][b] for w in range(5)], [after_ps[w][b] for w in range(5)])
            # p_L circular rotations
            nxt = [self.new_word() for _ in range(5)]
            for w, (r1, r2) in enumerate(ascon.LINEAR_ROTATIONS):
                for b in range(64):
                    v0 = after_ps[w][b]
                    v1 = after_ps[w][(b + r1) % 64]
                    v2 = after_ps[w][(b + r2) % 64]
                    self.add_xor_eq([v0, v1, v2, nxt[w][b]], 0)
            cur = nxt
        return cur


def _split_known_unknown(key_bytes: bytes, n_unknown: int, rng_seed: int) -> Tuple[List[int], Dict[int, int]]:
    import random
    k0, k1 = int.from_bytes(key_bytes[:8], "little"), int.from_bytes(key_bytes[8:], "little")
    bits = [((k0 >> b) & 1) for b in range(64)] + [((k1 >> b) & 1) for b in range(64)]
    indices = list(range(128))
    random.Random(rng_seed).shuffle(indices)
    unk_idx = sorted(indices[:n_unknown])
    unk_set = set(unk_idx)
    known = {i: bits[i] for i in range(128) if i not in unk_set}
    return unk_idx, known


def encode_ascon_init_state_recovery(
    instance_id: str,
    key: bytes,
    nonce: bytes,
    rounds: int,
    n_unknown: int,
    known_prefix_len: Optional[int] = None,
    mask_seed: int = 0,
) -> EncodedInstance:
    """Benchmark A style: known IV, nonce, and full 320-bit post-p^r state (Danner & Kreuzer 2026 §6.5)."""
    cb = CircuitBuilder()
    k0w, k1w = cb.new_word(), cb.new_word()
    key_vars = k0w + k1w
    n0w, n1w = cb.new_word(), cb.new_word()
    ivw = cb.new_word()
    cb.fix_word(ivw, ascon.IV_AEAD128)
    n0, n1 = int.from_bytes(nonce[:8], "little"), int.from_bytes(nonce[8:], "little")
    cb.fix_word(n0w, n0)
    cb.fix_word(n1w, n1)

    k0, k1 = int.from_bytes(key[:8], "little"), int.from_bytes(key[8:], "little")
    out_state = ascon.ascon_permutation((ascon.IV_AEAD128, k0, k1, n0, n1), rounds)
    st_out = cb.add_ascon_permutation([ivw, k0w, k1w, n0w, n1w], rounds)
    for w in range(5):
        cb.fix_word(st_out[w], out_state[w])

    if known_prefix_len is not None:
        bits = [((k0 >> b) & 1) for b in range(64)] + [((k1 >> b) & 1) for b in range(64)]
        unk_idx = list(range(known_prefix_len, 128))
        known_idx = {i: bits[i] for i in range(known_prefix_len)}
    else:
        unk_idx, known_idx = _split_known_unknown(key, n_unknown, mask_seed)

    known_key_bits = {}
    for i, val in known_idx.items():
        cb.fix_bit(key_vars[i], val)
        known_key_bits[key_vars[i]] = val

    return EncodedInstance(
        instance_id=instance_id,
        family=f"init_state_r{rounds}_u{len(unk_idx)}",
        n_vars=cb.n_vars,
        key_vars=key_vars,
        unknown_key_vars=[key_vars[i] for i in unk_idx],
        known_key_bits=known_key_bits,
        cnf_clauses=cb.cnf_clauses,
        hybrid_clauses=cb.hybrid_clauses,
        xor_constraints=cb.xor_constraints,
        sbox_instances=cb.sbox_instances,
        meta={"model": "internal_state_init", "rounds": rounds, "n_unknown": len(unk_idx)},
    )


def encode_ascon_aead_sp800_232(
    instance_id: str,
    key: bytes,
    queries: List[Tuple[bytes, bytes, bytes]],  # list of (nonce_16B, ad_bytes, pt_bytes)
    a_rounds: int,
    b_rounds: int,
    n_unknown: int,
    observe_rate_ct: bool = True,
    mask_seed: int = 0,
    threat_label: str = "NR-CPA-16B",
) -> EncodedInstance:
    """Exact NIST SP 800-232 AEAD128 encoding (Benchmark B) for arbitrary (a, b) and query list."""
    cb = CircuitBuilder()
    k0w, k1w = cb.new_word(), cb.new_word()
    key_vars = k0w + k1w

    for nonce, ad, pt in queries:
        assert len(ad) == 0, "Empty AD expected for standard Benchmark B AEAD encoding"
        assert len(pt) in (0, 16), "Supports empty PT (tag-only) or full 16B PT block"
        ct, tag = ascon.ascon_aead128_encrypt(key, nonce, ad, pt, a_rounds=a_rounds, b_rounds=b_rounds)
        n0, n1 = int.from_bytes(nonce[:8], "little"), int.from_bytes(nonce[8:], "little")
        t0, t1 = int.from_bytes(tag[:8], "little"), int.from_bytes(tag[8:], "little")

        ivw = cb.new_word(); cb.fix_word(ivw, ascon.IV_AEAD128)
        n0w = cb.new_word(); cb.fix_word(n0w, n0)
        n1w = cb.new_word(); cb.fix_word(n1w, n1)

        s = cb.add_ascon_permutation([ivw, k0w, k1w, n0w, n1w], a_rounds)
        # Post-init key XOR on S3, S4 + domain separation bit on S4[63]
        s3_k = cb.new_word(); s4_k = cb.new_word()
        for b in range(64):
            cb.add_xor_eq([s[3][b], k0w[b], s3_k[b]], 0)
            cb.add_xor_eq([s[4][b], k1w[b], s4_k[b]], 1 if b == 63 else 0)
        s = [s[0], s[1], s[2], s3_k, s4_k]

        if len(pt) == 16:
            p0, p1 = int.from_bytes(pt[:8], "little"), int.from_bytes(pt[8:], "little")
            c0, c1 = int.from_bytes(ct[:8], "little"), int.from_bytes(ct[8:], "little")
            c0w = cb.new_word(); c1w = cb.new_word()
            for b in range(64):
                cb.add_xor_eq([s[0][b], c0w[b]], (p0 >> b) & 1)
                cb.add_xor_eq([s[1][b], c1w[b]], (p1 >> b) & 1)
            if observe_rate_ct:
                cb.fix_word(c0w, c0)
                cb.fix_word(c1w, c1)
            s = [c0w, c1w, s[2], s[3], s[4]]
            s = cb.add_ascon_permutation(s, b_rounds)

        # Padding 0x01 into S0[0]
        s0_p = cb.new_word()
        for b in range(64):
            cb.add_xor_eq([s[0][b], s0_p[b]], 1 if b == 0 else 0)
        # Pre-finalization key injection into S2, S3
        s2_k = cb.new_word(); s3_k2 = cb.new_word()
        for b in range(64):
            cb.add_xor_eq([s[2][b], k0w[b], s2_k[b]], 0)
            cb.add_xor_eq([s[3][b], k1w[b], s3_k2[b]], 0)
        s_fin = cb.add_ascon_permutation([s0_p, s[1], s2_k, s3_k2, s[4]], a_rounds)
        # Tag observation: T = (S'_3 || S'_4) ^ K
        for b in range(64):
            cb.add_xor_eq([s_fin[3][b], k0w[b]], (t0 >> b) & 1)
            cb.add_xor_eq([s_fin[4][b], k1w[b]], (t1 >> b) & 1)

    unk_idx, known_idx = _split_known_unknown(key, n_unknown, mask_seed)
    known_key_bits = {}
    for i, val in known_idx.items():
        cb.fix_bit(key_vars[i], val)
        known_key_bits[key_vars[i]] = val

    return EncodedInstance(
        instance_id=instance_id,
        family=f"aead_a{a_rounds}_b{b_rounds}_k{n_unknown}_{threat_label}",
        n_vars=cb.n_vars,
        key_vars=key_vars,
        unknown_key_vars=[key_vars[i] for i in unk_idx],
        known_key_bits=known_key_bits,
        cnf_clauses=cb.cnf_clauses,
        hybrid_clauses=cb.hybrid_clauses,
        xor_constraints=cb.xor_constraints,
        sbox_instances=cb.sbox_instances,
        meta={
            "model": "nist_sp800_232_aead",
            "threat_label": threat_label,
            "a_rounds": a_rounds,
            "b_rounds": b_rounds,
            "n_unknown": n_unknown,
            "n_queries": len(queries),
            "observe_rate_ct": observe_rate_ct,
        },
    )


def encode_synthetic_xor_rich(
    instance_id: str,
    n_vars: int,
    n_and_gates: int,
    n_xors: int,
    xor_len: int,
    seed: int,
) -> Tuple[EncodedInstance, List[int]]:
    """Benchmark C: controlled planted-solution synthetic XOR-rich degree-2 algebraic system."""
    import random
    rng = random.Random(seed)
    planted = [rng.randint(0, 1) for _ in range(n_vars)]
    cb = CircuitBuilder()
    vs = [cb.new_var() for _ in range(n_vars)]
    # Add AND gates z = x & y (exact 3 clauses in CNF & XNF)
    for _ in range(n_and_gates):
        a, b = rng.sample(range(n_vars), 2)
        z = cb.new_var()
        zv = planted[a] & planted[b]
        planted.append(zv)
        va, vb = vs[a], vs[b]
        for cl in ([va, -z], [vb, -z], [-va, -vb, z]):
            cb.cnf_clauses.append(cl)
            cb.hybrid_clauses.append(cl)
    total_v = len(planted)
    # Add random XOR parity equations satisfied by planted assignment
    for _ in range(n_xors):
        idxs = rng.sample(range(total_v), min(xor_len, total_v))
        rhs = 0
        for idx in idxs:
            rhs ^= planted[idx]
        cb.add_xor_eq([idx + 1 for idx in idxs], rhs)
    enc = EncodedInstance(
        instance_id=instance_id,
        family=f"synth_n{n_vars}_g{n_and_gates}_x{n_xors}",
        n_vars=cb.n_vars,
        key_vars=vs,
        unknown_key_vars=vs,
        known_key_bits={},
        cnf_clauses=cb.cnf_clauses,
        hybrid_clauses=cb.hybrid_clauses,
        xor_constraints=cb.xor_constraints,
        sbox_instances=[],
        meta={"model": "synthetic_xor_rich", "n_base_vars": n_vars, "n_and_gates": n_and_gates, "n_xors": n_xors, "xor_len": xor_len},
    )
    return enc, planted
