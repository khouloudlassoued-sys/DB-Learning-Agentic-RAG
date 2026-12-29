"""Tests gratuits de P6 : page Streamlit pilotée par AppTest, LLM simulé. Ni clé, ni quota, ni modèle à télécharger.

    python -m pytest tests/test_p6.py -q
"""
import json
import os
import sys
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

RACINE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RACINE / "src"), str(RACINE / "scripts")]
import essais_p5  # noqa: E402
import lancer_interface  # noqa: E402
from agentic.outils import commun  # noqa: E402
from agentic.simulation import FauxLLM, appel, faux_outils  # noqa: E402
from app import affichage_agentic as aff  # noqa: E402
from app import ressources_agentic as res  # noqa: E402
from app import simulation_agentic as simu  # noqa: E402

PAGE = str(RACINE / "src" / "app" / "app_agentic.py")
CLE = "gsk_" + "x" * 30


@pytest.fixture
def simulation(monkeypatch):
    monkeypatch.setenv("DB_LEARNING_SIMULATION", "1")
    monkeypatch.delenv("ACCESS_CODE", raising=False)
    monkeypatch.setattr(simu, "DELAI_S", 0)


def ouvrir():
    page = AppTest.from_file(PAGE, default_timeout=60).run()
    assert not page.exception
    return page


def demander(page, question):
    page.chat_input[0].set_value(question).run()
    assert not page.exception
    return page.session_state.historique[-1]


def textes(page):
    return "\n".join(str(e.value) for famille in (page.markdown, page.caption, page.warning, page.info, page.error) for e in famille)


# ------------------------------------------------------------------ parcours de l'utilisateur
def test_accueil_en_francais_puis_en_anglais(simulation):
    page = ouvrir()
    assert "Mode simulation" in page.warning[0].value and len(page.button) == 1 + len(simu.QUESTIONS)
    page.sidebar.selectbox[0].set_value("en").run()
    assert not page.exception and "Simulation mode" in page.warning[0].value and page.chat_input[0].placeholder == "Your question"


@pytest.mark.parametrize("question,sources", [(simu.DOCUMENTS, ["documents"]), (simu.BASE, ["sql"]), (simu.WEB, ["web"]),
                                              (simu.TROIS, ["sql", "documents", "web"])])
def test_une_puis_trois_sources(simulation, question, sources):
    page = ouvrir()
    e = demander(page, question)
    assert e["statut"] == "repondu" and [s["source"] for s in e["sources"]] == sources
    affiche = textes(page)
    assert all(s["id"] in affiche for s in e["sources"]) and all(aff.nom_source(s) in affiche for s in sources)
    if "sql" in sources:
        assert list(page.dataframe[0].value.columns) == ["nom", "moyenne"] and simu.SQL in [c.value for c in page.code]


def test_bouton_exemple_et_diagnostic(simulation):
    page = ouvrir()
    next(b for b in page.button if b.label == simu.BASE).click().run()
    assert page.session_state.historique[0]["statut"] == "repondu"
    assert "exemple_1" not in [b.key for b in page.button]
    page.sidebar.checkbox[0].check().run()
    assert not page.exception and "Appels au modèle" in [m.label for m in page.metric]


def test_version_du_contenu_a_cote_de_l_adresse(simulation):
    page = ouvrir()
    demander(page, simu.WEB)
    affiche = textes(page)
    assert simu.URL in affiche and "version 9.7" in affiche and "L'adresse contient 9.4, mais la page lue est la version 9.7." in affiche


def test_attente_de_quota_puis_reponse(simulation, monkeypatch):
    monkeypatch.setattr(simu, "ATTENTE_S", 1)
    e = demander(ouvrir(), simu.ATTENTE)
    assert e["statut"] == "repondu" and e["attente_quota_s"] == 2            # retry-after 1 s, plus la marge de P5


def test_quota_atteint_puis_question_reposee(simulation):
    page = ouvrir()
    e = demander(page, simu.QUOTA)
    assert e["arret"] == "quota" and "Groq demande d'attendre 7m12s" in textes(page)
    next(b for b in page.button if b.label == "Reposer la question").click().run()
    assert [x["question"] for x in page.session_state.historique] == [simu.QUOTA] * 2


def test_memoire_nouvelle_conversation_et_sessions_isolees(simulation):
    page, autre = ouvrir(), ouvrir()
    demander(page, simu.DOCUMENTS)
    assert demander(page, simu.BASE)["trace"][0]["messages_memoire"] == 2
    assert demander(autre, simu.BASE)["trace"][0]["messages_memoire"] == 0
    next(b for b in page.button if b.label == "Nouvelle conversation").click().run()
    assert page.session_state.historique == [] and demander(page, simu.BASE)["trace"][0]["messages_memoire"] == 0


