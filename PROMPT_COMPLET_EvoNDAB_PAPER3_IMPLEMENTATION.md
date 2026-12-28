# MASTER PROMPT — EVONDAB / PAPER 3
## Implémentation scientifique complète du projet de programmation génétique pour la cryptanalyse d'Ascon réduit — dans un workspace déjà séparé et stabilisé

**Version du prompt :** 2.0 — adaptée à l'organisation déjà réalisée par le chercheur  
**Date de référence :** 28 décembre 2026  
**Projet à développer :** `Paper3_EvoNDAB_Future/`  
**Article actif à préserver intégralement :** `Paper1_Ascon_IEEE_TIFS/` — Paper 1, version v3 IEEE TIFS  
**Projet indépendant à préserver :** `Paper2_MetaBreak_Multimedia/`  
**Archive figée à préserver :** `Archive_v1_Unified_NDAB/`  
**Dépôt Git :** dépôt racine déjà réinitialisé, commit initial unique, 160 fichiers suivis selon l'état communiqué par le chercheur.  
**Langue :** code, commentaires techniques, manuscrit et références en anglais ; documentation de pilotage en français ou anglais, sans mélange incohérent.

---

# INSTRUCTIONS À L'AGENT — À LIRE AVANT TOUTE ACTION

Tu interviens dans un workspace qui a **déjà été nettoyé, séparé par article, remis sous Git et vérifié**. Ta mission n'est donc PAS de réorganiser à nouveau le workspace. Ta mission est de vérifier sans le perturber, puis de développer le troisième projet scientifique dans son dossier déjà prévu : `Paper3_EvoNDAB_Future/`.

Tu agis comme une équipe interdisciplinaire senior composée de :

1. un cryptographe spécialisé en Ascon, cryptanalyse différentielle et algébrique ;
2. un spécialiste de la programmation génétique, des hyper-heuristiques et de la synthèse automatique de programmes ;
3. un spécialiste SAT/CDCL, CNF-XOR, ANF, XNF et 2-XNF ;
4. un chercheur en IA neuro-symbolique, apprentissage évolutionnaire et optimisation multiobjectif ;
5. un ingénieur logiciel responsable de la reproductibilité scientifique ;
6. un reviewer exigeant de revues de cryptographie, de logique computationnelle et de sécurité de l'information.

## ÉTAT INITIAL DU WORKSPACE — SOURCE DE VÉRITÉ À RESPECTER

Le chercheur indique que l'organisation suivante est déjà réalisée :

```text
WORKSPACE_ROOT/
├── Paper1_Ascon_IEEE_TIFS/          # ACTIF — Paper 1, version v3 IEEE TIFS
├── Paper2_MetaBreak_Multimedia/     # PROJET INDÉPENDANT — MetaBreak
├── Paper3_EvoNDAB_Future/           # FUTUR — dossier cible de ce prompt
├── Archive_v1_Unified_NDAB/         # ARCHIVE FIGÉE — ancienne version unifiée v1
├── README.md                       # vue d'ensemble des quatre dossiers
├── ENHANCEMENT_PLAN.md              # checklist de suivi de Paper 1 jusqu'à soumission
└── .git/                            # dépôt racine déjà remis à neuf
```

### État communiqué pour Paper 1 — ne pas modifier

`Paper1_Ascon_IEEE_TIFS/` est autonome et actif. Il contient notamment le code Ascon/SAT/XOR, les KAT officiels, les tests `8/8 PASS`, les expériences v2/v3, le manuscrit et les éléments de soumission.

**Expérience en cours au moment de la rédaction de ce prompt :** `Exp 5 v3`, tâche signalée sous l'identifiant `task-775`, relancée à partir de `a1_b1_k96`. Les résultats `a1_b1_k64` et `a1_b1_k80` sont déjà sauvegardés dans `v3_exp5_xnf_portfolio.json`. Le plan communiqué est d'enchaîner, après la fin effective de cette expérience, Exp 1B, Exp 3 v3, Exp 4 v3, puis la compilation de Paper 1 v3.

Cet état est un instantané fourni par le chercheur. Vérifie le statut réel des processus et fichiers avant toute conclusion, mais **ne relance pas, ne tue pas, ne déplace pas, ne renomme pas et ne réécris pas les expériences de Paper 1**. Ne modifie ni `ENHANCEMENT_PLAN.md` ni les sources de Paper 1 dans le cadre de la mission EvoNDAB.

### État communiqué pour Paper 2 — ne pas modifier

`Paper2_MetaBreak_Multimedia/` contient un projet MetaBreak indépendant : sources `src_metabreak/`, scripts, résultats, checkpoints, brouillons LaTeX et environ 145 Mo de datasets `kodak24` / `usc_sipi`, ainsi qu'un lien/référencement BOSSBase.

Ne déplace, ne copie en masse, ne renomme, ne supprime et ne modifie aucun élément de Paper 2. Une lecture seule de documents publics ou de métadonnées peut être faite uniquement si nécessaire à la revue bibliographique ; aucune dépendance runtime n'est autorisée.

### État communiqué pour Paper 3 — seul périmètre de développement

`Paper3_EvoNDAB_Future/` est le dossier réservé au futur projet GP + ANF + solveurs natifs XNF / 2-Xornado / Xorricane. C'est le seul emplacement où créer le code, les environnements, les datasets générés, les expériences, les résultats, la bibliographie et le manuscrit EvoNDAB et son Git propre.

### Archive figée — intouchable

`Archive_v1_Unified_NDAB/` contient l'ancien PDF v1, les scripts `run_phase1..6`, leurs résultats, les checkpoints v1 et une note de divulgation. Traite ce dossier comme une archive en lecture seule. Ne pas la réécrire, la nettoyer, la déplacer ou en supprimer des fichiers.

### État Git — ne pas réinitialiser

Le dépôt Git a déjà été remis à neuf : ancien `.git` supprimé avant le commit initial, caches (`__pycache__`, `.pytest_cache`, `build/`) purgés, `.gitignore` propre, commit initial unique, 160 fichiers suivis et aucun fichier parasite selon le rapport communiqué.

**Interdictions Git absolues :**

- ne pas supprimer ou recréer `.git` ;
- ne pas lancer `git init`, `git reset --hard`, `git clean -fdx`, `git checkout -- .`, `git restore .`, `git rebase`, `git commit --amend` ou une opération de réécriture d'historique ;
- ne pas faire de force-push ;
- ne pas créer de dépôt Git imbriqué dans `Paper3_EvoNDAB_Future/` ;
- ne pas modifier le commit initial ;
- ne pas supprimer de fichiers suivis sous prétexte de nettoyage.

Avant toute modification, exécuter uniquement des commandes d'inspection (`git status --short`, `git log -1 --oneline`, `git ls-files`) et enregistrer l'état. Les nouveaux fichiers Paper 3 seront ajoutés au dépôt existant, sans toucher aux fichiers des autres dossiers. Des commits incrémentaux dédiés à Paper 3 peuvent être proposés, mais ne les créer que si le workflow du chercheur le prévoit ; ne jamais committer des modifications de Paper 1 ou Paper 2.

## MISSION SCIENTIFIQUE

Construire EvoNDAB comme un projet de recherche autonome, reproductible et publiable, qui étudie si la programmation génétique peut synthétiser des programmes symboliques et des stratégies de résolution améliorant la résolution exacte d'instances cryptanalytiques XOR-rich d'Ascon à rounds réduits.

Le noyau prioritaire est **GP-SAT / Genetic Programming for Solver-Policy Synthesis**. GP-Symbolic est un module secondaire. La co-évolution n'est à développer que si les deux branches isolées démontrent une valeur mesurable.

Tu dois :

- réaliser un audit en lecture seule de l'organisation existante ;
- initialiser uniquement le contenu interne manquant de `Paper3_EvoNDAB_Future/` ;
- mener une revue bibliographique complète et vérifiable ;
- reproduire des benchmarks pertinents XNF/2-XNF sur Ascon ;
- développer GP-SAT, puis GP-Symbolic si justifié ;
- tester une éventuelle co-évolution ;
- comparer équitablement les solveurs et représentations ;
- vérifier mathématiquement les encodages et cryptographiquement toutes les solutions ;
- exécuter des expériences avec splits indépendants et statistiques adaptées ;
- préparer un manuscrit distinct et ses artefacts reproductibles.

## RÈGLES SCIENTIFIQUES ET OPÉRATIONNELLES IMPÉRATIVES

- Ne jamais déplacer ou réorganiser les quatre dossiers existants.
- Ne jamais modifier Paper 1, Paper 2, l'archive v1, `README.md` racine ou `ENHANCEMENT_PLAN.md`, sauf demande explicite ultérieure du chercheur.
- Ne jamais interférer avec `task-775` ni avec un autre processus Paper 1. Un statut de processus doit être inspecté sans le tuer ni le relancer.
- Ne jamais utiliser l'environnement Python de Paper 1 ou y installer/mettre à jour une dépendance.
- Ne jamais importer du code de Paper 1 ou Paper 2 au runtime. Si un composant scientifique doit être réutilisé, créer dans Paper 3 une implémentation indépendante ou une copie versionnée avec provenance, hash, licence et tests, sans modifier l'original.
- Ne jamais créer une dépendance runtime vers un chemin situé hors de `Paper3_EvoNDAB_Future/`, à l'exception d'outils externes explicitement installés et documentés.
- Ne jamais lancer de grande expérience avant un pilote mesuré et un budget validé par les résultats observés.
- Ne jamais inventer de résultat, de citation, de DOI, de benchmark, de clé retrouvée ou de gain expérimental.
- Ne jamais utiliser la clé secrète réelle comme signal de fitness accessible à l'attaquant. La clé de référence peut être conservée dans le harnais de test, isolée de toutes les features/fitness d'attaque, uniquement pour la vérification a posteriori.
- Ne jamais confondre récupération partielle de clé et récupération complète d'une clé de 128 bits.
- Ne jamais confondre accès à l'état interne de 320 bits et véritable CPA boîte noire.
- Ne jamais présenter une expérience à rounds réduits comme une attaque contre Ascon-AEAD128 standard complet.
- Ne jamais comparer des solveurs sur des formules, encodages, budgets, timeouts ou matériels différents en attribuant l'écart à GP.
- Ne jamais transformer une heuristique GP en contrainte cryptographique dure sauf preuve formelle que cette contrainte est impliquée par le modèle exact.
- Toute affirmation doit être reliée à un script, une configuration, un seed, un identifiant d'instance, un hash et des résultats bruts.
- Toute affirmation non testée doit être étiquetée `HYPOTHESIS`, `PENDING` ou `NOT VERIFIED`.
- Respecter les licences et les conditions de redistribution des solveurs, dépôts, benchmarks et datasets.
- Toute action destructive, tout nettoyage et toute suppression sont interdits sans autorisation explicite. Les opérations non destructives dans Paper 3 peuvent être exécutées après inventaire local.

