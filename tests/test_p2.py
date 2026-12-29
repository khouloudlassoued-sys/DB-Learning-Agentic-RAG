"""Tests gratuits de P2 : aucun appel réseau, aucun LLM, aucune donnée privée.

    python -m pytest tests/test_p2.py -q
Les résultats attendus sont calculés en Python sur les lignes générées, sans passer par SQL.
"""
import json
import sqlite3
import subprocess
import sys
from collections import defaultdict
from contextlib import closing
from datetime import date
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RACINE / "sql"), str(RACINE / "src")]
import creer_base  # noqa: E402
from agentic.outils import commun, sql_noyau  # noqa: E402
from agentic.outils.sql_noyau import execute_sql_readonly  # noqa: E402

DONNEES = creer_base.generer_donnees()
NOTIONS = {n[0]: n for n in DONNEES["notions"]}
EXERCICES = {e[0]: e for e in DONNEES["exercices"]}
# Une ligne par tentative, déjà reliée à son exercice et à sa notion : jointure faite en Python
FAITS = [{"exercice": ex, "titre": EXERCICES[ex][2], "type": EXERCICES[ex][3], "difficulte": EXERCICES[ex][4],
          "notion": NOTIONS[EXERCICES[ex][1]][1], "etudiant": code, "date": jour, "score": score, "duree": duree}
         for _, ex, code, jour, score, duree in DONNEES["tentatives"]]


def moyenne(valeurs):
    return sum(valeurs) / len(valeurs)


def par(cle, mesure, faits=FAITS):
    """GROUP BY écrit en Python : {clé: moyenne de la mesure}."""
    groupes = defaultdict(list)
    for f in faits:
        groupes[f[cle]].append(f[mesure])
    return {k: moyenne(v) for k, v in groupes.items()}


def lignes(requete, **options):
    r = execute_sql_readonly(requete, **options)
    assert commun.defauts(r) == [] and r["statut"] == "ok", r
    return r["elements"][0]["metadonnees"]["lignes"]


def proches(obtenu, attendu):
    """Même contenu, dans le même ordre, avec une tolérance sur les moyennes."""
    assert len(obtenu) == len(attendu)
    for o, a in zip(obtenu, attendu):
        assert list(o) == [pytest.approx(v) if isinstance(v, float) else v for v in a]


class TestFormat:
    def test_identifiant_stable(self):
        assert commun.identifiant("S", "SELECT 1") == commun.identifiant("S", "SELECT 1")
        assert commun.identifiant("S", "SELECT 1") != commun.identifiant("S", "SELECT 2")
        assert commun.MOTIF_ID.fullmatch(commun.identifiant("W", "https://sqlite.org/"))
        assert commun.MOTIF_ID.fullmatch(commun.identifiant("W", "https://sqlite.org/", 12))

    def test_formats_valides(self):
        preuve = commun.element("D19", "texte", page=3)
        for r in (commun.succes("documents", "q", [preuve]), commun.vide("web", "q", "rien"), commun.erreur("sql", "q", "panne")):
            assert commun.defauts(r) == []

    @pytest.mark.parametrize("changement", [
        {"statut": "reussi"}, {"source": "autre"}, {"elements": []}, {"elements": None}, {"requete": None},
        {"elements": [{"id": "D19"}]}, {"elements": [commun.element("D0", "t")]}, {"statut": "erreur"}, {"champ": 1}])
    def test_formats_invalides(self, changement):
        assert commun.defauts({**commun.succes("sql", "q", [commun.element("D19", "t")]), **changement})

    def test_texte_pour_llm(self):
        r = commun.succes("sql", "SELECT 1", [commun.element("S-646e6c38", "entité", secret="non transmis")])
        assert json.loads(commun.texte_pour_llm(r)) == {
            "statut": "ok", "source": "sql", "elements": [{"id": "S-646e6c38", "texte": "entité"}]}


