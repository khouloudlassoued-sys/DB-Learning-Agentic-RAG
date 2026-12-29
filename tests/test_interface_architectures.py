"""Tests gratuits du sélecteur d'architecture. Moteurs, contrôles, base SQL et serveur MCP réels ; LLM, passages et Web simulés.

    python -m pytest tests/test_interface_architectures.py -q
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

RACINE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RACINE), str(RACINE / "src"), str(RACINE / "scripts")]
from agentic.graphe import AgentDBLearning  # noqa: E402
from agentic.multi_agent import LimitesMulti, MultiAgentDBLearning  # noqa: E402
from agentic.outils import pont_mcp  # noqa: E402
from agentic.simulation import FauxLLM, appel, faux_outils  # noqa: E402
from app import affichage_agentic as aff  # noqa: E402
from app import architectures as arch  # noqa: E402
from app import ressources_agentic as res  # noqa: E402
from app import simulation_agentic as simu  # noqa: E402
from rag import generation  # noqa: E402

PAGE = str(RACINE / "src" / "app" / "app_agentic.py")
CODES = ("S0", "S1", "S2", "S3", "S4")
CLE = "gsk_" + "x" * 30


@pytest.fixture(autouse=True)
def reglages(monkeypatch, tmp_path):
    import streamlit as st
    st.cache_resource.clear()
    monkeypatch.setenv("DB_LEARNING_SIMULATION", "1")
    monkeypatch.setenv("DB_LEARNING_ARCHITECTURES", "1")
    monkeypatch.delenv("ACCESS_CODE", raising=False)
    monkeypatch.setattr(simu, "DELAI_S", 0)
    monkeypatch.setattr(simu, "ATTENTE_S", 1)
    monkeypatch.setattr(res, "JOURNAL", tmp_path / "journal.jsonl")
    monkeypatch.setattr(res, "TRACE", tmp_path / "trace.jsonl")
    monkeypatch.setattr(pont_mcp, "DOSSIER", tmp_path)


def ouvrir(code="S2"):
    page = AppTest.from_file(PAGE, default_timeout=60).run()
    return choisir(page, code) if code != "S2" else verifier(page)


def verifier(page):
    assert not page.exception, page.exception
    return page


def choisir(page, code):
    page.sidebar.selectbox[1].set_value(code).run()
    assert page.session_state.architecture == code
    return verifier(page)


def demander(page, question):
    page.chat_input[0].set_value(question).run()
    return verifier(page).session_state.historique[-1]


def textes(page):
    return "\n".join(str(e.value) for famille in (page.markdown, page.caption, page.warning, page.info, page.error) for e in famille)


# ------------------------------------------------------------------ sélecteur
def test_s2_par_defaut_et_page_p6_sans_selecteur(monkeypatch):
    page = ouvrir()
    assert page.sidebar.selectbox[1].value == "S2" and len(page.sidebar.selectbox[1].options) == 5
    assert type(demander(page, simu.BASE)) is dict and type(page.session_state.agent) is AgentDBLearning
    monkeypatch.setenv("DB_LEARNING_ARCHITECTURES", "0")
    p6 = verifier(AppTest.from_file(PAGE, default_timeout=60).run())
    assert len(p6.sidebar.selectbox) == 1 and "architecture" not in demander(p6, simu.BASE)
    monkeypatch.delenv("DB_LEARNING_ARCHITECTURES")
    assert not arch.selecteur_actif()


@pytest.mark.parametrize("langue", ["fr", "en"])
@pytest.mark.parametrize("code", CODES)
def test_sources_et_textes_de_chaque_architecture(code, langue):
    page = ouvrir()
    page.sidebar.selectbox[0].set_value(langue).run()
    choisir(page, code)
    cote = "\n".join(m.value for m in page.sidebar.markdown)
    assert {s for s in arch.TROIS_SOURCES if aff.nom_source(s, langue) in cote} == set(arch.ARCHITECTURES[code].sources)
    assert ("MCP" in cote) == (code == "S3")
    assert ("Sans mémoire" in textes(page) or "No memory" in textes(page)) == (code == "S0")


def test_couts_annonces_pour_s4():
    limites = LimitesMulti()
    assert (limites.appels_llm, limites.tokens) == (16, 40_000) and "16 appels et 40 000 tokens" in arch.ARCHITECTURES["S4"].details[0]


# ------------------------------------------------------------------ réponses, sources, coûts
@pytest.mark.parametrize("code,question,statut,sources", [
    ("S0", simu.DOCUMENTS, "repondu", ["documents"]), ("S0", simu.BASE, "insuffisant", []), ("S0", simu.TROIS, "insuffisant", []),
    ("S1", simu.DOCUMENTS, "repondu", ["documents"]), ("S1", simu.BASE, "insuffisant", []), ("S1", simu.WEB, "insuffisant", []),
    ("S2", simu.TROIS, "repondu", ["sql", "documents", "web"]), ("S3", simu.TROIS, "repondu", ["sql", "documents", "web"]),
    ("S4", simu.DOCUMENTS, "repondu", ["documents"]), ("S4", simu.WEB, "repondu", ["web"]),
    ("S4", simu.TROIS, "repondu", ["sql", "documents", "web"])])
def test_reponse_et_sources(code, question, statut, sources):
    page = ouvrir(code)
    page.sidebar.checkbox[0].check().run()
    e = demander(page, question)
    affiche = textes(page)
    assert e["statut"] == statut and [s["source"] for s in e["sources"]] == sources and not e["arret"]
    assert all(s["id"] in affiche for s in e["sources"])
    assert e["architecture"] == code and all(ev["systeme"] == code for ev in e["trace"])
    assert e["tokens_entree"] + e["tokens_sortie"] == sum(ev["tokens_entree"] + ev["tokens_sortie"] for ev in e["trace"] if ev["type"] == "llm")
    assert f"{code} | {e['nb_appels_llm']} appel(s) au modèle" in affiche and "None" not in affiche


def test_s0_utilise_le_rag_sans_agent():
    page = ouvrir("S0")
    e = demander(page, simu.DOCUMENTS)
    assert isinstance(page.session_state.agent, arch.RAGClassique) and e["nb_appels_llm"] == 1
    assert [ev["type"] for ev in e["trace"]] == ["entree", "outil", "llm", "verification", "final"] and e["verdict"]["origine"] == "python"
    assert "[P1]" not in e["reponse"] and f"[{e['sources'][0]['id']}]" in e["reponse"]


def test_s3_passe_par_le_serveur_mcp(monkeypatch):
    appels, d_origine = [], pont_mcp.PontMCP.appeler
    monkeypatch.setattr(pont_mcp.PontMCP, "appeler", lambda self, q: appels.append(q) or d_origine(self, q))
    page = ouvrir()
    direct = demander(page, simu.BASE)
    assert appels == []                                   # S2 garde l'accès direct
    par_mcp = demander(choisir(page, "S3"), simu.BASE)
    assert appels == [simu.SQL] and par_mcp["sources"] == direct["sources"]


def test_s4_montre_les_delegations():
    page = ouvrir("S4")
    e = demander(page, simu.TROIS)
    assert isinstance(page.session_state.agent, MultiAgentDBLearning)
    assert [m["agent"] for m in e["missions"]] == ["agent_sql", "agent_documents", "agent_web"]
    affiche = textes(page)
    for agent in ("Agent SQL", "Agent Documents", "Agent Web"):
        assert f"mission confiée à l'{agent[0].lower() + agent[1:]}" in affiche and f"{agent}, compte rendu" in affiche
    tableau = next(d.value for d in page.dataframe if "Mission" in d.value.columns)
    assert list(tableau["Agent"]) == ["Agent SQL", "Agent Documents", "Agent Web", "Superviseur"]
    assert tableau["Appels au modèle"].sum() == e["nb_appels_llm"] and tableau["Tokens"].sum() == e["tokens_entree"] + e["tokens_sortie"]
    assert simu.SQL in [c.value for c in page.code] and "missions" in json.loads(aff.exporter([e]))[0]


# ------------------------------------------------------------------ isolation
def test_memoire_isolee_entre_architectures():
    page = ouvrir()
    demander(page, simu.DOCUMENTS)
    identifiants = {"S2": page.session_state.conversation}
    for code in ("S1", "S3", "S4", "S0"):
        choisir(page, code)
        assert page.session_state.historique == [] and simu.DOCUMENTS not in [m.value for m in page.chat_message]
        assert demander(page, simu.DOCUMENTS)["trace"][0]["messages_memoire"] == 0
        identifiants[code] = page.session_state.conversation
    assert len(set(identifiants.values())) == 5
    for code in ("S1", "S2", "S3", "S4"):                 # retour : chacune retrouve seulement son propre échange
        choisir(page, code)
        assert page.session_state.conversation == identifiants[code] and len(page.session_state.historique) == 1
        assert demander(page, simu.DOCUMENTS)["trace"][0]["messages_memoire"] == 2
    assert demander(choisir(page, "S0"), simu.DOCUMENTS)["trace"][0]["messages_memoire"] == 0


def test_nouvelle_conversation_n_efface_que_l_architecture_affichee():
    page = ouvrir()
    demander(page, simu.BASE)
    demander(choisir(page, "S4"), simu.BASE)
    next(b for b in page.button if b.label == "Nouvelle conversation").click().run()
    assert page.session_state.historique == [] and demander(page, simu.BASE)["trace"][0]["messages_memoire"] == 0
    assert len(choisir(page, "S2").session_state.historique) == 1


# ------------------------------------------------------------------ erreurs
@pytest.mark.parametrize("code", CODES)
def test_quota_atteint_puis_attente(code):
    page = ouvrir(code)
    e = demander(page, simu.QUOTA)
    assert e["statut"] == "erreur" and e["arret"] == "quota" and "Groq demande d'attendre 7m12s" in textes(page)
    assert "Reposer la question" in [b.label for b in page.button]
    e = demander(page, simu.ATTENTE)
    assert e["statut"] == ("repondu" if len(arch.ARCHITECTURES[code].sources) == 3 else "insuffisant")


@pytest.mark.parametrize("code", CODES)
def test_panne_imprevue_et_interruption(code):
    page = ouvrir(code)
    demander(page, simu.DOCUMENTS)

    def tomber(*_):
        raise RuntimeError("détail interne " + CLE)
    ancien = page.session_state.agent
    ancien.repondre = tomber
    e = demander(page, simu.DOCUMENTS)
    assert e["statut"] == "erreur" and e["erreurs"] == ["RuntimeError"] and "détail interne" not in textes(page)
    page.session_state.inacheve = True
    page.run()
    assert "a été interrompue" in textes(verifier(page)) and "agent" not in page.session_state
    assert demander(page, simu.DOCUMENTS)["statut"] == "repondu" and page.session_state.agent is not ancien


def test_serveur_mcp_absent(monkeypatch, tmp_path):
    monkeypatch.setattr(pont_mcp.PontMCP.__init__, "__defaults__", (tmp_path / "absent.py", *pont_mcp.PontMCP.__init__.__defaults__[1:]))
    page = ouvrir("S3")
    assert "Serveur MCP indisponible" in page.error[0].value and not page.chat_input
    assert demander(choisir(page, "S2"), simu.BASE)["statut"] == "repondu"      # les autres architectures restent utilisables


# ------------------------------------------------------------------ mode réel, services remplacés
@pytest.fixture
def reel(monkeypatch):
    """Assemblage du mode réel : ChatGroq, l'appel HTTP de S0 et le chargement des documents sont remplacés."""
    monkeypatch.setenv("DB_LEARNING_SIMULATION", "0")
    monkeypatch.setenv("GROQ_API_KEY", CLE)
    monkeypatch.setenv("TAVILY_API_KEY", "tvly-factice")
    monkeypatch.setattr(res, "lire_etat", lambda racine: {"groq": True, "tavily": True, "documents": True})
    monkeypatch.setattr(res, "charger_documents", lambda racine: (faux_outils()[0], 91))
    llm = FauxLLM()
    monkeypatch.setattr(res, "creer_modele", lambda: llm)
    return llm