def test_questions_refusees_sans_appel(simulation):
    page = ouvrir()
    page.chat_input[0].set_value("   ").run()
    assert page.session_state.historique == [] and "La question est vide." in textes(page)
    page.session_state.historique = [demander(page, simu.BASE)] * 30
    page.chat_input[0].set_value("Encore une ?").run()
    assert len(page.session_state.historique) == 30 and "Plafond de 30 questions" in textes(page)


def test_panne_imprevue_sans_message_brut(simulation, monkeypatch):
    page = ouvrir()
    demander(page, simu.BASE)
    avant = page.session_state.conversation

    def tomber(*_):
        raise RuntimeError("détail interne " + CLE)
    page.session_state.agent.repondre = tomber
    e = demander(page, simu.BASE)
    assert e["statut"] == "erreur" and e["erreurs"] == ["RuntimeError"] and "détail interne" not in textes(page)
    assert page.session_state.conversation != avant


def test_question_interrompue(simulation):
    """État laissé par une page relancée pendant le travail de l'agent : la suite repart avec un agent et une mémoire neufs."""
    page = ouvrir()
    demander(page, simu.BASE)
    ancien = page.session_state.agent
    page.session_state.inacheve = True
    page.run()
    assert "a été interrompue" in textes(page) and "agent" not in page.session_state
    e = demander(page, simu.DOCUMENTS)
    assert e["statut"] == "repondu" and e["trace"][0]["messages_memoire"] == 0 and page.session_state.agent is not ancien
    assert "a été interrompue" not in textes(page) and len(page.session_state.historique) == 2


def test_code_d_acces_du_rag(simulation, monkeypatch):
    monkeypatch.setenv("ACCESS_CODE", "essai")
    page = ouvrir()
    assert not page.chat_input and page.text_input
    page.text_input[0].set_value("essai")
    page.button[0].click().run()
    assert page.chat_input


# ------------------------------------------------------------------ mode réel, avec un LLM remplacé
@pytest.fixture
def reel(monkeypatch, tmp_path):
    """Assemblage du mode réel : seuls ChatGroq et le chargement des documents sont remplacés, et les fichiers vont ailleurs."""
    monkeypatch.setenv("DB_LEARNING_SIMULATION", "0")
    monkeypatch.setenv("GROQ_API_KEY", CLE)
    monkeypatch.setenv("TAVILY_API_KEY", "tvly-factice")
    monkeypatch.delenv("ACCESS_CODE", raising=False)
    monkeypatch.setattr(res, "JOURNAL", tmp_path / "journal.jsonl")
    monkeypatch.setattr(res, "TRACE", tmp_path / "trace.jsonl")
    monkeypatch.setattr(res, "lire_etat", lambda racine: {"groq": True, "tavily": True, "documents": True})
    monkeypatch.setattr(res, "charger_documents", lambda racine: (faux_outils()[0], 91))
    llm = FauxLLM()
    monkeypatch.setattr(res, "creer_modele", lambda: llm)
    return llm, tmp_path


def test_mode_reel_trace_et_journal(reel):
    llm, dossier = reel
    llm.reponses += [appel("search_documents", "weak entity"), "STATUT: repondu\nUne entité faible dépend d'une autre entité [D19].", simu.ACCORD]
    page = ouvrir()
    e = demander(page, "Qu'est-ce qu'une entité faible ?")
    assert e["statut"] == "repondu" and "(91 passages)" in textes(page) and "/ 200 000 tokens" in textes(page)
    assert llm.recus[0]["outils"] == ["search_documents", "query_sql", "search_web"]
    assert len((dossier / "journal.jsonl").read_text(encoding="utf-8").splitlines()) == 3
    trace = (dossier / "trace.jsonl").read_text(encoding="utf-8")
    assert '"type": "final"' in trace and CLE not in trace + aff.exporter(page.session_state.historique) + textes(page)


def test_sans_donnees_du_cours(reel, monkeypatch):
    llm, _ = reel
    monkeypatch.setattr(res, "lire_etat", lambda racine: {"groq": True, "tavily": False, "documents": False})
    llm.reponses += [appel("query_sql", simu.SQL), f"STATUT: repondu\nLa plus basse est 8,33 [{commun.identifiant('S', simu.SQL)}].", simu.ACCORD]
    page = ouvrir()
    assert demander(page, "Quelle est la moyenne la plus basse ?")["statut"] == "repondu"
    assert llm.recus[0]["outils"] == ["query_sql", "search_web"]
    assert "Documents du cours indisponibles" in textes(page) and "Recherche Web indisponible" in textes(page)


def test_sans_cle_groq(reel, monkeypatch):
    monkeypatch.setattr(res, "lire_etat", lambda racine: {"groq": False, "tavily": False, "documents": False})
    page = ouvrir()
    assert "GROQ_API_KEY absente" in page.error[0].value and not page.chat_input


