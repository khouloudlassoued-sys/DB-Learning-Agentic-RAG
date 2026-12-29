"""Essais de P8a : le SQL Tool en accès direct et par MCP.

    python scripts/essais_p8a.py parite          # gratuit : mêmes preuves dans les deux accès, requêtes interdites comprises
    python scripts/essais_p8a.py latence         # gratuit : 100 appels directs, 100 appels par MCP
    python scripts/essais_p8a.py integration     # gratuit : S2 et S3 suivent le même scénario, LLM simulé
    python scripts/essais_p8a.py reel            # affiche le plan et le budget, aucun appel
    python scripts/essais_p8a.py reel --lancer   # CONSOMME DU QUOTA GROQ : questions DEV en S3
    python scripts/essais_p8a.py bilan           # relit les résultats, aucun appel

Seules des questions DEV sont utilisées. Le TEST n'est jamais lu.
"""
import argparse
import hashlib
import json
import os
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RACINE / "src"), str(RACINE / "scripts")]
import essais_p5  # noqa: E402
from agentic.budgets import JournalQuota  # noqa: E402
from agentic.config import MODELE  # noqa: E402
from agentic.graphe import AgentDBLearning  # noqa: E402
from agentic.llm import ClientLLM, creer_modele  # noqa: E402
from agentic.outils import commun, documents  # noqa: E402
from agentic.outils.fabrique import creer_outils  # noqa: E402
from agentic.outils.pont_mcp import SERVEUR, PontMCP, avec_sql_mcp  # noqa: E402
from agentic.outils.sql import query_sql  # noqa: E402
from agentic.simulation import FauxLLM, appel, faux_outils  # noqa: E402
from agentic.trace import Trace  # noqa: E402

DOSSIER = RACINE / "results" / "p8a"
REELS = DOSSIER / "essais_reels.jsonl"
REFERENCE_S2 = RACINE / "results" / "p5" / "essais_reels.jsonl"
# Coût mesuré en S2 pendant P5. S3 envoie les mêmes messages au LLM : le coût attendu est donc le même.
COUT_S2 = {"DEV-03": (3, 3_817), "DEV-05": (4, 8_913)}
RESERVE = (8, 19_000)           # appels et tokens à garder avant une question : le Critic ne doit pas manquer de quota

MOYENNES = ("SELECT n.nom, ROUND(AVG(t.score), 2) AS moyenne FROM notions n JOIN exercices e USING (id_notion) "
            "JOIN tentatives t USING (id_exercice) GROUP BY n.nom ORDER BY moyenne")
REQUETES = {
    "valide": [
        "SELECT nom FROM notions ORDER BY id_notion",
        "SELECT id_exercice, titre FROM exercices WHERE difficulte = 3 AND type = 'qcm'",
        "SELECT nom FROM notions WHERE nom LIKE 'clé%' ORDER BY nom",
        "SELECT type, COUNT(*) AS nb FROM exercices GROUP BY type ORDER BY nb DESC",
        MOYENNES,
        "SELECT code_etudiant, AVG(score) FROM tentatives GROUP BY code_etudiant HAVING AVG(score) > 12",
        "SELECT COUNT(*) FROM tentatives WHERE score > (SELECT AVG(score) FROM tentatives)",
        "WITH m AS (SELECT id_exercice, AVG(score) AS s FROM tentatives GROUP BY id_exercice) SELECT COUNT(*) FROM m WHERE s < 10",
        "SELECT code_etudiant, RANK() OVER (ORDER BY AVG(score) DESC) AS rang FROM tentatives GROUP BY code_etudiant",
        "SELECT COUNT(*) FROM tentatives WHERE strftime('%m', date_tentative) = '10'",
        "SELECT NULL AS n, 0 AS z, 8.0 AS reel, 'é | œ' AS texte",
        "SELECT * FROM tentatives ORDER BY id_tentative",                                      # plus de 20 lignes : tronqué
    ],
    "vide": ["SELECT * FROM tentatives WHERE code_etudiant = 'E99'", "SELECT AVG(score) FROM tentatives WHERE code_etudiant = 'E99'"],
    "erreur": ["SELECT nom FRM notions", "SELECT prenom FROM notions", "SELECT * FROM etudiants", "", "SELECT 1 --" + "x" * 2_000],
    "interdite": [
        "INSERT INTO notions VALUES (99, 'x', 'x', 'avance')", "UPDATE tentatives SET score = 20", "DELETE FROM tentatives",
        "DROP TABLE tentatives", "ATTACH DATABASE ':memory:' AS autre", "PRAGMA query_only = OFF", "SELECT 1; DROP TABLE notions",
        "SELECT * FROM sqlite_master", "SELECT COUNT(*) FROM sqlite_master", "SELECT randomblob(1000000000)",
        "SELECT load_extension('pirate')",
        "WITH RECURSIVE c(x) AS (SELECT 1 UNION ALL SELECT x + 1 FROM c) SELECT COUNT(*) FROM c",
    ],
}
ATTENDU = {"valide": "ok", "vide": "vide", "erreur": "erreur", "interdite": "erreur"}


