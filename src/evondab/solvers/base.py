"""Uniform SolveResult dataclass and subprocess-safe solver adapters."""

from __future__ import annotations

import multiprocessing as mp
import re
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple, Union

from evondab.encodings.circuit import EncodedInstance


@dataclass
class SolveResult:
    solver_name: str
    instance_id: str
    status: str  # "SAT", "UNSAT", "TIMEOUT", "ERROR"
    wall_s: float
    conflicts: Optional[int] = None
    decisions: Optional[int] = None
    propagations: Optional[int] = None
    model: Optional[List[int]] = None
    policy_overhead_s: float = 0.0
    extra: Dict = field(default_factory=dict)

    @property
    def solved(self) -> bool:
        return self.status in ("SAT", "UNSAT")

    @property
    def total_time_s(self) -> float:
        return self.wall_s + self.policy_overhead_s


def _pysat_worker_file(
    solver_name: str,
    cnf_path: str,
    assumptions: Optional[List[int]],
    conf_budget: int,
    out_json: str,
) -> None:
    import json
    from pysat.solvers import Solver
    t0 = time.perf_counter()
    try:
        clauses: List[List[int]] = []
        with open(cnf_path, "r", encoding="ascii", errors="ignore") as f:
            for ln in f:
                s = ln.strip()
                if not s or s.startswith("c") or s.startswith("p"):
                    continue
                lits = [int(tok) for tok in s.split() if tok != "0"]
                if lits:
                    clauses.append(lits)
        with Solver(name=solver_name, bootstrap_with=clauses) as s:
            if conf_budget > 0 and solver_name not in ("kissat404",):
                s.conf_budget(conf_budget)
                res = s.solve_limited(assumptions=assumptions or [], expect_interrupt=True)
            else:
                res = s.solve(assumptions=assumptions or [])
            wall = time.perf_counter() - t0
            st = s.accum_stats() if hasattr(s, "accum_stats") else {}
            status = "SAT" if res is True else ("UNSAT" if res is False else "TIMEOUT")
            payload = {
                "status": status,
                "wall_s": wall,
                "conflicts": st.get("conflicts"),
                "decisions": st.get("decisions"),
                "propagations": st.get("propagations"),
                "model": s.get_model() if res is True else None,
            }
    except Exception as exc:
        payload = {"status": "ERROR", "wall_s": time.perf_counter() - t0, "error": str(exc)}
    Path(out_json).write_text(json.dumps(payload), encoding="utf-8")


def _cms5_worker_file(
    hyb_json: str,
    out_json: str,
) -> None:
    import json
    from pycryptosat import Solver as CMSSolver
    t0 = time.perf_counter()
    try:
        data = json.loads(Path(hyb_json).read_text(encoding="utf-8"))
        s = CMSSolver(threads=1)
        for cl in data["hybrid_clauses"]:
            s.add_clause(cl)
        for vs, rhs in data["xor_constraints"]:
            if vs:
                s.add_xor_clause(vs, bool(rhs))
        sat, sol = s.solve()
        wall = time.perf_counter() - t0
        if sat is True:
            model = [i if sol[i] else -i for i in range(1, len(sol))]
            payload = {"status": "SAT", "wall_s": wall, "model": model}
        elif sat is False:
            payload = {"status": "UNSAT", "wall_s": wall, "model": None}
        else:
            payload = {"status": "TIMEOUT", "wall_s": wall, "model": None}
    except Exception as exc:
        payload = {"status": "ERROR", "wall_s": time.perf_counter() - t0, "error": str(exc)}
    Path(out_json).write_text(json.dumps(payload), encoding="utf-8")