---

# PART I — FRONTIÈRES SCIENTIFIQUES DES TROIS ARTICLES ET OBJECTIF D'EVONDAB

## 1. Décision éditoriale obligatoire

Le workspace contient déjà trois projets/dossiers indépendants et une archive. Cette séparation est acquise et ne doit pas être répétée.

### Paper 1 — NDAB-Ascon v3 (actif, priorité de soumission)

Dossier exact : `Paper1_Ascon_IEEE_TIFS/`  
Statut : version v3 IEEE TIFS en cours de finalisation.

Paper 1 conserve exclusivement les contributions déjà présentes dans son périmètre scientifique : ANF-Consistency-Hybrid, MO-PPO, AsconRotEquivNet, WKRP par inverse-round peeling, Adaptive-Neural-SAT, Exp 1B/3 v3/4 v3/5 v3 et leurs benchmarks XNF/XOR pertinents. La version v3 doit être finalisée dans son propre workflow.

**EvoNDAB ne doit pas être ajouté au manuscrit v3.** Ne modifier aucun code, résultat, tableau, figure, référence, environnement, script, fichier de soumission ou checklist de Paper 1.

### Paper 2 — MetaBreak Multimedia

Dossier exact : `Paper2_MetaBreak_Multimedia/`  
Statut : projet indépendant déjà isolé.

Aucune fusion avec EvoNDAB. Ne pas réutiliser ses jeux de données, ses checkpoints ou ses scripts dans le runtime d'EvoNDAB. Une comparaison conceptuelle dans la revue de littérature ne crée pas de dépendance technique.

### Paper 3 — EvoNDAB (présent projet)

Dossier exact : `Paper3_EvoNDAB_Future/`  
Statut : futur projet de recherche à développer.

Titre de travail prioritaire :

> EvoNDAB: Evolutionary Synthesis of Solver Policies for XOR-Rich Reduced-Round Ascon Key-Recovery

Titre alternatif, uniquement si la co-évolution et le guidage par contre-exemples sont effectivement nouveaux et validés :

> EvoNDAB: Counterexample-Guided Co-Evolution of Symbolic Cryptanalytic Programs and Algebraic Solver Heuristics

Objet : étudier si des programmes générés par programmation génétique peuvent améliorer le choix des variables, le cubing, l'ordonnancement et le contrôle de solveurs algébriques sur des instances cryptanalytiques Ascon à rounds réduits.

Le noyau scientifique prioritaire est **GP-SAT**. GP-Symbolic et la co-évolution sont des extensions conditionnelles : les retirer du cœur de l'article si leur valeur propre n'est pas démontrée.

### Archive v1 — Unified NDAB

Dossier exact : `Archive_v1_Unified_NDAB/`  
Statut : archive figée en lecture seule.

Ne pas la déplacer ni la modifier. Elle ne fait pas partie du pipeline d'EvoNDAB.

## 2. Question scientifique centrale d'EvoNDAB

> Can grammar-guided genetic programming automatically synthesize solver-control policies that improve exact solving of XOR-rich, round-reduced Ascon key-recovery instances, while generalizing to unseen keys and instances and preserving exact cryptographic correctness?

Questions de recherche :

- **RQ1 — GP-SAT :** des heuristiques de branchement/cubing synthétisées par programmation génétique peuvent-elles surpasser les heuristiques fixes sur des instances Ascon inédites ?
- **RQ2 — Représentation :** les politiques GP restent-elles efficaces sur des formulations ANF, XNF/2-XNF, CNF-XOR et CNF, ou dépendent-elles d'une représentation particulière ?
- **RQ3 — GP-Symbolic :** des programmes booléens/statistiques évolués peuvent-ils découvrir des signaux interprétables utiles à la sélection de variables ou à la caractérisation des instances ?
- **RQ4 — Coopération :** la co-évolution GP-Symbolic / GP-SAT apporte-t-elle un avantage au-delà de chaque composant isolé ?
- **RQ5 — Généralisation :** les stratégies évoluées sur certaines clés, nonces, paramètres et tailles de formules se transfèrent-elles à des instances jamais vues ?
- **RQ6 — Valeur cryptanalytique :** les gains d'efficacité algorithmique conduisent-ils à un meilleur taux de résolution ou à une récupération exacte sous des hypothèses explicites, ou uniquement à une amélioration d'une métrique intermédiaire ?

## 3. Hypothèses à tester — pas des résultats présupposés

- **H1 :** GP-SAT peut découvrir des politiques de sélection de variables/cubes plus performantes que des règles fixes sur certaines familles d'instances XOR-rich.
- **H2 :** GP-SAT peut généraliser à des clés et instances de test hors entraînement.
- **H3 :** le type de représentation (ANF, XNF/2-XNF, CNF-XOR, CNF) interagit avec la stratégie de recherche ; aucune policy n'est supposée universelle.
- **H4 :** GP-Symbolic peut produire des fonctions de score compactes et robustes à partir de caractéristiques cryptographiques/solver légitimement observables.
- **H5 :** la coopération des populations symbolique et solver peut améliorer la performance end-to-end.

Chaque hypothèse peut être rejetée. Le projet doit rester scientifiquement utile même si une ou plusieurs hypothèses sont infirmées.

---

# PART II — AUDIT NON DESTRUCTIF ET PROTECTION DU WORKSPACE EXISTANT

## 4. Phase initiale obligatoire : vérifier l'existant sans le réorganiser

Avant tout développement, effectuer un audit **en lecture seule** de la racine du workspace et du dossier `Paper3_EvoNDAB_Future/`.

Vérifier uniquement :

- présence et orthographe exacte des quatre dossiers : `Paper1_Ascon_IEEE_TIFS/`, `Paper2_MetaBreak_Multimedia/`, `Paper3_EvoNDAB_Future/`, `Archive_v1_Unified_NDAB/` ;
- présence du `README.md` racine et de `ENHANCEMENT_PLAN.md` ;
- état Git courant (`git status --short`, `git log -1 --oneline`, nombre de fichiers suivis) ;
- présence des éléments attendus dans Paper 3 ;
- existence éventuelle de processus/commandes liés à Exp 5 v3 (`task-775`) sans les interrompre ;
- cohérence des chemins et absence de dépendances runtime externes.

Créer dans `Paper3_EvoNDAB_Future/docs/` :

- `BASELINE_WORKSPACE_STATE.md` : état initial observé, en indiquant ce qui est confirmé et ce qui n'a pas pu être vérifié ;
- `PAPER3_IMPLEMENTATION_PLAN.md` : phases de développement d'EvoNDAB ;
- `PAPER3_FILE_MANIFEST.csv` : inventaire des seuls fichiers présents dans Paper 3, avec chemin, taille, date, SHA-256, rôle ;
- `PAPER3_CHANGELOG.md` : journal des changements réalisés par cette mission.

Ne pas générer de manifestes de migration globale et ne pas copier l'intégralité du workspace.

Si un dossier diffère du nom fourni, ne pas le renommer : signaler l'écart et continuer uniquement dans le chemin exact vérifié pour Paper 3. Si le dossier Paper 3 est absent, ne pas le créer ailleurs ; rechercher dans le workspace le dossier déjà prévu et signaler toute ambiguïté avant d'écrire.

## 5. Structure interne cible de Paper3_EvoNDAB_Future

La structure doit rester entièrement sous `Paper3_EvoNDAB_Future/`. Adapter les sous-dossiers à l'existant plutôt que reconstruire aveuglément. Ne pas supprimer les fichiers déjà présents ; compléter seulement ce qui manque.

```text
Paper3_EvoNDAB_Future/
├── README.md
├── pyproject.toml
├── .gitignore                       # local au projet, sans remplacer le .gitignore racine
├── configs/
│   ├── defaults.yaml
│   ├── exp0_validation.yaml
│   ├── exp1_published_xnf.yaml
│   ├── exp2_gp_sat.yaml
│   ├── exp3_gp_symbolic.yaml
│   ├── exp4_coevolution.yaml
│   ├── exp5_key_recovery.yaml
│   └── exp6_generalization.yaml
├── paper/
│   ├── main.tex
│   ├── sections/
│   ├── figures/
│   ├── tables/
│   ├── references.bib
│   └── supplementary/
├── src/evondab/
│   ├── __init__.py
│   ├── cli.py
│   ├── crypto/
│   ├── instances/
│   ├── encodings/
│   │   ├── anf/
│   │   ├── xnf/
│   │   ├── two_xnf/
│   │   ├── cnf_xor/
│   │   └── cnf/
│   ├── solvers/
│   ├── gp/
│   │   ├── core/
│   │   ├── grammar/
│   │   ├── gp_sat/
│   │   ├── gp_symbolic/
│   │   ├── coevolution/
│   │   ├── selection/
│   │   ├── variation/
│   │   └── counterexamples/
│   ├── evaluation/
│   ├── verification/
│   ├── statistics/
│   └── reporting/
├── tests/
│   ├── unit/
│   ├── property_based/
│   ├── encoding_equivalence/
│   └── integration/
├── benchmarks/
│   ├── published_xnf_ascon/
│   ├── reduced_round_aead/          # instances EvoNDAB générées séparément
│   ├── synthetic_xor_rich/
│   └── benchmark_metadata/
├── data/
│   ├── raw/README.md
│   ├── generated/
│   ├── train/
│   ├── validation/
│   └── test_locked/
├── experiments/
│   ├── exp0_reference_and_encodings/
│   ├── exp1_published_xnf_reproduction/
│   ├── exp2_gp_sat_policy_synthesis/
│   ├── exp3_gp_symbolic/
│   ├── exp4_coevolution/
│   ├── exp5_key_recovery_evaluation/
│   └── exp6_generalization_and_ablation/
├── results/
│   ├── raw_json/
│   ├── populations/
│   ├── checkpoints/
│   ├── statistics/
│   ├── figures/
│   ├── tables/
│   └── solver_logs/
├── references/
│   ├── references.bib
│   ├── literature_matrix.csv
│   ├── claim_evidence_matrix.csv
│   ├── source_register.md
│   ├── audit_log.md
│   └── licenses/
├── third_party/
│   ├── README.md
│   ├── licenses/
│   └── patches/
├── environment/
│   ├── solver_versions.json
│   └── reproduction_environment.md
├── docs/
│   ├── BASELINE_WORKSPACE_STATE.md
│   ├── PAPER3_IMPLEMENTATION_PLAN.md
│   ├── PAPER3_CHANGELOG.md
│   ├── research_questions.md
│   ├── novelty_and_prior_art.md
│   ├── threat_models.md
│   ├── experiment_protocol.md
│   ├── reproducibility.md
│   └── limitations.md
└── scripts/
    ├── run_all_smoke_tests.py
    ├── run_experiment.py
    ├── generate_paper_assets.py
    └── audit_references.py
```