def test_reel_outils_traces_et_compteur_commun(reel, tmp_path):
    question = "Qu'est-ce qu'une entité faible ?"
    page = ouvrir("S1")
    reel.reponses += [appel("search_documents", "weak entity"), "STATUT: repondu\nUne entité faible dépend d'une autre entité [D19].", simu.ACCORD]
    assert demander(page, question)["statut"] == "repondu" and reel.recus[0]["outils"] == ["search_documents"]
    choisir(page, "S4")
    reel.reponses += [appel("agent_documents", "Définis l'entité faible."), appel("search_documents", "weak entity"), "Preuve utile : [D19].",
                      "STATUT: repondu\nUne entité faible dépend d'une autre entité [D19].", simu.ACCORD]
    assert demander(page, question)["nb_appels_llm"] == 5
    assert reel.recus[3]["outils"] == ["agent_documents", "agent_sql", "agent_web"]
    assert len((tmp_path / "journal.jsonl").read_text(encoding="utf-8").splitlines()) == 8
    assert (tmp_path / "trace_S1.jsonl").is_file() and (tmp_path / "trace_S4.jsonl").is_file() and not (tmp_path / "trace.jsonl").exists()


def rag_factice(monkeypatch, reponses):
    """S0 en mode réel : configuration simulée, appel HTTP remplacé juste avant le réseau."""
    pipeline = {"position": {"simulation": 26}}
    monkeypatch.setitem(res.PIPELINES, str(RACINE), pipeline)
    monkeypatch.setattr(arch.qa, "charger_generation",
                        lambda racine, p, appeler, cache: (arch.ressources_simulees(appeler) | {"mode": "valide"}, []))
    recus = []

    def appeler_groq(messages, modele, parametres, cle, post):
        recus.append(cle)
        return reponses.pop(0)
    monkeypatch.setattr(generation, "appeler_groq", appeler_groq)
    return recus