# ------------------------------------------------------------------ mise en forme
def test_texte_affiche_sans_contenu_actif():
    texte = aff.texte_reponse("<script>x()</script>![i](http://a/b.png) Prix 5$ et 6$ [D7, S-1a2b3c4d] `a[D1]$`")
    assert "script" not in texte and "http" not in texte and r"5\$" in texte
    assert "**[D7, S-1a2b3c4d]**" in texte and "`a[D1]$`" in texte
    page = aff.page_web({"texte": "t\ncorps", "metadonnees": {"titre": "a](http://pirate) *b*", "url": "https://sqlite.org/a_(b).html"}})
    assert page["titre"].startswith(r"a\]") and page["url"].endswith("a_%28b%29.html") and page["alerte"] == ""


def test_un_titre_par_source_et_ponctuation_anglaise():
    sources = [{"id": i, "source": s} for i, s in (("D1", "documents"), ("S-1", "sql"), ("D2", "documents"))]
    assert {n: [p["id"] for p in g] for n, g in aff.grouper(sources).items()} == {"documents": ["D1", "D2"], "sql": ["S-1"]}
    e = {"type": "outil", "source": "sql", "statut": "ok", "ids_preuves": ["S-1"]}
    assert aff.etape_terminee(e, "en") == "Learning database (SQL): result received (1 evidence item)"
    lignes = aff.lignes_trace([{"etape": 1, "type": "entree", "statut": "ok"}])
    assert None not in lignes[0].values()


def test_colonnes_sql_en_double():
    assert aff.tableau_sql({"metadonnees": {"colonnes": ["n", "n"], "lignes": [[1, 2]]}}) == (["n", "n (2)"], [[1, 2]])


@pytest.mark.parametrize("arret,erreur,attendu", [
    ("quota", "quota Groq atteint : Rate limit. Please try again in 1h2m3.5s. Need more", "1h2m3.5s."),
    ("quota", "qwen : 181000 tokens et 60 requêtes sur 24 h, seuil d'arrêt à 90%", "24 heures"),
    ("llm", "Groq 401 : invalid", "GROQ_API_KEY"), ("llm", "APITimeoutError : délai", "réseau"), ("", "", "")])
def test_aide_selon_l_arret(arret, erreur, attendu):
    aide = aff.aide_arret({"arret": arret, "erreurs": [erreur], "statut": "erreur"})
    assert attendu in aide and bool(aide) == bool(arret)


def test_export_sans_secret():
    contenu = aff.exporter([{"erreurs": [f"refus {CLE} org_abc123"], "authorization": "x"}])
    assert CLE not in contenu and "org_abc123" not in contenu and "authorization" not in json.loads(contenu)[0]


# ------------------------------------------------------------------ non-régression et lancement
def test_agent_de_p5_inchange():
    assert essais_p5.empreinte_agent() == "bb55612b6578"


def test_commande_de_lancement():
    c = lancer_interface.commande("app_agentic.py", 8501)
    assert c[0] == sys.executable and Path(c[4]).is_file() and "localhost" in c


@pytest.mark.skipif(os.environ.get("P6_INTEGRATION") != "1", reason="lent : charge bge-m3 et l'index (P6_INTEGRATION=1 pour le lancer)")
def test_integration_vrais_documents_et_sql(monkeypatch, tmp_path):
    """Vrai retriever, vraie base SQL, vraie page. Seul le LLM suit un scénario écrit à l'avance."""
    monkeypatch.setenv("DB_LEARNING_SIMULATION", "0")
    monkeypatch.setenv("GROQ_API_KEY", CLE)
    monkeypatch.delenv("ACCESS_CODE", raising=False)
    monkeypatch.setattr(res, "JOURNAL", tmp_path / "journal.jsonl")
    monkeypatch.setattr(res, "TRACE", tmp_path / "trace.jsonl")

    def rediger(messages):
        recus = [json.loads(m.content)["elements"][0]["id"] for m in messages if m.type == "tool"]
        return f"STATUT: repondu\nLa notion la plus faible est « Valeur NULL » [{recus[0]}]. Le cours l'explique [{recus[1]}]."
    llm = FauxLLM(reponses=[appel("query_sql", simu.SQL), appel("search_documents", "valeur NULL"), rediger, simu.ACCORD])
    monkeypatch.setattr(res, "creer_modele", lambda: llm)
    page = AppTest.from_file(PAGE, default_timeout=600).run()
    assert not page.exception and "(91 passages)" in textes(page)
    e = demander(page, essais_p5.EPREUVE_5)
    document = next(s for s in e["sources"] if s["source"] == "documents")
    assert e["statut"] == "repondu" and document["metadonnees"]["titre"][:10] in textes(page) and "(PDF" in textes(page)