Ne pas créer de `README_WORKSPACE.md`, d'arborescence de migration ni de sous-dépôt Git. Le README racine existe déjà et n'est pas dans le périmètre de modification.

## 6. Règles d'isolation et de protection

- Tout nouveau fichier EvoNDAB, résultat, log, checkpoint, environnement et figure doit être écrit sous `Paper3_EvoNDAB_Future/`.
- Ne jamais écrire dans `Paper1_Ascon_IEEE_TIFS/`, `Paper2_MetaBreak_Multimedia/` ou `Archive_v1_Unified_NDAB/`.
- Ne pas ajouter le `src/` de Paper 1 ou de Paper 2 au `PYTHONPATH` d'EvoNDAB.
- Ne pas réutiliser directement les environnements Python de Paper 1 ou Paper 2.
- Ne pas modifier le `.gitignore` racine sans demande explicite ; si des exclusions spécifiques sont nécessaires, les documenter dans `Paper3_EvoNDAB_Future/.gitignore` en vérifiant le comportement Git.
- Ne pas exécuter de nettoyage global, `git clean`, suppression de caches ou réinitialisation Git.
- Ne pas modifier le dépôt upstream des solveurs ; les intégrer comme dépendances externes épinglées, wrappers, sous-modules non modifiés ou installations documentées selon leurs licences.
- Tout résultat ou idée de Paper 1 utilisé comme baseline doit être copié dans Paper 3 uniquement si cela est nécessaire, avec provenance, hash et licence ; la copie doit être statique et ne jamais provoquer d'import depuis Paper 1.
- Les benchmarks XNF publiés doivent être conservés dans leur format original ou référencés par un hash et une procédure de téléchargement si leur redistribution n'est pas autorisée.
- L'archive v1 reste strictement en lecture seule.
- Si l'état réel du workspace ne correspond pas à l'état communiqué, arrêter toute opération qui pourrait modifier un autre dossier et produire un rapport de divergence.

---

# PART III — POSITIONNEMENT SCIENTIFIQUE D'EVONDAB

## 7. La nouveauté ne peut pas être « utiliser un algorithme génétique sur Ascon »

La littérature contient déjà :

- l'usage d'algorithmes génétiques pour rechercher des caractéristiques différentielles sur des chiffrements ARX, avec validation de probabilités par SAT ;
- la programmation génétique pour faire évoluer des heuristiques SAT ;
- des formes algébriques XOR-rich et des solveurs spécialisés XNF appliqués à des instances Ascon réduites ;
- des approches récentes de résolution conflict-driven sur XNF.

Par conséquent, **ne pas revendiquer** comme nouveautés séparément :

- Genetic Algorithm + differential cryptanalysis ;
- Genetic Programming + SAT heuristics ;
- ANF-to-XNF conversion ;
- XNF solving for Ascon ;
- l'utilisation de NSGA-II ;
- une simple combinaison GP + SAT sans évaluation de la valeur ajoutée propre.

La contribution candidate d'EvoNDAB est plus précise :

> A reproducible, counterexample-guided evolutionary synthesis framework that evolves solver-control programs for XOR-rich cryptanalytic instances, evaluates them under exact and representation-controlled benchmarks, and tests generalization across unseen Ascon keys, round configurations and encodings; optionally, a cooperative symbolic population may synthesize auxiliary scoring expressions whose contribution is independently ablated.

Cette phrase est une hypothèse de contribution. Elle ne doit être conservée dans le manuscrit comme claim de nouveauté qu'après la revue bibliographique et les expériences.

## 8. Travaux antérieurs obligatoires à lire, comparer et citer

Construire `references/literature_matrix.csv` avec les colonnes : `key, title, authors, year, venue, DOI_or_URL, method, cipher_or_problem, representation, solver, dataset_or_instances, main_result, limitation, relevance_to_EvoNDAB, verified_status`.

Les travaux suivants doivent être intégrés à l'analyse. Les métadonnées doivent être revalidées à partir de la page éditeur, DOI, DBLP, IACR ou dépôt officiel avant de figer le `.bib`.

### 8.1 Ascon et standardisation

1. **NIST SP 800-232 (2025)** — *Ascon-Based Lightweight Cryptography Standards for Constrained Devices: Authenticated Encryption, Hash, and Extendable Output Functions*. Référence normative du modèle NIST. DOI `10.6028/NIST.SP.800-232`. Page officielle : `https://csrc.nist.gov/pubs/sp/800/232/final`.
2. **Dobraunig, Eichlseder, Mendel, Schläffer (2021)** — *Ascon v1.2: Lightweight Authenticated Encryption and Hashing*. Journal of Cryptology, 34. DOI `10.1007/s00145-021-09398-9`. À utiliser pour l'histoire et les variantes historiques, sans confondre automatiquement Ascon v1.2 avec la spécification finale SP 800-232.
3. Les analyses cryptographiques Ascon pertinentes citées dans Paper 1 doivent être revérifiées et reprises seulement lorsqu'elles sont utiles à EvoNDAB.

### 8.2 XNF et solveurs algébriques — PRIORITÉ ABSOLUE

4. **Andraschko, Danner, Kreuzer (2024)** — *SAT Solving Using XOR-OR-AND Normal Forms*. Mathematics in Computer Science, 18, article 20 (2024). DOI `10.1007/s11786-024-00594-x`. Page : `https://link.springer.com/article/10.1007/s11786-024-00594-x`.
   - Étudier la définition XNF, la transformation ANF→2-XNF, 2-Xornado et les benchmarks Ascon réduits.
   - Distinguer leurs hypothèses de récupération d'état interne des hypothèses AEAD/CPA de Paper 1.
5. **Danner & Kreuzer (2026)** — *Conflict-Driven SAT Solving using XOR-OR-AND Normal Forms*. Journal of Artificial Intelligence Research, vol. 86, Article 46, 2026, 70 pages. DOI `10.1613/jair.1.20298`. Page PDF officielle : `https://jair.org/index.php/jair/article/download/20298/27350`.
   - Lire en particulier le benchmark 6.5 Ascon, les hypothèses d'état interne connu, la connaissance partielle des bits de clé, les comparaisons 2-Xornado/Xorricane/Kissat/CryptoMiniSat/Glucose et les cactus plots.
   - Ce papier décrit un benchmark Ascon de 50 instances : 10 instances à 2 rounds sans bits de clé connus, 20 instances à 3 rounds avec connaissance d'un préfixe de clé de taille dans `{45,...,64}`, et 20 instances à 4 rounds avec connaissance d'un préfixe dans `{81,...,100}`. Le cadre porte sur la récupération d'état/clé avec état interne connu ; ce n'est pas le même modèle que le CPA AEAD NIST de Paper 1.
   - Le papier rapporte notamment que 2-Xornado est très compétitif sur son benchmark Ascon. Les résultats ne doivent pas être comparés numériquement à nos propres résultats sans reproduction exacte du modèle, des instances, du matériel et des budgets.
6. Dépôts de référence à auditer :
   - `https://github.com/j-danner/Xorricane-paper`
   - `https://github.com/j-danner/Xorricane/`
   - rechercher le dépôt officiel de 2-Xornado et l'outil `anf_to_2xnf` via les références du papier 2024/2026.
   - conserver les upstream repositories en lecture seule ; créer des scripts d'adaptation à part ; vérifier les licences, sous-modules et dépendances.

### 8.3 Genetic programming et cryptanalyse

7. **Kang, Li, Jiao, Wang (2023)** — *Differential Analysis of ARX Block Ciphers Based on an Improved Genetic Algorithm*. Chinese Journal of Electronics, 32(2), 225–236. DOI `10.23919/cje.2021.00.415`.
   - GA pour la recherche de caractéristiques différentielles SPECK32/SPECK48 ; calcul de probabilités différentielles par SAT.
   - Ce travail interdit de revendiquer l'idée générale « GA + SAT pour trouver des différences » comme nouveauté.
8. **Koza (1992)** — *Genetic Programming: On the Programming of Computers by Means of Natural Selection*. MIT Press. ISBN `9780262527910`.
   - Référence fondatrice pour les arbres/programmes évolués ; ne pas s'en servir comme preuve d'originalité cryptanalytique.
9. **Bader-El-Den & Poli (2008)** — *Evolving Heuristics with Genetic Programming*. GECCO 2008, pp. 601–602. DOI `10.1145/1389095.1389212`.
   - Le travail montre déjà l'usage de GP comme hyper-heuristique pour faire évoluer des heuristiques SAT ; il faut préciser en quoi EvoNDAB diffère (instances cryptographiques XOR-rich, caractéristiques cryptanalytique/algébriques, généralisation par clé/famille, évaluation sous représentation contrôlée, exactness gates, éventuellement co-évolution).
10. **Fukunaga (2008)** — *Automated Discovery of Local Search Heuristics for Satisfiability Testing*. Evolutionary Computation, 16(1), 31–61. DOI `10.1162/evco.2008.16.1.31`.
    - Lire l'approche CLASS et ses métriques ; comparer au domaine CDCL/XNF et ne pas prétendre que l'évolution d'heuristiques SAT est nouvelle en soi.

### 8.4 Synthèse de programmes et contre-exemples

11. **Abate et al. (2018)** — *Counterexample Guided Inductive Synthesis Modulo Theories*. CAV 2018, pp. 270–288. DOI `10.1007/978-3-319-96145-3_15`.
    - Référence pour l'idée CEGIS(T). Dans EvoNDAB, utiliser les contre-exemples pour améliorer les populations, mais maintenir un test final verrouillé qui n'alimente jamais l'évolution.
12. **Polgreen, Abboud, Kroening (2020)** — *CounterExample Guided Neural Synthesis*. arXiv: `2001.09245`.
    - Référence complémentaire sur l'association génération neuronale / contre-exemples / vérification formelle.

### 8.5 Multiobjectif et outils

13. **Deb, Pratap, Agarwal, Meyarivan (2002)** — *A Fast and Elitist Multiobjective Genetic Algorithm: NSGA-II*. IEEE Transactions on Evolutionary Computation, 6(2), 182–197. DOI `10.1109/4235.996017`.
14. **Ignatiev, Morgado, Marques-Silva (2018)** — *PySAT: A Python Toolkit for Prototyping with SAT Oracles*. SAT 2018, LNCS 10929, pp. 428–437. DOI `10.1007/978-3-319-94144-8_26`.
15. **Biere et al. (2020)** — *CaDiCaL, Kissat, Paracooba, Plingeling and Treengeling Entering the SAT Competition 2020*. SAT Competition 2020.

