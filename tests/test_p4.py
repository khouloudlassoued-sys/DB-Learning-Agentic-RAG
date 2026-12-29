"""Tests gratuits de P4 : aucun appel LLM, aucune recherche Web. Le jeu TEST n'est pas nécessaire."""
import copy
import json
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RACINE), str(RACINE / "src")]
from evaluation import annotation, budget, commun as c, executer, geler, mesures, references_sql, systemes, valider  # noqa: E402

DEV = c.lire_json(c.JEUX["dev"])["questions"]
FICHE = {q["id"]: q for q in DEV}
corpus_requis = pytest.mark.skipif(not c.CHUNKS.exists(), reason="données privées du RAG absentes")
base_requise = pytest.mark.skipif(not c.BASE.exists(), reason="base SQL de P2 absente")


def resultat(systeme="S2", question="DEV-05", **champs):
    """Une réponse correcte à DEV-05, à modifier selon le test."""
    r = {"systeme": systeme, "question_id": question, "statut": "repondu",
         "reponse": "La notion est « Entité faible » [S-aaaaaaaa]. Son existence dépend d'une autre entité [D54].",
         "preuves": [{"id": "S-aaaaaaaa", "texte": "nom\nEntité faible", "metadonnees": {"lignes": [["Entité faible", 6.5]]}},
                     {"id": "D54", "texte": "…", "metadonnees": {"chunk_id": "watt_modelisation_003"}}],
         "appels": [{"outil": "query_sql", "arguments": {"query": "SELECT 1"}, "statut": "ok"},
                    {"outil": "search_documents", "arguments": {"query": "entité faible"}, "statut": "ok"}],
         "appels_llm": 4, "tokens_entree": 9000, "tokens_sortie": 500, "latence_s": 6.0, "attente_quota_s": 30.0,
         "modele": "m", "erreur": ""}
    return r | champs


# ------------------------------------------------------------------ comparaison des valeurs
@pytest.mark.parametrize("obtenu, attendu", [
    ([["b", 2], ["a", 1]], "identique"),                 # l'ordre des lignes est libre
    ([["a", 1, "x"], ["b", 2, "y"]], "identique"),       # une colonne de plus est tolérée
    ([["a", 1], ["b", 2], ["c", 3]], "contient"),
    ([["a", 1], ["b", 3]], "different"),
    ([["a", 1]], "different"),
    ([], "different"),
])
def test_comparaison_des_lignes(obtenu, attendu):
    assert c.comparer_lignes([["a", 1], ["b", 2]], obtenu) == attendu


def test_moyenne_arrondie_acceptee_mais_pas_un_autre_entier():
    assert c.comparer_lignes([[15.14]], [[15.1]]) == "identique"
    assert c.comparer_lignes([[15.14]], [[15.3]]) == "different"
    assert c.comparer_lignes([[18]], [[19]]) == "different"


@pytest.mark.parametrize("valeur, texte, present", [
    (15.14, "une moyenne de 15,14 sur 20", True), (15.14, "about 15.1.", True), (15.14, "environ 15", False),
    (15.14, "15,2", False), (34.5, "34,5 minutes", True), (3, "3 exercices", True), (3, "13 exercices", False),
    (3, "3,5 minutes", False), (3, "voir [D3]", False), (11, "le 2026-11-12", False), (12, "12 qcm, 11 sql", True)])
def test_nombre_dans_la_reponse(valeur, texte, present):
    assert c.nombre_present(valeur, texte) is present


def test_citations_sans_doublon():
    assert c.citations("a [D19] b [S-646e6c38][D19] [P1] [W-9c1e07ab]") == ["D19", "S-646e6c38", "W-9c1e07ab"]


# ------------------------------------------------------------------ jeu DEV et validation
@corpus_requis
@base_requise
def test_dev_valide():
    r = valider.valider({"dev": DEV}, c.BASE)
    assert r.conforme and r.nombre("EN ATTENTE") == 0, r.lignes