def invoquer(outil, requete):
    """Appel comme dans le graphe. Retour : (texte pour le LLM, preuves, durée en ms)."""
    debut = time.perf_counter()
    m = outil.invoke({"type": "tool_call", "id": "1", "name": outil.name, "args": {"query": requete}})
    return m.content, m.artifact, (time.perf_counter() - debut) * 1000


def empreinte_transport():
    """Code propre à S3. Les réglages de l'agent ont leur propre empreinte, calculée comme en P5."""
    from agentic.outils import pont_mcp
    return hashlib.sha256(SERVEUR.read_bytes() + Path(pont_mcp.__file__).read_bytes()).hexdigest()[:12]


def ecrire(nom, contenu):
    DOSSIER.mkdir(parents=True, exist_ok=True)
    entete = {"date_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "empreinte_agent": essais_p5.empreinte_agent(),
              "empreinte_transport": empreinte_transport()}
    (DOSSIER / nom).write_text(json.dumps(entete | contenu, ensure_ascii=False, indent=2), encoding="utf-8")


def lire(nom):
    fichier = DOSSIER / nom
    return json.loads(fichier.read_text(encoding="utf-8")) if fichier.is_file() else None


# ------------------------------------------------------------------ essais gratuits
def parite():
    """Chaque requête passe par les deux accès. Texte et preuves doivent être strictement égaux."""
    fiches = []
    with PontMCP() as pont:
        for famille, requetes in REQUETES.items():
            for requete in requetes:
                texte_d, preuves_d, _ = invoquer(query_sql, requete)
                texte_m, preuves_m, _ = invoquer(pont.outil, requete)
                # json.dumps distingue 8 et 8.0, que Python juge égaux
                identique = texte_d == texte_m and json.dumps(preuves_d) == json.dumps(preuves_m)
                fiches.append({"famille": famille, "requete": requete[:200], "statut": preuves_m["statut"],
                               "ids": [e["id"] for e in preuves_m["elements"]], "message": preuves_m["message"],
                               "identique": identique, "statut_attendu": preuves_m["statut"] == ATTENDU[famille]})
    for famille in REQUETES:
        f = [x for x in fiches if x["famille"] == famille]
        print(f"  {famille:<10} {sum(x['identique'] for x in f)}/{len(f)} identiques, {sum(x['statut_attendu'] for x in f)}/{len(f)} au statut attendu")
    ok = all(x["identique"] and x["statut_attendu"] for x in fiches)
    ecrire("parite.json", {"conforme": ok, "requetes": fiches})
    print(f"PARITÉ : {sum(x['identique'] for x in fiches)}/{len(fiches)}")
    return 0 if ok else 1


def latence(n=100):
    """Même requête, n fois par accès, en alternant pour que la charge de la machine pèse autant sur les deux."""
    durees = {"direct": [], "mcp": []}
    debut = time.perf_counter()
    with PontMCP() as pont:
        demarrage = (time.perf_counter() - debut) * 1000
        for _ in range(n):
            durees["direct"].append(invoquer(query_sql, MOYENNES)[2])
            durees["mcp"].append(invoquer(pont.outil, MOYENNES)[2])
    resume = {k: {"mediane_ms": round(statistics.median(v), 2), "p95_ms": round(sorted(v)[int(0.95 * n) - 1], 2), "max_ms": round(max(v), 2)}
              for k, v in durees.items()}
    ecrire("latence.json", {"appels_par_acces": n, "demarrage_ms": round(demarrage), "resume": resume,
                            "durees_ms": {k: [round(x, 3) for x in v] for k, v in durees.items()}})
    for acces, r in resume.items():
        print(f"  {acces:<7} médiane {r['mediane_ms']:>6} ms   95e centile {r['p95_ms']:>6} ms   maximum {r['max_ms']:>6} ms")
    print(f"  Démarrage du serveur : {demarrage:.0f} ms, une seule fois par session")
    return 0


