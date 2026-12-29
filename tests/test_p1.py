"""Tests gratuits de P1 : aucun appel à Groq, aucune donnée privée, aucun modèle à télécharger.

Le RAG est remplacé par 91 faux chunks, et Groq par un petit serveur HTTP local.
    python -m pytest tests -q
"""
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import numpy
import pytest

RACINE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RACINE / "scripts"), str(RACINE / "src")]
import rag_existant as rx  # noqa: E402
import test_tool_calling as tc  # noqa: E402
from agentic.budgets import BudgetAtteint, JournalQuota  # noqa: E402

tc.__test__ = False                      # script d'épreuves réelles : pytest ne doit pas le collecter
FAUSSE_CLE = "gsk_" + "x" * 30


# ------------------------------------------------------------------ transfert du RAG
@pytest.fixture
def drive(tmp_path, monkeypatch):
    """Faux dossier Drive, avec un vrai index Chroma construit par le code existant."""
    from rag.index import chroma_construire, fermer
    source = tmp_path / "projet-qcm-rag"
    chunks = [{"chunk_id": f"c_{i:03d}", "texte": f"texte {i}", "document": "d", "doc_id": "d", "langue": "fr", "fichier": "f.pdf",
               "pages": [1], "pages_imprimees": [1], "section": "s", "chapitre": "1"} for i in range(91)]
    contenus = {r: "{}" for r in rx.EMPREINTES_DONNEES}
    contenus["data/rag/chunks.jsonl"] = "\n".join(json.dumps(c) for c in chunks)
    contenus[rx.FICHE_EMBEDDINGS] = json.dumps({"revision": rx.REVISION_BGE_M3})
    for relatif, texte in contenus.items():
        (source / relatif).parent.mkdir(parents=True, exist_ok=True)
        (source / relatif).write_text(texte, encoding="utf-8")
    vecteurs = numpy.random.default_rng(0).normal(size=(91, 1024))
    base = chroma_construire(vecteurs / numpy.linalg.norm(vecteurs, axis=1, keepdims=True), chunks, source / rx.DOSSIER_INDEX)
    fermer("chroma", base)
    (source / "test_protege").mkdir()
    (source / "test_protege" / "secret.json").write_text("{}")
    monkeypatch.setattr(rx, "EMPREINTES_DONNEES", {r: rx.sha256(source / r) for r in rx.EMPREINTES_DONNEES})
    projet = tmp_path / "projet"
    projet.mkdir()
    monkeypatch.setattr(rx, "RACINE", projet)
    return source


def test_aller_retour_du_zip(drive, tmp_path):
    avant = {f: rx.sha256(f) for f in drive.rglob("*") if f.is_file()}
    sortie = tmp_path / "rag.zip"
    assert rx.preparer(drive, sortie)
    assert not any("test_protege" in n for n in zipfile.ZipFile(sortie).namelist())
    assert {f: rx.sha256(f) for f in drive.rglob("*") if f.is_file()} == avant      # le Drive n'est jamais modifié
    assert rx.installer(sortie)
    bilan = rx.Bilan()
    rx.controler_donnees(rx.RACINE, bilan)
    assert bilan.conforme
    assert not rx.installer(sortie)                                                  # une 2e installation n'écrase rien


@pytest.mark.parametrize("defaut", ["modifie", "absent", "index_gpu", "secret", "chunk_en_moins"])
def test_zip_refuse_si_source_non_conforme(drive, tmp_path, monkeypatch, defaut):
    cible = drive / "data/rag/corpus_rag.json"
    if defaut == "modifie":
        cible.write_text('{"a": 1}')
    elif defaut == "absent":
        cible.unlink()
    elif defaut == "index_gpu":
        monkeypatch.setattr(rx, "SHA_CHROMA_GPU", rx.sha256(drive / rx.DOSSIER_INDEX / "chroma.sqlite3"))
    elif defaut == "secret":
        f = drive / rx.FICHIERS_OPTIONNELS[3]
        f.parent.mkdir(parents=True)
        f.write_text(FAUSSE_CLE)
    else:
        with sqlite3.connect(drive / rx.DOSSIER_INDEX / "chroma.sqlite3") as cx:
            cx.execute("DELETE FROM embeddings WHERE embedding_id = 'c_000'")
        cx.close()
    assert not rx.preparer(drive, tmp_path / "rag.zip")
    assert not (tmp_path / "rag.zip").exists()


def test_zip_altere_ou_dangereux_refuse(drive, tmp_path):
    sortie = tmp_path / "rag.zip"
    assert rx.preparer(drive, sortie)
    for nom, contenu in (("data/rag/ajout.json", "x"), ("../evasion.txt", "x")):
        copie = tmp_path / "copie.zip"
        copie.write_bytes(sortie.read_bytes())
        with zipfile.ZipFile(copie, "a") as z:
            z.writestr(nom, contenu)
        assert not rx.installer(copie)
    assert not (rx.RACINE / "data").exists() and not (tmp_path / "evasion.txt").exists()