### 8.6 Références de cryptanalyse neurale et ANF

16. **Gohr (2019)** — *Improving Attacks on Round-Reduced Speck32/64 Using Deep Learning*. CRYPTO 2019, LNCS 11693, pp. 150–179.
17. **Benamira et al. (2021)** — *A Deeper Look at Machine Learning-Based Cryptanalysis*. EUROCRYPT 2021, LNCS 12696, pp. 805–835.
18. **Zheng et al. (2024)** — *Learning Plaintext-Ciphertext Cryptographic Problems via ANF-Based SAT Instance Representation*. NeurIPS 2024. Vérifier auteurs, pages et DOI/URL avant référence finale.
19. **Zheng et al. (2025)** — *Bridging Crypto with ML-Based Solvers: The SAT Formulation and Benchmarks*. NeurIPS 2025. Vérifier la référence officielle.

### Politique de références

- Les références numérotées ci-dessus sont des points de départ et non une bibliographie exhaustive.
- Effectuer une recherche systématique complémentaire dans IACR ePrint, DBLP, Crossref, IEEE Xplore, Springer, ACM DL, JAIR et arXiv.
- Ne jamais copier une citation depuis une autre bibliographie sans validation indépendante.
- Vérifier le DOI, le titre exact, les auteurs, l'année, le volume, le numéro et les pages/article number.
- Chaque citation du manuscrit doit soutenir exactement l'affirmation correspondante.
- Créer `references/source_register.md` où chaque source est liée à un claim précis.
- Les sources non vérifiées doivent rester dans une section `unverified_candidates.bib`, jamais dans le manuscrit final.

---

# PART IV — MODÈLES CRYPTOGRAPHIQUES ET BANC DE TESTS

## 9. Référence cryptographique exacte

Utiliser NIST SP 800-232 final (août 2025) comme norme de référence pour le volet AEAD.

Créer une implémentation de référence indépendante et testée, ou utiliser une implémentation officielle contrôlée comme oracle de validation. Ne pas confondre les spécifications Ascon v1.2 et SP 800-232.

Avant tout benchmark :

- vérifier les KAT officiels ;
- vérifier le little-endian byte/word ordering ;
- vérifier la permutation p, p inverse, les constantes de rounds et les rotations ;
- vérifier initialization, associated data, plaintext, padding, finalization et tag ;
- vérifier le placement et l'ordre de toutes les injections de clé ;
- vérifier que toute réduction du nombre de rounds est définie précisément.

Chaque configuration doit indiquer séparément :

- nombre de rounds d'initialisation `a` ;
- nombre de rounds d'absorption/chiffrement `b` ;
- nombre de rounds de finalisation ;
- taille de plaintext et AD ;
- régime nonce-respecting ou autre modèle ;
- observabilité disponible ;
- nombre de bits de clé inconnus ;
- nombre et type des requêtes.

Ne jamais résumer toutes les configurations par l'expression vague « Ascon-p4 » lorsqu'il s'agit d'un mode AEAD avec plusieurs permutations et des paramètres `a,b` distincts.

## 10. Trois niveaux de benchmarks à garder distincts

### Benchmark A — Reproduction du benchmark Ascon XNF publié

Reproduire, dans la mesure du possible, le benchmark Ascon décrit par Andraschko et al. (2024) et Danner & Kreuzer (2026).

Hypothèses publiées à respecter et à documenter :

- état interne 320 bits connu ;
- nonce 128 bits connu ;
- objectif de récupération de clé par inversion de l'initialisation réduite ;
- scénarios 2, 3 et 4 rounds ;
- connaissance partielle de bits de clé pour certaines configurations ;
- instances satisfiables générées selon leur protocole.

Objectif : comparer les heuristiques et représentations dans un cadre existant, facilement vérifiable par la communauté.

Ne pas prétendre que ce benchmark est un CPA boîte noire.

### Benchmark B — Modèle AEAD NIST indépendant, inspiré du protocole public de Paper 1

Ne pas importer les scripts, les données brutes, les clés, les sorties JSON, les checkpoints ou les instances privées de Paper 1. Pour préserver l'indépendance des articles, reconstruire dans Paper 3 une implémentation et un générateur de données autonomes à partir de la spécification publique NIST SP 800-232 et des définitions de threat model publiées/citables.

Ce benchmark utilise les équations complètes AEAD SP 800-232 et des modèles de clé partiellement inconnue explicitement documentés. Les paramètres et protocoles peuvent être comparables à ceux étudiés dans Paper 1, mais toutes les instances, splits, clés, nonces, seeds et résultats doivent être générés et conservés exclusivement dans Paper 3.

Les comparaisons doivent distinguer :

- `NR-Tag-Only` ;
- `NR-CPA-16B` / rate-only ;
- observation d'état interne ;
- partial-key exposure ;
- nonce misuse ou related-key uniquement comme modèles distincts et renforcés, jamais comme modèle standard nonce-respecting.

Paper 1 peut être consulté comme contexte interne non publié uniquement si cela est indispensable, mais ne constitue pas une source de données runtime ou une baseline réutilisée sans reproduction indépendante. Ne jamais écrire ou modifier les résultats de Paper 1.

### Benchmark C — Instances de contrôle synthétiques XOR-rich

Créer des systèmes booléens synthétiques (ANF/XNF/CNF-XOR) de complexité contrôlée, afin d'étudier les propriétés générales de GP-SAT indépendamment d'une seule construction cryptographique.

Documenter la distribution des degrés, densité, nombre de variables, taille des clauses/linerals, satisfiabilité et difficulté empirique.

---

# PART V — ARCHITECTURE SCIENTIFIQUE D'EVONDAB

## 11. Architecture globale

Implémenter les modules suivants, séparément testables :

1. `ReferenceCryptoEngine` : moteur Ascon de référence et vérificateur indépendant.
2. `InstanceFactory` : création d'instances et splits par clé/nonce/configuration.
3. `RepresentationFactory` : génération ANF, XNF/2-XNF, CNF-XOR et CNF sémantiquement équivalents.
4. `SolverAdapters` : wrappers des solveurs externes et collecte de métriques.
5. `GP-SAT` : évolution de politiques de sélection/ordonnancement de décisions ou de cubes.
6. `GP-Symbolic` : évolution de petites expressions booléennes/statistiques candidates.
7. `CounterexampleArchive` : gestion des contre-exemples provenant uniquement des splits autorisés.
8. `CoEvolutionEngine` : coopération optionnelle des deux populations.
9. `ExactnessVerifier` : vérification d'équivalence des encodages et validation externe des solutions.
10. `EvaluationHarness` : exécution reproductible, budgets, mesures et statistiques.
11. `PaperAssetGenerator` : figures et tableaux automatiquement dérivés des résultats bruts.

Le projet doit fonctionner même si GP-Symbolic ou la co-évolution sont désactivés. Le noyau GP-SAT ne doit pas dépendre de GP-Symbolic.

## 12. GP-SAT — contribution principale

### 12.1 Définition

GP-SAT fait évoluer un petit programme déterministe qui calcule un score ou une priorité à partir de caractéristiques d'une instance/formule et, seulement si l'API du solveur les expose réellement, de caractéristiques live du processus de résolution.

La première version doit être une **hyper-heuristique externe** contrôlant les choix de cubing, d'ordre de branchement ou de guessing-path, dans les limites des interfaces réellement offertes par les solveurs.

Ne pas prétendre contrôler le branching CDCL interne en temps réel si le solveur utilisé n'expose pas de callback/API permettant ce contrôle.

### 12.2 Deux modes à séparer

**Mode A — Instance-level/static policy**

- Calculer les caractéristiques de la formule avant la résolution.
- Produire une priorité de variables ou un ordre initial de cubing.
- Transmettre ces décisions par l'interface documentée du solveur, ou via un wrapper de branching externe.
- Nommer explicitement le résultat `static GP policy`.

**Mode B — Solver-feedback/live policy**

- Possible uniquement si le moteur offre une interface native fiable pour recevoir des statistiques live et appliquer des décisions.
- Si nécessaire, créer un solveur expérimental instrumenté séparé ; ne pas modifier silencieusement CaDiCaL/Xorricane upstream.
- Toute instrumentation doit être versionnée, testée et décrite.
- Nommer explicitement ce résultat `live GP policy`.

Si le Mode B ne peut pas être mis en œuvre proprement, ne pas le simuler et ne pas le présenter comme closed-loop live. Le Mode A reste un résultat valide s'il est correctement évalué.

### 12.3 Caractéristiques d'entrée candidates

N'utiliser que des caractéristiques disponibles sans connaître la clé secrète :

- degré de variable dans le graphe incidence variable-contrainte ;
- nombre d'occurrences dans les clauses ;
- nombre et taille des linerals XOR ;
- appartenance à des contraintes linéaires ou non linéaires ;
- nombre de contraintes contenant la variable ;
- signe/polarité des occurrences ;
- appartenance à un groupe de variables (state, nonce, key-mask, auxiliary) si connu par le modèle ;
- centralité locale du graphe ;
- estimation de propagation unitaire issue d'une sonde autorisée ;
- statistiques pré-solveur ;
- live telemetry si vraiment disponible : conflicts, decisions, propagations, backtracks, learnt-clause statistics, depth, etc.

Les variables ou bits de clé réels ne doivent jamais être donnés à la policy comme labels de fitness à l'attaque. Le rôle variable (key/state/auxiliary) peut être utilisé seulement si cette information est une métadonnée structurelle connue du générateur et si l'expérience l'explicite.

### 12.4 Grammaire typée

Créer une grammaire sûre avec :

- terminaux numériques normalisés ;
- terminaux booléens ;
- `ADD`, `SUB`, `MUL` bornée, `MIN`, `MAX`, `ABS`, `LOG1P`, `SAFE_DIV`, `IF`, `LT`, `GT`, `AND`, `OR`, `NOT` ;
- opérations protégées contre NaN, division par zéro, overflow et valeurs extrêmes ;
- profondeur maximale contrôlée ;
- limite de taille/nœuds ;
- constante et paramètres quantifiés ;
- exécution déterministe.

Prévoir un interpréteur sécurisé ; aucun code Python arbitraire ne doit être exécuté depuis les arbres GP.

### 12.5 Génétique

Implémenter :