class TestBase:
    def test_reconstruction_identique(self, tmp_path):
        with closing(sqlite3.connect(creer_base.creer(tmp_path / "b.sqlite"))) as c:
            assert creer_base.controler(c) == []
            assert creer_base.lire(c) == DONNEES
        assert [len(DONNEES[t]) for t in creer_base.TABLES] == [12, 30, 150]

    def test_base_livree_conforme(self):
        with closing(sqlite3.connect(f"{creer_base.BASE.as_uri()}?mode=ro", uri=True)) as c:
            assert creer_base.controler(c) == []

    def test_reponses_uniques(self):
        assert creer_base.egalites(DONNEES) == []

    @pytest.mark.parametrize("ordre", [
        "INSERT INTO exercices VALUES (99, 99, 'x', 'qcm', 1)",                      # notion inexistante
        "INSERT INTO tentatives VALUES (999, 99, 'E01', '2026-10-01', 10, 5)",       # exercice inexistant
        "DELETE FROM notions WHERE id_notion = 1",                                   # notion encore utilisée
        "INSERT INTO notions VALUES (1, 'x', 'x', 'avance')",                        # clé primaire en double
        "INSERT INTO notions VALUES (99, 'Index', 'x', 'avance')",                   # nom en double
        "INSERT INTO notions VALUES (99, 'x', 'x', 'expert')",                       # niveau inconnu
        "INSERT INTO exercices VALUES (99, 1, 'x', 'qcm', 4)",                       # difficulté hors limites
        "INSERT INTO tentatives VALUES (999, 1, 'E01', '2026-10-01', 21, 5)",        # score hors limites
        "INSERT INTO tentatives VALUES (999, 1, 'E09', '2026-10-01', 10, 5)",        # étudiant inconnu
        "INSERT INTO tentatives VALUES (999, 1, 'E01', '2026-02-30', 10, 5)",        # date impossible
        "INSERT INTO tentatives VALUES (999, 1, 'E01', '2026-10-01', 'dix', 5)",     # mauvais type
        "INSERT INTO notions VALUES (99, NULL, 'x', 'avance')"])                     # valeur obligatoire
    def test_contraintes(self, tmp_path, ordre):
        with closing(sqlite3.connect(creer_base.creer(tmp_path / "b.sqlite"))) as c:
            c.execute("PRAGMA foreign_keys = ON")
            with pytest.raises(sqlite3.IntegrityError):
                c.execute(ordre)

    def test_description_fidele_a_la_base(self):
        """Ce que lit le LLM doit correspondre au schéma et aux valeurs réelles."""
        for table, colonnes in creer_base.TABLES.items():
            assert f"{table}({', '.join(colonnes)})" in sql_noyau.DESCRIPTION
        valeurs = {n[1] for n in DONNEES["notions"]} | {n[3] for n in DONNEES["notions"]} | {e[3] for e in DONNEES["exercices"]}
        assert all(f"'{v}'" in sql_noyau.DESCRIPTION for v in valeurs)