def test_code_rag_gele():
    for relatif, attendu in rx.EMPREINTES_CODE.items():
        assert hashlib.sha256((RACINE / relatif).read_bytes()).hexdigest() == attendu, relatif


def test_comparaison_t1():
    _, ids, scores = rx.REFERENCE_T["T1"]
    contexte = [{"chunk_id": i, "score_dense": s} for i, s in zip(ids, scores)]
    assert rx.comparer(contexte, ids, scores)[0]
    assert not rx.comparer(contexte[::-1], ids, scores)[0]                           # l'ordre compte
    assert not rx.comparer([{**c, "score_dense": c["score_dense"] + 0.01} for c in contexte], ids, scores)[0]


# ------------------------------------------------------------------ budget
def test_budget_jour_minute_et_glissement(tmp_path):
    t = [1_000_000.0]
    j = JournalQuota(tmp_path / "q.jsonl", horloge=lambda: t[0], attendre=lambda s: t.__setitem__(0, t[0] + s))
    j.enregistrer("m", 7_000)
    assert j.autoriser("m", 2_000) >= 60                                             # attend que la minute se libère
    with pytest.raises(BudgetAtteint):
        j.autoriser("m", 9_000)                                                      # plus grand que la limite par minute
    j.enregistrer("m", 172_000)                                                      # total 179 000
    j.autoriser("autre", 2_000)                                                      # quotas séparés par modèle
    t[0] += 120
    with pytest.raises(BudgetAtteint):
        j.autoriser("m", 2_000)                                                      # 181 000 > 180 000 : arrêt avant l'appel
    t[0] += 86_400
    assert j.autoriser("m", 2_000) == 0


# ------------------------------------------------------------------ faux Groq, vraie bibliothèque langchain-groq
def appel(outil, requete):
    return {"tool_calls": [{"id": "a", "type": "function", "function": {"name": outil, "arguments": json.dumps({"query": requete})}}]}


BON_SQL = ("SELECT n.nom, AVG(t.score) FROM notions n JOIN exercices e USING(id_notion) "
           "JOIN tentatives t USING(id_exercice) GROUP BY n.nom")


def bon_modele(corps):
    """Réponses d'un modèle qui réussit tout."""
    messages = corps["messages"]
    question = next(m["content"] for m in messages if m["role"] == "user")
    observations = [m["content"] for m in messages if m["role"] == "tool"]
    if corps.get("response_format"):
        return {"content": '{"verdict": "a_corriger", "problemes": ["date inventée"]}'}
    if "Bonjour" in question:
        return {"content": "Bonjour !"}
    if "clé primaire" in question:
        return appel("search_documents", "clé primaire")
    if "PostgreSQL" in question:
        return appel("search_web", "PostgreSQL version")
    if "pour chaque notion" in question:
        return appel("query_sql", BON_SQL)
    if "noms des notions" in question:
        return appel("query_sql", "SELECT nom FROM notions")
    if len(observations) == 0:
        return appel("query_sql", BON_SQL)
    if len(observations) == 1:
        return appel("search_documents", "entité faible")
    return {"content": "La notion la plus faible est l'entité faible [S-646e6c38]. Elle dépend d'une autre entité [D19]."}


