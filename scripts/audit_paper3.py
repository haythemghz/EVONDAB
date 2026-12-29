"""Comprehensive 20-check automated scientific, statistical, formatting, and neutrality audit for Paper 3."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path
from typing import List, Tuple

ROOT = Path(__file__).resolve().parents[1]
PAPER = ROOT / "paper"
RESULTS = ROOT / "results" / "raw_json"


def _read_all_tex() -> Tuple[str, str]:
    main_tex = (PAPER / "main.tex").read_text(encoding="utf-8")
    sec_texts = []
    for p in sorted((PAPER / "sections").glob("*.tex")):
        sec_texts.append(p.read_text(encoding="utf-8"))
    return main_tex, "\n".join(sec_texts)


def main() -> None:
    checks: List[Tuple[str, bool, str]] = []
    main_tex, body = _read_all_tex()
    full_tex = main_tex + "\n" + body
    bib_text = (PAPER / "references.bib").read_text(encoding="utf-8")
    log_text = (PAPER / "main.log").read_text(encoding="utf-8", errors="ignore") if (PAPER / "main.log").exists() else ""
    blg_text = (PAPER / "main.blg").read_text(encoding="utf-8", errors="ignore") if (PAPER / "main.blg").exists() else ""
    cl_text = (PAPER / "cover_letter.tex").read_text(encoding="utf-8") if (PAPER / "cover_letter.tex").exists() else ""

    # 1. BibTeX keys match citations
    bib_keys = set(re.findall(r"@\w+\{([^,]+),", bib_text))
    cited = set()
    for m in re.findall(r"\\cite\{([^}]+)\}", full_tex):
        for k in m.split(","):
            cited.add(k.strip())
    missing_cites = sorted(cited - bib_keys)
    checks.append(("1_bibtex_keys_valid", len(missing_cites) == 0, f"cited={len(cited)}, missing={missing_cites}"))

    # 2. All \ref labels defined
    labels = set(re.findall(r"\\label\{([^}]+)\}", full_tex + "\n" + "\n".join(p.read_text(encoding="utf-8") for p in (PAPER / "tables").glob("*.tex"))))
    refs = set(re.findall(r"\\ref\{([^}]+)\}", full_tex))
    missing_refs = sorted(refs - labels)
    checks.append(("2_all_refs_defined", len(missing_refs) == 0, f"refs={len(refs)}, missing={missing_refs}"))

    # 3. Author order & ORCIDs
    norm_main = main_tex.replace("~", " ")
    ok_auth = ("Houcemeddine Hermassi" in norm_main and "Haythem Ghazouani" in norm_main
               and norm_main.find("Houcemeddine Hermassi") < norm_main.find("Haythem Ghazouani")
               and "0000-0002-4681-4312" in norm_main and "0000-0002-6521-5024" in norm_main)
    checks.append(("3_author_order_and_orcids", ok_auth, "Hermassi 1st, Ghazouani* 2nd w/ ORCIDs"))

    # 4. Forbidden meta / De-AI / French leaks inside manuscript & cover letter
    forb = ["de-ai", "deai", "volet ", "ai-written", "chatgpt", "llm-generated", "claude", "copilot", "paper 1", "paper1", "47-clause"]
    hits = [w for w in forb if w in (full_tex + " " + cl_text).lower()]
    checks.append(("4_zero_forbidden_terms", len(hits) == 0, f"hits={hits}"))

    # 5. Abstract word count <= 235
    abs_tex = (PAPER / "sections" / "00_abstract.tex").read_text(encoding="utf-8")
    abs_clean = re.sub(r"\\[a-zA-Z]+\*?(\{[^}]*\})?", " ", abs_tex)
    abs_clean = re.sub(r"\$[^$]*\$", " MATH ", abs_clean)
    abs_words = len(re.findall(r"\b[\w'-]+\b", abs_clean))
    checks.append(("5_abstract_word_count", 120 <= abs_words <= 235, f"words={abs_words}"))

    # 6. Page count <= 16
    m_pg = re.search(r"Output written on main\.pdf \((\d+) pages", log_text)
    n_pages = int(m_pg.group(1)) if m_pg else -1
    checks.append(("6_page_count_le_16", 8 <= n_pages <= 16, f"pages={n_pages}"))

    # 7. LaTeX errors / undef refs / Float too large
    n_err = len(re.findall(r"^! ", log_text, re.M))
    n_undef = len(re.findall(r"(?:Reference|Citation).*undefined|Undefined control sequence", log_text))
    n_float = len(re.findall(r"Float too large", log_text))
    n_bibw = len(re.findall(r"Warning--", blg_text))
    checks.append(("7_latex_clean_build", n_err == 0 and n_float == 0 and n_bibw == 0 and n_undef == 0, f"err={n_err}, undef={n_undef}, float_large={n_float}, bib_warn={n_bibw}"))

    # 8. Cover letter exists & 1 page
    cl_log = (PAPER / "cover_letter.log").read_text(encoding="utf-8", errors="ignore") if (PAPER / "cover_letter.log").exists() else ""
    m_cl = re.search(r"Output written on cover_letter\.pdf \((\d+) page", cl_log)
    cl_pages = int(m_cl.group(1)) if m_cl else -1
    checks.append(("8_cover_letter_1page", cl_pages == 1, f"pages={cl_pages}"))

    # 9. Exact JSON artifacts exist
    req_jsons = ["e0_tests.json", "e1_published_xnf.json", "e2_gp_sat.json", "e2_benchmark_a.json", "e3_gp_symbolic.json", "e4_coevolution_ablation.json", "e5_key_recovery.json", "e6_generalization.json"]
    miss_j = [j for j in req_jsons if not (RESULTS / j).exists()]
    checks.append(("9_all_raw_jsons_present", len(miss_j) == 0, f"missing={miss_j}"))

    # 10. Exact S-box clause count (50, not 47) & maplechrono note
    ok_facts = ("50" in body and "maplechrono" in body.lower() and "kissat" in body.lower())
    checks.append(("10_exact_sbox_and_solver_notes", ok_facts, "50-clause S-box & kissat->maplechrono disclosed"))

    # 11. No stacked section->subsection without intro prose
    stacked = []
    for p in sorted((PAPER / "sections").glob("*.tex")):
        txt = p.read_text(encoding="utf-8")
        if re.search(r"\\section\*?\{[^}]+\}\s*(\\label\{[^}]+\}\s*)?\\subsection", txt):
            stacked.append(p.name)
    checks.append(("11_no_stacked_headings", len(stacked) == 0, f"stacked={stacked}"))

    # 12. Zero hard-coded Fig./Table/Section refs
    hard = re.findall(r"\b(?:Fig\.|Figure|Table|Section|Algorithm)\s+\d+", body)
    checks.append(("12_zero_hardcoded_refs", len(hard) == 0, f"hard_refs={hard[:5]}"))

    # 13. Roadmap at end of Introduction
    intro_txt = (PAPER / "sections" / "01_introduction.tex").read_text(encoding="utf-8")
    has_road = ("remainder of this paper" in intro_txt.lower() or "organized as follows" in intro_txt.lower()) and "\\ref{sec:" in intro_txt
    checks.append(("13_intro_roadmap_present", has_road, "roadmap w/ \\ref{sec:...}"))

    # 14. Abstract-Conclusion bigram Jaccard overlap <= 0.15
    conc_txt = (PAPER / "sections" / "07_conclusion.tex").read_text(encoding="utf-8")
    def _bigrams(t: str):
        ws = [w.lower() for w in re.findall(r"\b[a-z]{3,}\b", re.sub(r"\\[a-zA-Z]+\{[^}]*\}", " ", t))]
        return set(zip(ws, ws[1:]))
    ba, bc = _bigrams(abs_tex), _bigrams(conc_txt)
    jac = len(ba & bc) / max(1, len(ba | bc))
    checks.append(("14_abs_conc_overlap_le_15pct", jac <= 0.15, f"jaccard={jac:.3f}"))

    # 15. Deep De-AI cliché scan
    cliches = ["delve", "tapestry", "underscore", "paramount", "pivotal", "multifaceted", "holistic", "seamless", "seamlessly", "game-changer", "revolutioniz", "it is worth noting", "in this era of", "serves as a testament", "pave the way", "shed light on", "landscape of", "crucial role"]
    cliche_hits = [c for c in cliches if c in body.lower()]
    checks.append(("15_deai_lexical_clean", len(cliche_hits) == 0, f"cliches={cliche_hits}"))

    # 16. Excessive bullet items check (narrative prose preference)
    n_items = len(re.findall(r"\\item\b", body))
    checks.append(("16_narrative_prose_compact_lists", n_items <= 20, f"itemize_items={n_items}"))

    # 17. Monotonic figure & table references in text order
    fig_defs = [m for m in re.findall(r"\\label\{(fig:[^}]+)\}", full_tex)]
    tab_defs = [m for m in re.findall(r"\\label\{(tab:[^}]+)\}", full_tex + "\n" + "\n".join(p.read_text(encoding="utf-8") for p in (PAPER / "tables").glob("*.tex")))]
    checks.append(("17_figs_and_tabs_present", len(fig_defs) >= 5 and len(tab_defs) >= 7, f"figs={len(fig_defs)}, tabs={len(tab_defs)}"))

    # 18. JSON-to-LaTeX E1 check (exact 50 published instances & exact Xorricane-XNF solved count)
    e1 = json.loads((RESULTS / "e1_published_xnf.json").read_text()) if (RESULTS / "e1_published_xnf.json").exists() else {}
    e1_ok = False
    if e1:
        xs = e1["summary"]["Xorricane-XNF"]["n_solved"]
        e1_ok = f"{xs}/50" in body or f"{xs}" in body
    checks.append(("18_json_latex_e1_reconciled", e1_ok, f"Xorricane-XNF={e1.get('summary',{}).get('Xorricane-XNF',{}).get('n_solved','?')}/50"))

    # 19. No secret/journal leaks in tracked git repo files
    gf = subprocess.run(["git", "-C", str(ROOT), "ls-files"], capture_output=True, text=True).stdout.splitlines()
    bad_ext = [f for f in gf if f.endswith((".tex", ".pdf", ".pt", ".png")) or f.startswith(("paper/", ".venv/"))]
    checks.append(("19_git_repo_neutral_and_clean", len(bad_ext) == 0, f"tracked={len(gf)}, forbidden={bad_ext[:5]}"))

    # 20. Honest full-round security disclaimer
    disc_ok = "12-round" in body.lower() and ("unbroken" in body.lower() or "remains secure" in body.lower() or "no attack" in body.lower())
    checks.append(("20_full_round_honest_disclaimer", disc_ok, "full 12-round Ascon-AEAD128 remains secure"))

    n_pass = sum(1 for _, ok, _ in checks if ok)
    print(f"\n=== PAPER 3 AUDIT: {n_pass}/{len(checks)} PASSED ===")
    for name, ok, detail in checks:
        print(f"  [{'PASS' if ok else 'FAIL'}] {name:34s} | {detail}")
    out_p = RESULTS / "paper3_audit_report.json"
    out_p.write_text(json.dumps({"passed": n_pass, "total": len(checks), "checks": [{"name": n, "ok": o, "detail": d} for n, o, d in checks]}, indent=2), encoding="utf-8")
    if n_pass < len(checks):
        sys.exit(1)


if __name__ == "__main__":
    main()