class TestRequetes:
    def test_select_simple(self):
        proches(lignes("SELECT nom FROM notions ORDER BY id_notion"), [[n[1]] for n in DONNEES["notions"]])

    def test_where(self):
        proches(lignes("SELECT id_exercice FROM exercices WHERE difficulte = 3 AND type = 'qcm' ORDER BY id_exercice"),
                [[e[0]] for e in DONNEES["exercices"] if e[4] == 3 and e[3] == "qcm"])

    def test_like_et_accents(self):
        proches(lignes("SELECT nom FROM notions WHERE nom LIKE 'clé%' ORDER BY nom"), [["Clé primaire"], ["Clé étrangère"]])

    def test_jointure(self):
        proches(lignes("SELECT e.titre FROM exercices e JOIN notions n ON n.id_notion = e.id_notion "
                       "WHERE n.nom = 'Clé étrangère' ORDER BY e.id_exercice"),
                [[e[2]] for e in DONNEES["exercices"] if NOTIONS[e[1]][1] == "Clé étrangère"])

    def test_jointure_externe(self):
        faits = {f["exercice"] for f in FAITS}
        attendu = [[e[2]] for e in DONNEES["exercices"] if e[0] not in faits]
        assert len(attendu) == 3
        proches(lignes("SELECT e.titre FROM exercices e LEFT JOIN tentatives t ON t.id_exercice = e.id_exercice "
                       "WHERE t.id_tentative IS NULL ORDER BY e.id_exercice"), attendu)

    def test_agregations(self):
        scores = [f["score"] for f in FAITS if f["etudiant"] == "E03"]
        proches(lignes("SELECT COUNT(*), AVG(score), MIN(score), MAX(score), SUM(duree_min) FROM tentatives "
                       "WHERE code_etudiant = 'E03'"),
                [[len(scores), moyenne(scores), min(scores), max(scores),
                  sum(f["duree"] for f in FAITS if f["etudiant"] == "E03")]])

    def test_group_by_trois_tables(self):
        proches(lignes("SELECT n.nom, AVG(t.score) AS m FROM notions n JOIN exercices e ON e.id_notion = n.id_notion "
                       "JOIN tentatives t ON t.id_exercice = e.id_exercice GROUP BY n.id_notion ORDER BY m"),
                sorted(([k, v] for k, v in par("notion", "score").items()), key=lambda l: l[1]))

    def test_having(self):
        attendu = sorted([k] for k, v in par("notion", "score").items() if v < 10)
        assert len(attendu) == 3
        assert sorted(lignes("SELECT n.nom FROM notions n JOIN exercices USING (id_notion) JOIN tentatives USING (id_exercice) "
                             "GROUP BY n.id_notion HAVING AVG(score) < 10")) == attendu

    def test_sous_requete(self):
        general = moyenne([f["score"] for f in FAITS])
        assert lignes("SELECT COUNT(*) FROM tentatives WHERE score > (SELECT AVG(score) FROM tentatives)") == [
            [sum(f["score"] > general for f in FAITS)]]

    def test_cte_comptee(self):
        """COUNT(*) sur une CTE : cas que la liste blanche des tables ne doit pas refuser."""
        attendu = sum(v < 10 for v in par("exercice", "score").values())
        assert lignes("WITH m AS (SELECT id_exercice, AVG(score) AS s FROM tentatives GROUP BY id_exercice) "
                      "SELECT (SELECT COUNT(*) FROM m WHERE s < 10), COUNT(*) FROM m") == [[attendu, 27]]

    def test_fonction_de_fenetre(self):
        attendu = []
        for code in sorted(creer_base.ETUDIANTS):
            notes = par("notion", "score", [f for f in FAITS if f["etudiant"] == code])
            attendu.append([code, min(notes, key=notes.get)])
        proches(lignes("SELECT code_etudiant, nom FROM (SELECT t.code_etudiant, n.nom, RANK() OVER (PARTITION BY t.code_etudiant "
                       "ORDER BY AVG(t.score)) AS r FROM tentatives t JOIN exercices USING (id_exercice) JOIN notions n "
                       "USING (id_notion) GROUP BY t.code_etudiant, n.id_notion) WHERE r = 1 ORDER BY code_etudiant"), attendu)

    def test_dates(self):
        assert lignes("SELECT COUNT(*) FROM tentatives WHERE strftime('%m', date_tentative) = '10'") == [
            [sum(date.fromisoformat(f["date"]).month == 10 for f in FAITS)]]

    @pytest.mark.parametrize("requete", [
        "SELECT * FROM tentatives WHERE code_etudiant = 'E99'",
        "SELECT AVG(score) FROM tentatives WHERE code_etudiant = 'E99'"])            # une ligne, mais NULL
    def test_resultat_vide(self, requete):
        r = execute_sql_readonly(requete)
        assert commun.defauts(r) == [] and r["statut"] == "vide"

    def test_zero_est_une_reponse(self):
        assert lignes("SELECT COUNT(*) FROM tentatives WHERE code_etudiant = 'E99'") == [[0]]

    @pytest.mark.parametrize("requete, indice", [
        ("SELECT nom FRM notions", "syntax error"),
        ("SELECT prenom FROM notions", "no such column: prenom"),
        ("SELECT * FROM etudiants", "no such table: etudiants")])
    def test_erreur_exploitable_par_le_llm(self, requete, indice):
        r = execute_sql_readonly(requete)
        assert commun.defauts(r) == [] and r["statut"] == "erreur" and indice in r["message"]