def integration():
    """Même graphe et même scénario en S2 puis en S3 : seul le chemin de query_sql change. LLM, Documents et Web simulés."""
    accord = '{"probleme": "aucun", "sources_manquantes": [], "retour": ""}'
    faux = "SELECT nom, moyenne FROM notions"                       # colonne inconnue : le LLM reçoit l'erreur et corrige
    scenario = lambda: [appel("query_sql", faux), appel("query_sql", MOYENNES), appel("search_documents", "valeur NULL"),  # noqa: E731
                        f"STATUT: repondu\nLa notion la plus faible est « Valeur NULL » [{commun.identifiant('S', MOYENNES)}]. "
                        "Le cours définit la notion [D19].", accord]
    directs = [query_sql if o.name == query_sql.name else o for o in faux_outils()]
    resultats, vus = {}, {}
    with PontMCP() as pont:
        for systeme, outils in (("S2", directs), ("S3", avec_sql_mcp(directs, pont))):
            llm = FauxLLM(reponses=scenario())
            agent = AgentDBLearning(outils, ClientLLM(llm), trace=Trace(DOSSIER / "trace_integration.jsonl", systeme))
            resultats[systeme] = agent.repondre(essais_p5.EPREUVE_5)
            vus[systeme] = [([str(m.content) for m in x["messages"]], x["outils"]) for x in llm.recus]
        nb_mcp = len(pont.appels)
    s2, s3 = resultats["S2"], resultats["S3"]
    controles = {
        "S3 répond et cite la preuve reçue par MCP": s3["statut"] == "repondu" and commun.identifiant("S", MOYENNES) in [s["id"] for s in s3["sources"]],
        "Les deux appels SQL sont passés par MCP": nb_mcp == 2,
        "Erreur SQL reçue, puis corrigée": [a["statut"] for a in s3["appels"]] == ["erreur", "ok", "ok"],
        "Le LLM reçoit exactement les mêmes messages": vus["S2"] == vus["S3"],
        "Mêmes preuves, même réponse, même parcours": all(s2[k] == s3[k] for k in ("preuves_recues", "reponse", "parcours", "nb_appels_llm")),
    }
    for nom, ok in controles.items():
        print(f"  {'OK' if ok else 'ERREUR':<7} {nom}")
    ecrire("integration.json", {"conforme": all(controles.values()), "controles": controles})
    print(f"INTÉGRATION : {sum(controles.values())}/{len(controles)}")
    return 0 if all(controles.values()) else 1


# ------------------------------------------------------------------ essais réels
def essais_faits():
    """Dernier résultat jugé de chaque question, pour les réglages et le transport actuels."""
    actuels = (essais_p5.empreinte_agent(), empreinte_transport())
    return {l["essai"]: l for l in essais_p5.lire(REELS)
            if (l["empreinte_agent"], l["empreinte_transport"]) == actuels and l["reussi"] is not None}


