"""Tests gratuits de P7 : quota, reprise, empreintes, protection de S0, bilan et graphiques. Aucun appel réel, TEST non nécessaire."""
import argparse
import csv
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RACINE), str(RACINE / "src")]
from agentic.budgets import BudgetAtteint, JournalQuota  # noqa: E402
from agentic.graphe import AgentDBLearning  # noqa: E402
from agentic.adaptateur_evaluation import convertir  # noqa: E402
from agentic.llm import ClientLLM  # noqa: E402
from agentic.simulation import FauxLLM, appel, faux_documents, faux_outil  # noqa: E402
from agentic.trace import Trace  # noqa: E402
from evaluation import bilan_p7, campagne, commun as c  # noqa: E402

DEV = c.lire_json(c.JEUX["dev"])["questions"]
MODELE = "qwen/qwen3.8-27b"
donnees = pytest.mark.skipif(not c.CHUNKS.exists(), reason="données privées du RAG absentes")


class Horloge:
    """Temps simulé : attendre une minute ne prend aucun temps."""
    def __init__(self):
        self.t = 1_000_000.0

    def __call__(self):
        return self.t

    def attendre(self, s):
        self.t += s


@pytest.fixture
def horloge():
    return Horloge()


def journal(dossier, horloge, classe=JournalQuota):
    return classe(dossier / "quota.jsonl", horloge=horloge, attendre=horloge.attendre)


def reponse(**champs):
    return {"statut": "repondu", "reponse": "Texte [D1].", "preuves": [{"id": "D1", "texte": "…", "metadonnees": {}}], "appels": [], "appels_llm": 1,
            "tokens_entree": 2_600, "tokens_sortie": 100, "attente_quota_s": 0.0, "modele": MODELE, "erreur": ""} | champs


def serie(dossier, horloge, repondre, questions=DEV, systeme="S2", **options):
    return campagne.lancer(questions, systeme, "dev", repondre, dossier, journal(dossier, horloge), MODELE, "v1", **options)


# ------------------------------------------------------------------ quota
def test_fenetre_et_recharge_continue(tmp_path, horloge):
    """180 000 tokens dépensés : la fenêtre de 24 h bloque encore après 12 h, la recharge en a rendu 100 000."""
    j = journal(tmp_path, horloge)
    j.enregistrer(MODELE, 180_000)
    horloge.t += 12 * 3600
    assert campagne.disponible(j, MODELE)[0] == 0
    assert campagne.disponible(journal(tmp_path, horloge, campagne.JournalContinu), MODELE)[0] == pytest.approx(100_000, abs=1)


def test_recharge_continue_conforme_aux_entetes_groq(tmp_path, horloge):
    """En-têtes de décembre : 16 requêtes utilisées, retour complet en 3 h 50 min 24 s."""
    j = journal(tmp_path, horloge, campagne.JournalContinu)
    for _ in range(16):
        j.enregistrer(MODELE, 0)
    assert j.consommation(MODELE)[1] == 16
    horloge.t += 3 * 3600 + 50 * 60 + 24
    assert j.consommation(MODELE)[1] == 0


def test_recharge_sans_credit_en_plus(tmp_path, horloge):
    """Une longue pause ne donne pas plus d'une journée de quota."""
    j = journal(tmp_path, horloge, campagne.JournalContinu)
    j.enregistrer(MODELE, 1_000)
    horloge.t += 3 * 86_400
    j.enregistrer(MODELE, 50_000)
    assert campagne.disponible(j, MODELE)[0] == 130_000


def test_question_non_commencee_sans_reserve(tmp_path, horloge):
    journal(tmp_path, horloge).enregistrer(MODELE, 165_000)
    nb, arret = serie(tmp_path, horloge, lambda q: pytest.fail("aucun appel attendu"))
    assert nb == 0 and "quota insuffisant" in arret and not (tmp_path / "S2.jsonl").exists()


