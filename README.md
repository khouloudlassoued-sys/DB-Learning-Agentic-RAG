# DB Learning AI: multi-source Agentic RAG assistant

**English** | [Français](README.fr.md)

An agent answers questions about databases. It chooses between three sources by itself, combines them, checks its answer and cites its evidence.

| Source | Content | Tool |
|---|---|---|
| Documents | Two course books, 91 indexed passages | `search_documents` |
| SQL | Fictional learning records: 12 concepts, 30 exercises, 150 attempts | `query_sql`, read-only |
| Web | Official documentation, 8 allowed domains | `search_web` |

This project extends the classic RAG [DB Learning RAG Assistant](https://github.com/khouloudlassoued-sys/DB-Learning-RAG-Assistant). The retriever, the index and the language model of that first project are reused without changes.

> University project, course *Prompt Engineering & Agentic IA*, Dr Ing. Rihab Laajili, academic year 2026/2027.

The interface is available in French and English. The notebooks and the files in `docs/` are in French.

## Architecture

```mermaid
flowchart TD
  U["Question, Streamlit interface"] --> E["entree (input)<br/>empty or too long question"]
  E --> A["agent<br/>the LLM chooses a tool or writes"]
  A -->|"tool call"| O["outils (tools)<br/>Documents, SQL or Web"]
  O -->|"evidence"| A
  A -->|"candidate answer"| V["verifier (check)<br/>Python checks, then Critic"]
  V -->|"at most one correction"| A
  V --> F["finaliser (finish)<br/>cited answer, partial answer or abstention"]
  A -->|"budget or quota reached"| F
```

The LLM decides which searches to run and writes the answer. Python applies the limits, checks the citations and stops the agent. Technologies: LangChain, LangGraph, Groq (`qwen/qwen3.8-27b`), ChromaDB, bge-m3, SQLite, Tavily, Streamlit.

## Status

| Part | Status |
|---|---|
| Classic RAG, reused | Done |
| Three tools, Single Agent, interface | Built, tried with the real model and validated |
| Classic RAG / Agentic RAG comparison | Measured on 16 questions and validated (P7) |
| MCP bonus: SQL tool served by a separate server | Validated, with one real question (P8a) |
| Multi-Agent bonus | Validated on four development questions: compliant, but 1.7 times more tokens (P8b) |

The details, requirement by requirement, are in [docs/MATRICE_CONFORMITE.md](docs/MATRICE_CONFORMITE.md).

## Installation

You need **Python 3.13** and about 5 GB of disk space, including 2.3 GB for the bge-m3 model, downloaded at the first launch.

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

Below, `python` means the Python of `.venv`.

### Course data

The `data/` and `results/` folders are absent from the repository on purpose. Git ignores them. `data/` holds the course passages and their index, `results/` holds the run logs and the raw text of Web pages.

| Item | In the repository | How to get it |
|---|---|---|
| SQLite database | Yes, `sql/suivi_apprentissage.sqlite` | `python sql/creer_base.py` checks it, or creates it again if the file is missing |
| Course passages and index | No | `rag_runtime.zip`, sent to the teacher through a private link |
| The two books (PDF) | No | Official sites: [Rigaux](https://rigaux.github.io/sql/), [Watt and Eng](https://opentextbc.ca/dbdesign01/) |
| bge-m3 model | No | Downloaded at the first launch |
| Result summaries | Yes, `docs/resultats/` | Nothing to do |

**With `rag_runtime.zip`**, put the file at the root of the project, then run these commands. The first one creates `data/` and `results/`, the second one checks the fingerprints.

```bash
python scripts/rag_existant.py installer --zip rag_runtime.zip
python scripts/rag_existant.py verifier
```

**Without this file, the project still starts**: the SQL database, the Web search, the simulation and the tests work, and the interface reports that the course is missing. S0 and S1, which only use the course, then work in simulation only. The few tests that need these data are skipped.

**Rebuilding the index from the books** is possible with the notebooks of the [first project](https://github.com/khouloudlassoued-sys/DB-Learning-RAG-Assistant#6-prepare-the-local-resources), NB00 to NB07. Then copy the `data/rag/` folder that they produce, without replacing `src/rag/`. This path has not been tested from start to finish. NB07 calls the Groq API. The rebuilt files can have different fingerprints, and `verifier` then reports errors. Only `rag_runtime.zip` gives exactly the index used for the results below.

### API keys

Copy `.env.example` to a file named `.env`, then paste a [Groq](https://console.groq.com) key and a [Tavily](https://app.tavily.com) key into it. Both services have a free plan. Git ignores the `.env` file.

## Usage

| Command | Effect | Key needed |
|---|---|---|
| `python scripts/lancer_interface.py --simulation` | Interface with the architecture selector and answers written in advance | None |
| `python scripts/lancer_interface.py` | Same interface, real systems | Groq and Tavily |
| `python scripts/lancer_interface.py --p6` | P6 interface, without the architecture selector | Groq and Tavily |
| `python scripts/lancer_interface.py --classique` | Original RAG, for comparison | Groq |
| `python scripts/lancer_interface_mcp.py --simulation` | Same interface, SQL tool served by an MCP server | None |
| `python -m pytest -q` | All tests | None |
| `python sql/creer_base.py` | Creates or checks the SQL database | None |

The interface opens at <http://localhost:8501>. Ctrl+C stops it. At the very first launch on a computer, Streamlit may ask for an email address in the terminal: leave it empty and press Enter.

Choose the architecture in the sidebar. S2 is selected at the start, and each architecture keeps its own conversation.

| Code | Architecture | Sources |
|---|---|---|
| S0 | Classic RAG | Documents |
| S1 | Single Agent | Documents |
| S2 | Single Agent | Documents, SQL, Web |
| S3 | Single Agent, SQL served through MCP | Documents, SQL, Web |
| S4 | Multi-Agent: a supervisor and three specialists | Documents, SQL, Web |

The page with this selector is tested in simulation: all five architectures on Linux, and S3 and S4 on Windows too, with one question each. It has not been tried with the real services: see [docs/INTERFACE_ARCHITECTURES.md](docs/INTERFACE_ARCHITECTURES.md).

Example questions:

- *What is a multivalued attribute? Give the example used in the course.* (Documents)
- *How many exercises are there of each type?* (SQL)
- *Quelle notion l'étudiant E08 maîtrise-t-il le moins ? Explique-la d'après le cours.* (SQL and Documents. In English: which concept does student E08 master the least? Explain it using the course.)

### Google Colab

The notebooks `notebooks/P1_colab.ipynb` to `P9_colab.ipynb` describe each phase in detail. They read the archives and the data in `MyDrive/DB-Learning-Agentic-RAG/`, as described in [docs/PROJECT_STRUCTURE.md](docs/PROJECT_STRUCTURE.md). Put the keys in the Colab secrets `GROQ_API_KEY` and `TAVILY_API_KEY`.

## SQL database

`notions` (1) — (N) `exercices` (1) — (N) `tentatives` (concepts, exercises, attempts), with foreign keys. The schema is in `sql/schema.sql` and the data script in `sql/creer_base.py`. The data are fictional and reproducible: the seed is fixed and the fingerprint of the content is checked.

## Organization

| Folder | Content |
|---|---|
| `src/rag/` | Original RAG, frozen and checked with fingerprints |
| `src/agentic/` | Tools, graph, verification, guardrails, budgets, trace |
| `src/app/` | Original interface and interface of the five architectures |
| `sql/` | Schema, data script, database |
| `evaluation/` | Questions, runs, metrics, annotation without the system names |
| `scripts/`, `tests/` | Commands and automatic tests |
| `notebooks/` | One project step per notebook, with its results |
| `docs/` | Summary of each phase, compliance, licenses, demonstration |

## Results

Three systems answered the same test set, once per question. S0 is the classic RAG, S1 the agent limited to the documents, S2 the agent with the three sources.

| 6 document questions | S0 | S1 | S2 |
|---|---:|---:|---:|
| Successful tasks | 6 of 6 | 3 of 6 | 3 of 6 |
| Faithfulness to the sources, from 0 to 1 | 1.00 | 0.89 | 0.89 |
| Tokens per question | 2,758 | 7,030 | 7,803 |

| 10 SQL, Web or mixed questions | S0 | S2 |
|---|---:|---:|
| Complete answers | 0 of 10 | 8 of 10 |
| Partial answers | 1 of 10 | 1 of 10 |
| Tokens per question | 2,656 | 7,316 |

**On the course alone, the classic RAG is more faithful and cheaper. The agent becomes useful when the question needs another source.** The scores were proposed by an AI, then reviewed and validated. Sixteen questions do not allow a statistical conclusion.

### SQL tool through MCP

The same SQL tool can be served by an MCP server, without changing the agent. 31 queries out of 31 give the same result as direct access. One real question cost 3 calls and 3,817 tokens, as with direct access. MCP brings interoperability, not a better answer. Details: [docs/P8a.md](docs/P8a.md).

### Multi-Agent

A supervisor delegates to three specialized agents: Documents, SQL and Web. On four development questions, it is compliant like the single agent, with 33 calls against 15 and 53,778 tokens against 32,263. No quality gain is shown, and these four questions do not allow a general conclusion. Details and observed defects: [docs/P8b.md](docs/P8b.md).

### Trials before the final measurement

| Trials | Result |
|---|---|
| Automatic checks, 16 trials kept | 16 compliant |
| Development questions | 8 of 8 compliant, 8,589 tokens per question on average |

These checks, made before the measurement, cover the tools, the status and the citations. **They do not measure accuracy.** One real question asked in the interface received a wrong answer, reported as partial: see [docs/P6.md](docs/P6.md). The figures for each trial are in `docs/resultats/`.

## Limitations

- The model is a *preview* version at Groq and may be withdrawn.
- The free plan limits the agent to 8,000 tokens per minute: a question may take one to three minutes of waiting.
- The corpus is small and the evaluation set has 16 questions.
- The language check may reject an English answer that contains accented French names.
- The conversation memory disappears when the page is closed.

## Licenses and tools used

The code of this project is under the [MIT license](LICENSE). This license covers only our own code. The books, their excerpts, the Web pages, the models and the libraries keep their own licenses: see [LICENCES.md](LICENCES.md). The evaluation scores were proposed by an AI, then reviewed and validated: see [docs/annotation_p7/](docs/annotation_p7/README.md).

Repository: [@khouloudlassoued-sys](https://github.com/khouloudlassoued-sys)