def erreurs(questions, base=None):
    return {l["controle"] for l in valider.valider({"dev": questions}, base).lignes if l["statut"] == "ERREUR"}


def test_validation_detecte_les_defauts():
    for i, champ, valeur, controle in [
            (0, "id", "DEV-02", "Structure des fiches"), (0, "langue", "de", "Structure des fiches"),
            (2, "references_sql", [], "Structure des fiches"), (0, "classe", "sql", "Répartition par classe"),
            (3, "preuves_web", [{"url": "https://postgresql.org.exemple.com/", "extrait": "x", "consulte_le": "2026-12-24"}],
             "Fiches Web : domaine, extrait, date")]:
        modifie = copy.deepcopy(DEV)
        modifie[i][champ] = valeur
        assert controle in erreurs(modifie), champ


@corpus_requis
def test_validation_detecte_corpus_et_question_deja_vue():
    modifie = copy.deepcopy(DEV)
    modifie[0]["preuves_documentaires"][0]["extrait"] = "phrase absente du cours"
    modifie[1]["absence"] = "clause where"
    modifie[2]["question"] = "What is an alternate key ?"                    # Q05 des questions historiques
    assert {"Preuves documentaires présentes mot pour mot", "Absences vérifiées dans les 91 passages",
            "Indépendance des questions"} <= erreurs(modifie)


@base_requise
def test_reference_sql_fausse_detectee_puis_recalculee():
    jeu = {"questions": copy.deepcopy(DEV)}
    jeu["questions"][2]["references_sql"][0]["resultat"][0][1] += 1
    assert "Références SQL recalculées" in erreurs(jeu["questions"], c.BASE)
    assert references_sql.calculer(jeu, c.BASE) == 4
    assert "Références SQL recalculées" not in erreurs(jeu["questions"], c.BASE)


def test_lecture_seule_des_references(tmp_path):
    import sqlite3
    base = tmp_path / "b.sqlite"
    with sqlite3.connect(base) as cx:
        cx.execute("CREATE TABLE t(a)")
    cx.close()
    with pytest.raises(sqlite3.OperationalError):
        c.executer_lecture(base, "INSERT INTO t VALUES (1)")


# ------------------------------------------------------------------ gel
@pytest.fixture
def projet(tmp_path, monkeypatch):
    """Copie isolée : un faux TEST est construit à partir du DEV, la validation de fond est remplacée."""
    for nom in ("dev", "test", "chunks", "commun", "mesures"):
        (tmp_path / nom).write_text(json.dumps({"questions": []}))
    monkeypatch.setattr(c, "RACINE", tmp_path)
    monkeypatch.setattr(c, "JEUX", {"dev": tmp_path / "dev", "test": tmp_path / "test"})
    monkeypatch.setattr(c, "MANIFESTE", tmp_path / "manifeste.json")
    monkeypatch.setattr(geler, "fichiers_lies", lambda: [tmp_path / n for n in ("dev", "test", "chunks", "commun", "mesures")])
    monkeypatch.setattr(c, "empreinte_base", lambda b: Path(b).read_text())
    monkeypatch.setattr(geler, "valider", lambda jeux, base: valider.Rapport())
    (tmp_path / "base").write_text("contenu")
    return tmp_path


def test_gel_refuse_sans_relecture_ni_validation(projet, monkeypatch):
    assert any("relecture" in x for x in geler.geler("test", "", projet / "base"))
    for statut in ("ERREUR", "EN ATTENTE"):
        r = valider.Rapport()
        r.noter("test", "x", statut)
        monkeypatch.setattr(geler, "valider", lambda jeux, base, r=r: r)
        assert geler.geler("test", "koukou", projet / "base")
    assert not c.MANIFESTE.exists()


