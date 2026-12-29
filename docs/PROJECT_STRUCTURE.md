# DB Learning AI : organisation du projet

Règles communes à toutes les phases, de P1 à P9. Elles adaptent l'arborescence de la stratégie V2 (§6) sans déplacer de module existant.

## 1. Où se trouve quoi

| Lieu | Rôle | Durée de vie |
|---|---|---|
| `MyDrive/DB-Learning-Agentic-RAG/` | **Dossier permanent** : notebooks, archives, données, résultats | Permanente |
| `/content/DB-Learning-Agentic-RAG/` | **Zone de travail** Colab : code extrait des archives, fichiers en cours | Perdue à la fin de la session |
| Dépôt GitHub `DB-Learning-Agentic-RAG` (à créer) | Code et documentation, sans données privées ni résultats | Permanente |

Règle simple : **on ouvre les notebooks depuis le dossier permanent, et tout résultat à garder s'y trouve sous `results/`.**

### Dossier permanent, sur Google Drive

```text
MyDrive/DB-Learning-Agentic-RAG/
├── notebooks/                      P1_colab.ipynb, P2_colab.ipynb, ...
├── archives/                       DB-Learning-Agentic-RAG_P1.zip, _P2.zip, ...
├── data/
│   ├── rag_runtime.zip             données privées du RAG, index compris (une seule copie)
│   └── evaluation/test_v1.json     TEST réservé, à ne pas ouvrir pendant P5
├── docs/                           P1.md, PROJECT_STRUCTURE.md, NOTEBOOK_GUIDELINES.md, ...
└── results/
    ├── quota_groq.jsonl            journal Groq commun à toutes les phases
    ├── P1/
    │   ├── P1_derniere_validee.json
    │   └── run_AAAAMMJJ_HHMMSS/
    │       ├── P1_manifest.json
    │       ├── P1_parite.json
    │       └── ...
    └── P2/ ...
```

### Code du projet, dans les archives puis sur GitHub

| Catégorie demandée | Emplacement | Remarque |
|---|---|---|
| Notebooks | `notebooks/` | |
| Modules réutilisables | `src/rag/`, `src/agentic/`, `src/app/` | `src/rag/` est gelé |
| Scripts | `scripts/` | |
| Tests | `tests/` | `test_p1.py`, `test_p2.py`, ... |
| Documentation | `docs/` | |
| Configurations | `configs/resultats_attendus.json` | Les réglages de l'agent restent dans `src/agentic/config.py`, ceux du RAG dans `data/rag/` : ils sont importés ou contrôlés par empreinte |
| Données documentaires | `data/rag/` | Privées, exclues de Git |
| Données SQL | `sql/` | Emplacement de la V2, conservé : le code importe `sql/creer_base.py` |
| Datasets et mesures | `evaluation/` | Emplacement de la V2, conservé pour la même raison |
| Archives | Drive, `archives/` | Jamais dans Git |

L'ancien projet `projet-qcm-rag/` reste intact et n'est jamais recopié. Ses fichiers gelés gardent leurs noms, par exemple `results/nb05/rapport_d07.json`.

## 2. Noms des fichiers

| Type | Règle | Exemple |
|---|---|---|
| Notebook | `PX_colab.ipynb` | `P3_colab.ipynb` |
| Notebook exécuté | `PX_colab_execution.ipynb`, dans son exécution | `P2_colab_execution.ipynb` |
| Documentation | `PX.md` | `P3.md` |
| Archive | `DB-Learning-Agentic-RAG_PX.zip` | `DB-Learning-Agentic-RAG_P3.zip` |
| Résultat | `PX_` puis un nom explicite | `P3_recherches.json` |
| Exécution | `run_AAAAMMJJ_HHMMSS`, en temps universel (UTC) | `run_20261224_120000` |
| Manifeste | `PX_manifest.json` | `P5_manifest.json` |

UTC est l'heure des machines Colab. À Paris et à Tunis, il faut ajouter une heure en décembre.

**Zone de travail et zone permanente.** Les scripts écrivent dans `results/p3/recherches.json` (minuscules, zone de travail). La sauvegarde en fait `results/P3/run_.../P3_recherches.json`. Les scripts déjà validés, comme `bilan_p2.py`, n'ont donc pas besoin d'être modifiés.