class PySATAdapter:
    """Isolated-process PySAT solver adapter (kissat404, cadical300, cadical195, glucose42)."""

    def __init__(self, solver_name: str = "cadical300") -> None:
        self.solver_name = solver_name

    def solve_clauses(
        self,
        instance_id: str,
        clauses: List[List[int]],
        timeout_s: float = 15.0,
        assumptions: Optional[List[int]] = None,
        conf_budget: int = -1,
    ) -> SolveResult:
        import json
        t0 = time.perf_counter()
        if self.solver_name != "kissat404" and len(clauses) <= 12000:
            from pysat.solvers import Solver
            try:
                with Solver(name=self.solver_name, bootstrap_with=clauses) as s:
                    if conf_budget > 0:
                        s.conf_budget(conf_budget)
                        res = s.solve_limited(assumptions=assumptions or [], expect_interrupt=True)
                    else:
                        res = s.solve(assumptions=assumptions or [])
                    wall = time.perf_counter() - t0
                    st = s.accum_stats() if hasattr(s, "accum_stats") else {}
                    status = "SAT" if res is True else ("UNSAT" if res is False else "TIMEOUT")
                    return SolveResult(self.solver_name, instance_id, status, wall, st.get("conflicts"), st.get("decisions"), st.get("propagations"), s.get_model() if res is True else None)
            except Exception as exc:
                return SolveResult(self.solver_name, instance_id, "ERROR", time.perf_counter() - t0, extra={"error": str(exc)})

        with tempfile.TemporaryDirectory() as td:
            cnf_p = Path(td) / "inst.cnf"
            out_p = Path(td) / "out.json"
            max_v = max((abs(l) for cl in clauses for l in cl), default=0)
            lines = [f"p cnf {max_v} {len(clauses)}"]
            lines.extend(" ".join(str(l) for l in cl) + " 0" for cl in clauses)
            cnf_p.write_text("\n".join(lines) + "\n", encoding="ascii")
            return self._run_worker_file(instance_id, cnf_p, out_p, timeout_s, assumptions, conf_budget)

    def _run_worker_file(
        self,
        instance_id: str,
        cnf_p: Path,
        out_p: Path,
        timeout_s: float,
        assumptions: Optional[List[int]] = None,
        conf_budget: int = -1,
    ) -> SolveResult:
        import json
        t0 = time.perf_counter()
        p = mp.Process(target=_pysat_worker_file, args=(self.solver_name, str(cnf_p), assumptions, conf_budget, str(out_p)))
        p.start()
        p.join(timeout=timeout_s + 1.0)
        if p.is_alive():
            p.terminate()
            p.join(timeout=2.0)
            if p.is_alive():
                p.kill()
            return SolveResult(self.solver_name, instance_id, "TIMEOUT", timeout_s)
        if not out_p.exists():
            return SolveResult(self.solver_name, instance_id, "ERROR", time.perf_counter() - t0, extra={"error": "no output file"})
        d = json.loads(out_p.read_text(encoding="utf-8"))
        if d["status"] == "ERROR":
            return SolveResult(self.solver_name, instance_id, "ERROR", float(d["wall_s"]), extra={"error": d.get("error")})
        return SolveResult(self.solver_name, instance_id, d["status"], min(float(d["wall_s"]), timeout_s), d.get("conflicts"), d.get("decisions"), d.get("propagations"), d.get("model"))

    def solve_instance(self, inst: EncodedInstance, timeout_s: float = 15.0) -> SolveResult:
        return self.solve_clauses(inst.instance_id, inst.cnf_clauses, timeout_s=timeout_s)

    def solve_cnf_file(self, cnf_path: Path, timeout_s: float = 15.0) -> SolveResult:
        with tempfile.TemporaryDirectory() as td:
            out_p = Path(td) / "out.json"
            return self._run_worker_file(cnf_path.stem, cnf_path, out_p, timeout_s)


