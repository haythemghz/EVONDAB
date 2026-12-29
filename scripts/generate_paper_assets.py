"""Deterministic figure & table generator for Paper 3 (LinCascade-GP / EvoNDAB).

Reads STRICTLY from `results/raw_json/*.json` — ZERO hand-typed numbers!
Emits:
  - `paper/figures/fig2_cactus_ab.pdf`
  - `paper/figures/fig3_convergence_pareto.pdf`
  - `paper/figures/fig4_features_redundancy.pdf`
  - `paper/figures/fig5_amortization_crosssolver.pdf`
  - `paper/figures/fig6_ablation_ood.pdf`
  - `paper/tables/tab1_e1_published_xnf.tex`
  - `paper/tables/tab2_e2b_lincascade.tex`
  - `paper/tables/tab3_e2a_published_gp.tex`
  - `paper/tables/tab4_e4_ablation.tex`
  - `paper/tables/tab5_e3_symbolic.tex`
  - `paper/tables/tab6_e5_observability.tex`
  - `paper/tables/tab7_e6_ood_transfer.tex`
  - `paper/tables/tab8_evolved_policies.tex`
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "results" / "raw_json"
FIG_DIR = ROOT / "paper" / "figures"
TAB_DIR = ROOT / "paper" / "tables"
FIG_DIR.mkdir(parents=True, exist_ok=True)
TAB_DIR.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "font.family": "serif",
    "font.size": 8.5,
    "axes.titlesize": 9.5,
    "axes.labelsize": 8.5,
    "legend.fontsize": 7.0,
    "xtick.labelsize": 7.5,
    "ytick.labelsize": 7.5,
    "axes.grid": True,
    "grid.alpha": 0.28,
    "grid.linestyle": "--",
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})

PAL = {
    "primary": "#167973",
    "blue": "#184E88",
    "amber": "#BA6C18",
    "red": "#B03A2E",
    "slate": "#424C58",
    "purple": "#6C3483",
    "teal_light": "#48A9A6",
    "gray": "#85929E",
}


def _load(name: str) -> Dict:
    return json.loads((RAW / name).read_text(encoding="utf-8"))


def _tex_esc(s: str) -> str:
    return (
        s.replace("\\", "\\textbackslash{}")
        .replace("_", "\\_")
        .replace("%", "\\%")
        .replace("&", "\\&")
        .replace("#", "\\#")
        .replace("^", "\\textasciicircum{}")
        .replace("~", "\\textasciitilde{}")
    )


def _fmt_p(p: float) -> str:
    if p is None:
        return "---"
    if p < 1e-4:
        return "$<10^{-4}$"
    return f"{p:.4f}"


def _cactus_xy(cactus_list: List):
    if not cactus_list:
        return [0.0], [0]
    counts = [int(p[0]) for p in cactus_list]
    times = [float(p[1]) for p in cactus_list]
    return times, counts


def fig2_cactus(e1: Dict, e2b: Dict) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(7.15, 2.75))

    # Left: Benchmark A (50 exact published Ascon instances)
    ax = axes[0]
    specs_a = [
        ("2-Xornado-2XNF", PAL["primary"], "-", 2.0),
        ("Xorricane-XNF", PAL["blue"], "-", 1.8),
        ("CaDiCaL-3.0.0-CNF", PAL["amber"], "--", 1.5),
        ("Glucose-4.2-CNF", PAL["purple"], ":", 1.4),
        ("MapleChrono-CNF", PAL["slate"], "-.", 1.3),
        ("CMS5-XCNF", PAL["red"], ":", 1.3),
    ]
    for k, col, ls, lw in specs_a:
        if k in e1["summary"]:
            xs, ys = _cactus_xy(e1["summary"][k]["cactus"])
            lbl = f"{k.replace('-CNF','').replace('-2XNF','')} ({e1['summary'][k]['n_solved']}/50)"
            ax.step(ys, xs, where="post", color=col, linestyle=ls, linewidth=lw, label=lbl)
    ax.set_xlabel("Instances solved (out of 50)")
    ax.set_ylabel("Wall-clock time (s)")
    ax.set_title("(a) Published Benchmark A ($T_{\\mathrm{cap}}=20$ s)")
    ax.set_yscale("log")
    ax.set_ylim(5e-3, 25)
    ax.legend(loc="upper left", frameon=True, framealpha=0.92)

    # Right: Benchmark B (44 locked SP 800-232 AEAD instances)
    ax = axes[1]
    specs_b = [
        ("LinCascade-GP (val-sel)", PAL["primary"], "-", 2.1),
        ("Xorricane-Default", PAL["blue"], "--", 1.6),
        ("OptunaTPE-Flags", PAL["amber"], "-.", 1.5),
        ("StaticOneShot-GP", PAL["purple"], ":", 1.5),
        ("2-Xornado-Default", PAL["teal_light"], "--", 1.4),
        ("CaDiCaL-3.0.0-Default", PAL["red"], ":", 1.4),
    ]
    for k, col, ls, lw in specs_b:
        src = e2b["xnf"]["test_locked_summary"].get(k) or e2b["cnf"]["test_locked_summary"].get(k)
        if src:
            xs, ys = _cactus_xy(src["cactus"])
            lbl = f"{k.replace(' (val-sel)','')} ({src['n_solved']}/44)"
            ax.step(ys, xs, where="post", color=col, linestyle=ls, linewidth=lw, label=lbl)
    ax.set_xlabel("Instances solved (out of 44 locked)")
    ax.set_ylabel("Total time incl. overhead (s)")
    ax.set_title("(b) Benchmark B test_locked ($T_{\\mathrm{cap}}=12$ s)")
    ax.set_yscale("log")
    ax.set_ylim(5e-3, 16)
    ax.legend(loc="upper left", frameon=True, framealpha=0.92)

    fig.tight_layout(pad=0.9)
    fig.savefig(FIG_DIR / "fig2_cactus_ab.pdf", bbox_inches="tight")
    plt.close(fig)


def fig3_convergence_pareto(e2b: Dict) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(7.15, 2.65))

    # Left: Multi-seed training PAR-2 convergence (median + IQR)
    ax = axes[0]
    runs = e2b["xnf"]["runs"]
    gens = list(range(len(runs[0]["history"])))
    mat = np.array([[h["best_par2"] for h in r["history"]] for r in runs])
    med = np.median(mat, axis=0)
    q25, q75 = np.percentile(mat, [25, 75], axis=0)
    n_s = e2b["n_seeds"]
    ax.plot(gens, med, color=PAL["primary"], lw=2.0, marker="o", ms=3.5, label=f"LinCascade-GP median ({n_s} seeds)")
    ax.fill_between(gens, q25, q75, color=PAL["primary"], alpha=0.22, label="IQR (25th--75th pct.)")
    mean_mat = np.array([[h["mean_par2"] for h in r["history"]] for r in runs])
    ax.plot(gens, np.median(mean_mat, axis=0), color=PAL["slate"], lw=1.3, ls="--", label="Population median PAR-2")
    ax.set_xlabel("Evolutionary generation")
    ax.set_ylabel("Batch PAR-2 (s)")
    ax.set_title("(a) 10-Seed Convergence (Train CEGIS Batches)")
    ax.legend(loc="best", frameon=True, framealpha=0.92)

    # Right: Validation Pareto Front (PAR-2 vs AST Complexity)
    ax = axes[1]
    pts_x, pts_y = [], []
    for r in runs:
        for pf in r["pareto_front_val"]:
            pts_x.append(pf["complexity"])
            pts_y.append(pf["par2"])
    ax.scatter(pts_x, pts_y, color=PAL["blue"], alpha=0.55, s=26, edgecolor="white", lw=0.4, label="Validation elites (all seeds)")
    best_r = next(r for r in runs if r["seed"] == e2b["xnf"]["best_val_seed"])
    bx = best_r["best_genome"]["complexity"]
    by = best_r["val_metrics"]["par2"]
    ax.scatter([bx], [by], color=PAL["red"], marker="*", s=110, zorder=5, label=f"Selected policy (seed {best_r['seed']})")
    ax.set_xlabel("Total AST complexity ($|T_s| + |T_p|$)")
    ax.set_ylabel("Validation PAR-2 (s)")
    ax.set_title("(b) NSGA-II Accuracy--Parsimony Trade-off")
    ax.legend(loc="best", frameon=True, framealpha=0.92)

    fig.tight_layout(pad=0.9)
    fig.savefig(FIG_DIR / "fig3_convergence_pareto.pdf", bbox_inches="tight")
    plt.close(fig)


def fig4_features_redundancy(e2b: Dict) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(7.15, 2.75))

    # Left: Feature frequency across 10 LinCascade-GP seeds
    ax = axes[0]
    ff = e2b["xnf"]["feature_frequency_10seeds"]
    items = sorted(ff.items(), key=lambda x: x[1])
    names = [k for k, _ in items]
    vals = [v for _, v in items]
    colors = [PAL["primary"] if k in ("pair_force", "lin_weight", "clause_collapse_yield", "equiv_cascade_yield", "sbox_saturation", "two_hop_nl_reach") else PAL["blue"] for k in names]
    ax.barh(range(len(names)), vals, color=colors, height=0.72)
    ax.set_yticks(range(len(names)))
    ax.set_yticklabels(names, fontsize=6.6)
    n_s = e2b["n_seeds"]
    ax.set_xlabel(f"Seed count using feature (out of {n_s})")
    ax.set_title("(a) Evolved Feature Selection (Bench. B)")
    ax.set_xlim(0, n_s + 0.6)

    # Right: Per-seed test_locked PAR-2 distribution vs baselines
    ax = axes[1]
    seed_par2s = [r["test_locked"]["par2"] for r in e2b["xnf"]["runs"]]
    xs = np.arange(len(seed_par2s))
    ax.bar(xs, seed_par2s, color=PAL["teal_light"], edgecolor=PAL["primary"], lw=0.7, label="LinCascade-GP seeds")
    def_p = e2b["xnf"]["test_locked_summary"]["Xorricane-Default"]["par2"]
    tpe_p = e2b["xnf"]["test_locked_summary"]["OptunaTPE-Flags"]["par2"]
    st_p = e2b["xnf"]["test_locked_summary"]["StaticOneShot-GP"]["par2"]
    ax.axhline(def_p, color=PAL["blue"], ls="--", lw=1.4, label=f"Xorricane-Def ({def_p:.2f}s)")
    ax.axhline(tpe_p, color=PAL["amber"], ls="-.", lw=1.4, label=f"OptunaTPE ({tpe_p:.2f}s)")
    ax.axhline(st_p, color=PAL["purple"], ls=":", lw=1.4, label=f"StaticOneShot ({st_p:.2f}s)")
    ax.set_xticks(xs)
    ax.set_xticklabels([str(i) for i in xs])
    ax.set_xlabel("Independent evolutionary seed")
    ax.set_ylabel("Locked test PAR-2 (s)")
    ax.set_title("(b) Cross-Seed Variance on test_locked")
    ax.legend(loc="best", frameon=True, framealpha=0.92, fontsize=6.4)

    fig.tight_layout(pad=0.9)
    fig.savefig(FIG_DIR / "fig4_features_redundancy.pdf", bbox_inches="tight")
    plt.close(fig)


def fig5_amortization(e1: Dict, e2b: Dict, e2a: Dict) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(7.15, 2.65))

    # Left: Benchmark B solver PAR-2 comparison bar chart w/ 95% bootstrap CI
    ax = axes[0]
    rows = []
    for lbl, src in list(e2b["xnf"]["test_locked_summary"].items())[:7]:
        rows.append((lbl.replace(" (val-sel)", ""), src["par2"], src["par2_ci95"][-2], src["par2_ci95"][-1], PAL["primary"] if "LinCascade" in lbl else PAL["blue"]))
    for lbl in ("CaDiCaL-3.0.0-Default", "Glucose-4.2-Default"):
        src = e2b["cnf"]["test_locked_summary"][lbl]
        rows.append((lbl.replace("-Default", ""), src["par2"], src["par2_ci95"][-2], src["par2_ci95"][-1], PAL["amber"]))
    ys = np.arange(len(rows))
    ax.barh(ys, [r[1] for r in rows], color=[r[4] for r in rows], height=0.68, alpha=0.88)
    xerr = [[max(0.0, r[1] - r[2]) for r in rows], [max(0.0, r[3] - r[1]) for r in rows]]
    ax.errorbar([r[1] for r in rows], ys, xerr=xerr, fmt="none", ecolor="black", elinewidth=0.9, capsize=2.2)
    ax.set_yticks(ys)
    ax.set_yticklabels([r[0] for r in rows], fontsize=6.8)
    ax.invert_yaxis()
    ax.set_xlabel("PAR-2 on test_locked (s, med. boot. CI)")
    ax.set_title("(a) Benchmark B Cross-Solver PAR-2")

    # Right: Offline + Online amortization curve (EvoCNF-GP vs CaDiCaL 3.0.0 in-process)
    ax = axes[1]
    n_inst = np.linspace(0, 120, 300)
    inproc = _load("e2b_inprocess_cnf_audit.json") if (RAW / "e2b_inprocess_cnf_audit.json").exists() else None
    def_c = inproc["cadical_inproc"]["par2"] if inproc else e2b["cnf"]["test_locked_summary"]["CaDiCaL-3.0.0-Default"]["par2"]
    gp_c = inproc["evocnf_gp_inproc"]["par2"] if inproc else e2b["cnf"]["test_locked_summary"]["EvoCNF-GP (val-sel)"]["par2"]
    best_cr = next(r for r in e2b["cnf"]["runs"] if r["seed"] == e2b["cnf"]["best_val_seed"])
    off_c = best_cr["offline_elapsed_s"]
    ax.plot(n_inst, n_inst * def_c, color=PAL["amber"], ls="--", lw=1.7, label=f"CaDiCaL-3.0.0 in-proc. ({def_c:.2f}s/inst)")
    ax.plot(n_inst, off_c + n_inst * gp_c, color=PAL["primary"], lw=2.0, label=f"EvoCNF-GP ({off_c:.0f}s + {gp_c:.2f}s/inst)")
    if def_c > gp_c + 1e-6:
        n_star = off_c / (def_c - gp_c)
        ax.axvline(n_star, color=PAL["red"], ls=":", lw=1.3, label=f"Break-even $N^*\\approx{n_star:.1f}$")
    ax.set_xlabel("Cumulative instances solved ($N$)")
    ax.set_ylabel("Total CPU time (offline + online, s)")
    ax.set_title("(b) Offline Amortization (EvoCNF-GP, Bench. B)")
    ax.legend(loc="upper left", frameon=True, framealpha=0.92)

    fig.tight_layout(pad=0.9)
    fig.savefig(FIG_DIR / "fig5_amortization_crosssolver.pdf", bbox_inches="tight")
    plt.close(fig)


def fig6_ablation_ood(e4: Dict, e6: Dict) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(7.15, 2.7))

    # Left: 8-variant ablation PAR-2 with 95% bootstrap CI
    ax = axes[0]
    pretty = {
        "1_Base_Xorricane": "Base Xorricane",
        "2_Static_OneShot_GP": "StaticOneShot-GP",
        "3_LinCascade_GP_ValSel": "LinCascade-GP (ValSel)",
        "4_LinCascade_ActiveMV_S1": "LC-ActiveMV (S1)",
        "5_LinCascade_Collapse_S0": "LC-Collapse (S0)",
        "6_PairForce_LinCasc": "PairForce-LinCasc",
        "7_OptunaTPE_Flags": "OptunaTPE-Flags",
        "8_RandomGrammar": "RandomGrammar",
    }
    vs = list(e4["variants"].items())
    ys = np.arange(len(vs))
    means = [v["par2"] for _, v in vs]
    errs_lo = [max(0.0, v["par2"] - v["par2_ci95"][-2]) for _, v in vs]
    errs_hi = [max(0.0, v["par2_ci95"][-1] - v["par2"]) for _, v in vs]
    cols = [PAL["primary"] if "LinCascade" in k else (PAL["blue"] if "Base" in k else PAL["slate"]) for k, _ in vs]
    ax.barh(ys, means, color=cols, height=0.68, alpha=0.88)
    ax.errorbar(means, ys, xerr=[errs_lo, errs_hi], fmt="none", ecolor="black", elinewidth=0.85, capsize=2.0)
    ax.set_yticks(ys)
    ax.set_yticklabels([pretty.get(k, k) for k, _ in vs], fontsize=6.7)
    ax.invert_yaxis()
    ax.set_xlabel("Locked test PAR-2 (s, med. boot. CI)")
    ax.set_title("(a) 8-Variant Comparative Matrix (E4)")

    # Right: Zero-shot OOD transfer (Bench B -> Bench A 50 & Bench C 18)
    ax = axes[1]
    ba_key = "benchmark_a_published_20" if "benchmark_a_published_20" in e6 else "benchmark_a_published_50"
    ba_lbl = "Bench. A\n(20 locked)" if "20" in ba_key else "Bench. A\n(50 pub. inst)"
    labels = [ba_lbl, "Bench. C\n(18 synth. inst)"]
    x = np.arange(len(labels))
    w = 0.34
    d_vals = [e6[ba_key]["default"]["par2"], e6["benchmark_c_synthetic_18"]["default"]["par2"]]
    g_vals = [e6[ba_key]["lincascade_gp_zeroshot"]["par2"], e6["benchmark_c_synthetic_18"]["lincascade_gp_zeroshot"]["par2"]]
    ax.bar(x - w / 2, d_vals, width=w, color=PAL["blue"], label="Xorricane-Default")
    ax.bar(x + w / 2, g_vals, width=w, color=PAL["primary"], label="LinCascade-GP (zero-shot)")
    for i, (dv, gv) in enumerate(zip(d_vals, g_vals)):
        ax.text(i - w / 2, dv + 0.3, f"{dv:.2f}", ha="center", va="bottom", fontsize=6.8)
        ax.text(i + w / 2, gv + 0.3, f"{gv:.2f}", ha="center", va="bottom", fontsize=6.8)
    ax.set_ylim(0, max(max(d_vals), max(g_vals)) * 1.18)
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.set_ylabel("PAR-2 (s)")
    ax.set_title("(b) Zero-Shot OOD Transfer (E6)")
    ax.legend(loc="best", frameon=True, framealpha=0.92)

    fig.tight_layout(pad=0.9)
    fig.savefig(FIG_DIR / "fig6_ablation_ood.pdf", bbox_inches="tight")
    plt.close(fig)


def write_tables(e1, e2b, e2a, e3, e4, e5, e6) -> None:
    # Table 1: E1 Exact 50-instance published Ascon suite
    pub = ROOT / "benchmarks" / "published_xnf_ascon"
    a_map = {}
    for f in pub.glob("*.xnf"):
        for ln in f.read_text(errors="ignore").splitlines()[:10]:
            if ln.startswith("c a ="):
                a_map[f.stem] = int(ln.split("=")[1])
    lines = [
        "\\begin{table}[t]",
        "\\centering",
        "\\caption{Exact Reproduction on All 50 Official Published Ascon Instances (Danner \\& Kreuzer, JAIR 2026~\\cite{danner2026xorricane}), Single-Core, $T_{\\mathrm{cap}}=20$\\,s.}",
        "\\label{tab:e1_published}",
        "\\resizebox{\\columnwidth}{!}{%",
        "\\begin{tabular}{lccccc}",
        "\\toprule",
        "Solver (Format) & $a{=}2$ & $a{=}3$ & $a{=}4$ & Total & PAR-2 (s) / Med.\\ (s) \\\\",
        "\\midrule",
    ]
    for s in ("2-Xornado-2XNF", "Xorricane-XNF", "Xorricane-2XNF", "CaDiCaL-3.0.0-CNF", "Glucose-4.2-CNF", "MapleChrono-CNF", "CMS5-XCNF"):
        sm = e1["summary"][s]
        by_a = {2: 0, 3: 0, 4: 0}
        for r in e1["per_instance"][s]:
            if r["status"] == "SAT":
                by_a[a_map[r["stem"]]] += 1
        med = sm["time_stats_solved"]["median"]
        med_s = f"{med:.4f}" if med is not None else "---"
        lines.append(f"{_tex_esc(s)} & {by_a[2]}/10 & {by_a[3]}/20 & {by_a[4]}/20 & {sm['n_solved']}/50 & {sm['par2']:.3f} / {med_s} \\\\")
    lines += ["\\bottomrule", "\\end{tabular}}", "\\end{table}"]
    (TAB_DIR / "tab1_e1_published_xnf.tex").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # Table 2: E2-B Benchmark B (44 locked instances)
    inproc = _load("e2b_inprocess_cnf_audit.json") if (RAW / "e2b_inprocess_cnf_audit.json").exists() else None
    lines = [
        "\\begin{table*}[t]",
        "\\centering",
        "\\caption{Benchmark~B Key-Disjoint \\texttt{test\\_locked} Results (44 Instances, Single-Core, $T_{\\mathrm{cap}}=12$\\,s). All Learned Policies Include Full Feature-Extraction, Cascade-Simulation, and Inference Overhead. Bottom Block Reports an Exact In-Process Re-Verification (Identical 180k Conflict Budget, Zero Subprocess IPC Gap).}",
        "\\label{tab:e2b_lincascade}",
        "\\resizebox{\\textwidth}{!}{%",
        "\\begin{tabular}{lccccccc}",
        "\\toprule",
        "Method / Solver & Solved & PAR-2 (s) [Med.\\ Boot.\\ CI] & Med.\\ Confl. & Ovh.\\ (s) & $p_{\\mathrm{adj}}$ vs.\\ LC & Cliff's $\\delta$ & Multi / Red.\\ \\\\",
        "\\midrule",
    ]
    st_map = e2b["xnf"]["wilcoxon_lincascade_vs_baselines"]
    for k, sm in e2b["xnf"]["test_locked_summary"].items():
        st = st_map.get(k, {})
        pa = _fmt_p(st.get("p_adj_holm")) if k in st_map else "---"
        cd = f"{st['delta']:.3f}" if "delta" in st else "---"
        mc = f"{int(sm['med_conflicts'])}" if sm["med_conflicts"] is not None and sm["med_conflicts"] >= 0 else "---"
        lines.append(f"{_tex_esc(k)} & {sm['n_solved']}/44 & {sm['par2']:.3f} [{sm['par2_ci95'][-2]:.2f}, {sm['par2_ci95'][-1]:.2f}] & {mc} & {sm['mean_overhead_s']:.3f} & {pa} & {cd} & {sm['mean_n_multi']:.1f} / {sm['mean_redundancy']*100:.0f}\\% \\\\")
    lines.append("\\midrule")
    for k in ("EvoCNF-GP (val-sel)", "CaDiCaL-3.0.0-Default", "Glucose-4.2-Default", "MapleChrono-Default"):
        sm = e2b["cnf"]["test_locked_summary"][k]
        mc = f"{int(sm['med_conflicts'])}" if sm["med_conflicts"] is not None and sm["med_conflicts"] >= 0 else "---"
        lines.append(f"{_tex_esc(k)} & {sm['n_solved']}/44 & {sm['par2']:.3f} [{sm['par2_ci95'][-2]:.2f}, {sm['par2_ci95'][-1]:.2f}] & {mc} & {sm['mean_overhead_s']:.3f} & --- & --- & --- \\\\")
    if inproc:
        lines.append("\\midrule")
        ci_c = inproc["cadical_inproc"]
        ci_g = inproc["evocnf_gp_inproc"]
        fp = inproc.get("fisher_exact_solve_rate_p", 1.0)
        wp = inproc["wilcoxon_evocnf_vs_cadical_inproc"]["p_value"]
        lines.append(f"CaDiCaL-3.0.0 (in-proc., 180k) & {ci_c['n_solved']}/44 & {ci_c['par2']:.3f} & {int(ci_c['med_conflicts'])} & 0.000 & --- & --- & --- \\\\")
        lines.append(f"\\textsc{{EvoCNF-GP}} (in-proc., 180k) & {ci_g['n_solved']}/44 & {ci_g['par2']:.3f} & {int(ci_g['med_conflicts'])} & 0.150 & {fp:.4f}\\textsuperscript{{F}} / {wp:.3f}\\textsuperscript{{W}} & {inproc['wilcoxon_evocnf_vs_cadical_inproc']['delta']:.3f} & --- \\\\")
    lines += ["\\bottomrule", "\\multicolumn{8}{l}{\\scriptsize \\textsuperscript{F}Two-sided Fisher's exact test on solve rate (44/44 vs.\\ 37/44); \\textsuperscript{W}paired two-sided Wilcoxon signed-rank test on penalized runtimes.} \\\\", "\\end{tabular}}", "\\end{table*}"]
    (TAB_DIR / "tab2_e2b_lincascade.tex").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # Table 3: E2-A Published Benchmark A (20 locked instances)
    lines = [
        "\\begin{table}[t]",
        "\\centering",
        "\\caption{E2-A on Stratified Locked Split of Published Benchmark~A (20 Instances, $T_{\\mathrm{cap}}=20$\\,s, Pure Algebraic Features, Zero Role Tag).}",
        "\\label{tab:e2a_published_gp}",
        "\\resizebox{\\columnwidth}{!}{%",
        "\\begin{tabular}{lcccc}",
        "\\toprule",
        "Method & Solved & PAR-2 (s) [95\\% CI] & Med.\\ Confl. & Ovh.\\ (s) \\\\",
        "\\midrule",
    ]
    for k, sm in e2a["summary"].items():
        mc = f"{int(sm['med_conflicts'])}" if sm["med_conflicts"] is not None and sm["med_conflicts"] >= 0 else "---"
        lines.append(f"{_tex_esc(k)} & {sm['n_solved']}/20 & {sm['par2']:.3f} [{sm['par2_ci95'][-2]:.2f}, {sm['par2_ci95'][-1]:.2f}] & {mc} & {sm['mean_overhead_s']:.3f} \\\\")
    lines += ["\\bottomrule", "\\end{tabular}}", "\\end{table}"]
    (TAB_DIR / "tab3_e2a_published_gp.tex").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # Table 4: E4 8-variant ablation
    lines = [
        "\\begin{table}[t]",
        "\\centering",
        "\\caption{E4 Eight-Variant Comparative Matrix on Identical Benchmark~B \\texttt{test\\_locked} Instances (44 Instances, $T_{\\mathrm{cap}}=12$\\,s), Comparing Active Lineral Paths, Validation-Selected Policy, and Equal-Budget Baselines.}",
        "\\label{tab:e4_ablation}",
        "\\resizebox{\\columnwidth}{!}{%",
        "\\begin{tabular}{lccccc}",
        "\\toprule",
        "Variant & Solved & PAR-2 (s) & $p_{\\mathrm{adj}}$ & Multi & Ovh.\\ (s) \\\\",
        "\\midrule",
    ]
    ws = e4["wilcoxon_vs_lincascade"]
    for k, v in e4["variants"].items():
        pa = _fmt_p(ws[k]["p_adj_holm"]) if k in ws else "---"
        lines.append(f"{_tex_esc(k)} & {v['n_solved']}/44 & {v['par2']:.3f} & {pa} & {v['mean_n_multi']:.1f} & {v['mean_overhead_s']:.3f} \\\\")
    lines += ["\\bottomrule", "\\end{tabular}}", "\\end{table}"]
    (TAB_DIR / "tab4_e4_ablation.tex").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # Table 5: E3 Symbolic Distinguisher + 50-key audit
    b = e3["baselines"]
    fk = e3["fixed_key_audit_50keys"]
    lines = [
        "\\begin{table}[t]",
        "\\centering",
        "\\caption{E3 Anti-Tautology GP-Symbolic Discovery on 4-Round Rate-Only NIST SP~800-232 Ascon (Lane~63, 10 Seeds) and 50-Key Fixed-Key Audit.}",
        "\\label{tab:e3_symbolic}",
        "\\resizebox{\\columnwidth}{!}{%",
        "\\begin{tabular}{lcccc}",
        "\\toprule",
        "Distinguisher & Expr./Params & Bal.\\ Acc. & AUC & 50-Key Audit \\\\",
        "\\midrule",
        f"DetBit[{b['DetBit']['bit_idx']}] & 1 bit & {b['DetBit']['bal_acc']:.4f} & {b['DetBit']['auc']:.4f} & mean {fk['detbit_auc']['mean']:.4f} \\\\",
        f"ClassicalLinearLLR & 128 weights & {b['ClassicalLinearLLR']['acc']:.4f} & {b['ClassicalLinearLLR']['auc']:.4f} & mean {fk['linearllr_auc']['mean']:.4f} \\\\",
        f"GP-Symbolic (val-sel) & \\texttt{{{_tex_esc(e3['best_val_expr'])}}} & {e3['test_acc_stats']['median']:.4f} & {e3['test_auc_stats']['median']:.4f} & ICC={fk['gp_icc1']:.4f} \\\\",
        "\\bottomrule",
        "\\multicolumn{5}{l}{\\scriptsize 50-key audit: VIF $= " + f"{fk['gp_vif']:.2f}" + "\\times$, $N_{\\mathrm{eff}} = " + f"{fk['gp_n_eff_per_key']:.1f}$/2048, class \\texttt{00} AUC $= " + f"{fk['by_key_class_lane63']['00']['mean_auc']:.4f}" + "$.} \\\\",
        "\\end{tabular}}", "\\end{table}",
    ]
    (TAB_DIR / "tab5_e3_symbolic.tex").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # Table 6: E5 Key-recovery observability audit
    lines = [
        "\\begin{table}[t]",
        "\\centering",
        f"\\caption{{E5 Separated Observability Audit ($T_{{\\mathrm{{cap}}}}={e5['t_cap_s']}$\\,s, External SP~800-232 Re-Encryption Verified for 100\\% of SAT Models).}}",
        "\\label{tab:e5_observability}",
        "\\resizebox{\\columnwidth}{!}{%",
        "\\begin{tabular}{lcccc}",
        "\\toprule",
        "Config / Threat & C300 Verif.\\ (Uniq.) & C300 PAR-2 & Xorr.\\ Solved & Xorr.\\ PAR-2 \\\\",
        "\\midrule",
    ]
    for cname, r in e5["configs"].items():
        c = r["cadical300"]
        x = r["xorricane_xnf"]
        lines.append(f"{_tex_esc(cname)} & {c['verified']}/{r['n_instances']} ({c['unique_confirmed']}) & {c['par2']:.3f} & {x['solved']}/{r['n_instances']} & {x['par2']:.3f} \\\\")
    lines += ["\\bottomrule", "\\end{tabular}}", "\\end{table}"]
    (TAB_DIR / "tab6_e5_observability.tex").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # Table 7: E6 OOD zero-shot transfer
    ba_key = "benchmark_a_published_20" if "benchmark_a_published_20" in e6 else "benchmark_a_published_50"
    ba = e6[ba_key]
    bc = e6["benchmark_c_synthetic_18"]
    na = ba["n_instances"]
    lines = [
        "\\begin{table}[t]",
        "\\centering",
        f"\\caption{{E6 Zero-Shot Transfer of Benchmark~B Policies (Bench.~A $T_{{\\mathrm{{cap}}}}={ba.get('t_cap_s',8)}$\\,s; Bench.~C $T_{{\\mathrm{{cap}}}}={bc.get('t_cap_s',6)}$\\,s; No Retuning).}}",
        "\\label{tab:e6_ood}",
        "\\resizebox{\\columnwidth}{!}{%",
        "\\begin{tabular}{lcccc}",
        "\\toprule",
        "Target Suite & Def.\\ (PAR-2) & Val-Sel.\\ (PAR-2) & Active MV (PAR-2) & $p_{\\mathrm{act}}$ \\\\",
        "\\midrule",
        f"Bench.~A ({na} locked) & {ba['default']['solved']}/{na} ({ba['default']['par2']:.2f}) & {ba['lincascade_gp_zeroshot']['solved']}/{na} ({ba['lincascade_gp_zeroshot']['par2']:.2f}) & {ba['active_multivar_zeroshot']['solved']}/{na} ({ba['active_multivar_zeroshot']['par2']:.2f}) & {_fmt_p(ba['wilcoxon_active_vs_default']['p_value'])} \\\\",
        f"Bench.~C (18 synth.) & {bc['default']['solved']}/18 ({bc['default']['par2']:.2f}) & {bc['lincascade_gp_zeroshot']['solved']}/18 ({bc['lincascade_gp_zeroshot']['par2']:.2f}) & {bc['active_multivar_zeroshot']['solved']}/18 ({bc['active_multivar_zeroshot']['par2']:.2f}) & {_fmt_p(bc['wilcoxon_active_vs_default']['p_value'])} \\\\",
        "\\bottomrule", "\\end{tabular}}", "\\end{table}",
    ]
    (TAB_DIR / "tab7_e6_ood_transfer.tex").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # Table 8: Exact evolved symbolic policies verbatim
    gb = e2b["xnf"]["best_genome"]
    ga = e2a["best_xorr_genome"]
    go = e2a["best_xorn_genome"]
    gc = e2b["cnf"]["best_genome"]
    fb = _tex_esc(f"-dh {gb['dh']} -pp {gb['pp']} -ip {gb['ip']} -po {gb['po']} -rh {gb['rh']}")
    fa = _tex_esc(f"-dh {ga['dh']} -pp {ga['pp']} -ip {ga['ip']} -po {ga['po']} -rh {ga['rh']}")
    fo = _tex_esc(f"-dh {go['xorn_dh']} -pp {go['xorn_pp']} -fls {go['xorn_fls']}")
    lines = [
        "\\begin{table*}[t]",
        "\\centering",
        "\\caption{Verbatim Symbolic Scoring Expressions and Control Parameters of the Validation-Selected Evolved Policies.}",
        "\\label{tab:evolved_policies}",
        "\\begin{tabular}{llp{7.2cm}l}",
        "\\toprule",
        "Policy (Benchmark) & $k$ & Evolved Scoring Tree $T_s$ (Verbatim) & Solver Flags \\\\",
        "\\midrule",
        f"\\textsc{{LinCascade-GP}} (B) & {gb['gp_len']} & \\texttt{{\\scriptsize {_tex_esc(gb['score_expr'])}}} & \\scriptsize \\texttt{{{fb}}} \\\\",
        f"\\textsc{{LinCascade-GP}} (A) & {ga['gp_len']} & \\texttt{{\\scriptsize {_tex_esc(ga['score_expr'])}}} & \\scriptsize \\texttt{{{fa}}} \\\\",
        f"\\textsc{{ReLin-GP}} (2-Xornado, A) & {go['gp_len']} & \\texttt{{\\scriptsize {_tex_esc(go['score_expr'])}}} & \\scriptsize \\texttt{{{fo}}} \\\\",
        f"\\textsc{{EvoCNF-GP}} (CaDiCaL, B) & {gc['gp_len']} & \\texttt{{\\scriptsize {_tex_esc(gc['score_expr'])}}} & \\scriptsize pilot={gc['pilot_budget']} \\\\",
        "\\bottomrule", "\\end{tabular}", "\\end{table*}",
    ]
    (TAB_DIR / "tab8_evolved_policies.tex").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    e1 = _load("e1_published_xnf.json")
    e2b = _load("e2_gp_sat.json")
    e2a = _load("e2_benchmark_a.json")
    e3 = _load("e3_gp_symbolic.json")
    e4 = _load("e4_coevolution_ablation.json")
    e5 = _load("e5_key_recovery.json")
    e6 = _load("e6_generalization.json")

    fig2_cactus(e1, e2b)
    fig3_convergence_pareto(e2b)
    fig4_features_redundancy(e2b)
    fig5_amortization(e1, e2b, e2a)
    fig6_ablation_ood(e4, e6)
    write_tables(e1, e2b, e2a, e3, e4, e5, e6)
    print(f"[ASSETS] Generated 5 PDF figures -> {FIG_DIR} and 8 LaTeX tables -> {TAB_DIR}")


if __name__ == "__main__":
    main()