def http(contenu, **autres):
    return {"ok": True, "http": 200, "contenu": json.dumps(contenu), "finish_reason": "stop", "entetes": {}, "erreur": None, "latence_s": 1.0,
            "usage": {"prompt_tokens": 100, "completion_tokens": 10}} | autres


def test_reel_s0_correction_puis_sortie_refusee(reel, monkeypatch, tmp_path):
    bonne = {"statut": "repondu", "reponse": "NULL est une valeur absente [P1].", "citations": ["P1"]}
    mauvaise = {"statut": "repondu", "reponse": "TEXTE SANS CITATION", "citations": []}
    recus = rag_factice(monkeypatch, [http(mauvaise), http(bonne), http(mauvaise), http(mauvaise)])
    page = ouvrir("S0")
    e = demander(page, "Que représente NULL ?")
    assert e["statut"] == "repondu" and (e["nb_appels_llm"], e["nb_corrections"], e["tokens_entree"]) == (2, 1, 200)
    e = demander(page, "Et NOT NULL ?")
    assert e["statut"] == "insuffisant" and e["verdict"]["probleme"] == "forme" and "TEXTE SANS CITATION" not in textes(page)
    assert recus == [CLE] * 4 and CLE not in textes(page) + aff.exporter(page.session_state.historique)
    assert len((tmp_path / "journal.jsonl").read_text(encoding="utf-8").splitlines()) == 4