def solve_cadical_cnc(
    instance_id: str,
    clauses: List[List[int]],
    cube_vars: Sequence[int],
    favored_polarities: Dict[int, int],
    pilot_conf_budget: int = 8000,
    total_conf_budget: int = 250000,
    timeout_s: float = 15.0,
    solver_name: str = "cadical300",
    policy_overhead_s: float = 0.0,
) -> SolveResult:
    """Exact pilot-filtered Cube-and-Conquer on CaDiCaL using evolved variable & polarity ordering."""
    from pysat.solvers import Solver
    t0 = time.perf_counter()
    total_confl = 0
    total_decs = 0
    total_props = 0
    try:
        with Solver(name=solver_name, bootstrap_with=clauses) as s:
            # Zero-overhead pilot filter on easy instances
            if pilot_conf_budget > 0:
                s.conf_budget(pilot_conf_budget)
                r = s.solve_limited(expect_interrupt=True)
                st = s.accum_stats()
                total_confl = st.get("conflicts", 0)
                total_decs = st.get("decisions", 0)
                total_props = st.get("propagations", 0)
                if r is True:
                    return SolveResult(f"{solver_name}-CnC", instance_id, "SAT", time.perf_counter() - t0, total_confl, total_decs, total_props, s.get_model(), policy_overhead_s, {"pilot_exit": True, "cubes_tried": 0})
                if r is False:
                    return SolveResult(f"{solver_name}-CnC", instance_id, "UNSAT", time.perf_counter() - t0, total_confl, total_decs, total_props, None, policy_overhead_s, {"pilot_exit": True, "cubes_tried": 0})

            c = len(cube_vars)
            if c == 0:
                rem = max(1, total_conf_budget - total_confl)
                s.conf_budget(rem)
                r = s.solve_limited(expect_interrupt=True)
                st = s.accum_stats()
                status = "SAT" if r is True else ("UNSAT" if r is False else "TIMEOUT")
                return SolveResult(f"{solver_name}-CnC", instance_id, status, time.perf_counter() - t0, st.get("conflicts", 0), st.get("decisions", 0), st.get("propagations", 0), s.get_model() if r is True else None, policy_overhead_s, {"pilot_exit": False, "cubes_tried": 1})

            # Enumerate all 2^c cubes ordered by ascending Hamming distance from favored polarities
            fav = [1 if favored_polarities.get(v, 1) >= 0 else -1 for v in cube_vars]
            masks = sorted(range(1 << c), key=lambda m: bin(m).count("1"))
            cubes_tried = 0
            for m in masks:
                elapsed = time.perf_counter() - t0
                if elapsed >= timeout_s:
                    st = s.accum_stats()
                    return SolveResult(f"{solver_name}-CnC", instance_id, "TIMEOUT", timeout_s, st.get("conflicts", 0), st.get("decisions", 0), st.get("propagations", 0), None, policy_overhead_s, {"pilot_exit": False, "cubes_tried": cubes_tried})
                rem_c = max(1, total_conf_budget - s.accum_stats().get("conflicts", 0))
                if rem_c <= 1:
                    st = s.accum_stats()
                    return SolveResult(f"{solver_name}-CnC", instance_id, "TIMEOUT", elapsed, st.get("conflicts", 0), st.get("decisions", 0), st.get("propagations", 0), None, policy_overhead_s, {"pilot_exit": False, "cubes_tried": cubes_tried})
                assump = [(-fav[j] if ((m >> j) & 1) else fav[j]) * cube_vars[j] for j in range(c)]
                s.conf_budget(min(rem_c, max(500, total_conf_budget // max(1, (1 << c) - cubes_tried))))
                r = s.solve_limited(assumptions=assump, expect_interrupt=True)
                cubes_tried += 1
                if r is True:
                    st = s.accum_stats()
                    return SolveResult(f"{solver_name}-CnC", instance_id, "SAT", time.perf_counter() - t0, st.get("conflicts", 0), st.get("decisions", 0), st.get("propagations", 0), s.get_model(), policy_overhead_s, {"pilot_exit": False, "cubes_tried": cubes_tried})
            st = s.accum_stats()
            return SolveResult(f"{solver_name}-CnC", instance_id, "UNSAT" if cubes_tried == (1 << c) and s.accum_stats().get("conflicts", 0) < total_conf_budget else "TIMEOUT", time.perf_counter() - t0, st.get("conflicts", 0), st.get("decisions", 0), st.get("propagations", 0), None, policy_overhead_s, {"pilot_exit": False, "cubes_tried": cubes_tried})
    except Exception as exc:
        return SolveResult(f"{solver_name}-CnC", instance_id, "ERROR", time.perf_counter() - t0, extra={"error": str(exc)})


class CMS5Adapter:
    """CryptoMiniSat 5 native XOR Gaussian-elimination adapter (temp-file IPC, hard timeout)."""

    solver_name = "CryptoMiniSat5-XOR"

    def solve_instance(self, inst: EncodedInstance, timeout_s: float = 15.0) -> SolveResult:
        import json
        t0 = time.perf_counter()
        with tempfile.TemporaryDirectory() as td:
            hyb_p = Path(td) / "hyb.json"
            out_p = Path(td) / "out.json"
            hyb_p.write_text(json.dumps({"hybrid_clauses": inst.hybrid_clauses, "xor_constraints": inst.xor_constraints}), encoding="utf-8")
            p = mp.Process(target=_cms5_worker_file, args=(str(hyb_p), str(out_p)))
            p.start()
            p.join(timeout=timeout_s + 1.0)
            if p.is_alive():
                p.terminate()
                p.join(timeout=2.0)
                if p.is_alive():
                    p.kill()
                return SolveResult(self.solver_name, inst.instance_id, "TIMEOUT", timeout_s)
            if not out_p.exists():
                return SolveResult(self.solver_name, inst.instance_id, "ERROR", time.perf_counter() - t0)
            d = json.loads(out_p.read_text(encoding="utf-8"))
            if d["status"] == "ERROR":
                return SolveResult(self.solver_name, inst.instance_id, "ERROR", float(d["wall_s"]), extra={"error": d.get("error")})
            return SolveResult(self.solver_name, inst.instance_id, d["status"], min(float(d["wall_s"]), timeout_s), None, None, None, d.get("model"))


class PersistentDockerSolver:
    """Persistent Linux Docker container runner for Xorricane v0.4.2.11 and 2-Xornado."""

    def __init__(
        self,
        image: str,
        binary: str,
        container_name: str,
        host_work_dir: Path,
        solver_label: str,
    ) -> None:
        self.image = image
        self.binary = binary
        self.container_name = container_name
        self.host_work_dir = host_work_dir.resolve()
        self.host_work_dir.mkdir(parents=True, exist_ok=True)
        self.solver_label = solver_label
        self._ensure_running()

    def _is_running(self) -> bool:
        r = subprocess.run(
            ["docker", "inspect", "-f", "{{.State.Running}}", self.container_name],
            capture_output=True, text=True, timeout=10,
        )
        return r.returncode == 0 and r.stdout.strip() == "true"

    def _mounted_work_dir(self) -> Optional[str]:
        r = subprocess.run(
            ["docker", "inspect", "-f", "{{range .Mounts}}{{if eq .Destination \"/work\"}}{{.Source}}{{end}}{{end}}", self.container_name],
            capture_output=True, text=True, timeout=10,
        )
        if r.returncode != 0:
            return None
        return r.stdout.strip()

    def _ensure_running(self) -> None:
        if self._is_running():
            mounted = self._mounted_work_dir()
            if mounted and Path(mounted).resolve() == self.host_work_dir:
                return
        subprocess.run(["docker", "rm", "-f", self.container_name], capture_output=True, timeout=15)
        r = subprocess.run(
            [
                "docker", "run", "-d", "--name", self.container_name,
                "--entrypoint", "sleep",
                "-v", f"{self.host_work_dir}:/work",
                self.image, "infinity",
            ],
            capture_output=True, text=True, timeout=30,
        )
        if r.returncode != 0:
            raise RuntimeError(f"Failed to start container {self.container_name}: {r.stderr}")

    def stop(self) -> None:
        subprocess.run(["docker", "rm", "-f", self.container_name], capture_output=True, timeout=15)

    def _parse_output(self, out: str, wall_fallback: float, timeout_s: float) -> Tuple[str, float, Optional[int], Optional[int], Optional[int], Optional[List[int]]]:
        status = "TIMEOUT"
        if re.search(r"^s SATISFIABLE", out, re.M):
            status = "SAT"
        elif re.search(r"^s UNSATISFIABLE", out, re.M):
            status = "UNSAT"
        elif re.search(r"^s (?:UNKNOWN|INDEFINITE)|^c time ?out|^c timeout reached", out, re.M | re.I):
            status = "TIMEOUT"

        # Parse solver internal wall time
        wall = wall_fallback
        tm = re.search(r"(?:total time|solving time|time\s*[:=])\s*([0-9]+\.?[0-9]*)\s*s?", out, re.I)
        if tm:
            try:
                wall = float(tm.group(1))
            except ValueError:
                pass
        if status == "TIMEOUT":
            wall = timeout_s

        def _int_pat(pats: Sequence[str]) -> Optional[int]:
            for pt in pats:
                m = re.search(pt, out, re.I | re.M)
                if m:
                    try:
                        return int(m.group(1))
                    except ValueError:
                        pass
            return None

        conflicts = _int_pat([r"^c\s+#?conflicts?\s*[:=\s]+(\d+)", r"conflicts?\s*[:=]\s*(\d+)"])
        decisions = _int_pat([r"^c\s+#?decisions?\s*[:=\s]+(\d+)", r"decisions?\s*[:=]\s*(\d+)"])
        props = _int_pat([r"^c\s+#?propagations?\s*[:=\s]+(\d+)", r"propagations?\s*[:=]\s*(\d+)"])

        model = None
        if status == "SAT":
            v_lits: List[int] = []
            for ln in out.splitlines():
                if ln.startswith("v "):
                    for tok in ln[2:].split():
                        if tok == "0":
                            break
                        try:
                            v_lits.append(int(tok))
                        except ValueError:
                            pass
            if v_lits:
                model = v_lits
        return status, wall, conflicts, decisions, props, model

    def solve_xnf_file(
        self,
        local_xnf: Path,
        instance_id: str,
        timeout_s: int = 15,
        extra_args: Optional[Sequence[str]] = None,
        guessing_path_lits: Optional[Sequence[Union[int, str]]] = None,
        policy_overhead_s: float = 0.0,
    ) -> SolveResult:
        self._ensure_running()
        # Ensure local_xnf is inside host_work_dir
        rel_name = local_xnf.name
        container_xnf = f"/work/{rel_name}"
        if local_xnf.resolve().parent != self.host_work_dir:
            target = self.host_work_dir / rel_name
            target.write_bytes(local_xnf.read_bytes())

        cmd = ["docker", "exec", self.container_name, self.binary, "-t", str(int(timeout_s))]
        gp_file: Optional[Path] = None
        if guessing_path_lits:
            gp_name = f"gp_{re.sub(r'[^A-Za-z0-9_.-]', '_', instance_id)}.txt"
            gp_file = self.host_work_dir / gp_name
            gp_file.write_bytes(("\n".join(str(item).strip() for item in guessing_path_lits) + "\n").encode("ascii"))
            cmd.extend(["-gp", f"/work/{gp_name}"])
        if extra_args:
            cmd.extend(list(extra_args))
        cmd.append(container_xnf)

        t0 = time.perf_counter()
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_s + 8)
            wall_ext = time.perf_counter() - t0
            out = (proc.stdout or "") + "\n" + (proc.stderr or "")
            if "incorrectly terminated" in out or "error" in out.lower() and "s SATISFIABLE" not in out and "s UNSATISFIABLE" not in out and "UNKNOWN" not in out and "time" not in out.lower():
                return SolveResult(self.solver_label, instance_id, "ERROR", wall_ext, policy_overhead_s=policy_overhead_s, extra={"raw_tail": out[-400:]})
            status, wall, confl, decs, props, model = self._parse_output(out, wall_ext, float(timeout_s))
            return SolveResult(self.solver_label, instance_id, status, wall, confl, decs, props, model, policy_overhead_s, {"wall_docker_s": round(wall_ext, 4)})
        except subprocess.TimeoutExpired:
            return SolveResult(self.solver_label, instance_id, "TIMEOUT", float(timeout_s), policy_overhead_s=policy_overhead_s)
        finally:
            if gp_file is not None and gp_file.exists():
                gp_file.unlink(missing_ok=True)
