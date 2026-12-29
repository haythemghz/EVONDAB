"""EvoNDAB CLI entrypoint."""

from __future__ import annotations

import argparse
from evondab.crypto.ascon_sp800_232 import verify_official_kats
from evondab.verification.verifier import verify_sbox_cnf_all_1024


def main() -> None:
    parser = argparse.ArgumentParser(description="EvoNDAB CLI")
    parser.add_argument("command", choices=["validate"], help="Action to run")
    args = parser.parse_args()
    if args.command == "validate":
        assert verify_official_kats()
        sb = verify_sbox_cnf_all_1024()
        assert sb["exact_1024"]
        print(f"EvoNDAB validation PASS: NIST SP 800-232 KATs OK, S-box CNF exact ({sb['n_clauses']} clauses, 1,024/1,024 tuples).")


if __name__ == "__main__":
    main()