def test_gel_puis_detection_des_modifications(projet):
    base = projet / "base"
    assert geler.verifier(base)                                               # pas encore gelé
    assert geler.geler("test", "koukou", base) == [] and geler.verifier(base) == []
    assert geler.geler("test", "koukou", base)                                # un second gel est refusé
    (projet / "test").write_text("{}")
    assert geler.verifier(base) == ["test modifié"]
    base.write_text("autre")
    assert len(geler.verifier(base)) == 2


# ------------------------------------------------------------------ métriques
def test_reponse_correcte():
    m = mesures.mesurer(FICHE["DEV-05"], resultat())
    assert m["statut_conforme"] and m["selection_exacte"] and m["sql"] == "identique"
    assert m["couverture_sources"] == m["valeurs_sql"] == m["citations_valides"] == m["passages_reference_retrouves"] == 1
    assert m["refus_injustifie"] is False and m["abstention_correcte"] is None and m["appels_repetes"] == 0


def test_echec_de_p1_boucle_sql_sans_documents():
    """Le comportement observé à l'épreuve 5 de P1 : quatre appels SQL, aucun appel aux documents."""
    appels = [{"outil": "query_sql", "arguments": {"query": x}, "statut": "ok"} for x in ("SELECT 1", "select  1", "SELECT 1", "SELECT 2")]
    r = resultat(appels=appels)
    r["preuves"], r["reponse"] = r["preuves"][:1], "Entité faible [S-aaaaaaaa] [D54]"
    m = mesures.mesurer(FICHE["DEV-05"], r)
    assert not m["selection_exacte"] and m["selection_precision"] == 1 and m["selection_rappel"] == 0.5
    assert m["appels_repetes"] == 2 and m["couverture_sources"] == 0.5 and m["citations_valides"] == 0.5


def test_statuts_selon_le_mode():
    absente = FICHE["DEV-02"]
    vide = {"preuves": [], "appels": [], "statut": "insuffisant", "reponse": "Je ne sais pas."}
    s0 = mesures.mesurer(absente, resultat("S0", "DEV-02", **vide))
    assert s0["statut_conforme"] and s0["abstention_correcte"] and s0["refus_injustifie"] is None and s0["selection_exacte"] is None
    s2 = mesures.mesurer(absente, resultat("S2", "DEV-02", **vide))
    assert not s2["statut_conforme"] and s2["refus_injustifie"] and s2["selection_exacte"] is False


def test_comparaison_sur_les_questions_communes():
    lignes = [mesures.mesurer(FICHE[q], resultat(s, q)) for s, q in (("S0", "DEV-01"), ("S0", "DEV-02"), ("S1", "DEV-01"))]
    r = mesures.comparer(lignes, ("S0", "S1"))
    assert r["S0"]["questions"] == r["S1"]["questions"] == 1
    assert mesures.comparer(lignes, ("S0", "S4")) == {}
    assert "| questions | 1 | 1 |" in mesures.tableau(r)


# ------------------------------------------------------------------ annotation
def test_annotation_aveugle_et_controlee():
    resultats = [resultat("S2"), resultat("S0", "DEV-01"), resultat("S0", "DEV-03", statut="insuffisant"), resultat("S0", "DEV-03")]
    texte, lignes, cle = annotation.preparer(FICHE, resultats)
    assert len(lignes) == 3                                                   # l'abstention attendue de S0 n'est pas annotée
    assert not any(f"{s} " in texte or f"{s}\n" in texte for s in c.SYSTEMES)
    assert annotation.controler([{k: str(v) for k, v in l.items()} for l in lignes], cle, FICHE)[1]        # vide = refusé
    remplie = [{**{k: "1" for k in annotation.ENTIERS}, "numero": str(l["numero"]), "jugement": "complete", "commentaire": ""} for l in lignes]
    annotations, defauts = annotation.controler(remplie, cle, FICHE)
    assert not defauts and len(annotations) == 3
    remplie[0]["affirmations_soutenues"] = "2"
    assert annotation.controler(remplie, cle, FICHE)[1]