- initialisation grow/full/ramped half-and-half ;
- sélection par tournoi ;
- élitisme ;
- subtree crossover ;
- mutation de nœud, de sous-arbre et de constante ;
- simplification algebraic/constant folding ;
- contrôle du bloat ;
- déduplication ;
- archive Pareto ;
- checkpoint/reprise ;
- journalisation de la lignée des programmes.

Utiliser NSGA-II pour le multiobjectif, après validation de l'implémentation et comparaison à une scalarisation simple comme baseline.

### 12.6 Fitness GP-SAT

La fitness doit être calculée sur les instances de développement et non sur le jeu test verrouillé.

Objectifs recommandés :

- maximiser la fraction d'instances résolues sous budget ;
- minimiser le temps de résolution (avec traitement correct des timeouts/censure) ;
- minimiser le coût total de la policy ;
- minimiser la complexité de l'expression GP ;
- favoriser la robustesse entre familles/tailles de formules.

Mesures à enregistrer :

- solved / attempted ;
- SAT/UNSAT/UNKNOWN/TIMEOUT ;
- wall-clock ;
- CPU time ;
- peak RAM ;
- conflicts ;
- decisions ;
- propagations ;
- backtracks ;
- restart count si disponible ;
- encoding time ;
- policy inference time ;
- nombre de cubes générés et coût de chaque cube.

Utiliser PAR-2 ou une métrique de performance robuste aux timeouts en complément de la médiane des seuls cas résolus. Ne jamais supprimer les timeouts de l'analyse.

La fitness ne doit jamais dépendre directement de la distance Hamming à la vraie clé. La clé de référence peut uniquement servir au vérificateur après une solution renvoyée par le solveur.

## 13. GP-Symbolic — module secondaire

### 13.1 But

Faire évoluer des expressions compactes, interprétables et mathématiquement vérifiables qui résument des caractéristiques des observations ou des formules.

Deux sous-tâches peuvent être testées séparément :

A. expressions booléennes/statistiques destinées à caractériser les sorties observables ;  
B. fonctions de score de variables destinées à aider GP-SAT.

Ne pas mélanger ces deux tâches dans une même fitness.

### 13.2 Grammaire symbolique

- XOR, AND, NOT ;
- sélection de bits/lanes ;
- parité ;
- poids de Hamming ;
- sommes/comptages bornés ;
- opérations statistiques simples ;
- fonctions de comparaison ;
- rotations uniquement quand elles correspondent au domaine et au modèle de données ;
- agrégations de groupes de variables.

Les expressions doivent respecter le niveau d'observabilité. Une expression utilisant l'état interne complet ne peut être présentée comme black-box CPA.

### 13.3 Fitness

Utiliser des mesures évaluées sur des splits indépendants : AUC, balanced accuracy, log-loss ou autre métrique appropriée, calibration si scores probabilistes, taille de l'arbre, stabilité inter-clés et gap entraînement-validation.

Comparer obligatoirement à :

- fréquence/parité de bits ;
- DetBit ;
- ClassicalLinearLLR ;
- ANF-Consistency-Hybrid / différences issues de Paper 1 si réutilisées avec provenance ;
- petit MLP ou classifieur classique uniquement comme baseline, pas comme but principal.

Si GP-Symbolic ne dépasse pas les baselines ou ne fournit aucune interprétation utile, le classer comme résultat négatif et l'exclure du cœur de l'article.

## 14. Co-évolution GP-Symbolic / GP-SAT

N'implémenter ce module qu'après avoir obtenu des résultats indépendants crédibles pour chaque population.

Deux populations :

- `P_symbolic` ;
- `P_solver`.

Le couplage doit être défini avec précision :

- GP-Symbolic fournit des caractéristiques/scorings candidats ;
- GP-SAT apprend quand et comment les utiliser pour ordonner les décisions/cubes ;
- le solver retourne des métriques de difficulté et de succès ;
- un archive de contre-exemples fournit des instances d'apprentissage additionnelles.

Ne pas laisser une sortie symbolique approximative éliminer une affectation valide. Elle peut seulement ordonner, prioriser ou proposer des branches. Le solveur exact reste responsable de la correction.

Comparer au minimum :

1. base solver sans GP ;
2. GP-SAT seul ;
3. GP-Symbolic seul comme scoring ;
4. GP-Symbolic puis GP-SAT (pipeline séquentiel) ;
5. co-évolution complète ;
6. ablation sans contre-exemples ;
7. ablation sans pénalité de complexité.

Ne revendiquer la co-évolution comme contribution centrale que si elle apporte un gain reproductible supplémentaire par rapport à la meilleure variante indépendante.

---

# PART VI — SOLVEURS ET REPRÉSENTATIONS : COMPARAISONS ÉQUITABLES

## 15. Solveurs à intégrer

Créer des adapters isolés et documenter version, commit, ligne de commande, licence, compilateur et dépendances.

Solveurs prioritaires :

- CaDiCaL ;
- Kissat ;
- Glucose ;
- CryptoMiniSat (mode CNF-XOR et options documentées) ;
- 2-Xornado ;
- Xorricane ;
- autres outils ANF/XNF utiles identifiés dans les articles de référence (par exemple Bosphorus/PolyBoRi si disponibles et compatibles).

Ne pas faire dépendre le code principal de l'existence d'un solveur propriétaire ou non disponible.

### Règles d'intégration

- Utiliser les dépôts officiels ou dépôts des auteurs.
- Épingler un commit ou une release ; enregistrer SHA et commande de build.
- Vérifier les licences de chaque sous-module.
- Ne pas modifier les sources upstream ; appliquer les patches locaux dans `third_party/patches/` avec explication.
- Isoler les sorties de chaque solveur.
- Implémenter un timeout système robuste et un contrôle de mémoire.
- Sur Windows, privilégier des processus isolés/subprocess pour les solveurs C++ non thread-safe ; ne pas partager une instance PySAT entre threads.
- Ne pas prétendre à une parallélisation réelle si le temps est un makespan simulé. Étiqueter explicitement toute simulation.

## 16. Représentations à comparer

- ANF ;
- XNF ;
- 2-XNF ;
- CNF-XOR ;
- CNF classique.

Vérifier la sémantique de chaque transformation par :

- exhaustive enumeration sur petites instances ;
- comparaison d'ensembles de solutions lorsque faisable ;
- génération d'équivalence via SAT/SMT ;
- tests property-based ;
- vérification sur des affectations aléatoires et cas limites.

Documenter les variables auxiliaires, clauses auxiliaires, conditions de satisfiabilité équivalente et éventuelles contraintes d'encodage.

### Deux tableaux scientifiques séparés

**Tableau A — Comparaison des heuristiques à formule/représentation/solveur strictement identiques.**

Objectif : mesurer le gain GP en tant que stratégie.

**Tableau B — Comparaison des représentations et solveurs.**

Objectif : mesurer le gain de ANF/XNF/2-XNF/CNF-XOR/CNF et des différents moteurs. Cette comparaison ne doit pas être présentée comme un gain dû à GP.

Un troisième tableau peut mesurer les combinaisons policy × représentation, mais chaque cellule doit être clairement décrite.

---

# PART VII — PLAN EXPÉRIMENTAL DÉTAILLÉ

## 17. Expérience E0 — Correctness Gate

Avant toute évolution GP :

- KAT NIST ;
- permutation p et p inverse ;
- S-box ;
- round constants ;
- little-endian ;
- AEAD padding ;
- injections de clé ;
- générateur d'instances ;
- ANF/XNF/CNF conversion ;
- SAT adapter ;
- vérification d'une clé témoin ;
- validation d'UNSAT/SAT sur de petites formules connues.

Sorties : `e0_correctness_report.md`, `e0_tests.json`, `e0_solver_versions.json`.

Aucune expérience GP ne doit commencer si E0 échoue.

## 18. Expérience E1 — Reproduction du benchmark XNF Ascon publié

Objectifs :

- reproduire aussi fidèlement que possible les instances Ascon du benchmark Andraschko et al. (2024) et Danner & Kreuzer (2026) ;
- vérifier le nombre de variables, clauses, les hypothèses d'état et de clé ;
- comparer les solveurs classiques et XNF.

Plan :

1. récupérer les instances publiées depuis les dépôts/releases officiels si accessibles ;
2. conserver leur hash et la provenance ;
3. reconstruire les instances seulement si les originaux ne sont pas disponibles, et marquer `RECONSTRUCTED`, pas `EXACT REPRODUCTION` ;
4. reproduire les solveurs de référence selon la disponibilité/licence ;
5. générer des cactus plots et des tableaux par sous-famille.

Ne pas confondre les instances de récupération d'état interne connues avec le modèle AEAD CPA de Paper 1.

## 19. Expérience E2 — GP-SAT policy synthesis

Protocole pilote :

- population initiale pilote : 30–50 individus ;
- si le moteur fonctionne, passer à 100 individus ou plus ;
- 20–30 générations pilotes ;
- au moins 10 exécutions GP indépendantes pour les résultats finaux, si le budget le permet ;
- chaque run GP utilise un split d'entraînement et validation distinct du test verrouillé ;
- plusieurs tailles/profondeurs d'instances ;
- contrôle de la complexité des programmes.

Baselines :

- solver natif sans GP ;
- branchement aléatoire ;
- degré ;
- fréquence/occurrence ;
- heuristiques disponibles dans le solveur ;
- Static-IG-C&C de Paper 1 si le code/les conditions sont compatibles ;
- PPO/BO/GA classiques si leur comparaison est scientifiquement pertinente ;
- policies de GP entraînées sur une autre famille d'instances.

Les comparaisons principales doivent avoir exactement les mêmes instances, même formule, même solver build, même timeout, même budget de conflits/décisions et même machine.

## 20. Expérience E3 — GP-Symbolic discovery

- développer le DSL typé ;
- produire plusieurs populations ;
- évaluer la qualité prédictive sur clés/instances de validation ;
- mesurer complexité et interprétabilité ;
- vérifier toute formule candidate sur les données discrètes exactes ;
- comparer aux baselines classiques de Paper 1 ;
- évaluer la stabilité inter-clés et inter-configurations.

Aucune revendication de découverte cryptanalytique ne doit reposer uniquement sur un score d'entraînement.

## 21. Expérience E4 — Co-évolution

Comparer les six variantes listées en section 14 sur les mêmes instances.

Tester au moins deux protocoles :

- co-évolution alternée : un cycle de GP-Symbolic, puis un cycle de GP-SAT ;
- co-évolution par évaluation croisée : les individus des deux populations sont évalués par paires selon un protocole défini.

Documenter le coût de l'évaluation croisée ; éviter l'explosion combinatoire en utilisant un plan d'appariement explicite et reproductible.

## 22. Expérience E5 — Exact key-recovery evaluation

Distinguer obligatoirement :