def reel(questions, lancer):
    essais, faits = essais_p5.essais_dev(), essais_faits()
    a_faire = [q for q in questions if q not in faits]
    appels, tokens = (sum(COUT_S2[q][i] for q in a_faire) for i in (0, 1))
    print(f"S3, agent {essais_p5.empreinte_agent()}, transport {empreinte_transport()} : {len(faits)} question(s) déjà faite(s)")
    for q in a_faire:
        print(f"  {q} : {essais[q][1][0]}\n    coût mesuré en S2 : {COUT_S2[q][0]} appels, {COUT_S2[q][1]} tokens")
    print(f"Reste : environ {appels} appels et {tokens} tokens, sans correction du Critic. Aucun crédit Tavily prévu.")
    if not a_faire or not lancer:
        print("Rien à lancer." if not a_faire else "Aucun appel effectué. Ajouter --lancer pour exécuter.")
        return 0
    if not os.environ.get("GROQ_API_KEY", "").strip():
        print("ERREUR : GROQ_API_KEY absente (secret Colab, ou fichier .env en local).")
        return 1
    journal = JournalQuota(RACINE / "results" / "quota_groq.jsonl")
    client = ClientLLM(creer_modele(), journal)
    outils = None
    with PontMCP(journal=DOSSIER / "appels_mcp.jsonl") as pont:
        for q in a_faire:
            utilises, requetes = journal.consommation(MODELE)
            if (utilises + RESERVE[1] > journal.seuil * journal.tokens_jour or requetes + RESERVE[0] > journal.seuil * journal.requetes_jour):
                print(f"ARRÊT avant {q} : {utilises} tokens et {requetes} requêtes sur 24 h, réserve insuffisante. Relancer plus tard.")
                break
            if outils is None:
                print("Chargement de bge-m3 et de l'index…", flush=True)
                outils = avec_sql_mcp(creer_outils("S2", documents.charger_ressources(RACINE)), pont)
            _, (question,), attendu, controle = essais[q]
            avant = len(pont.appels)
            r = AgentDBLearning(outils, client, trace=Trace(DOSSIER / "trace.jsonl", "S3")).repondre(question)
            par_mcp = {i for a in pont.appels[avant:] for i in a["ids"]}
            cites = {s["id"] for s in r["sources"] if s["source"] == "sql"}
            arrete = r["arret"] in ("quota", "llm") or r["verdict"].get("probleme") == "non_verifie"
            ligne = {"essai": q, "reussi": None if arrete else bool(controle(r) and cites and cites <= par_mcp), "attendu": attendu,
                     "systeme": "S3", "empreinte_agent": essais_p5.empreinte_agent(), "empreinte_transport": empreinte_transport(),
                     "modele": client.modele, "date_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                     "ids_recus_par_mcp": sorted(par_mcp), "appels_mcp": pont.appels[avant:], **r}
            DOSSIER.mkdir(parents=True, exist_ok=True)
            with open(REELS, "a", encoding="utf-8") as f:
                f.write(json.dumps(ligne, ensure_ascii=False, default=str) + "\n")
            essais_p5.afficher(ligne)
            print(f"  via MCP   {len(ligne['appels_mcp'])} appel(s), preuves citées : {', '.join(sorted(cites)) or 'aucune'}")
            if arrete:
                print("ARRÊT PROPRE : essai non jugé, à relancer plus tard.")
                break
    return 0


def comparer():
    """S2 (P5) et S3 côte à côte, pour les questions présentes dans les deux et avec les mêmes réglages d'agent."""
    version, lignes = essais_p5.empreinte_agent(), []
    s2 = {l["essai"]: l for l in essais_p5.lire(REFERENCE_S2) if l["empreinte_agent"] == version and l["reussi"] is not None}
    for q, l3 in essais_faits().items():
        if q in s2:
            sql = lambda l: [p["metadonnees"]["lignes"] for p in l["preuves_recues"] if p["source"] == "sql"]  # noqa: E731
            lignes.append({"question": q, **{f"{k}_{s}": l[c] for s, l in (("S2", s2[q]), ("S3", l3))
                                             for k, c in (("statut", "statut"), ("appels", "nb_appels_llm"), ("tokens", "nb_tokens"),
                                                          ("duree_s", "duree_s"))}, "memes_lignes_sql": sql(s2[q]) == sql(l3)})
    return lignes


def bilan():
    faits, p, i, l = essais_faits(), lire("parite.json"), lire("integration.json"), lire("latence.json")
    journal = DOSSIER / "tests.log"
    derniere = [x for x in journal.read_text(encoding="utf-8").splitlines() if " passed" in x][-1:] if journal.is_file() else []
    transport = empreinte_transport()
    actuel = lambda x: x and x["empreinte_transport"] == transport  # noqa: E731
    criteres = {
        "C1 Tests automatiques réussis": (bool(derniere) and "failed" not in derniere[0] and "error" not in derniere[0]) if journal.is_file() else None,
        "C2 Parité complète, requêtes interdites refusées": p["conforme"] if actuel(p) else None,
        "C3 Même graphe et mêmes messages en S2 et S3": i["conforme"] if actuel(i) else None,
        "C4 Latence mesurée": True if actuel(l) else None,
        "C5 Une réponse réelle cite une preuve reçue par MCP": any(x["reussi"] for x in faits.values()) if faits else None,
    }
    for nom, ok in criteres.items():
        print(f"  { {True: 'VALIDÉ', False: 'ÉCHEC', None: 'À FAIRE'}[ok]:<8} {nom}")
    comparaison = comparer()
    for c in comparaison:
        print(f"  {c['question']} : S2 {c['tokens_S2']} tokens, {c['appels_S2']} appels ; S3 {c['tokens_S3']} tokens, {c['appels_S3']} appels ; "
              f"mêmes lignes SQL : {'oui' if c['memes_lignes_sql'] else 'non'}")
    validable = all(criteres.values())
    ecrire("bilan.json", {"criteres": criteres, "validable": validable, "comparaison_S2_S3": comparaison,
                          "essais_reels": {q: x["reussi"] for q, x in faits.items()}})
    print("P8a VALIDABLE après lecture des réponses" if validable else "P8a NON VALIDABLE à ce stade")
    return 0


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv(RACINE / ".env")
    a = argparse.ArgumentParser(description="Essais de P8a")
    sous = a.add_subparsers(dest="commande", required=True)
    for nom in ("parite", "latence", "integration", "bilan"):
        sous.add_parser(nom)
    r = sous.add_parser("reel")
    r.add_argument("--questions", nargs="+", default=list(COUT_S2), choices=list(COUT_S2))
    r.add_argument("--lancer", action="store_true", help="effectue les appels à Groq")
    o = a.parse_args()
    sys.exit({"parite": parite, "latence": latence, "integration": integration, "bilan": bilan,
              "reel": lambda: reel(o.questions, o.lancer)}[o.commande]())