@pytest.fixture
def groq_local(tmp_path, monkeypatch):
    """Sert /models et /chat/completions ; état modifiable : comportement du modèle et pannes à simuler."""
    etat = {"modele": bon_modele, "pannes": [], "corps": []}

    class Serveur(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def envoyer(self, code, objet, **entetes):
            donnees = json.dumps(objet).encode()
            self.send_response(code)
            limites = {"x-ratelimit-limit-requests": "100", "x-ratelimit-limit-tokens": "8000"}
            for k, v in {"content-type": "application/json", "content-length": str(len(donnees)), **limites, **entetes}.items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(donnees)

        def do_GET(self):
            self.envoyer(200, {"data": [{"id": tc.QWEN}]})

        def do_POST(self):
            corps = json.loads(self.rfile.read(int(self.headers["content-length"])))
            etat["corps"].append(corps)
            if etat["pannes"]:
                code, objet, entetes = etat["pannes"].pop(0)
                return self.envoyer(code, objet, **entetes)
            message = {"role": "assistant", "content": None, **etat["modele"](corps)}
            self.envoyer(200, {"id": "x", "object": "chat.completion", "created": 0, "model": corps["model"],
                               "choices": [{"index": 0, "finish_reason": "stop", "message": message}],
                               "usage": {"prompt_tokens": 90, "completion_tokens": 10, "total_tokens": 100}})

    serveur = HTTPServer(("127.0.0.1", 0), Serveur)
    threading.Thread(target=serveur.serve_forever, daemon=True).start()
    monkeypatch.setenv("GROQ_API_BASE", f"http://127.0.0.1:{serveur.server_port}")
    monkeypatch.setenv("GROQ_API_KEY", FAUSSE_CLE)
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    monkeypatch.setattr(tc, "RACINE", tmp_path)
    monkeypatch.setattr(sys, "argv", ["test_tool_calling.py"])
    # Pas d'attente réelle dans les tests : la limite par minute est testée à part
    monkeypatch.setattr(tc, "JournalQuota", lambda f: JournalQuota(f, requetes_minute=1000, tokens_minute=10**6,
                                                                   tokens_jour=10**7, requetes_jour=1000, attendre=lambda s: None))
    yield etat
    serveur.shutdown()


def resultats(tmp_path):
    f = tmp_path / "results/p1/tool_calling_qwen3.8-27b.jsonl"
    return [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines()]


def test_epreuves_bon_modele(groq_local, tmp_path):
    assert tc.main() == 0
    lignes = resultats(tmp_path)
    assert [l["reussi"] for l in lignes] == [True] * 8
    assert sum(l["appels"] for l in lignes) == 10
    premier = groq_local["corps"][0]
    assert premier["parallel_tool_calls"] is False and premier["reasoning_effort"] == "none"
    assert len(premier["tools"]) == 3
    assert FAUSSE_CLE not in (tmp_path / "results/p1/tool_calling_qwen3.8-27b.jsonl").read_text(encoding="utf-8")
    nb = len(groq_local["corps"])
    assert tc.main() == 0 and len(groq_local["corps"]) == nb                         # relance : aucun nouvel appel


def test_epreuves_modele_sans_outils(groq_local, tmp_path):
    groq_local["modele"] = lambda corps: {"content": "Je ne sais pas."}
    assert tc.main() == 1
    assert {l["epreuve"] for l in resultats(tmp_path) if l["reussi"]} == {4}          # seule la salutation réussit


def test_epreuves_pannes(groq_local, tmp_path):
    groq_local["pannes"] = [(429, {"error": {"message": "TPM"}}, {"retry-after": "2"}),   # attente, puis nouvel essai
                            (500, {"error": {"message": "panne"}}, {})]                   # panne : épreuve 1 non jugée
    assert tc.main() == 1                                                            # l'épreuve en panne reste à juger
    assert resultats(tmp_path)[0]["reussi"] is None
    assert tc.main() == 0                                                            # la relance ne reprend qu'elle


def test_epreuves_appel_mal_forme_et_quota_du_jour(groq_local, tmp_path):
    groq_local["pannes"] = [(400, {"error": {"message": "bad", "code": "tool_use_failed"}}, {}),
                            (429, {"error": {"message": "tokens per day (TPD)"}}, {"retry-after": "3000"})]
    assert tc.main() == 1
    lignes = resultats(tmp_path)
    assert [l["reussi"] for l in lignes] == [False, None]                            # faute du modèle, puis arrêt propre


@pytest.mark.parametrize("sql", ["DELETE FROM notions", "SELECT 1; SELECT 2", "PRAGMA table_info(notions)",
                                 "WITH RECURSIVE r(n) AS (SELECT 1 UNION ALL SELECT n+1 FROM r) SELECT MAX(n) FROM r"])
def test_sql_du_modele_reste_inoffensif(sql):
    lignes, erreur = tc.executer_sql(sql)
    assert lignes is None and erreur


def test_quotas_sans_fuite_de_cle(groq_local, tmp_path):
    """Le script réel, lancé dans une copie du projet pour ne pas écrire dans results/."""
    copie = tmp_path / "copie"
    (copie / "src/agentic").mkdir(parents=True)
    (copie / "scripts").mkdir()
    shutil.copy(RACINE / "scripts/groq_quotas.py", copie / "scripts")
    shutil.copy(RACINE / "src/agentic/budgets.py", copie / "src/agentic")
    r = subprocess.run([sys.executable, str(copie / "scripts/groq_quotas.py"), "--sonde"], capture_output=True, text=True,
                       encoding="utf-8", env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    assert r.returncode == 0, r.stderr
    texte = (copie / "results/p1/quotas.json").read_text(encoding="utf-8")
    assert json.loads(texte)["modeles"][tc.QWEN]["limites"]["x-ratelimit-limit-tokens"] == "8000"
    assert FAUSSE_CLE not in r.stdout + r.stderr + texte