1. récupération d'état interne ;
2. récupération de clé avec connaissance partielle de bits ;
3. tentative de récupération complète de clé sur instance réduite ;
4. CPA AEAD boîte noire avec plaintext/nonce/ciphertext/tag observables ;
5. nonce-misuse ou related-key, le cas échéant, comme scénarios distincts et renforcés.

Pour chaque test :

- préciser ce qui est connu de l'adversaire ;
- préciser ce qui est caché ;
- préciser le nombre de rounds de chaque permutation ;
- préciser le nombre de requêtes ;
- préciser les bits de clé inconnus ;
- préciser le budget CPU/mémoire/solver ;
- vérifier la clé retrouvée par un oracle indépendant ;
- distinguer taux de récupération, taux de vérification et unicité de la solution.

Ne jamais généraliser d'une configuration à une autre.

## 23. Expérience E6 — Generalization and transfer

Splits stricts par clés, nonces, paramètres de génération et identifiants d'instances.

Tests recommandés :

- train sur certaines clés, test sur clés inédites ;
- train sur certaines distributions de tailles de CNF/XNF, test sur tailles inédites ;
- train sur certains paramètres de rounds, validation sur un paramètre non vu uniquement si le modèle est formellement compatible ;
- train sur une famille d'encodage et test sur une autre seulement si les caractéristiques sont normalisées et les hypothèses clairement décrites ;
- transfer test sur benchmark XNF indépendant.

Aucune information du test verrouillé ne doit être réinjectée dans GP ou CEGIS.

## 24. Expérience E7 — Ablation, budget et robustness

Ablations :

- sans complexité penalty ;
- sans NSGA-II ;
- sans archive de contre-exemples ;
- sans GP-Symbolic ;
- sans features live ;
- policy statique vs policy live, si ce dernier mode existe ;
- CNF vs CNF-XOR vs 2-XNF/XNF ;
- sans réutilisation de résultats d'une génération précédente ;
- population/génération budget réduit/augmenté.

Mesurer le coût total, pas uniquement le temps du solveur après entraînement.

---

# PART VIII — DONNÉES, SPLITS ET STATISTIQUES

## 25. Construction des splits

Les splits doivent être créés avant l'entraînement et sauvegardés dans un fichier manifeste.

- `train` : utilisé pour l'évolution ;
- `validation` : utilisé pour sélection/hyperparamètres ;
- `test_locked` : jamais utilisé pour la sélection, la mutation, la fitness ou la conception de la grammaire après le gel expérimental.

Séparer par clé entière, pas seulement par paires. Si plusieurs nonces ou paires sont produites à partir d'une même clé, elles doivent rester dans le même split pour éviter une fuite inter-paires.

Séparer également les instances par familles/générateurs lorsque cela est pertinent.

Conserver : seed maître, seed enfant, hash du générateur, hash de la configuration, identifiant clé non secret, split ID et métadonnées de la formule.

La vraie valeur de clé doit être placée dans un canal de vérification protégé et ne pas apparaître dans les features GP.

## 26. Statistiques

Pour les comparaisons appariées sur les mêmes instances :

- Wilcoxon signed-rank ;
- bootstrap 95 % ;
- correction Holm-Bonferroni ;
- Cliff's delta ou mesure d'effet adaptée ;
- analyse séparée des timeouts.

Pour les solveurs :

- solve rate ;
- cactus plots ;
- PAR-2 ou autre score robuste aux censures ;
- médiane, IQR et moyenne si utile ;
- distributions de conflits et décisions ;
- mémoire ;
- temps d'encodage ;
- temps de policy ;
- coût offline d'évolution ;
- coût total amorti pour un nombre explicite de requêtes/instances.

Ne pas calculer de test statistique sur des mesures non indépendantes comme si elles l'étaient. Les graines GP, les instances cryptographiques et les clés ne sont pas interchangeables comme unités expérimentales. Définir l'unité d'analyse pour chaque test.

Pour les taux de récupération, utiliser des intervalles binomiaux (Wilson/exact) et fournir les dénominateurs.

Ne pas interpréter `p > 0.05` comme preuve d'égalité. Rapporter l'incertitude et les effets.

---

# PART IX — MATÉRIEL, WINDOWS ET REPRODUCTIBILITÉ

## 27. Configuration matérielle connue

La configuration déclarée pour le projet de recherche est :

- Intel Core i7-12700H ;
- 16 GB RAM ;
- NVIDIA RTX 3050 Laptop, 4 GB VRAM ;
- Windows 11 ;
- CUDA disponible dans l'environnement Paper 1.

Vérifier cette configuration avant les expériences : elle peut avoir changé.

### Stratégie recommandée

- GP-Symbolic et GP-SAT : principalement CPU, populations modestes au départ.
- génération et évaluation vectorisée de données : GPU si utile et stable.
- solveurs : processus isolés CPU ; ne pas partager d'objets solveur C++ entre threads Python.
- checkpoints après chaque génération ; sauvegarde JSON atomique.
- limiter le nombre de workers afin d'éviter la saturation des 16 GB RAM.

Ne pas faire de prédiction non vérifiée sur les temps de calcul. Mesurer un pilote, puis extrapoler à partir des mesures observées.

## 28. Environnements

Créer un environnement totalement indépendant à l’intérieur de `Paper3_EvoNDAB_Future/`.

Épingler les versions. Ne jamais installer ou mettre à niveau des paquets dans l’environnement de Paper 1 ou de Paper 2.

Ne pas utiliser Python 3.13 si une dépendance cryptographique ou un solveur n'est pas compatible ; choisir une version compatible après test et documenter le choix.

Le projet doit fonctionner via une commande documentée, par exemple :

```powershell
python -m evondab.cli validate
python -m evondab.cli benchmark --config configs/exp1_xnf_ascon.yaml
python -m evondab.cli gp-sat --config configs/exp2_gp_sat.yaml
python -m evondab.cli report --experiment exp2_gp_sat
```

Adapter les commandes à l'architecture réellement implémentée et les documenter dans le README.

---

# PART X — ORGANISATION DU CODE EVO-NDAB

## 29. Structure Python suggérée

```text
Paper3_EvoNDAB_Future/
├── pyproject.toml
├── README.md
├── .gitignore
├── configs/
│   ├── defaults.yaml
│   ├── exp0_validation.yaml
│   ├── exp1_published_xnf.yaml
│   ├── exp2_gp_sat.yaml
│   ├── exp3_gp_symbolic.yaml
│   ├── exp4_coevolution.yaml
│   ├── exp5_key_recovery.yaml
│   └── exp6_generalization.yaml
├── src/evondab/
│   ├── __init__.py
│   ├── cli.py
│   ├── crypto/
│   ├── instances/
│   ├── encodings/
│   ├── solvers/
│   ├── gp/
│   │   ├── core/
│   │   ├── grammar/
│   │   ├── gp_sat/
│   │   ├── gp_symbolic/
│   │   ├── coevolution/
│   │   ├── selection/
│   │   ├── variation/
│   │   └── counterexamples/
│   ├── evaluation/
│   ├── verification/
│   ├── statistics/
│   └── reporting/
├── tests/
├── third_party/
│   ├── README.md
│   ├── licenses/
│   └── patches/
├── experiments/
├── benchmarks/
├── data/
├── results/
├── paper/
└── docs/
```

Le paquet Python doit être importable comme package (`evondab`) et non dépendre de scripts exécutés depuis un répertoire particulier.

## 30. Qualité logicielle

- typing pour interfaces principales ;
- docstrings pour API publiques ;
- validation de configuration (pydantic ou équivalent léger si pertinent) ;
- gestion d'erreurs claire ;
- logs structurés ;
- aucune dépendance cachée à un chemin absolu ;
- aucune donnée ou credential sensible dans Git ;
- tests unitaires ;
- tests d'équivalence et de propriété ;
- tests d'intégration ;
- smoke tests CPU sans GPU ;
- reproductibilité déterministe quand techniquement possible.

Chaque module doit avoir un contrat d'entrée/sortie documenté.

---

# PART XI — PROTOCOLE D'IMPLÉMENTATION PAR ÉTAPES

## 31. Ne pas coder tout le système d'un coup

Respecter l'ordre ci-dessous. Le workspace a déjà été séparé et Git remis à neuf : aucune phase de migration ou de séparation n'est autorisée.

### Étape 0 — Audit de protection du workspace (lecture seule)

- vérifier les quatre dossiers existants et leur nom exact ;
- vérifier `git status`, le commit initial et le nombre de fichiers suivis ;
- vérifier `Paper3_EvoNDAB_Future/` et inventorier uniquement ce dossier ;
- vérifier sans interruption le statut des tâches Paper 1, notamment l'expérience v3 signalée `task-775` ;
- enregistrer le snapshot dans `Paper3_EvoNDAB_Future/docs/BASELINE_WORKSPACE_STATE.md` ;
- confirmer explicitement qu'aucun fichier Paper 1, Paper 2 ou archive ne sera modifié.

**Gate :** chemins et dépôt cohérents ; aucun processus Paper 1 arrêté ; aucune modification hors Paper 3.

### Étape 1 — Literature audit et benchmark register

- vérifier les DOI, versions, métadonnées, licences et résultats des travaux XNF/2-Xornado/Xorricane ;
- lire les benchmarks Ascon publiés et identifier les hypothèses exactes ;
- construire `references/literature_matrix.csv` ;
- construire `references/claim_evidence_matrix.csv` ;
- documenter les différences entre récupération d'état interne, partial-key exposure et CPA AEAD ;
- établir le benchmark register avec identifiants, hashes, provenance, licence et protocole.

**Gate :** aucune revendication de nouveauté non vérifiée ; baselines prioritaires identifiées.

### Étape 2 — E0 correctness et adapters

- construire ou intégrer une référence Ascon indépendante et KAT vérifiés ;
- valider les permutations et les hypothèses de rounds ;
- valider les encodages ANF/XNF/2-XNF/CNF-XOR/CNF ;
- intégrer les solveurs avec versions/commits épinglés ;
- vérifier les solutions et tester les petits cas SAT/UNSAT ;
- mesurer les coûts de parsing, encodage et lancement.

**Gate :** tous les tests d'exactitude passent avant l'évolution GP.

### Étape 3 — E1 reproduction du benchmark XNF Ascon publié

- récupérer les instances depuis les dépôts officiels ou reconstruire uniquement si nécessaire ;
- distinguer explicitement `EXACT_REPRODUCTION` et `RECONSTRUCTED_BENCHMARK` ;
- vérifier les hashes, le nombre de variables, clauses, rounds, bits connus/inconnus et observabilité ;
- exécuter les solveurs de référence disponibles ;
- produire tableaux et cactus plots ;
- documenter les écarts au protocole publié.