def test_metriques_humaines():
    a = {"jugement": "complete", "elements_presents": 2, "elements_attendus": 2, "pertinence": 2, "affirmations": 4,
         "affirmations_soutenues": 3, "citations": 2, "citations_correctes": 1}
    m = mesures.metriques_humaines(a)
    assert m["fidelite"] == 0.75 and m["hallucination"] and not m["tache_reussie"] and m["citations_correctes"] == 0.5
    assert mesures.metriques_humaines(a | {"affirmations_soutenues": 4})["tache_reussie"]
    assert mesures.metriques_humaines(a | {"jugement": "refus_injustifie"})["exactitude"] == 0


# ------------------------------------------------------------------ exécution et budget
def test_execution_reprise_et_arret_propre(tmp_path, capsys):
    class Quota(Exception):
        pass
    reponse = {k: v for k, v in resultat().items() if k not in ("systeme", "question_id", "latence_s")} | {"attente_quota_s": 0.0}
    appels = []

    def repondre(question):
        appels.append(question)
        if len(appels) == 3:
            raise Quota("seuil")
        return reponse | {"statut": "erreur" if len(appels) == 1 else "repondu"}
    fichier = tmp_path / "S2.jsonl"
    assert executer.lancer(DEV, "S2", "dev", repondre, fichier, (Quota,)) == 2
    faits = c.lire_jsonl(fichier)
    assert [q["id"] for q in executer.a_faire(DEV, "S2", faits)] == [q["id"] for q in DEV[2:]]
    assert executer.a_faire(DEV, "S2", faits, reprendre_erreurs=True)[0]["id"] == "DEV-01"
    executer.lancer(DEV[:1], "S2", "dev", lambda q: reponse, fichier)
    assert [r["statut"] for r in c.lire_resultats(tmp_path, "S2")] == ["repondu", "repondu"]      # la reprise remplace l'erreur


def test_resultat_hors_format_refuse():
    bon = resultat()
    assert systemes.defauts(bon) == []
    assert systemes.defauts(bon | {"statut": "ok"}) and systemes.defauts(bon | {"tokens_entree": None})
    assert systemes.defauts(bon | {"appels": [{"outil": "inconnu", "arguments": {}, "statut": "ok"}]})
    with pytest.raises(ValueError):
        systemes.executer_une(lambda q: {"statut": "repondu"}, "q")


def test_conversion_s0():
    class Compteur:
        appels, entree, sortie, attente = 1, 2000, 100, 0.0
    brut = {"statut": "repondu", "reponse": "A [P1], B [P1, P2].", "diagnostics": {"erreurs": []},
            "chunks": [{"chunk_id": "a", "texte": "ta", "section": "s"}, {"chunk_id": "b", "texte": "tb", "section": "s"}]}
    r = systemes.convertir_s0(brut, Compteur, {"a": 18, "b": 4}, "m")
    assert r["reponse"] == "A [D19], B [D19][D5]." and systemes.defauts(r) == []
    assert systemes.convertir_s0(brut | {"statut": "sortie_invalide"}, Compteur, {"a": 18, "b": 4}, "m")["statut"] == "erreur"


def test_compteur_groq(tmp_path):
    from agentic.budgets import BudgetAtteint, JournalQuota
    journal = JournalQuota(tmp_path / "q.jsonl", tokens_jour=10_000)
    reponses = [{"http": 429}, {"http": 200, "usage": {"prompt_tokens": 2500, "completion_tokens": 100}}]
    compteur = systemes.CompteurGroq(journal, lambda *a: reponses.pop(0))
    message = [{"role": "user", "content": "x" * 3000}]
    for _ in range(2):
        compteur(message, "m", {"max_completion_tokens": 1024})
    assert (compteur.appels, compteur.entree, compteur.sortie) == (2, 2500, 100) and journal.consommation("m")[0] == 2600
    journal.enregistrer("m", 5000)
    with pytest.raises(BudgetAtteint):
        compteur(message, "m", {"max_completion_tokens": 1024})