Exception conservée : `docs/p1_resultats_colab.json` garde sa minuscule, car le notebook P1 validé le lit sous ce nom.

## 3. Cycle d'une exécution

| Étape | Appel | Effet |
|---|---|---|
| Ouvrir | `ouvrir_execution("P3", PROJET, PERMANENT, python=PY)` | Crée une exécution, ou reprend la dernière si elle n'est pas validée |
| Étape coûteuse | `with execution.etape("8.2 ..."):` | Sauvegarde chaque minute, puis à la fin, même après une erreur |
| Tests | `execution.tests("tests/test_p3.py", python=PY)` | Enregistre `P3_tests.log` et le nombre réel de réussites |
| Sauvegarder | `execution.sauvegarder("9 Bilan")` | Copie ce qui a changé, contrôle les copies, affiche les chemins |
| Notebook exécuté | `execution.joindre(chemin)` | Ajoute une copie du notebook |
| Terminer | `execution.terminer(validable=True)` | Clôt et liste les fichiers manquants |
| Valider | `valider(PERMANENT, "P3", execution.identifiant, par="...")` | **Décision humaine.** Fige l'exécution et met à jour `P3_derniere_validee.json` |

Statuts : `en_cours`, `terminee`, `validee`.

- **Après une coupure de Colab :** relancer le notebook depuis le début. Les fichiers sauvegardés reviennent dans la zone de travail et les scripts ne refont pas les appels déjà payés. Au pire, la dernière minute est perdue.
- **Exécution validée :** elle n'est plus modifiable. Recommencer demande `nouvelle=True`, ce qui refait les appels à Groq et à Tavily.
- **Dernière exécution validée :** `derniere_validee(PERMANENT, "P3")`, ou le fichier `P3_derniere_validee.json`.
- **Vue d'ensemble :** `etat(PERMANENT)`.
- **Besoin d'un résultat d'une autre phase :** `restaurer_validee(PERMANENT, "P4", PROJET, "evaluation/jeux/manifeste.json")`.

## 4. Manifeste

| Champ | Contenu |
|---|---|
| `phase`, `execution`, `date`, `statut`, `validable`, `validation` | Identité et état |
| `environnement` | Lieu, système, Python, SQLite, versions installées des paquets de `requirements.txt` |
| `configuration` | Réglages transmis par le notebook |
| `empreintes_references` | SHA-256 du code et des données dont dépend le résultat |
| `fichiers` | Nom, origine, rôle, taille, SHA-256 |
| `fichiers_manquants`, `fichiers_exclus` | Ce qui est attendu et absent, ce qui n'a pas été copié et pourquoi |
| `tests` | Réussites, échecs, durée, lus dans la sortie de pytest |
| `sessions` | Une entrée par session Colab, avec les requêtes et tokens Groq par modèle |

Une information inconnue vaut `null` ou figure dans `informations_absentes`. Un fichier qui contient une clé API n'est pas copié. Un fichier de plus de 20 Mo non plus : les index et les modèles restent à leur place.

## 5. Journal Groq commun

`results/quota_groq.jsonl` réunit les appels de toutes les phases. Il est lu à l'ouverture et complété à chaque sauvegarde. Un appel n'est ni perdu, ni compté deux fois.

**Limite :** deux notebooks ouverts en même temps ne voient leurs appels respectifs qu'à la sauvegarde suivante. Ne pas lancer deux séries Groq en parallèle.

## 6. Inventaire de P1 et P2

« Drive, ancien dossier » désigne `MyDrive/DB-Learning-Agentic-RAG_resultats/`. Son contenu n'a pas pu être consulté pour écrire ce document : le notebook d'organisation indique ce qui s'y trouve vraiment.

### P1, validée