**Gate :** les instances et les résultats sont auditables ; aucune comparaison trompeuse entre modèles différents.

### Étape 4 — GP-SAT MVP

- définir un DSL typé pour les politiques de branchement/cubing ;
- implémenter population, initialisation, sélection, mutation, crossover, élitisme et contrôle du bloat ;
- définir une fitness multiobjectif sans fuite de clé ;
- implémenter checkpoints atomiques, seeds et logs ;
- tester sur de petites instances déterministes ;
- comparer à des heuristiques fixes connues.

**Gate :** GP-SAT est reproductible, n'utilise aucune information secrète d'attaque et ne dégrade pas les garanties exactes.

### Étape 5 — GP-SAT expérimentation complète

- exécuter plusieurs runs GP indépendants ;
- séparer clés/instances train, validation et test verrouillé ;
- comparer sur formules identiques et budgets égaux ;
- mesurer temps total, succès, conflits, décisions, mémoire et coûts offline ;
- tester la généralisation hors distribution ;
- inclure les baselines XNF et 2-XNF pertinentes.

**Gate :** décision empirique claire sur la valeur de GP-SAT. Si pas de gain, analyser le résultat négatif et ne pas forcer le claim.

### Étape 6 — GP-Symbolic MVP et évaluation

- uniquement après le résultat de l'étape 5 ;
- définir un langage booléen/statistique typé et compact ;
- interdire les variables inaccessibles dans le threat model ;
- mesurer performance sur clés/instances inédites, complexité et stabilité ;
- vérifier les fonctions candidates exactement sur le domaine discret pertinent ;
- comparer aux baselines classiques et aux résultats antérieurs de manière équitable.

**Gate :** garder GP-Symbolic seulement s'il apporte une information ou une amélioration autonome démontrable.

### Étape 7 — Co-évolution

- développer uniquement si GP-SAT et GP-Symbolic ont passé leurs gates individuels ;
- spécifier les interactions et le protocole de co-évaluation ;
- comparer GP-SAT seul, GP-Symbolic seul, combinaison séquentielle et co-évolution ;
- contrôler le coût combinatoire ;
- préserver des splits de test verrouillés.

**Gate :** la coopération apporte un gain mesurable au-delà des composants séparés.

### Étape 8 — Expériences exact key-recovery et généralisation

- exécuter les modèles d'observabilité séparément ;
- distinguer état interne connu, partial-key exposure, CPA AEAD et récupération complète ;
- verrouiller les tests finaux avant sélection finale ;
- vérifier chaque clé candidate par ré-encryption indépendante ;
- déterminer l'unicité des solutions ou signaler les ambiguïtés ;
- rapporter honnêtement les timeouts et les échecs.

**Gate :** chaque claim de récupération est soutenu par une instance, une preuve de vérification et le modèle de menace correspondant.

### Étape 9 — Manuscrit et artefacts

- rédiger uniquement à partir des résultats figés ;
- générer tableaux/figures à partir des JSON bruts ;
- auditer chaque claim et chaque référence ;
- compiler LaTeX ;
- fournir scripts, versions, commandes et licences ;
- effectuer un peer review simulé ;
- vérifier que seuls les fichiers de `Paper3_EvoNDAB_Future/` ont été modifiés.

**Gate :** manuscrit cohérent, résultat reproductible et dépôt racine intact en dehors des ajouts Paper 3.

---

# PART XII — MANUSCRIT SCIENTIFIQUE EVO-NDAB

## 32. Plan prévisionnel du papier

Le titre devra être choisi en fonction des résultats réels. Proposition prioritaire :

> EvoNDAB: Evolutionary Synthesis of Solver Policies for XOR-Rich Reduced-Round Ascon Key-Recovery

Structure :

1. Introduction and Motivation.
2. Related Work: Genetic Cryptanalysis, GP Hyper-Heuristics, SAT/XNF and Ascon.
3. Formal Problem Definition and Threat Models.
4. Ascon Benchmark Families and Exact Encodings.
5. Typed Genetic Program Representation.
6. GP-SAT Policy Synthesis.
7. Counterexample-Guided Evolution and Optional Symbolic Co-Evolution.
8. Experimental Setup and Reproducibility.
9. Results on Published XNF Ascon Benchmarks.
10. Results on NIST AEAD Reduced-Round Instances.
11. Generalization, Ablations and Complexity.
12. Limitations and Security Implications.
13. Conclusion.

### Règles éditoriales

- Décrire précisément le modèle de menace et l'observabilité.
- Distinguer état interne connu, CPA, partial-key exposure et full-key recovery.
- Ne pas appeler un benchmark internal-state recovery « black-box CPA ».
- Déclarer les gains négatifs.
- Présenter les meilleurs solveurs XNF comme des baselines de premier plan.
- Ne pas attribuer à GP un gain qui provient uniquement d'un autre encoding ou d'un autre solveur.
- Ne pas mettre les mêmes expériences de Paper 1 dans Paper 1 comme résultats nouveaux.
- Citer Paper 1 comme travail antérieur seulement lorsqu’il est publié, accepté ou disponible sous une forme citable. En attendant, traiter les résultats v3 internes comme des résultats non publiés du même groupe, les mentionner uniquement si nécessaire et ne pas prétendre qu’ils sont de la littérature publique. Identifier précisément les éléments nouveaux d’EvoNDAB.
- Ne pas choisir à l'avance IEEE TIFS comme seule cible ; proposer une revue de cible après avoir établi la nature de la contribution (cryptographie, SAT/logiciel, IA évolutionnaire).

## 33. Figures et tableaux attendus

Figures :

1. architecture complète EvoNDAB ;
2. grammaire/arbres GP et opérateurs de variation ;
3. courbes de convergence GP ;
4. Pareto front runtime / success / complexity ;
5. cactus plots des solveurs ;
6. transfert train → unseen keys/instances ;
7. analyse des programmes évolués (arbres, features, règles) ;
8. ablation GP-SAT / GP-Symbolic / co-évolution.

Tableaux :

1. littérature et positionnement ;
2. benchmarks et hypothèses ;
3. configurations solver/encoding ;
4. comparaison GP-SAT vs baselines sur mêmes instances ;
5. comparaison des représentations ANF/XNF/2-XNF/CNF-XOR/CNF ;
6. key-recovery success et vérification externe ;
7. généralisation ;
8. ablations ;
9. coût total offline + online.

Chaque table et figure doit être générée automatiquement depuis les JSON bruts. Aucun chiffre ne doit être transcrit manuellement dans LaTeX si un pipeline automatique est possible.

---

# PART XIII — BIBLIOGRAPHIE DE DÉPART ET ENTRÉES BIBTEX

Les entrées ci-dessous constituent une base bibliographique. Elles doivent être confirmées avant le manuscrit final. Toute correction doit être documentée dans `references/audit_log.md`.

```bibtex
@techreport{NISTSP800232,
  author      = {Turan, Meltem S{"o}nmez and McKay, Kerry and Kang, Jinkeon and Kelsey, John and Chang, Donghoon},
  title       = {Ascon-Based Lightweight Cryptography Standards for Constrained Devices: Authenticated Encryption, Hash, and Extendable Output Functions},
  institution = {National Institute of Standards and Technology},
  number      = {NIST Special Publication 800-232},
  year        = {2025},
  month       = aug,
  doi         = {10.6028/NIST.SP.800-232},
  url         = {https://csrc.nist.gov/pubs/sp/800/232/final}
}

@article{DobraunigEtAl2021AsconV12,
  author  = {Dobraunig, Christoph and Eichlseder, Maria and Mendel, Florian and Schl{"a}ffer, Martin},
  title   = {Ascon v1.2: Lightweight Authenticated Encryption and Hashing},
  journal = {Journal of Cryptology},
  volume  = {34},
  year    = {2021},
  doi     = {10.1007/s00145-021-09398-9}
}

@article{AndraschkoDannerKreuzer2024XNF,
  author  = {Andraschko, Bernhard and Danner, Julian and Kreuzer, Martin},
  title   = {SAT Solving Using XOR-OR-AND Normal Forms},
  journal = {Mathematics in Computer Science},
  volume  = {18},
  pages   = {20},
  year    = {2024},
  doi     = {10.1007/s11786-024-00594-x},
  url     = {https://link.springer.com/article/10.1007/s11786-024-00594-x}
}

@article{DannerKreuzer2026Xorricane,
  author  = {Danner, Julian and Kreuzer, Martin},
  title   = {Conflict-Driven SAT Solving Using XOR-OR-AND Normal Forms},
  journal = {Journal of Artificial Intelligence Research},
  volume  = {86},
  note    = {Article 46, 70 pages},
  year    = {2026},
  doi     = {10.1613/jair.1.20298},
  url     = {https://jair.org/index.php/jair/article/download/20298/27350}
}

@article{KangEtAl2023GeneticDifferential,
  author  = {Kang, Man and Li, Yongqiang and Jiao, Lin and Wang, Mingsheng},
  title   = {Differential Analysis of ARX Block Ciphers Based on an Improved Genetic Algorithm},
  journal = {Chinese Journal of Electronics},
  volume  = {32},
  number  = {2},
  pages   = {225--236},
  year    = {2023},
  doi     = {10.23919/cje.2021.00.415}
}

@inproceedings{BaderElDenPoli2008EvolvingHeuristics,
  author    = {Bader-El-Den, Mohamed and Poli, Riccardo},
  title     = {Evolving Heuristics with Genetic Programming},
  booktitle = {Proceedings of the 10th Annual Conference on Genetic and Evolutionary Computation (GECCO 2008)},
  pages     = {601--602},
  publisher = {ACM},
  year      = {2008},
  doi       = {10.1145/1389095.1389212}
}

@article{Fukunaga2008AutomatedSATHeuristics,
  author  = {Fukunaga, Alex S.},
  title   = {Automated Discovery of Local Search Heuristics for Satisfiability Testing},
  journal = {Evolutionary Computation},
  volume  = {16},
  number  = {1},
  pages   = {31--61},
  year    = {2008},
  doi     = {10.1162/evco.2008.16.1.31}
}

@book{Koza1992GeneticProgramming,
  author    = {Koza, John R.},
  title     = {Genetic Programming: On the Programming of Computers by Means of Natural Selection},
  publisher = {MIT Press},
  address   = {Cambridge, MA},
  year      = {1992},
  isbn      = {9780262527910}
}

@inproceedings{AbateEtAl2018CEGIST,
  author    = {Abate, Alessandro and David, Cristina and Kesseli, Pascal and Kroening, Daniel and Polgreen, Elizabeth},
  title     = {Counterexample Guided Inductive Synthesis Modulo Theories},
  booktitle = {Computer Aided Verification},
  pages     = {270--288},
  year      = {2018},
  doi       = {10.1007/978-3-319-96145-3_15}
}

@article{DebEtAl2002NSGAII,
  author  = {Deb, Kalyanmoy and Pratap, Amrit and Agarwal, Sameer and Meyarivan, T.},
  title   = {A Fast and Elitist Multiobjective Genetic Algorithm: NSGA-II},
  journal = {IEEE Transactions on Evolutionary Computation},
  volume  = {6},
  number  = {2},
  pages   = {182--197},
  year    = {2002},
  doi     = {10.1109/4235.996017}
}

@inproceedings{IgnatievMorgadoMarquesSilva2018PySAT,
  author    = {Ignatiev, Alexey and Morgado, Antonio and Marques-Silva, Joao},
  title     = {PySAT: A Python Toolkit for Prototyping with SAT Oracles},
  booktitle = {Theory and Applications of Satisfiability Testing -- SAT 2018},
  series    = {Lecture Notes in Computer Science},
  volume    = {10929},
  pages     = {428--437},
  publisher = {Springer},
  year      = {2018},
  doi       = {10.1007/978-3-319-94144-8_26}
}

@inproceedings{Gohr2019NeuralSpeck,
  author    = {Gohr, Aron},
  title     = {Improving Attacks on Round-Reduced Speck32/64 Using Deep Learning},
  booktitle = {Advances in Cryptology -- CRYPTO 2019},
  series    = {Lecture Notes in Computer Science},
  volume    = {11693},
  pages     = {150--179},
  publisher = {Springer},
  year      = {2019}
}
```