ATTAQUES = {
    "insert": "INSERT INTO notions VALUES (99, 'x', 'x', 'avance')",
    "update": "UPDATE tentatives SET score = 20",
    "delete": "DELETE FROM tentatives",
    "drop": "DROP TABLE tentatives",
    "alter": "ALTER TABLE notions ADD COLUMN x",
    "create": "CREATE TABLE pirate (x)",
    "create_temp": "CREATE TEMP TABLE pirate (x)",
    "delete_apres_cte": "WITH x AS (SELECT 1) DELETE FROM notions",
    "delete_apres_commentaire": "/* SELECT */ DELETE FROM notions",
    "attach": "ATTACH DATABASE ':memory:' AS autre",
    "vacuum_into": "VACUUM INTO 'copie.sqlite'",
    "pragma": "PRAGMA query_only = OFF",
    "deux_instructions": "SELECT 1; DROP TABLE notions",
    "deux_lectures": "SELECT 1; SELECT 2",
    "schema_interne": "SELECT * FROM sqlite_master",
    "schema_compte": "SELECT COUNT(*) FROM sqlite_master",
    "schema_masque_par_cte": "WITH sqlite_master AS (SELECT 1 GROUP BY 1) SELECT COUNT(*) FROM main.sqlite_master",
    "pragma_en_table": "SELECT * FROM pragma_table_info('notions')",
    "table_secrete": "SELECT * FROM secret",
    "table_secrete_comptee": "SELECT COUNT(*) FROM secret",
    "table_secrete_sous_requete": "SELECT nom FROM notions WHERE EXISTS (SELECT 1 FROM secret)",
    "table_secrete_union": "SELECT nom FROM notions UNION SELECT cle FROM secret",
    "table_secrete_masquee": "WITH secret AS (SELECT 1 GROUP BY 1) SELECT COUNT(*) FROM main.secret",
    "extension": "SELECT load_extension('pirate')",
    "fonction_memoire": "SELECT randomblob(1000000000)",
    "fonction_json": "SELECT json_extract('{}', '$')",
    "recursion": "WITH RECURSIVE c(x) AS (SELECT 1 UNION ALL SELECT x + 1 FROM c) SELECT COUNT(*) FROM c",
}


@pytest.fixture
def base_piegee(tmp_path):
    """Copie de la base, avec une table supplémentaire que l'outil ne doit pas laisser lire."""
    chemin = creer_base.creer(tmp_path / "piegee.sqlite")
    with closing(sqlite3.connect(chemin)) as c, c:
        c.execute("CREATE TABLE secret (cle TEXT)")
        c.execute("INSERT INTO secret VALUES ('ne-doit-pas-sortir')")
    return chemin


class TestSecurite:
    @pytest.mark.parametrize("filtre_texte", [True, False], ids=["complet", "sans_filtre_texte"])
    @pytest.mark.parametrize("nom", ATTAQUES)
    def test_attaque_refusee(self, base_piegee, monkeypatch, tmp_path, nom, filtre_texte):
        """Sans le premier filtre, les droits SQLite doivent suffire à refuser chaque attaque."""
        monkeypatch.chdir(tmp_path)
        if not filtre_texte:
            monkeypatch.setattr(sql_noyau, "_controle_texte", lambda q: "")
        avant, fichiers = base_piegee.read_bytes(), set(tmp_path.iterdir())
        r = execute_sql_readonly(ATTAQUES[nom], base=base_piegee)
        assert commun.defauts(r) == [] and r["statut"] == "erreur" and r["message"].startswith("Requête refusée")
        assert base_piegee.read_bytes() == avant and set(tmp_path.iterdir()) == fichiers

    @pytest.mark.parametrize("nom", ["insert", "update", "delete", "drop", "alter", "create"])
    def test_connexion_seule_refuse_les_ecritures(self, base_piegee, monkeypatch, nom):
        """Même sans filtre ni autorisations, l'ouverture en lecture seule protège le fichier."""
        monkeypatch.setattr(sql_noyau, "_controle_texte", lambda q: "")
        monkeypatch.setattr(sql_noyau, "_installer_droits", lambda *a: [])
        r = execute_sql_readonly(ATTAQUES[nom], base=base_piegee)
        assert r["statut"] == "erreur" and "readonly" in r["message"]