def test_reel_s0_cle_refusee(reel, monkeypatch):
    rag_factice(monkeypatch, [{"ok": False, "http": 401, "erreur": "Invalid API Key", "latence_s": 0.1, "entetes": {}}])
    page = ouvrir("S0")
    e = demander(page, "Que représente NULL ?")
    assert e["statut"] == "erreur" and e["arret"] == "llm" and "vérifiez GROQ_API_KEY" in textes(page)


@pytest.mark.parametrize("code", CODES)
def test_sans_donnees_du_cours(reel, monkeypatch, code):
    monkeypatch.setattr(res, "lire_etat", lambda racine: {"groq": True, "tavily": True, "documents": False})
    page = ouvrir(code)
    seulement_cours = code in ("S0", "S1")
    assert bool(page.chat_input) != seulement_cours and ("indisponibles" in page.error[0].value if seulement_cours else not page.error)


# ------------------------------------------------------------------ lancement
def test_commandes_de_lancement():
    aide = subprocess.run([sys.executable, "scripts/lancer_interface.py", "--help"], cwd=RACINE, capture_output=True, text=True, check=True).stdout
    assert all(option in aide for option in ("--simulation", "--classique", "--p6", "--port", "--sans-navigateur"))


@pytest.mark.skipif(os.environ.get("P6_INTEGRATION") != "1", reason="lent : charge bge-m3 et l'index (P6_INTEGRATION=1 pour le lancer)")
def test_integration_vrais_documents(reel, monkeypatch):
    """Vrais modèle d'embeddings, index, prompt et contrôles de S0, S1 et S4. Seules les réponses du LLM sont écrites à l'avance."""
    monkeypatch.undo()
    for nom, valeur in (("DB_LEARNING_SIMULATION", "0"), ("DB_LEARNING_ARCHITECTURES", "1"), ("GROQ_API_KEY", CLE)):
        monkeypatch.setenv(nom, valeur)
    import tempfile
    dossier = Path(tempfile.mkdtemp())
    monkeypatch.setattr(res, "JOURNAL", dossier / "journal.jsonl")
    monkeypatch.setattr(res, "TRACE", dossier / "trace.jsonl")
    messages_recus = []
    monkeypatch.setattr(generation, "appeler_groq", lambda messages, *_: messages_recus.append(messages) or http(
        {"statut": "repondu", "reponse": "Réponse écrite à l'avance [P1].", "citations": ["P1"]}))
    question = "Quand dit-on qu'une relation est en première forme normale ?"
    rediger = lambda m: f"STATUT: repondu\nRéponse écrite à l'avance [{json.loads(m[-2].content)['elements'][0]['id']}]."  # noqa: E731
    llm = FauxLLM(reponses=[appel("search_documents", question), rediger, simu.ACCORD])
    monkeypatch.setattr(res, "creer_modele", lambda: llm)
    page = AppTest.from_file(PAGE, default_timeout=600).run()
    s0 = demander(choisir(page, "S0"), question)
    assert s0["statut"] == "repondu" and len(s0["preuves_recues"]) == 9 and "première forme normale" in messages_recus[0][1]["content"]
    s1 = demander(choisir(page, "S1"), question)
    assert s1["statut"] == "repondu" and [p["id"] for p in s1["preuves_recues"]] == [p["id"] for p in s0["preuves_recues"]]
    assert s0["sources"][0]["metadonnees"]["titre"] == s1["sources"][0]["metadonnees"]["titre"]