# ------------------------------------------------------------------ reprise
def test_reprise_sans_repeter(tmp_path, horloge):
    """Coupure après trois questions : la relance pose les cinq autres, une seule fois chacune."""
    posees = []

    def repondre(question):
        if len(posees) == 3:
            raise KeyboardInterrupt
        posees.append(question)
        return reponse()
    with pytest.raises(KeyboardInterrupt):
        serie(tmp_path, horloge, repondre, campagne.restantes(DEV, "S2", []))
    faits = c.lire_jsonl(tmp_path / "S2.jsonl")
    assert len(faits) == 3
    reste = campagne.restantes(DEV, "S2", faits)
    serie(tmp_path, horloge, lambda q: posees.append(q) or reponse(), reste)
    assert len(posees) == len(set(posees)) == len(DEV)
    assert campagne.restantes(DEV, "S2", c.lire_jsonl(tmp_path / "S2.jsonl")) == []


def test_quota_pendant_une_question(tmp_path, horloge):
    def repondre(question):
        raise BudgetAtteint("seuil")
    nb, arret = serie(tmp_path, horloge, repondre)
    assert nb == 0 and "à refaire" in arret
    assert not (tmp_path / "S2.jsonl").exists() and len(c.lire_jsonl(tmp_path / "interrompues.jsonl")) == 1


def test_reponse_non_verifiee_faute_de_quota(tmp_path, horloge):
    """Vrai graphe : le quota tombe juste avant le Critic. La réponse existe, mais elle ne doit pas compter."""
    j = journal(tmp_path, horloge)

    def rediger(messages):
        j.enregistrer(MODELE, 178_000, "autre programme")
        return "STATUT: repondu\nA weak entity depends on another entity [D19]."
    llm = FauxLLM(reponses=[appel("search_documents", "weak entity"), rediger])
    agent = AgentDBLearning([faux_outil("search_documents", "documents", faux_documents)], ClientLLM(llm, j))
    nb, arret = campagne.lancer(DEV[:1], "S1", "dev", lambda q: convertir(agent.repondre(q), MODELE), tmp_path, j, MODELE, "v1")
    assert nb == 0 and "avant sa vérification" in arret
    assert not (tmp_path / "S1.jsonl").exists()
    assert c.lire_jsonl(tmp_path / "interrompues.jsonl")[0]["statut"] == "repondu"


def test_ligne_coupee_mise_de_cote(tmp_path):
    f = tmp_path / "S2.jsonl"
    f.write_text('{"question_id": "DEV-01"}\n{"question_id": "DEV-0', encoding="utf-8")
    assert campagne.reparer(f) == 1 and campagne.reparer(f) == 0
    assert [l["question_id"] for l in c.lire_jsonl(f)] == ["DEV-01"]
    assert "DEV-0" in (tmp_path / "S2.incomplet.txt").read_text(encoding="utf-8")


def test_panne_rejouee_une_seule_fois():
    panne, juste = {"question_id": "DEV-01", "panne": True}, {"question_id": "DEV-02", "panne": False}
    ids = lambda faits, **o: {q["id"] for q in campagne.restantes(DEV[:2], "S2", faits, **o)}       # noqa: E731
    assert ids([panne, juste]) == set()
    assert ids([panne, juste], rejouer_pannes=True) == {"DEV-01"}
    assert ids([panne, panne, juste], rejouer_pannes=True) == set()


def test_panne_reconnue_mais_pas_une_abstention(tmp_path, horloge):
    reponses = iter([reponse(statut="erreur", erreur="Groq 503 : indisponible"), reponse(statut="insuffisant", erreur="budget de la question atteint")])
    serie(tmp_path, horloge, lambda q: next(reponses), DEV[:2])
    assert [l["panne"] for l in c.lire_jsonl(tmp_path / "S2.jsonl")] == [True, False]


def test_questions_communes_en_premier():
    classes = [q["classe"] for q in campagne.ordonner(DEV)]
    assert set(classes[:2]) == set(campagne.CLASSES_COMMUNES)


# ------------------------------------------------------------------ empreintes et autorisations
def options(**champs):
    return argparse.Namespace(**({"autoriser_appels": True, "mesure_finale": True, "jeu": "dev", "systeme": "S2"} | champs))


@donnees
def test_empreinte_change_avec_le_moteur(tmp_path):
    config = c.lire_json(campagne.CONFIG)
    for f in {f for s in config["systemes"] for f in campagne.fichiers_de(s, config)}:
        (tmp_path / f).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / f).write_bytes((RACINE / f).read_bytes())
    avant = {s: campagne.empreinte(s, tmp_path, config) for s in config["systemes"]}
    assert avant == {s: campagne.empreinte(s, RACINE, config) for s in config["systemes"]} and len(set(avant.values())) == 3
    with open(tmp_path / "src/agentic/verification.py", "a") as f:
        f.write("# modifié\n")
    apres = {s: campagne.empreinte(s, tmp_path, config) for s in config["systemes"]}
    assert apres["S0"] == avant["S0"] and apres["S1"] != avant["S1"] and apres["S2"] != avant["S2"]