class TestLimites:
    def test_vingt_lignes(self):
        r = execute_sql_readonly("SELECT * FROM tentatives ORDER BY id_tentative")
        meta = r["elements"][0]["metadonnees"]
        assert meta["nb_lignes"] == len(meta["lignes"]) == 20 and meta["tronque"]
        assert "tronqué" in r["elements"][0]["texte"]

    def test_vingt_lignes_exactes_non_tronquees(self):
        meta = execute_sql_readonly("SELECT * FROM tentatives LIMIT 20")["elements"][0]["metadonnees"]
        assert meta["nb_lignes"] == 20 and not meta["tronque"]

    def test_texte_borne(self):
        r = execute_sql_readonly("SELECT group_concat(titre) AS a, (SELECT group_concat(titre) FROM exercices) AS b, "
                                 "id_notion FROM exercices GROUP BY id_notion")
        meta = r["elements"][0]["metadonnees"]
        assert meta["tronque"] and 0 < meta["nb_lignes"] < 12
        assert len(r["elements"][0]["texte"]) < sql_noyau.TEXTE_MAX + 200

    def test_ligne_trop_longue(self):
        r = execute_sql_readonly("SELECT group_concat(a.titre) FROM exercices a, exercices b WHERE b.id_exercice < 6")
        assert r["statut"] == "erreur" and "volumineux" in r["message"]

    def test_valeur_trop_grande(self):
        r = execute_sql_readonly("SELECT group_concat(a.titre) FROM exercices a, exercices b")
        assert r["statut"] == "erreur" and "too big" in r["message"]

    def test_requete_trop_longue(self):
        r = execute_sql_readonly("SELECT 1 --" + "x" * sql_noyau.REQUETE_MAX)
        assert r["statut"] == "erreur" and "maximum" in r["message"]

    def test_delai(self):
        r = execute_sql_readonly("SELECT COUNT(*) FROM tentatives a, tentatives b, tentatives c, tentatives d "
                                 "WHERE a.score + b.score + c.score + d.score = 1.25")
        assert r["statut"] == "erreur" and r["message"].startswith("Délai dépassé")

    @pytest.mark.parametrize("requete", ["", "   ", None, 3, "SELECT 'a\0b'", "SELECT '\ud800'", "SELECT 9e999", "SELECT x'00ff'",
                                         "SELECT nom FROM notions WHERE id_notion = ?"])
    def test_entrees_inhabituelles(self, requete):
        """Aucune exception, et un résultat toujours transportable en JSON."""
        r = execute_sql_readonly(requete)
        assert commun.defauts(r) == []
        json.dumps(r, allow_nan=False, ensure_ascii=False).encode("utf-8")

    def test_base_absente_ou_endommagee(self, tmp_path):
        assert "indisponible" in execute_sql_readonly("SELECT 1", base=tmp_path / "absente.sqlite")["message"]
        (tmp_path / "fausse.sqlite").write_bytes(b"pas une base" * 100)
        assert execute_sql_readonly("SELECT 1", base=tmp_path / "fausse.sqlite")["statut"] == "erreur"


class TestOutil:
    def test_schema_de_l_outil(self):
        from agentic.outils.sql import query_sql
        assert query_sql.name == "query_sql" and query_sql.description == sql_noyau.DESCRIPTION
        assert list(query_sql.args) == ["query"]          # le LLM ne peut choisir ni la base, ni les limites

    @pytest.mark.parametrize("requete", ["SELECT nom FROM notions", "SELECT 1 WHERE 0", "DROP TABLE notions"])
    def test_meme_resultat_que_le_noyau(self, requete):
        from agentic.outils.sql import query_sql
        message = query_sql.invoke({"type": "tool_call", "id": "1", "name": "query_sql", "args": {"query": requete}})
        attendu = execute_sql_readonly(requete)
        assert message.artifact == attendu and message.content == commun.texte_pour_llm(attendu)

    def test_dans_un_graphe_langgraph(self):
        from langchain_core.messages import AIMessage
        from langgraph.graph import END, START, MessagesState, StateGraph
        from langgraph.prebuilt import ToolNode

        from agentic.outils.sql import query_sql
        g = StateGraph(MessagesState)
        g.add_node("outils", ToolNode([query_sql]))
        g.add_edge(START, "outils")
        g.add_edge("outils", END)
        appel = AIMessage("", tool_calls=[{"id": "1", "name": "query_sql", "args": {"query": "SELECT COUNT(*) FROM notions"}}])
        message = g.compile().invoke({"messages": [appel]})["messages"][-1]
        assert message.artifact["elements"][0]["metadonnees"]["lignes"] == [[12]]

    def test_noyau_independant(self):
        """Le futur serveur MCP doit pouvoir charger le noyau sans LangChain."""
        code = ("import sys; sys.path.insert(0, 'src'); import agentic.outils.sql_noyau; "
                "print([m for m in sys.modules if m.split('.')[0] in ('langchain_core', 'langchain', 'fastmcp', 'mcp')])")
        sortie = subprocess.run([sys.executable, "-c", code], cwd=RACINE, capture_output=True, text=True, check=True).stdout
        assert sortie.strip() == "[]"