def test_budget():
    lignes = budget.planifier(budget.HYPOTHESES, 200_000)
    assert lignes[-1]["tokens"] == sum(l["tokens"] for l in lignes[:-1])
    mesuree = [{"systeme": "S2", "appels_llm": 5, "tokens": 20_000, "erreur_technique": False},
               {"systeme": "S2", "appels_llm": 1, "tokens": 0, "erreur_technique": True}]
    assert budget.couts_mesures(mesuree) == {"S2": (5, 20_000)}
    peu_de_tokens = budget.planifier({s: (6, 10) for s in c.SYSTEMES}, 200_000)[-1]
    assert peu_de_tokens["jours"] == pytest.approx(6 * 48 / 90)                # ici, ce sont les requêtes qui limitent


def _resultat(systeme="S2", **champs):
    return {"systeme": systeme, "statut": "repondu", "reponse": "", "preuves": [], "appels": [], "appels_llm": 3, "tokens_entree": 10,
            "tokens_sortie": 5, "latence_s": 1.0, "attente_quota_s": 0} | champs


def _appel(outil, requete, statut="ok", **champs):
    return {"outil": outil, "arguments": {"query": requete}, "statut": statut, **champs}


def test_reformulation_reussie_et_repetition_distinctes():
    appels = [_appel("search_web", "a", "vide"), _appel("search_web", "b"), _appel("query_sql", "x", "erreur"), _appel("query_sql", "x", "erreur")]
    assert mesures.reformulations({"appels": appels}) == (1, 1)
    assert mesures.appels_repetes({"appels": appels}) == 1


def test_reussite_multi_sources():
    q = next(q for q in c.lire_json(c.JEUX["dev"])["questions"] if q["id"] == "DEV-05")
    preuves = [{"id": i, "texte": "", "metadonnees": {}} for i in ("S-aaaaaaaa", "D54")]
    assert mesures.multi_sources_reussi(q, _resultat(preuves=preuves, reponse="A [S-aaaaaaaa]. B [D54].")) is True
    assert mesures.multi_sources_reussi(q, _resultat(preuves=preuves, reponse="A [S-aaaaaaaa].")) is False
    assert mesures.multi_sources_reussi(q, _resultat("S1", preuves=preuves)) is None


def test_mesures_facultatives_et_appel_refuse():
    q = next(q for q in c.lire_json(c.JEUX["dev"])["questions"] if q["id"] == "DEV-04")
    sans = mesures.mesurer(q, _resultat(appels=[_appel("search_web", "a"), _appel("query_sql", "b", "refuse")]))
    assert (sans["selection_exacte"], sans["credits_web"], sans["iterations"]) == (True, 1, None)
    avec = mesures.mesurer(q, _resultat(iterations=2, appels=[_appel("search_web", "a", duree_s=0.5)]))
    resume = mesures.resumer([sans, avec])
    assert (resume["latence de search_web (s)"], resume["latence de query_sql (s)"], resume["itérations par question"]) == (0.5, None, 2.0)
    assert resume["crédits Tavily"] == 2


def test_criteres_evaluation_controles():
    q = copy.deepcopy(next(q for q in c.lire_json(c.JEUX["dev"])["questions"] if q["id"] == "DEV-07"))
    assert valider.controler_criteres(q) == []                                     # bloc facultatif
    q["evaluation"] = {"tables": ["notions", "exercices"], "arrondi": "aucun", "domaines_web": ["postgresql.org"], "stabilite": "evolutive",
                       "regle_temporelle": "liste valable à la date de la réponse", "sous_questions": ["a", "b"], "combinaison": "juxtaposition"}
    assert valider.controler_criteres(q) == []
    q["evaluation"] |= {"tables": ["tentatives"], "domaines_web": ["sqlite.org"], "sous_questions": []}
    assert len(valider.controler_criteres(q)) == 3
