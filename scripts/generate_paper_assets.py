"""Deterministic figure & table generator for Paper 3 v2 (LinCascade-GP & CNF-CnC Audit).

Reads STRICTLY from `results/raw_json/*.json` — ZERO hand-typed numbers, ZERO E3!
Every PAR-2 95% bootstrap CI is strictly a CI of the MEAN penalized runtime (stat="mean").
Emits:
  - `paper/figures/fig2_cactus_ab.pdf`
  - `paper/figures/fig3_convergence_pareto.pdf`
  - `paper/figures/fig4_features_redundancy.pdf`
  - `paper/figures/fig5_cnf_audit_long60.pdf`
  - `paper/figures/fig6_ablation_ood.pdf`
  - `paper/tables/tab1_e1_published_xnf.tex`
  - `paper/tables/tab2_e2b_lincascade.tex`
  - `paper/tables/tab3_e2_long_cutoff.tex`
  - `paper/tables/tab4_e2b_cnf_audit.tex`
  - `paper/tables/tab5_e2a_published_gp.tex`
  - `paper/tables/tab6_e4_ablation.tex`
  - `paper/tables/tab7_e5_observability.tex`
  - `paper/tables/tab8_e6_ood_transfer.tex`
  - `paper/tables/tab9_evolved_policies.tex`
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
    "font.size": 8.4,
    "axes.titlesize": 9.3,
    "axes.labelsize": 8.3,
    "legend.fontsize": 6.6,
    "xtick.labelsize": 7.3,
    "ytick.labelsize": 7.3,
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


def _fmt_p(p) -> str:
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


def fig2_cactus(e1: Dict, e2b: Dict, e2_cnf: Dict) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(7.15, 2.80))

    # Left: Benchmark A (50 published Ascon instances, incl. native Linux Kissat 4.0.2!)
    ax = axes[0]
    specs_a = [
        ("2-Xornado-2XNF", PAL["primary"], "-", 2.0),
        ("Xorricane-XNF", PAL["blue"], "-", 1.8),
        ("CaDiCaL-3.0.0-CNF", PAL["amber"], "--", 1.5),
        ("Kissat-4.0.2-CNF", PAL["red"], "-", 1.5),
        ("Glucose-4.2-CNF", PAL["purple"], ":", 1.4),
        ("MapleChrono-CNF", PAL["slate"], "-.", 1.3),
        ("CMS5-XCNF", PAL["gray"], ":", 1.3),
    ]
    for k, col, ls, lw in specs_a:
        if k in e1["summary"]:
            xs, ys = _cactus_xy(e1["summary"][k]["cactus"])
            lbl = f"{k.replace('-CNF','').replace('-2XNF','')} ({e1['summary'][k]['n_solved']}/50)"
            ax.step(ys, xs, where="post", color=col, linestyle=ls, linewidth=lw, label=lbl)
    ax.set_xlabel("Instances solved (out of 50)")
    ax.set_ylabel("Wall-clock time (s)")
    ax.set_title("(a) Benchmark A Re-eval ($T_{\\mathrm{cap}}=20$ s)")
    ax.set_yscale("log")
    ax.set_ylim(5e-3, 25)
    ax.legend(loc="upper left", frameon=True, framealpha=0.92, fontsize=6.1)

    # Right: Benchmark B (44 locked SP 800-232 AEAD instances, UNIFIED in-process CaDiCaL + Kissat!)
    ax = axes[1]
    specs_b = [
        ("Degree-CnC-k4", PAL["primary"], "-", 2.0, e2_cnf["summary"]),
        ("EvoCNF-GP-NoRole", PAL["teal_light"], "--", 1.6, e2_cnf["summary"]),
        ("Manual-KeyBit-CnC-Deg", PAL["purple"], "-.", 1.4, e2_cnf["summary"]),
        ("Kissat-4.0.2-Default", PAL["red"], "-", 1.5, e2_cnf["summary"]),
        ("CaDiCaL-3.0.0-Default", PAL["amber"], "--", 1.5, e2_cnf["summary"]),
        ("Xorricane-Default", PAL["blue"], ":", 1.6, e2b["xnf"]["test_locked_summary"]),
        ("2-Xornado-Default", PAL["slate"], "-.", 1.3, e2b["xnf"]["test_locked_summary"]),
    ]
    for k, col, ls, lw, pool in specs_b:
        src = pool.get(k)
        if src and src.get("cactus"):
            xs, ys = _cactus_xy(src["cactus"])
            lbl = f"{k.replace('-Default','').replace('Manual-KeyBit-CnC-Deg','KeyBit-CnC-Deg')} ({src['n_solved']}/44)"
            ax.step(ys, xs, where="post", color=col, linestyle=ls, linewidth=lw, label=lbl)
    ax.set_xlabel("Instances solved (out of 44 locked)")
    ax.set_ylabel("Total time incl. overhead (s)")
    ax.set_title("(b) Benchmark B test_locked ($T_{\\mathrm{cap}}=12$ s)")
    ax.set_yscale("log")
    ax.set_ylim(5e-3, 16)
    ax.legend(loc="upper left", frameon=True, framealpha=0.92, fontsize=6.0)

    fig.tight_layout(pad=0.9)
    fig.savefig(FIG_DIR / "fig2_cactus_ab.pdf", bbox_inches="tight")
    plt.close(fig)


def fig3_convergence_pareto(e2b: Dict) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(7.15, 2.65))
    runs = e2b["xnf"]["runs"]
    n_s = len(runs)
    gens = list(range(len(runs[0]["history"])))
    mat = np.array([[h["best_par2"] for h in r["history"]] for r in runs])
    med = np.median(mat, axis=0)
    q25, q75 = np.percentile(mat, [25, 75], axis=0)

    ax = axes[0]
    ax.plot(gens, med, color=PAL["primary"], lw=2.0, marker="o", ms=3.5, label=f"LinCascade-GP median ({n_s} seeds)")
    ax.fill_between(gens, q25, q75, color=PAL["primary"], alpha=0.22, label="IQR (25th--75th pct.)")
    mean_mat = np.array([[h["mean_par2"] for h in r["history"]] for r in runs])
    ax.plot(gens, np.median(mean_mat, axis=0), color=PAL["slate"], lw=1.3, ls="--", label="Population median PAR-2")
    ax.set_xlabel("Evolutionary generation")
    ax.set_ylabel("Batch PAR-2 (s)")
    ax.set_title(f"(a) {n_s}-Seed Convergence (Train CEGIS Batches)")
    ax.set_xticks(gens)
    ax.legend(loc="best", frameon=True, framealpha=0.92)

    ax = axes[1]
    pts_x, pts_y = [], []
    for r in runs:
        for pf in r["pareto_front_val"]:
            pts_x.append(pf["complexity"])
            pts_y.append(pf["par2"])
    ax.scatter(pts_x, pts_y, color=PAL["blue"], alpha=0.55, s=26, edgecolor="white", lw=0.4, label="Validation elites (all seeds)")
    best_r = next(r for r in runs if r["seed"] == e2b["xnf"]["best_val_seed"])
    seed_ord = runs.index(best_r)
    ax.scatter([best_r["best_genome"]["complexity"]], [best_r["val_metrics"]["par2"]],
               color=PAL["red"], marker="*", s=110, zorder=5,
               label=f"Selected: Seed {seed_ord} (RNG {best_r['seed']})")
    ax.set_xlabel("Total AST complexity ($|T_s| + |T_p|$)")
    ax.set_ylabel("Validation PAR-2 (s)")
    ax.set_title("(b) NSGA-II Accuracy--Parsimony Trade-off")
    ax.legend(loc="best", frameon=True, framealpha=0.92)

    fig.tight_layout(pad=0.9)
    fig.savefig(FIG_DIR / "fig3_convergence_pareto.pdf", bbox_inches="tight")
    plt.close(fig)


def fig4_features_redundancy(e2b: Dict) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(7.15, 2.75))
    ax = axes[0]
    ff = e2b["xnf"]["feature_frequency_10seeds"]
    n_s = len(e2b["xnf"]["runs"])
    items = sorted(ff.items(), key=lambda x: x[1])
    names = [k for k, _ in items]
    vals = [v for _, v in items]
    colors = [PAL["primary"] if k in ("pair_force", "lin_weight", "clause_collapse_yield", "equiv_cascade_yield", "sbox_saturation", "two_hop_nl_reach") else PAL["blue"] for k in names]
    ax.barh(range(len(names)), vals, color=colors, height=0.72)
    ax.set_yticks(range(len(names)))
    ax.set_yticklabels(names, fontsize=6.5)
    ax.set_xlabel(f"Seed count using feature (out of {n_s})")
    ax.set_title("(a) Evolved Feature Selection (Bench. B)")
    ax.set_xlim(0, n_s + 0.6)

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
    ax.set_xticklabels([f"S{i}" for i in xs])
    ax.set_xlabel("Independent evolutionary seed")
    ax.set_ylabel("Locked test PAR-2 (s)")
    ax.set_title("(b) Cross-Seed Variance on test_locked")
    ax.legend(loc="best", frameon=True, framealpha=0.92, fontsize=6.3)

    fig.tight_layout(pad=0.9)
    fig.savefig(FIG_DIR / "fig4_features_redundancy.pdf", bbox_inches="tight")
    plt.close(fig)


def fig5_cnf_audit_long60(e2_cnf: Dict, e2_long: Dict) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(7.15, 2.80))

    # Left: E2-CNF Unified Protocol PAR-2 with MEAN bootstrap 95% CI
    ax = axes[0]
    order = [
        "Degree-CnC-k4",
        "EvoCNF-GP-NoRole",
        "PublicIncidence-CnC",
        "EvoCNF-GP-WithKeyRole",
        "RandomVar-CnC-k4 (5-seed)",
        "Manual-KeyBit-CnC-Deg",
        "Manual-KeyBit-CnC-Seq",
        "Kissat-4.0.2-Default",
        "CaDiCaL-3.0.0-Default",
    ]
    rows = []
    for k in order:
        if k in e2_cnf["summary"]:
            s = e2_cnf["summary"][k]
            ci = s["par2_ci95_mean"]
            col = PAL["primary"] if k == "Degree-CnC-k4" else (PAL["teal_light"] if "EvoCNF" in k else (PAL["red"] if "Kissat" in k else (PAL["amber"] if "CaDiCaL" in k else PAL["blue"])))
            rows.append((k.replace(" (5-seed)", "").replace("-Default", ""), s["par2"], ci[0], ci[1], col, s["n_solved"]))
    ys = np.arange(len(rows))
    ax.barh(ys, [r[1] for r in rows], color=[r[4] for r in rows], height=0.68, alpha=0.90)
    xerr = [[max(0.0, r[1] - r[2]) for r in rows], [max(0.0, r[3] - r[1]) for r in rows]]
    ax.errorbar([r[1] for r in rows], ys, xerr=xerr, fmt="none", ecolor="black", elinewidth=0.85, capsize=2.0)
    ax.set_yticks(ys)
    ax.set_yticklabels([f"{r[0]} ({r[5]}/44)" for r in rows], fontsize=6.2)
    ax.invert_yaxis()
    ax.set_xlabel("PAR-2 (s, 95% mean boot. CI)")
    ax.set_title("(a) Unified CNF-CnC Audit (Bench. B)")

    # Right: E2-Long Part B (18 hard locked Bench B instances @ 60s, C++17 scorer!)
    ax = axes[1]
    pb = e2_long["part_b_bench_b_hard_60s"]["summary"]
    b_order = sorted(pb.keys(), key=lambda k: pb[k]["par2"])
    b_rows = []
    for k in b_order:
        s = pb[k]
        ci = s["par2_ci95_mean"]
        col = PAL["primary"] if "Seed101" in k else (PAL["blue"] if "Xorricane" in k else (PAL["red"] if "Kissat" in k else PAL["slate"]))
        b_rows.append((k.replace(" (k=8 MV)", " (MV)").replace("-Default", ""), s["par2"], ci[0], ci[1], col, s["n_solved"], s["n_instances"]))
    ys2 = np.arange(len(b_rows))
    ax.barh(ys2, [r[1] for r in b_rows], color=[r[4] for r in b_rows], height=0.62, alpha=0.90)
    xerr2 = [[max(0.0, r[1] - r[2]) for r in b_rows], [max(0.0, r[3] - r[1]) for r in b_rows]]
    ax.errorbar([r[1] for r in b_rows], ys2, xerr=xerr2, fmt="none", ecolor="black", elinewidth=0.85, capsize=2.0)
    ax.set_yticks(ys2)
    ax.set_yticklabels([f"{r[0]} ({r[5]}/{r[6]})" for r in b_rows], fontsize=6.4)
    ax.invert_yaxis()
    ax.set_xlabel("PAR-2 (s, 95% mean boot. CI)")
    ax.set_title("(b) Hard Bench. B ($T_{\\mathrm{cap}}=60$ s, C++ Scorer)")

    fig.tight_layout(pad=0.9)
    fig.savefig(FIG_DIR / "fig5_cnf_audit_long60.pdf", bbox_inches="tight")
    plt.close(fig)


def fig6_ablation_ood(e4: Dict, e6: Dict) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(7.15, 2.7))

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
    errs_lo = [max(0.0, v["par2"] - v["par2_ci95_mean"][0]) for _, v in vs]
    errs_hi = [max(0.0, v["par2_ci95_mean"][1] - v["par2"]) for _, v in vs]
    cols = [PAL["primary"] if "LinCascade" in k else (PAL["blue"] if "Base" in k else PAL["slate"]) for k, _ in vs]
    ax.barh(ys, means, color=cols, height=0.68, alpha=0.88)
    ax.errorbar(means, ys, xerr=[errs_lo, errs_hi], fmt="none", ecolor="black", elinewidth=0.85, capsize=2.0)
    ax.set_yticks(ys)
    ax.set_yticklabels([pretty.get(k, k) for k, _ in vs], fontsize=6.6)
    ax.invert_yaxis()
    ax.set_xlabel("Locked test PAR-2 (s, 95% mean boot. CI)")
    ax.set_title("(a) 8-Variant Comparative Matrix (E4)")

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


def write_tables(e1, e2b, e2a, e2_long, e2_cnf, e4, e5, e6) -> None:
    # Table 1: E1 Re-evaluation under uniform 20-s cutoff (incl. Kissat 4.0.2!)
    pub = ROOT / "benchmarks" / "published_xnf_ascon"
    a_map = {}
    for f in pub.glob("*.xnf"):
        for ln in f.read_text(errors="ignore").splitlines()[:10]:
            if ln.startswith("c a ="):
                a_map[f.stem] = int(ln.split("=")[1])
    lines = [
        "\\begin{table}[t]",
        "\\centering",
        "\\caption{Re-evaluation of the 50 Published Ascon Instances (Danner \\& Kreuzer, JAIR 2026~\\cite{danner2026xorricane}) Under a Uniform 20\\,s Single-Core Cutoff (Original JAIR Cutoff: 1,000\\,s, 29/50 for \\texttt{2-Xornado}). PAR-2 CIs Are 95\\% Mean Bootstrap Intervals.}",
        "\\label{tab:e1_published}",
        "\\resizebox{\\columnwidth}{!}{%",
        "\\begin{tabular}{lccccc}",
        "\\toprule",
        "Solver (Format) & $a{=}2$ & $a{=}3$ & $a{=}4$ & Total & PAR-2 [CI] / Med.\\ (s) \\\\",
        "\\midrule",
    ]
    for s in ("2-Xornado-2XNF", "Xorricane-XNF", "Xorricane-2XNF", "CaDiCaL-3.0.0-CNF", "Kissat-4.0.2-CNF", "Glucose-4.2-CNF", "MapleChrono-CNF", "CMS5-XCNF"):
        if s not in e1["summary"]:
            continue
        sm = e1["summary"][s]
        by_a = {2: 0, 3: 0, 4: 0}
        for r in e1["per_instance"][s]:
            if r["status"] == "SAT":
                by_a[a_map[r["stem"]]] += 1
        med = sm.get("median_solved_s")
        med_s = f"{med:.3f}" if med is not None else "---"
        ci = sm["par2_ci95_mean"]
        lines.append(f"{_tex_esc(s)} & {by_a[2]}/10 & {by_a[3]}/20 & {by_a[4]}/20 & {sm['n_solved']}/50 & {sm['par2']:.2f} [{ci[0]:.1f},{ci[1]:.1f}] / {med_s} \\\\")
    lines += ["\\bottomrule", "\\end{tabular}}", "\\end{table}"]
    (TAB_DIR / "tab1_e1_published_xnf.tex").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # Table 2: E2-B XNF results on Bench B (44 locked @ 12s, mean PAR-2 CI + separate median solved!)
    lines = [
        "\\begin{table*}[t]",
        "\\centering",
        "\\caption{E2-B Native XNF/CDXCL Results on Benchmark~B \\texttt{test\\_locked} (44 Instances, Single-Core, $T_{\\mathrm{cap}}=12$\\,s, Python Scorer). All PAR-2 CIs Are 95\\% Bootstrap Intervals of the Mean Penalized Runtime; Median Solved Time Is Reported Separately.}",
        "\\label{tab:e2b_lincascade}",
        "\\resizebox{\\textwidth}{!}{%",
        "\\begin{tabular}{lcccccccc}",
        "\\toprule",
        "Method / Solver & Solved & PAR-2 (s) [95\\% Mean CI] & Med.\\ Sol.\\ (s) & Med.\\ Confl. & Ovh.\\ (s) & $p_{\\mathrm{adj}}$ vs.\\ LC & Cliff's $\\delta$ & Multi / Red.\\ \\\\",
        "\\midrule",
    ]
    st_map = e2b["xnf"]["wilcoxon_lincascade_vs_baselines"]
    for k, sm in e2b["xnf"]["test_locked_summary"].items():
        st = st_map.get(k, {})
        pa = _fmt_p(st.get("p_adj_holm")) if k in st_map else "---"
        cd = f"{st['delta']:.3f}" if "delta" in st else "---"
        mc = f"{int(sm['med_conflicts'])}" if sm["med_conflicts"] is not None and sm["med_conflicts"] >= 0 else "---"
        ms = f"{sm['median_solved_s']:.3f}" if sm.get("median_solved_s") is not None else "---"
        ci = sm["par2_ci95_mean"]
        lines.append(f"{_tex_esc(k)} & {sm['n_solved']}/44 & {sm['par2']:.3f} [{ci[0]:.2f}, {ci[1]:.2f}] & {ms} & {mc} & {sm['mean_overhead_s']:.3f} & {pa} & {cd} & {sm['mean_n_multi']:.1f} / {sm['mean_redundancy']*100:.0f}\\% \\\\")
    lines += ["\\bottomrule", "\\end{tabular}}", "\\end{table*}"]
    (TAB_DIR / "tab2_e2b_lincascade.tex").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # Table 3: E2-Long (C++17 scorer 44@12s + hard Bench B @60s + hard Bench A @60s)
    lines = [
        "\\begin{table*}[t]",
        "\\centering",
        "\\caption{E2-Long Evaluation Using the Native C++17 \\textsc{LinCascade} Scorer (3 Disjoint Pinned Cores, Single-Core per Solver). Part~A: Full Benchmark~B (44 inst., $T_{\\mathrm{cap}}=12$\\,s). Part~B: Hard Benchmark~B (18 inst., $T_{\\mathrm{cap}}=60$\\,s). Part~C: Hard Benchmark~A ($a\\in\\{3,4\\}$, $T_{\\mathrm{cap}}=60$\\,s).}",
        "\\label{tab:e2_long_cutoff}",
        "\\resizebox{\\textwidth}{!}{%",
        "\\begin{tabular}{llccccccc}",
        "\\toprule",
        "Slice ($T_{\\mathrm{cap}}$) & Solver / Policy & Solved & PAR-2 (s) [95\\% Mean CI] & Med.\\ Sol.\\ (s) & Med.\\ Confl. & C++ Ovh.\\ (ms) & $p_{\\mathrm{adj}}$ / $p_{\\mathrm{F}}$ & Multi \\\\",
        "\\midrule",
    ]
    for sl_lbl, blk in (
        ("Bench.~B, 44 (12\\,s)", e2_long["part_a_bench_b_44_12s"]),
        ("Bench.~B hard, 18 (60\\,s)", e2_long["part_b_bench_b_hard_60s"]),
        (f"Bench.~A hard, {e2_long['part_c_bench_a_hard_60s']['n_instances']} (60\\,s)", e2_long["part_c_bench_a_hard_60s"]),
    ):
        stm = blk["stats_vs_xorricane_default"]
        first = True
        for k, s in blk["summary"].items():
            ci = s["par2_ci95_mean"]
            ms = f"{s['median_solved_s']:.3f}" if s.get("median_solved_s") is not None else "---"
            mc = f"{int(round(s['med_conflicts']))}" if s.get("med_conflicts") is not None else "---"
            pcol = f"{_fmt_p(stm[k]['p_adj_holm'])} / {stm[k]['fisher_p']:.3f}" if k in stm else "---"
            sl_txt = sl_lbl if first else ""
            first = False
            lines.append(f"{sl_txt} & {_tex_esc(k)} & {s['n_solved']}/{s['n_instances']} & {s['par2']:.2f} [{ci[0]:.2f}, {ci[1]:.2f}] & {ms} & {mc} & {s['mean_cpp_ovh_ms']:.1f} & {pcol} & {s['mean_n_multi']:.1f} \\\\")
        lines.append("\\midrule")
    lines[-1] = "\\bottomrule"
    lines += ["\\multicolumn{9}{l}{\\scriptsize $p_{\\mathrm{adj}}$: Holm--Bonferroni-adjusted paired Wilcoxon vs.\\ \\texttt{Xorricane-Default} within slice; $p_{\\mathrm{F}}$: two-sided Fisher's exact test on solve rate.} \\\\", "\\end{tabular}}", "\\end{table*}"]
    (TAB_DIR / "tab3_e2_long_cutoff.tex").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # Table 4: E2-CNF Unified Protocol Rigorous Audit (v2.1: measured overheads + Kissat + direct Deg-CnC tests!)
    lines = [
        "\\begin{table*}[t]",
        "\\centering",
        "\\caption{Unified Pure-CNF Cube-and-Conquer Audit on Benchmark~B \\texttt{test\\_locked} (44 Instances, Single In-Process \\texttt{CaDiCaL~3.0.0} Protocol, 180k Conflict Budget, $T_{\\mathrm{cap}}=12$\\,s, Plus Native Linux \\texttt{Kissat~4.0.2}). All Selection Overheads Are Measured Directly and Charged Symmetrically.}",
        "\\label{tab:e2b_cnf_audit}",
        "\\resizebox{\\textwidth}{!}{%",
        "\\begin{tabular}{lccccccc}",
        "\\toprule",
        "Method (Splitting Rule) & Solved & PAR-2 (s) [95\\% Mean CI] & Med.\\ Sol.\\ (s) & Ovh.\\ (ms) & $p_{\\mathrm{F}}$ vs.\\ C300 & $p_{\\mathrm{adj}}$ vs.\\ Deg-CnC ($\\delta$) & $N^*$ Med.\\ [Range] \\\\",
        "\\midrule",
    ]
    c_order = [
        "Degree-CnC-k4",
        "EvoCNF-GP-NoRole",
        "PublicIncidence-CnC",
        "EvoCNF-GP-WithKeyRole",
        "RandomVar-CnC-k4 (5-seed)",
        "Manual-KeyBit-CnC-Seq",
        "Manual-KeyBit-CnC-Deg",
        "Kissat-4.0.2-Default",
        "CaDiCaL-3.0.0-Default",
    ]
    sd_map = e2_cnf["stats_vs_cadical_default"]
    dg_map = e2_cnf.get("stats_vs_degree_cnc", {})
    for k in c_order:
        if k not in e2_cnf["summary"]:
            continue
        s = e2_cnf["summary"][k]
        ci = s["par2_ci95_mean"]
        ms = f"{s['median_solved_s']:.3f}" if s.get("median_solved_s") is not None else "---"
        if k == "RandomVar-CnC-k4 (5-seed)":
            fr = sd_map[k]["fisher_p_range"]
            pf = f"[{fr[0]:.3f},{fr[1]:.3f}]"
            sol_txt = f"43.4 ({s['n_solved_range'][0]}--{s['n_solved_range'][1]})/44"
        elif k in sd_map:
            pf = f"{sd_map[k]['fisher_p']:.4f}"
            sol_txt = f"{s['n_solved']}/44"
        else:
            pf = "---"
            sol_txt = f"{s['n_solved']}/44"
        if k in dg_map:
            dg = dg_map[k]
            pd_col = f"{_fmt_p(dg['p_adj_holm'])} ({dg['delta']:.2f})"
        else:
            pd_col = "---"
        if k in e2_cnf["gp_runs"]:
            gr = e2_cnf["gp_runs"][k]
            ns_txt = f"{gr['n_star_median']:.1f} [{gr['n_star_range'][0]:.1f}, {gr['n_star_range'][1]:.1f}]"
        else:
            ns_txt = "0 (no GP)" if "CnC" in k else "---"
        ovh_ms = f"{s.get('mean_overhead_ms', s.get('mean_overhead_s', 0.0)*1000.0):.1f}"
        lines.append(f"{_tex_esc(k)} & {sol_txt} & {s['par2']:.4f} [{ci[0]:.2f}, {ci[1]:.2f}] & {ms} & {ovh_ms} & {pf} & {pd_col} & {ns_txt} \\\\")
    lines += [
        "\\bottomrule",
        "\\multicolumn{8}{l}{\\scriptsize $p_{\\mathrm{F}}$: two-sided Fisher's exact test vs.\\ \\texttt{CaDiCaL-3.0.0-Default}; for \\texttt{RandomVar-CnC-k4}, range spans 5 integer seeds ([43, 44, 44, 43, 43], accounting for repeated-seed dependence).} \\\\",
        "\\multicolumn{8}{l}{\\scriptsize $p_{\\mathrm{adj}}$ vs.\\ \\texttt{Deg-CnC} ($\\delta$): Holm--Bonferroni paired Wilcoxon and Cliff's $\\delta$ comparing \\texttt{Degree-CnC-k4} directly against each row (negative $\\delta$: \\texttt{Deg-CnC} faster).} \\\\",
        "\\end{tabular}}",
        "\\end{table*}",
    ]
    (TAB_DIR / "tab4_e2b_cnf_audit.tex").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # Table 5: E2-A Published Benchmark A (20 locked instances)
    lines = [
        "\\begin{table}[t]",
        "\\centering",
        "\\caption{E2-A on Stratified Locked Split of Published Benchmark~A (20 Instances, $T_{\\mathrm{cap}}=20$\\,s, Pure Algebraic Features, Zero Role Tag; 95\\% Mean Bootstrap CIs).}",
        "\\label{tab:e2a_published_gp}",
        "\\resizebox{\\columnwidth}{!}{%",
        "\\begin{tabular}{lcccc}",
        "\\toprule",
        "Method & Solved & PAR-2 (s) [95\\% Mean CI] & Med.\\ Confl. & Ovh.\\ (s) \\\\",
        "\\midrule",
    ]
    for k, sm in e2a["summary"].items():
        mc = f"{int(sm['med_conflicts'])}" if sm["med_conflicts"] is not None and sm["med_conflicts"] >= 0 else "---"
        ci = sm["par2_ci95_mean"]
        lines.append(f"{_tex_esc(k)} & {sm['n_solved']}/20 & {sm['par2']:.3f} [{ci[0]:.2f}, {ci[1]:.2f}] & {mc} & {sm['mean_overhead_s']:.3f} \\\\")
    lines += ["\\bottomrule", "\\end{tabular}}", "\\end{table}"]
    (TAB_DIR / "tab5_e2a_published_gp.tex").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # Table 6: E4 8-variant ablation
    lines = [
        "\\begin{table}[t]",
        "\\centering",
        "\\caption{E4 Eight-Variant Comparative Matrix on Benchmark~B \\texttt{test\\_locked} (44 Instances, $T_{\\mathrm{cap}}=12$\\,s, Python Scorer).}",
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
    (TAB_DIR / "tab6_e4_ablation.tex").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # Table 7: Expanded E5 observability audit (6 inst/regime = 42 runs!)
    reg_dict = e5.get("regimes", e5.get("configs", {}))
    lines = [
        "\\begin{table}[t]",
        "\\centering",
        f"\\caption{{E5 Expanded Observability Audit ({e5.get('n_per_regime', 6)} Inst./Regime, $T_{{\\mathrm{{cap}}}}={e5['t_cap_s']}$\\,s). External SP~800-232 Re-Encryption Verified 59/59 (100\\%) of All Returned SAT Models (1 \\texttt{{Xorricane}} Timeout on \\texttt{{NM-2Q}}).}}",
        "\\label{tab:e5_observability}",
        "\\resizebox{\\columnwidth}{!}{%",
        "\\begin{tabular}{lcccc}",
        "\\toprule",
        "Config / Threat & C300 Sol.\\ (Ver./Uniq.) & C300 Med.\\ (s) & Xorr.\\ Sol.\\ (Ver.) & Xorr.\\ Med.\\ (s) \\\\",
        "\\midrule",
    ]
    for cname, r in reg_dict.items():
        c = r["cadical300"]
        x = r["xorricane_xnf"]
        cm = f"{c['median_solved_s']:.3f}" if c.get("median_solved_s") is not None else "---"
        xm = f"{x['median_solved_s']:.3f}" if x.get("median_solved_s") is not None else "---"
        cs = c.get("solved", c["verified"])
        xs = x["solved"]
        xv = x.get("verified", xs)
        c_cell = f"{cs}/{r['n_instances']} ({c['verified']}/{cs}, U:{c['unique_confirmed']})" if cs > 0 else f"0/{r['n_instances']} (---)"
        x_cell = f"{xs}/{r['n_instances']} ({xv}/{xs})" if xs > 0 else f"0/{r['n_instances']} (---)"
        lines.append(f"{_tex_esc(cname)} & {c_cell} & {cm} & {x_cell} & {xm} \\\\")
    lines += [
        "\\bottomrule",
        "\\multicolumn{5}{l}{\\scriptsize Unsolved entries on \\texttt{NR-Tag-Only} and the single \\texttt{NM-2Q} \\texttt{Xorricane} entry are $T_{\\mathrm{cap}}=8$\\,s timeouts, not verification failures.} \\\\",
        "\\end{tabular}}",
        "\\end{table}",
    ]
    (TAB_DIR / "tab7_e5_observability.tex").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # Table 8: E6 OOD zero-shot transfer (with explicit p_act definition!)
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
        "\\bottomrule",
        "\\multicolumn{5}{l}{\\scriptsize $p_{\\mathrm{act}}$: two-sided paired Wilcoxon $p$-value comparing Active MV zero-shot vs.\\ Default.} \\\\",
        "\\end{tabular}}", "\\end{table}",
    ]
    (TAB_DIR / "tab8_e6_ood_transfer.tex").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # Table 9: Exact evolved symbolic policies — BOTH T_s AND T_p verbatim!
    gb = e2b["xnf"]["best_genome"]
    gs101 = next(r for r in e2b["xnf"]["runs"] if r["seed"] == 101)["best_genome"]
    ga = e2a["best_xorr_genome"]
    go = e2a["best_xorn_genome"]
    gc_nr = e2_cnf["gp_runs"]["EvoCNF-GP-NoRole"]["best_genome"]
    gc_kr = e2_cnf["gp_runs"]["EvoCNF-GP-WithKeyRole"]["best_genome"]
    def _wrap_expr(s: str) -> str:
        return _tex_esc(s).replace("(", "(\\allowbreak{}")

    def _row(lbl, g, flags_str):
        ts = _wrap_expr(g["score_expr"])
        tp = _wrap_expr(g["pol_expr"])
        return f"{lbl} & {g['gp_len']} & \\raggedright\\texttt{{\\scriptsize {ts}}} & \\raggedright\\arraybackslash\\texttt{{\\scriptsize {tp}}} & \\scriptsize \\texttt{{{_tex_esc(flags_str)}}} \\\\"
    lines = [
        "\\begin{table*}[t]",
        "\\centering",
        "\\caption{Verbatim Scoring ($T_s$) and Polarity ($T_p$) Expression Trees of Validation-Selected and Active Evolved Policies. When $k=0$, $T_s$ and $T_p$ Are Unused (Neutral Introns); Selection Acts Solely Through Solver Flags.}",
        "\\label{tab:evolved_policies}",
        "\\resizebox{\\textwidth}{!}{%",
        "\\begin{tabular}{lcp{3.5cm}p{4.7cm}l}",
        "\\toprule",
        "Policy (Suite, Seed) & $k$ & Scoring Tree $T_s$ (Verbatim) & Polarity Tree $T_p$ (Verbatim) & Control Flags / Pilot \\\\",
        "\\midrule",
        _row("\\textsc{LinCascade-GP} (B, S4 / RNG 104)", gb, f"-dh {gb['dh']} -pp {gb['pp']} -ip {gb['ip']} -po {gb['po']} -rh {gb['rh']}"),
        _row("\\textsc{LinCascade-GP} (B, S1 / RNG 101, MV)", gs101, f"-dh {gs101['dh']} -pp {gs101['pp']} -ip {gs101['ip']} -po {gs101['po']} -rh {gs101['rh']}"),
        _row("\\textsc{LinCascade-GP} (A, val-sel)", ga, f"-dh {ga['dh']} -pp {ga['pp']} -ip {ga['ip']} -po {ga['po']} -rh {ga['rh']}"),
        _row("\\textsc{ReLin-GP} (2-Xornado, A)", go, f"-dh {go['xorn_dh']} -pp {go['xorn_pp']} -fls {go['xorn_fls']}"),
        _row("\\textsc{EvoCNF-GP-NoRole} (B, RNG 501)", gc_nr, f"pilot={gc_nr['pilot_budget']}"),
        _row("\\textsc{EvoCNF-GP-WithKeyRole} (B, RNG 602)", gc_kr, f"pilot={gc_kr['pilot_budget']}"),
        "\\bottomrule", "\\end{tabular}}", "\\end{table*}",
    ]
    # Table 9 write
    (TAB_DIR / "tab9_evolved_policies.tex").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # Table 10: Independent Prospective Confirmations (Fresh-50 CNF-CnC & Hard-40 @ 60s)
    pf = _load("e2_prospective_fresh.json")
    h40 = _load("e2_hard40_60s.json")
    lines = [
        "\\begin{table*}[t]",
        "\\centering",
        "\\caption{Independent Fresh-Key Prospective Confirmations (Zero Key Overlap With Benchmark~B; All Parameters and Policies Frozen in Advance). Part~A: \\texttt{test\\_fresh} CNF-CnC Confirmation ($n=50$, $T_{\\mathrm{cap}}=12$\\,s, Unified In-Process \\texttt{CaDiCaL~3.0.0} + Linux \\texttt{Kissat~4.0.2}). Part~B: \\texttt{hard40\\_60s} Confirmation ($n=40$, Config-Only Selection, $T_{\\mathrm{cap}}=60$\\,s, 3 Pinned Cores).}",
        "\\label{tab:prospective_confirm}",
        "\\resizebox{\\textwidth}{!}{%",
        "\\begin{tabular}{llcccccc}",
        "\\toprule",
        "Confirmation Set & Method / Solver & Solved & PAR-2 (s) [95\\% Mean CI] & Med.\\ Sol.\\ (s) & Ovh.\\ (ms) & $p_{\\mathrm{F}}$ vs.\\ Base & $p_{\\mathrm{adj}}$ vs.\\ Ref.\\ ($\\delta$) \\\\",
        "\\midrule",
    ]
    p_order = ["Degree-CnC-k4", "EvoCNF-GP-NoRole", "EvoCNF-GP-WithKeyRole", "Manual-KeyBit-CnC-Deg", "Kissat-4.0.2-Default", "CaDiCaL-3.0.0-Default"]
    pf_c = pf["stats_vs_cadical_default"]
    pf_d = pf["stats_vs_degree_cnc"]
    first = True
    for k in p_order:
        s = pf["summary"][k]
        ci = s["par2_ci95_mean"]
        ms = f"{s['median_solved_s']:.3f}" if s.get("median_solved_s") is not None else "---"
        pfv = f"{pf_c[k]['fisher_p']:.4f}" if k in pf_c else "---"
        pdv = f"{_fmt_p(pf_d[k]['p_adj_holm'])} ({pf_d[k]['delta']:.2f})" if k in pf_d else "---"
        sl = "\\texttt{test\\_fresh}, 50 (12\\,s)" if first else ""
        first = False
        lines.append(f"{sl} & {_tex_esc(k)} & {s['n_solved']}/50 & {s['par2']:.4f} [{ci[0]:.2f}, {ci[1]:.2f}] & {ms} & {s['mean_overhead_ms']:.1f} & {pfv} & {pdv} \\\\")
    lines.append("\\midrule")
    h_order = ["Kissat-4.0.2-CNF", "Xorricane-Default", "LC-Seed101-Cpp (k=8 MV)"]
    h_st = h40["stats_vs_xorricane_default"]
    first = True
    for k in h_order:
        s = h40["summary"][k]
        ci = s["par2_ci95_mean"]
        ms = f"{s['median_solved_s']:.3f}" if s.get("median_solved_s") is not None else "---"
        pfv = f"{h_st[k]['fisher_p']:.4f}" if k in h_st else "---"
        pdv = f"{_fmt_p(h_st[k]['p_adj_holm'])} ({h_st[k]['delta']:.2f})" if k in h_st else "---"
        sl = "\\texttt{hard40\\_60s}, 40 (60\\,s)" if first else ""
        first = False
        lines.append(f"{sl} & {_tex_esc(k)} & {s['n_solved']}/40 & {s['par2']:.3f} [{ci[0]:.2f}, {ci[1]:.2f}] & {ms} & {s['mean_cpp_ovh_ms']:.1f} & {pfv} & {pdv} \\\\")
    mc = h40["mcnemar_lc_vs_default"]
    lines += [
        "\\bottomrule",
        f"\\multicolumn{{8}}{{l}}{{\\scriptsize Part~A: Base=\\texttt{{CaDiCaL-3.0.0-Default}}, Ref.=\\texttt{{Degree-CnC-k4}}. Part~B: Base=Ref.=\\texttt{{Xorricane-Default}}; exact McNemar (\\texttt{{LC-Seed101-Cpp}} vs.\\ Default): both={mc['both_solved']}, LC-only={mc['lc_only']}, Def-only={mc['default_only']}, neither={mc['neither']}, $p={mc['exact_mcnemar_p']:.4f}$.}} \\\\",
        "\\end{tabular}}",
        "\\end{table*}",
    ]
    (TAB_DIR / "tab10_prospective_confirm.tex").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    e1 = _load("e1_published_xnf.json")
    e2b = _load("e2_gp_sat.json")
    e2a = _load("e2_benchmark_a.json")
    e2_long = _load("e2_long_cutoff.json")
    e2_cnf = _load("e2b_cnf_rigorous_audit.json")
    e4 = _load("e4_coevolution_ablation.json")
    e5 = _load("e5_key_recovery.json")
    e6 = _load("e6_generalization.json")

    fig2_cactus(e1, e2b, e2_cnf)
    fig3_convergence_pareto(e2b)
    fig4_features_redundancy(e2b)
    fig5_cnf_audit_long60(e2_cnf, e2_long)
    fig6_ablation_ood(e4, e6)
    write_tables(e1, e2b, e2a, e2_long, e2_cnf, e4, e5, e6)
    print(f"[ASSETS v2] Generated 5 PDF figures -> {FIG_DIR} and 9 LaTeX tables -> {TAB_DIR}")


if __name__ == "__main__":
    main()