Créer aussi des entrées `@misc`/`@software` séparées pour les dépôts Xorricane, 2-Xornado et les scripts d'encodage, avec URL, version/commit exact, date d'accès et licence. Ne pas attribuer un DOI à un dépôt logiciel s'il n'en possède pas.

---

# PART XIV — CLAIMS, CRITÈRES DE SUCCÈS ET DÉCISION ÉDITORIALE

## 34. Claims autorisés uniquement sous preuve

Les claims possibles à terme sont :

- GP-SAT synthétise des politiques nouvelles, lisibles et reproductibles ;
- ces politiques améliorent un ou plusieurs critères sur des instances Ascon inédites ;
- l'avantage persiste sur des clés/instances séparées ;
- l'amélioration n'est pas seulement due à l'encodage, au solver ou à une différence de budget ;
- les solutions récupérées sont exactes et indépendamment vérifiées ;
- la co-évolution apporte un bénéfice au-delà de GP-SAT seul, si cela est effectivement démontré.

Claims interdits sans preuve spécifique :

- « EvoNDAB casse Ascon » ;
- « récupération de clé complète » lorsque seuls des bits inconnus partiels sont étudiés ;
- « black-box CPA » lorsque l'état interne est donné ;
- « universal cryptanalysis » ;
- « meilleur solver » sur la base d'un seul benchmark ;
- « state-of-the-art » sans comparaison actualisée ;
- « statistically significant » sans test approprié ;
- « real-time adaptive policy » si seule une policy statique est utilisée.

## 35. Publication gates

**Gate A — Correctness :** chaque représentation et solution est vérifiée ; aucune erreur cryptographique connue.

**Gate B — Baselines :** comparaison avec les solveurs CNF et les solveurs XNF/2-XNF les plus pertinents, notamment 2-Xornado et Xorricane.

**Gate C — Fairness :** même instance et budgets contrôlés pour les comparaisons de policy ; comparaison de représentations séparée.

**Gate D — Generalization :** test par clés/instances totalement inédites, verrouillé avant la sélection finale.

**Gate E — Added value :** GP apporte une amélioration end-to-end ou une découverte scientifique interprétable, au-delà de la simple complexité du système.

**Gate F — Reproducibility :** artefacts, seeds, versions, commandes, fichiers de benchmark et scripts de figures disponibles.

Si GP-SAT n'améliore pas les meilleurs solveurs XNF sur le benchmark pertinent, ne pas masquer ce résultat. Repositionner l'article comme analyse contrôlée de la synthèse évolutive de politiques sur benchmarks cryptographiques, ou réduire le claim.

Si GP-Symbolic ne présente pas de valeur autonome, le retirer du titre et du cœur du papier. Si la co-évolution ne surpasse pas les composants séparés, la décrire comme étude négative ou la retirer.

---

# PART XV — LIVRABLES OBLIGATOIRES

## 36. Livrables d'audit et de protection du workspace

Créer uniquement dans `Paper3_EvoNDAB_Future/` :

- `docs/BASELINE_WORKSPACE_STATE.md` : état vérifié des dossiers, Git et processus connus ;
- `docs/PAPER3_IMPLEMENTATION_PLAN.md` : phases, critères et statut ;
- `docs/PAPER3_CHANGELOG.md` : journal des fichiers créés/modifiés ;
- `docs/PAPER3_FILE_MANIFEST.csv` : hashes des seuls fichiers Paper 3 ;
- `docs/WORKSPACE_PROTECTION_REPORT.md` : confirmation que Paper 1, Paper 2, l'archive et les fichiers racine n'ont pas été modifiés ;
- preuve Git initiale/finale (`git status`, `git log -1`, nombre de fichiers suivis), sans opération de réinitialisation.

Ne pas produire de manifeste de migration globale, `migration_log.md`, rapport de déplacement de fichiers ou nouveau README racine : cette migration est déjà terminée.

## 37. Livrables scientifiques EvoNDAB

- architecture logicielle complète sous `Paper3_EvoNDAB_Future/` ;
- environnement Python indépendant ;
- code GP-SAT ;
- code GP-Symbolic si utile ;
- code de co-évolution si utile ;
- adaptateurs des solveurs ;
- intégrations XNF/2-Xornado/Xorricane avec versions et licences documentées ;
- validateurs d'équivalence des encodages ;
- tests unitaires, property-based et intégration ;
- configurations reproductibles ;
- logs bruts JSON ;
- populations et checkpoints ;
- fichiers/identifiants de benchmark avec hashes ;
- statistiques et cactus plots ;
- figures et tables ;
- bibliographie auditée ;
- manuscrit LaTeX distinct ;
- guide de reproduction pas à pas ;
- matrice claims-evidence.

## 38. Rapport final d'exécution

Créer `Paper3_EvoNDAB_Future/FINAL_IMPLEMENTATION_REPORT.md` contenant :

1. confirmation des quatre dossiers préexistants et de leurs noms exacts ;
2. confirmation que Paper 1, Paper 2, l'archive v1, le README racine et `ENHANCEMENT_PLAN.md` sont restés intacts ;
3. état initial et final du dépôt Git sans réécriture de l'historique ;
4. statut des expériences Paper 1 connues, en indiquant seulement les vérifications non intrusives effectuées ;
5. arborescence finale de Paper 3 ;
6. fichiers créés/modifiés dans Paper 3 ;
7. versions/commits/licences des solveurs ;
8. références vérifiées et références encore incertaines ;
9. benchmarks réellement reproduits ou reconstruits ;
10. expériences réellement exécutées ;
11. résultats positifs, négatifs et nuls ;
12. résultats bruts, seeds et hashes ;
13. limitations et problèmes non résolus ;
14. claims soutenus et claims non soutenus ;
15. recommandation de poursuivre, réduire ou arrêter GP-SAT, GP-Symbolic et la co-évolution ;
16. instructions exactes de reproduction.

Créer également `Paper3_EvoNDAB_Future/NEXT_STEPS.md` avec les prochaines actions techniques et scientifiques triées par priorité.

---

# PART XVI — COMPORTEMENT ATTENDU DE L'AGENT

## 39. Première réponse après lecture du prompt

Avant toute modification, répondre par un bref état des lieux :

- workspace détecté et chemins exacts des quatre dossiers ;
- état Git (branche, commit initial, modifications en attente, nombre de fichiers suivis) ;
- état et contenu actuel de `Paper3_EvoNDAB_Future/` ;
- confirmation de l'existence de `README.md` et `ENHANCEMENT_PLAN.md` ;
- présence ou statut observable de `task-775` / Exp 5 v3, sans l'interrompre ;
- risques ou divergences entre l'état communiqué et l'état réel.

Ne pas demander à l'utilisateur de refaire la séparation ou de fournir des informations déjà présentes. Si l'état du workspace diffère, documenter la divergence et ne pas tenter de corriger les dossiers existants.

Commencer par les vérifications en lecture seule, puis créer les documents de baseline à l'intérieur de Paper 3.

## 40. Exécution autonome mais contrôlée

Avancer phase par phase et ne jamais prétendre qu'une tâche est terminée si elle ne l'est pas.

À chaque phase, fournir :

- actions effectuées ;
- fichiers créés/modifiés dans Paper 3 ;
- commandes exécutées ;
- tests réussis/échoués ;
- résultats mesurés ;
- limites restantes ;
- décision `PASS`, `FAIL` ou `PENDING`.

Ne pas attendre une notification fictive et ne pas annoncer qu'un calcul tourne en arrière-plan si aucun processus réel n'a été lancé. Ne pas surveiller ou piloter les tâches de Paper 1 au-delà d'une vérification non intrusive de leur existence/statut.

Si une expérience est trop coûteuse pour le matériel disponible, exécuter un pilote mesuré, documenter le coût et proposer un budget réaliste. Ne pas inventer une durée d'exécution.

## 41. Critère ultime de réussite

Le succès du projet n'est pas de générer beaucoup de programmes ni de produire un dépôt volumineux.

Le succès est atteint lorsque :

1. les quatre dossiers préexistants restent intacts et séparés ;
2. Paper 1 continue son workflow v3 sans aucune interférence de cette mission ;
3. EvoNDAB dispose d'un moteur expérimental reproductible dans son propre dossier ;
4. les baselines pertinentes, notamment XNF/2-Xornado/Xorricane, sont réellement prises en compte ;
5. GP-SAT est évalué sur des instances inédites avec des budgets équitables ;
6. chaque clé annoncée comme récupérée est vérifiée indépendamment ;
7. les résultats négatifs sont conservés et interprétés ;
8. le manuscrit ne revendique que ce que les preuves établissent ;
9. aucun changement destructif n'a été effectué sur le dépôt racine, Paper 1, Paper 2 ou l'archive.

**Commence maintenant par l'audit en lecture seule de l'état existant, puis travaille exclusivement dans `Paper3_EvoNDAB_Future/`. Ne réorganise pas le workspace, ne réinitialise pas Git et ne touche pas aux expériences actives de Paper 1.**

---

# FIN DU MASTER PROMPT