def test_tous_les_modules_de_l_agent_sont_couverts():
    """Un module ajouté au moteur sans être déclaré échapperait à l'empreinte."""
    declares = set(campagne.fichiers_de("S2"))
    hors_mesure = {"__init__.py", "executions.py", "simulation.py", "trace.py", "budgets.py"}       # aucun effet sur le contenu d'une réponse
    phases_suivantes = lambda f: "mcp" in f.as_posix() or "multi" in f.as_posix()                  # noqa: E731
    modules = {f.relative_to(RACINE).as_posix() for f in (RACINE / "src/agentic").rglob("*.py") if f.name not in hors_mesure and not phases_suivantes(f)}
    assert modules <= declares


def test_refus_sans_autorisation_et_configuration_melangee(tmp_path):
    assert campagne.refus(options(), [{"empreinte": "v1"}], "v1", tmp_path) == []
    assert "--autoriser-appels" in campagne.refus(options(autoriser_appels=False), [], "v1", tmp_path)[0]
    assert "autre configuration" in campagne.refus(options(), [{"empreinte": "v0"}], "v1", tmp_path)[0]


def test_test_refuse_sans_gel_ni_mesure_finale(tmp_path, monkeypatch):
    monkeypatch.setattr(campagne.geler, "verifier", lambda: ["test_v1.json modifié"])
    raisons = " ; ".join(campagne.refus(options(jeu="test", mesure_finale=False), [], "v1", tmp_path))
    assert "--mesure-finale" in raisons and "test_v1.json modifié" in raisons and "non figée" in raisons


@donnees
def test_configuration_figee_protegee_apres_le_premier_test(tmp_path, monkeypatch):
    assert campagne.geler_configuration(tmp_path) == []
    monkeypatch.setattr(campagne, "empreinte", lambda s, **k: "nouveau")
    assert campagne.geler_configuration(tmp_path) == []                      # aucune réponse TEST : une nouvelle version reste possible
    campagne.ajouter(tmp_path / "test/S2.jsonl", {"question_id": "X"})
    monkeypatch.setattr(campagne, "empreinte", lambda s, **k: "encore")
    assert campagne.geler_configuration(tmp_path) == ["S2"]


@donnees
def test_commande_sans_autorisation_ne_lance_rien(tmp_path, monkeypatch):
    monkeypatch.setattr(campagne, "SORTIES", tmp_path)                       # dossier vide : le test ne dépend pas des réponses déjà obtenues
    monkeypatch.setattr(campagne, "charger", lambda *a: pytest.fail("un système a été chargé"))
    monkeypatch.setattr(sys, "argv", ["campagne.py", "lancer", "--systeme", "S0", "--jeu", "dev", "--questions", "DEV-01"])
    with pytest.raises(SystemExit, match="--autoriser-appels"):
        campagne.main()
    assert not list(tmp_path.rglob("*.jsonl"))


# ------------------------------------------------------------------ protection de S0
OTPM = {"ok": False, "http": 429, "erreur": "Request too large for model `q` in organization `org_x` service tier `on_demand` on output tokens per minute (OT",
        "entetes": {}}
JUSTE = {"ok": True, "http": 200, "contenu": "{}", "usage": {"prompt_tokens": 2_600, "completion_tokens": 90}, "entetes": {}, "latence_s": 0.5}
PARAMETRES = {"temperature": 0.2, "max_completion_tokens": 1024}


def compteur(tmp_path, horloge, reponses):
    vus = []

    def http(messages, modele, parametres):
        vus.append(parametres["max_completion_tokens"])
        return reponses.pop(0)
    return campagne.CompteurProtege(journal(tmp_path, horloge), http), vus


def test_s0_garde_1024_sans_refus(tmp_path, horloge):
    cpt, vus = compteur(tmp_path, horloge, [JUSTE])
    assert cpt([{"content": "x"}], MODELE, PARAMETRES)["ok"] and vus == [1024] and not cpt.plafond_reduit and cpt.appels == 1