| Fichier | Rôle | Nom après rangement | Source et présence |
|---|---|---|---|
| Notebook exécuté | Sorties d'origine | `P1_colab_execution.ipynb` | Présent, copie intacte |
| `p1/empreintes.json` | Contrôle SHA-256 | `P1_empreintes.json` | Attendu dans l'ancien dossier Drive |
| `p1/parite.json` | Parité T1 à T5 | `P1_parite.json` | Attendu dans l'ancien dossier Drive |
| `p1/quotas.json` | Limites Groq | `P1_quotas.json` | Attendu dans l'ancien dossier Drive |
| `p1/tool_calling_qwen3.8-27b.jsonl` | Huit épreuves | `P1_tool_calling_qwen3.8-27b.jsonl` | Attendu dans l'ancien dossier Drive |
| `quota_groq.jsonl` | Appels Groq | `results/quota_groq.jsonl` | Attendu dans l'ancien dossier Drive |
| `docs/p1_resultats_colab.json` | Valeurs transcrites du notebook exécuté | Nom inchangé | Présent |
| `P1_colab.ipynb`, `P1.md` | Notebook pédagogique et synthèse | Noms inchangés | Présents |
| `DB-Learning-Agentic-RAG_P1.zip` | Code | `archives/` | Présent |
| `rag_runtime.zip` | Données privées du RAG | `data/` | Présent |

Jamais enregistrés pendant P1, donc absents : tokens par jour du compte Groq, arguments des requêtes de l'épreuve 5.

### P2, validée

| Fichier | Rôle | Nom après rangement | Source et présence |
|---|---|---|---|
| `p2/bilan.json` | Critères et résultat de chaque test | `P2_bilan.json` | Attendu dans l'ancien dossier Drive, écrit par la cellule 8.1 |
| Notebook exécuté dans Colab | Sorties d'origine | `P2_colab_execution.ipynb` | Attendu sur Drive, absent des fichiers du projet |
| `docs/P2_resultats_colab.json` | Valeurs transcrites du message de validation | Nom inchangé | Présent |
| `P2_colab.ipynb`, `P2.md` | Notebook pédagogique et synthèse | Noms inchangés | Présents |
| `DB-Learning-Agentic-RAG_P2.zip` | Code et base SQLite | `archives/` | Présent |

Jamais enregistré pendant P2 : un fichier `P2_tests.log` séparé. Le détail de chaque test est dans `P2_bilan.json`, la durée totale dans le notebook exécuté.

## 7. Résultats attendus pour chaque phase

La liste contrôlée par la sauvegarde est dans `configs/resultats_attendus.json`. **P6 à P9 sont des prévisions, à ajuster au début de chaque phase.**

Pour toutes les phases : `PX_manifest.json`, `PX_tests.log` et `PX_colab_execution.ipynb`.

**P3, Web Retrieval** (4 crédits Tavily)

- [ ] `P3_recherches.json` : quatre recherches réelles

**P4, datasets et protocole** (aucun quota)

- [ ] `P4_validation.json` et `P4_validation.md`
- [ ] `P4_gel_test.json` : après relecture du TEST

**P5, Single Agent** (Groq et Tavily)

- [ ] `P5_integration.json` : vrais outils, LLM simulé
- [ ] `P5_essais_reels.jsonl` : régression Documents + SQL, scénarios, questions DEV
- [ ] `P5_trace.jsonl` : arguments et résultats de chaque appel

**P6, interface** (quota faible, prévision)

- [ ] Captures de l'interface en français et en anglais

**P7, évaluation** (Groq, la phase la plus coûteuse, prévision)

- [ ] `test/P7_S0.jsonl`, `test/P7_S1.jsonl`, `test/P7_S2.jsonl`
- [ ] `test/P7_mesures.json` et `test/P7_mesures.md`
- [ ] `test/P7_annotations.json`

**P8a, MCP** (quota faible, prévision)

- [ ] Parité entre SQL direct et SQL par MCP, latence, pannes

**P8b, Multi-Agent** (Groq, prévision, seulement si la phase est lancée)

- [ ] Résultats de S4

**P9, livraison** (aucun quota, prévision)

- [ ] Suite complète des tests sur un clone neuf

## 8. Limites

- Colab envoie les fichiers vers Drive en arrière-plan. Le contrôle porte sur la copie vue par Colab ; `drive.flush_and_unmount()` en fin de session attend l'envoi complet.
- Colab n'enregistre le notebook qu'à la sauvegarde. Faire **Ctrl+S** avant la cellule qui joint le notebook exécuté.
- Le contrôle des clés API reconnaît les clés Groq, Tavily et Hugging Face, et les clés présentes dans l'environnement. Il ne remplace pas la vigilance.

> **À retenir** — Un seul dossier permanent, un dossier par exécution, un manifeste qui dit ce qui a été fait. Rien n'est écrasé, et la validation reste une décision humaine.
