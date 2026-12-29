# DB Learning AI : assistant Agentic RAG multi-sources

[English](README.md) | **Français**

Un agent répond à des questions sur les bases de données. Il choisit lui-même entre trois sources, les combine, vérifie sa réponse et cite ses preuves.

| Source | Contenu | Outil |
|---|---|---|
| Documents | Deux livres de cours, 91 passages indexés | `search_documents` |
| SQL | Suivi d'apprentissage fictif : 12 notions, 30 exercices, 150 tentatives | `query_sql`, lecture seule |
| Web | Documentation officielle, 8 domaines autorisés | `search_web` |

Ce projet fait évoluer le RAG classique [DB Learning RAG Assistant](https://github.com/khouloudlassoued-sys/DB-Learning-RAG-Assistant). Le retriever, l'index et le modèle de langage de ce premier projet sont repris sans modification.

> Projet universitaire, module *Prompt Engineering & Agentic IA*, Dr Ing. Rihab Laajili, année 2026/2027.

## Architecture

```mermaid
flowchart TD
  U["Question, interface Streamlit"] --> E["entree<br/>question vide ou trop longue"]
  E --> A["agent<br/>le LLM choisit un outil ou rédige"]
  A -->|"appel d'outil"| O["outils<br/>Documents, SQL ou Web"]
  O -->|"preuves"| A
  A -->|"réponse candidate"| V["verifier<br/>contrôles Python, puis Critic"]
  V -->|"une correction au plus"| A
  V --> F["finaliser<br/>réponse citée, partielle ou abstention"]
  A -->|"budget ou quota atteint"| F
```

Le LLM décide des recherches et rédige. Python applique les limites, contrôle les citations et arrête l'agent. Technologies : LangChain, LangGraph, Groq (`qwen/qwen3.8-27b`), ChromaDB, bge-m3, SQLite, Tavily, Streamlit.

## État

| Partie | État |
|---|---|
| RAG classique, réutilisé | Terminé |
| Trois outils, Single Agent, interface | Réalisés, essayés avec le vrai modèle et validés |
| Comparaison RAG classique / Agentic RAG | Mesurée sur 16 questions et validée (P7) |
| Bonus MCP : outil SQL servi par un serveur séparé | Validé, avec une question réelle (P8a) |
| Bonus Multi-Agent | Validé sur quatre questions de développement : conforme, mais 1,7 fois plus de tokens (P8b) |

Le détail, exigence par exigence, est dans [docs/MATRICE_CONFORMITE.md](docs/MATRICE_CONFORMITE.md).

## Installation

Il faut **Python 3.13** et environ 5 Go d'espace disque, dont 2,3 Go pour le modèle bge-m3, téléchargé au premier lancement.

**Windows (PowerShell)**

```powershell
git clone https://github.com/khouloudlassoued-sys/DB-Learning-Agentic-RAG.git
cd DB-Learning-Agentic-RAG
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install torch==2.14.1 --index-url https://download.pytorch.org/whl/cpu
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

**Linux**

```bash
git clone https://github.com/khouloudlassoued-sys/DB-Learning-Agentic-RAG.git
cd DB-Learning-Agentic-RAG
python3.13 -m venv .venv
.venv/bin/python -m pip install torch==2.14.1 --index-url https://download.pytorch.org/whl/cpu
.venv/bin/python -m pip install -r requirements.txt
```

Dans la suite, `python` désigne le Python de `.venv`.

### Données du cours

Les dossiers `data/` et `results/` sont absents du dépôt, par choix. Git les ignore. `data/` contient les passages du cours et leur index, `results/` contient les journaux d'exécution et le texte brut de pages Web.

| Élément | Dans le dépôt | Comment l'obtenir |
|---|---|---|
| Base SQLite | Oui, `sql/suivi_apprentissage.sqlite` | `python sql/creer_base.py` la contrôle, ou la recrée si le fichier manque |
| Passages du cours et index | Non | `rag_runtime.zip`, transmis à l'enseignante par un lien privé |
| Les deux livres (PDF) | Non | Sites officiels : [Rigaux](https://rigaux.github.io/sql/), [Watt et Eng](https://opentextbc.ca/dbdesign01/) |
| Modèle bge-m3 | Non | Téléchargé au premier lancement |
| Résumés des résultats | Oui, `docs/resultats/` | Rien à faire |

**Avec `rag_runtime.zip`**, placer le fichier à la racine du projet, puis lancer ces commandes. La première crée `data/` et `results/`, la seconde contrôle les empreintes.

```bash
python scripts/rag_existant.py installer --zip rag_runtime.zip
python scripts/rag_existant.py verifier
```

**Sans ce fichier, le projet démarre quand même** : la base SQL, la recherche Web, la simulation et les tests fonctionnent, et l'interface signale que le cours est absent. S0 et S1, qui utilisent seulement le cours, ne fonctionnent alors qu'en simulation. Les quelques tests qui ont besoin de ces données sont ignorés.

**Reconstruire l'index depuis les livres** est possible avec les notebooks du [premier projet](https://github.com/khouloudlassoued-sys/DB-Learning-RAG-Assistant#6-prepare-the-local-resources), de NB00 à NB07. Il faut ensuite copier le dossier `data/rag/` obtenu, sans remplacer `src/rag/`. Ce parcours n'a pas été testé du début à la fin. NB07 appelle l'API Groq. Les fichiers reconstruits peuvent avoir d'autres empreintes, et `verifier` signale alors des erreurs. Seul `rag_runtime.zip` donne exactement l'index utilisé pour les résultats ci-dessous.

### Clés API

Copier `.env.example` sous le nom `.env`, puis y coller une clé [Groq](https://console.groq.com) et une clé [Tavily](https://app.tavily.com). Ces deux services ont une offre gratuite. Le fichier `.env` est ignoré par Git.

## Utilisation

| Commande | Effet | Clé nécessaire |
|---|---|---|
| `python scripts/lancer_interface.py --simulation` | Interface avec le choix de l'architecture et des réponses écrites à l'avance | Aucune |
| `python scripts/lancer_interface.py` | Même interface, systèmes réels | Groq et Tavily |
| `python scripts/lancer_interface.py --p6` | Interface de P6, sans le choix de l'architecture | Groq et Tavily |
| `python scripts/lancer_interface.py --classique` | RAG d'origine, pour comparer | Groq |
| `python scripts/lancer_interface_mcp.py --simulation` | Même interface, outil SQL servi par un serveur MCP | Aucune |
| `python -m pytest -q` | Tous les tests | Aucune |
| `python sql/creer_base.py` | Crée ou contrôle la base SQL | Aucune |

L'interface s'ouvre à l'adresse <http://localhost:8501>. Ctrl+C l'arrête. Au tout premier lancement sur un ordinateur, Streamlit peut demander une adresse e-mail dans le terminal : la laisser vide et appuyer sur Entrée.

La barre latérale permet de choisir l'architecture. S2 est sélectionnée au départ, et chaque architecture garde sa propre conversation.

| Code | Architecture | Sources |
|---|---|---|
| S0 | RAG classique | Documents |
| S1 | Single Agent | Documents |
| S2 | Single Agent | Documents, SQL, Web |
| S3 | Single Agent, SQL servi par MCP | Documents, SQL, Web |
| S4 | Multi-Agent : superviseur et trois spécialistes | Documents, SQL, Web |

La page avec ce choix est testée en simulation : les cinq architectures sous Linux, S3 et S4 aussi sous Windows, avec une question chacune. Elle n'a pas été essayée avec les services réels : voir [docs/INTERFACE_ARCHITECTURES.md](docs/INTERFACE_ARCHITECTURES.md).

Exemples de questions :

- *What is a multivalued attribute? Give the example used in the course.* (Documents)
- *How many exercises are there of each type?* (SQL)
- *Quelle notion l'étudiant E08 maîtrise-t-il le moins ? Explique-la d'après le cours.* (SQL et Documents)

### Google Colab

Les notebooks `notebooks/P1_colab.ipynb` à `P9_colab.ipynb` détaillent chaque phase. Ils lisent les archives et les données dans `MyDrive/DB-Learning-Agentic-RAG/`, selon [docs/PROJECT_STRUCTURE.md](docs/PROJECT_STRUCTURE.md). Les clés se placent dans les secrets Colab `GROQ_API_KEY` et `TAVILY_API_KEY`.

## Base de données SQL

`notions` (1) — (N) `exercices` (1) — (N) `tentatives`, avec clés étrangères. Le schéma est dans `sql/schema.sql` et l'alimentation dans `sql/creer_base.py`. Les données sont fictives et reproductibles : la graine est fixe et l'empreinte du contenu est contrôlée.

## Organisation

| Dossier | Contenu |
|---|---|
| `src/rag/` | RAG d'origine, figé et contrôlé par empreintes |
| `src/agentic/` | Outils, graphe, vérification, garde-fous, budgets, trace |
| `src/app/` | Interface d'origine et interface des cinq architectures |
| `sql/` | Schéma, script d'alimentation, base |
| `evaluation/` | Questions, exécution, métriques, annotation sans le nom des systèmes |
| `scripts/`, `tests/` | Commandes et tests automatiques |
| `notebooks/` | Une étape du projet par notebook, avec ses résultats |
| `docs/` | Synthèse de chaque phase, conformité, licences, démonstration |

## Résultats

Trois systèmes ont répondu au même jeu de test, une fois par question. S0 est le RAG classique, S1 l'agent limité aux documents, S2 l'agent avec les trois sources.

| 6 questions documentaires | S0 | S1 | S2 |
|---|---:|---:|---:|
| Tâches réussies | 6 sur 6 | 3 sur 6 | 3 sur 6 |
| Fidélité aux sources, de 0 à 1 | 1,00 | 0,89 | 0,89 |
| Tokens par question | 2 758 | 7 030 | 7 803 |

| 10 questions SQL, Web ou mixtes | S0 | S2 |
|---|---:|---:|
| Réponses complètes | 0 sur 10 | 8 sur 10 |
| Réponses partielles | 1 sur 10 | 1 sur 10 |
| Tokens par question | 2 656 | 7 316 |

**Sur le cours seul, le RAG classique est plus fidèle et moins cher. L'agent devient utile quand la question demande une autre source.** Les notes ont été proposées par une IA, puis relues et validées. Seize questions ne permettent pas de conclusion statistique.

### Outil SQL par MCP

Le même outil SQL peut être servi par un serveur MCP, sans changer l'agent. 31 requêtes sur 31 donnent le même résultat qu'en accès direct. Une question réelle a coûté 3 appels et 3 817 tokens, comme en accès direct. MCP apporte l'interopérabilité, pas une meilleure réponse. Détails : [docs/P8a.md](docs/P8a.md).

### Multi-Agent

Un superviseur délègue à trois agents spécialisés : Documents, SQL et Web. Sur quatre questions de développement, il est conforme comme l'agent unique, avec 33 appels contre 15 et 53 778 tokens contre 32 263. Aucun gain de qualité n'est démontré, et ces quatre questions ne permettent pas de généraliser. Détails et défauts observés : [docs/P8b.md](docs/P8b.md).

### Essais avant la mesure finale

| Essais | Résultat |
|---|---|
| Contrôles automatiques, 16 essais retenus | 16 conformes |
| Questions de développement | 8 sur 8 conformes, 8 589 tokens par question en moyenne |

Ces contrôles d'avant la mesure portent sur les outils, le statut et les citations. **Ils ne mesurent pas l'exactitude.** Une question réelle posée dans l'interface a reçu une réponse fausse, signalée comme partielle : voir [docs/P6.md](docs/P6.md). Les chiffres par essai sont dans `docs/resultats/`.

## Limites

- Le modèle est en version *preview* chez Groq et peut être retiré.
- L'offre gratuite limite l'agent à 8 000 tokens par minute : une question peut demander une à trois minutes d'attente.
- Le corpus est petit et le jeu d'évaluation compte 16 questions.
- Le contrôle de langue peut refuser une réponse en anglais qui contient des noms français accentués.
- La mémoire de conversation disparaît à la fermeture de la page.

## Licences et outils utilisés

Le code de ce projet est sous [licence MIT](LICENSE). Cette licence ne couvre que notre propre code. Les livres, leurs extraits, les pages Web, les modèles et les bibliothèques gardent leurs propres licences : voir [LICENCES.md](LICENCES.md). Les notes de l'évaluation ont été proposées par une IA, puis relues et validées : voir [docs/annotation_p7/](docs/annotation_p7/README.md).

Dépôt : [@khouloudlassoued-sys](https://github.com/khouloudlassoued-sys)