def test_s0_reduit_apres_refus_de_sortie(tmp_path, horloge):
    cpt, vus = compteur(tmp_path, horloge, [OTPM, JUSTE])
    assert cpt([{"content": "x"}], MODELE, PARAMETRES)["ok"]
    assert vus == [1024, 950] and cpt.plafond_reduit and cpt.appels == 1
    assert PARAMETRES["max_completion_tokens"] == 1024 and cpt.journal.consommation(MODELE) == (2_690, 2)


def test_s0_s_arrete_si_le_quota_du_jour_est_epuise(tmp_path, horloge):
    cpt, _ = compteur(tmp_path, horloge, [{"ok": False, "http": 429, "erreur": "tokens per day", "entetes": {"retry-after": "1800"}}])
    with pytest.raises(BudgetAtteint):
        cpt([{"content": "x"}], MODELE, PARAMETRES)


def test_s0_attente_courte_exclue_de_la_latence(tmp_path, horloge):
    cpt, _ = compteur(tmp_path, horloge, [{"ok": False, "http": 429, "erreur": "tokens per minute", "entetes": {"retry-after": "7"}}])
    assert cpt([{"content": "x"}], MODELE, PARAMETRES)["http"] == 429 and cpt.attente == 7


# ------------------------------------------------------------------ Reflection, bilan et graphiques
def test_analyse_d_une_correction(tmp_path):
    """Vrai graphe : une citation inventée est refusée par les contrôles Python, puis corrigée."""
    llm = FauxLLM(reponses=[appel("search_documents", "weak entity"), "STATUT: repondu\nA weak entity depends on another one [D99].",
                            "STATUT: repondu\nA weak entity depends on another one [D19].", '{"probleme": "aucun", "sources_manquantes": [], "retour": ""}'])
    trace = Trace(tmp_path / "trace.jsonl", "S1")
    AgentDBLearning([faux_outil("search_documents", "documents", faux_documents)], ClientLLM(llm), trace=trace).repondre("What is a weak entity?")
    ligne, = bilan_p7.analyser_trace(bilan_p7.lire_trace(tmp_path / "trace.jsonl"))
    assert ligne["corrections"] == 1 and ligne["tokens_correction"] > 0 and ligne["tokens_critic"] > 0 and not ligne["limite_atteinte"]
    assert [v["origine"] for v in ligne["verdicts"]] == ["python", "critic"]


def resultats_simules(dossier):
    """Réponses fictives aux questions DEV, dans un dossier temporaire : elles ne deviennent jamais un résultat."""
    textes = {"documents": "[D19]", "sql": "[S-1]", "web": "[W-1]"}
    outil = {v: k for k, v in c.OUTIL_SOURCE.items()}
    for s in bilan_p7.SYSTEMES:
        for q in campagne.ordonner(DEV):
            if s not in q["systemes"]:
                continue
            seul = c.mode(s) == "documents_seuls"
            abstention = "repondu" not in q["statuts_acceptes"][c.mode(s)]
            sources = ["documents"] if seul else q["sources_necessaires"]
            campagne.ajouter(dossier / "dev" / f"{s}.jsonl", {"systeme": s, "jeu": "dev", "question_id": q["id"], "date": "2026-12-25", "empreinte": s, "latence_s": 2.0}
                             | reponse(statut="insuffisant" if abstention else "repondu", reponse=" ".join(textes[x] for x in sources),
                                       preuves=[{"id": textes[x][1:-1], "texte": "…", "metadonnees": {}} for x in sources],
                                       appels=[] if s == "S0" else [{"outil": outil[x], "arguments": {"query": "x"}, "statut": "ok"} for x in sources],
                                       tokens_entree=2_600 if s == "S0" else 8_000, attente_quota_s=0.0 if s == "S0" else 60.0))


def test_bilan_complet_et_graphiques(tmp_path):
    resultats_simules(tmp_path)
    bilan = bilan_p7.produire("dev", tmp_path)
    assert bilan["complet"] and bilan["reponses"] == {"S0": "2/2", "S1": "2/2", "S2": "8/8"}
    assert bilan["comparaisons"]["documentaire"]["S1"]["questions"] == 2
    assert bilan["annotation"].startswith("0/") and "exactitude" not in bilan["comparaisons"]["documentaire"]["S2"]
    assert bilan["comparaisons"]["documentaire"]["S2"]["temps perçu moyen (s)"] == 62
    with open(tmp_path / "dev_evaluation.csv", encoding="utf-8-sig") as f:
        lignes = list(csv.DictReader(f, delimiter=";"))
    assert len(lignes) == sum(int(v.split("/")[0]) for v in bilan["reponses"].values()) and all(l["exactitude"] == "" for l in lignes)
    pytest.importorskip("matplotlib")
    from evaluation import figures_p7
    (tmp_path / "evaluation.csv").write_bytes((tmp_path / "dev_evaluation.csv").read_bytes())
    produites = figures_p7.tracer(tmp_path)
    assert {"tokens_documentaire", "temps_documentaire", "reponses_par_classe", "couverture_s2"} == set(produites)
    assert all((tmp_path / "figures" / f"{n}.png").stat().st_size > 5_000 for n in produites)


def test_bilan_partiel_declare_les_manques(tmp_path):
    resultats_simules(tmp_path)
    f = tmp_path / "dev/S2.jsonl"
    f.write_text("\n".join(f.read_text(encoding="utf-8").splitlines()[:4]) + "\n", encoding="utf-8")
    bilan = bilan_p7.produire("dev", tmp_path)
    assert not bilan["complet"] and len(bilan["manquantes"]["S2"]) == 4
    assert {s: r["questions"] for s, r in bilan["comparaisons"]["fonctionnelle"].items()} == {"S0": 2, "S2": 2}     # seulement les questions communes


def test_bilan_vide_sans_reponse(tmp_path):
    assert bilan_p7.produire("dev", tmp_path) is None and not list(tmp_path.iterdir())


def test_annotation_humaine_reprise_dans_le_bilan(tmp_path):
    resultats_simules(tmp_path)
    c.ecrire_json(tmp_path / "dev/annotation/annotations.json", [
        {"systeme": "S2", "question_id": "DEV-01", "jugement": "complete", "elements_presents": 1, "elements_attendus": 1, "pertinence": 2,
         "affirmations": 2, "affirmations_soutenues": 1, "citations": 1, "citations_correctes": 1, "commentaire": ""}])
    _, lignes, _ = bilan_p7.lignes_evaluation("dev", tmp_path)
    ligne, = [l for l in lignes if l["systeme"] == "S2" and l["question_id"] == "DEV-01"]
    assert ligne["exactitude"] == 1 and ligne["fidelite"] == 0.5 and ligne["hallucination"] and not ligne["tache_reussie"]


# ------------------------------------------------------------------ intégration : vrais retriever et base SQL, LLM simulé
@donnees
@pytest.mark.skipif(not os.environ.get("P7_INTEGRATION"), reason="P7_INTEGRATION absente : charge bge-m3")
def test_integration_s0_s1_s2(tmp_path, horloge, monkeypatch):
    from agentic import adaptateur_evaluation as adaptateur
    from agentic.outils.documents import charger_ressources
    q = next(q for q in DEV if q["classe"] == "documents")
    contenu = json.dumps({"statut": "insuffisant", "blocs": []})
    s0 = campagne.creer_s0(c.RACINE, journal(tmp_path, horloge), lambda m, modele, p: JUSTE | {"contenu": contenu, "finish_reason": "stop"})
    r = s0(q["question"])
    assert len(r["preuves"]) > 0 and all(p["id"].startswith("D") for p in r["preuves"])
    ressources = charger_ressources(c.RACINE)
    for s in ("S1", "S2"):
        verdict = '{"probleme": "aucun", "sources_manquantes": [], "retour": ""}'
        ident = lambda messages: "STATUT: repondu\nIt can have several values " + _premier_id(messages) + "."      # noqa: E731
        repondre = adaptateur.creer(s, tmp_path, journal(tmp_path, horloge), FauxLLM(reponses=[appel("search_documents", "multivalued attribute"), ident, verdict]), ressources)
        rep = repondre(q["question"])
        assert rep["statut"] == "repondu" and rep["appels_llm"] == 3 and {p["id"] for p in rep["preuves"]} >= set(c.citations(rep["reponse"]))


def _premier_id(messages):
    import re
    return "[" + re.search(r"\bD\d+\b", next(str(m.content) for m in messages if m.type == "tool")).group(0) + "]"
