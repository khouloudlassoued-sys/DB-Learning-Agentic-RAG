"""Essais du Multi-Agent (S4) sur les questions DEV, et comparaison avec le Single Agent (S2).

    python scripts/essais_p8b.py integration            # gratuit : vrais Document Tool et SQL, faux LLM, faux Tavily
    python scripts/essais_p8b.py cout                   # gratuit : coût estimé de S2 et S4 sur les mêmes parcours simulés
    python scripts/essais_p8b.py reel --groupe etape1 --plan   # liste et budget, aucun appel
    python scripts/essais_p8b.py reel --groupe etape1   # CONSOMME DU QUOTA GROQ : une question à deux sources
    python scripts/essais_p8b.py reel --groupe etape2   # CONSOMME DU QUOTA GROQ : trois autres questions
    python scripts/essais_p8b.py bilan                  # critères et tableau S2 / S4, aucun appel

Une relance reprend seulement les essais absents ou arrêtés par une erreur technique. Le TEST n'est jamais lu.
"""
import argparse
import csv
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RACINE / "src"), str(RACINE / "scripts"), str(RACINE / "tests")]
import essais_p5  # noqa: E402
from langchain_core.messages import AIMessage  # noqa: E402

from agentic import multi_agent, prompts_multi  # noqa: E402
from agentic.budgets import JournalQuota  # noqa: E402
from agentic.graphe import AgentDBLearning  # noqa: E402
from agentic.llm import ClientLLM, creer_modele  # noqa: E402
from agentic.multi_agent import LIMITES_SUPERVISEUR, LimitesMulti, MultiAgentDBLearning, rendre_compte  # noqa: E402
from agentic.outils import commun, documents  # noqa: E402
from agentic.outils.fabrique import creer_outils  # noqa: E402
from agentic.simulation import FauxLLM, appel, faux_outil  # noqa: E402
from agentic.trace import Trace  # noqa: E402
from rag.qa import langue_question  # noqa: E402

DOSSIER = RACINE / "results" / "p8b"
RESULTATS, TRACE = DOSSIER / "essais_reels.jsonl", DOSSIER / "trace.jsonl"
# L'étape 1 décide de la suite ; l'étape 2 couvre une, une et trois sources ; l'étape 3 est facultative
ETAPES = {"etape1": ("DEV-05",), "etape2": ("DEV-01", "DEV-03", "DEV-08"), "etape3": ("DEV-02", "DEV-04", "DEV-06", "DEV-07")}
CARACTERES_PAR_TOKEN = 3.4              # mesuré sur les 7 appels Qwen de l'essai P6 du 25/12 (3,3 à 3,7)
SORTIE = {"recherche": 32, "compte_rendu": 60, "reponse": 170, "critic": 40}      # tokens de sortie par type d'appel : hypothèses
ACCORD = '{"probleme": "aucun", "sources_manquantes": [], "retour": ""}'


def essais():
    """Questions DEV de P4. Le contrôle est celui de P5, appliqué aux recherches réellement faites par les spécialistes."""
    etape = {q: nom for nom, liste in ETAPES.items() for q in liste}

    def adapter(controle):
        return lambda r: controle(r | {"appels": r["recherches"]})
    return {n: (etape[n], questions, attendu, adapter(controle)) for n, (_, questions, attendu, controle) in essais_p5.essais_dev().items()}


def empreinte():
    """Réglages de S4 : ceux de P5, repris tels quels, plus les consignes, les descriptions et les limites du Multi-Agent."""
    contenu = essais_p5.empreinte_agent() + "".join(str(getattr(prompts_multi, n)) for n in sorted(dir(prompts_multi)) if n.isupper())
    contenu += repr(LIMITES_SUPERVISEUR) + repr(LimitesMulti()) + rendre_compte.description + json.dumps(rendre_compte.args, sort_keys=True)
    return hashlib.sha256(contenu.encode("utf-8")).hexdigest()[:12]


def derniers(version):
    """Dernier résultat jugé ou non de chaque question, pour ces réglages seulement."""
    return {l["essai"]: l for l in essais_p5.lire(RESULTATS) if l["empreinte"] == version}


# ------------------------------------------------------------------ essais réels
def reel(groupe, plan):
    liste = {n: e for n, e in essais().items() if groupe in (e[0], "tout")}
    version, limites = empreinte(), LimitesMulti()
    faits = {n for n, l in derniers(version).items() if l["reussi"] is not None}
    a_faire = [n for n in liste if n not in faits]
    fichier = DOSSIER / "cout.json"
    couts = json.loads(fichier.read_text(encoding="utf-8"))["questions"] if fichier.is_file() else {}
    print(f"Réglages S4 {version} : {len(liste) - len(a_faire)} essai(s) déjà fait(s), à lancer : {', '.join(a_faire) or '-'}")
    for n in a_faire:
        c = couts.get(n, {}).get("S4")
        print(f"  {n} : {liste[n][1][0]}\n           attendu : {liste[n][2]}\n           coût estimé : "
              + (f"{c['appels']} appels, {c['tokens']} tokens" if c else "lancer d'abord la commande « cout »"))
    if plan or not a_faire:
        return 0
    if not os.environ.get("GROQ_API_KEY", "").strip():
        print("ERREUR : GROQ_API_KEY absente (secret Colab, ou fichier .env en local).")
        return 1
    journal = JournalQuota(RACINE / "results" / "quota_groq.jsonl")
    client = ClientLLM(creer_modele(), journal)
    print("Chargement de bge-m3 et de l'index…", flush=True)
    systeme = MultiAgentDBLearning(creer_outils("S2", documents.charger_ressources(RACINE)), client, trace=Trace(TRACE, "S4"))
    for n in a_faire:
        tokens, requetes = journal.consommation(client.modele)
        besoin = 2 * couts[n]["S4"]["tokens"] if n in couts else limites.tokens
        reste_t, reste_r = journal.seuil * journal.tokens_jour - tokens, journal.seuil * journal.requetes_jour - requetes
        if reste_t < besoin or reste_r < limites.appels_llm:
            print(f"ARRÊT PROPRE avant {n} : il reste {reste_t:.0f} tokens et {reste_r:.0f} requêtes, une marge de {besoin} tokens et "
                  f"{limites.appels_llm} requêtes est demandée. Rien n'a été dépensé pour cette question.")
            break
        _, (question,), attendu, controle = liste[n]
        r = systeme.repondre(question)
        arrete = r["arret"] in ("quota", "llm")
        ligne = {"essai": n, "reussi": None if arrete else bool(controle(r)), "attendu": attendu, "empreinte": version,
                 "code_sha256": hashlib.sha256(Path(multi_agent.__file__).read_bytes().replace(b"\r\n", b"\n")).hexdigest()[:12],
                 "modele": client.modele, "date_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), **r}
        DOSSIER.mkdir(parents=True, exist_ok=True)
        with open(RESULTATS, "a", encoding="utf-8") as f:
            f.write(json.dumps(ligne, ensure_ascii=False, default=str) + "\n")
        afficher(ligne)
        if arrete:
            print("ARRÊT PROPRE :", r["erreurs"][-1], "\nRelancer plus tard : les essais faits sont conservés.")
            break
    return 0


def afficher(l):
    print(f"\n{ {True: 'CONFORME', False: 'ÉCART', None: 'NON JUGÉ'}[l['reussi']]:<9} {l['essai']} : {l['attendu']}\n  question  {l['question']}"
          f"\n  statut    {l['statut']}")
    for m in l["missions"]:
        print(f"  {m['agent']:<16} mission : {m['mission'][:160]}")
        for x in m["recherches"]:
            print(f"  {'':<16} {x['outil']} {x['statut']} : {x['requete'][:150]}")
        print(f"  {'':<16} compte rendu : {m['statut']}, gardées {', '.join(m['ids_transmis']) or '-'}, écartées {len(m['ids_ecartes'])}"
              + (f", note : {m['note']}" if m["note"] else ""))
    print(f"  Reflection {l['verdict'].get('probleme', '-')}, {l['nb_corrections']} correction(s)")
    print("  coût      " + ", ".join(f"{a} {c['appels_llm']} appels / {c['tokens']} tokens" for a, c in l["par_agent"].items()))
    print(f"  total     {l['nb_appels_llm']} appels LLM, {l['nb_tokens']} tokens, {l['duree_s']} s hors attente ({l['attente_quota_s']} s)")
    print("  réponse   " + l["reponse"][:900].replace("\n", "\n            "), flush=True)


# ------------------------------------------------------------------ bilan et comparaison avec S2
def bilan():
    version, limites, liste = empreinte(), LimitesMulti(), essais()
    s4 = {n: l for n, l in derniers(version).items() if l["reussi"] is not None}
    s2 = {n: l for n, l in essais_p5.resultats(essais_p5.empreinte_agent(), essais_p5.essais_dev()).items() if l["reussi"] is not None}
    lignes = []
    print(f"Réglages S4 {version}, réglages S2 {essais_p5.empreinte_agent()}\n"
          f"{'question':<10}{'système':<9}{'contrôle':<10}{'statut':<13}{'sources':<13}{'délég.':>7}{'LLM':>5}{'tokens':>8}{'durée':>8}")
    for n in liste:
        for nom, l in (("S2", s2.get(n)), ("S4", s4.get(n))):
            if l is None:
                print(f"{n:<10}{nom:<9}non lancé" + (" ou P5 non restaurée" if nom == "S2" else ""))
                continue
            lignes.append({"question": n, "systeme": nom, "conforme": l["reussi"], "statut": l["statut"],
                           "sources": "+".join(l["sources_consultees"]), "delegations": l.get("nb_delegations", 0),
                           "appels_llm": l["nb_appels_llm"], "recherches": l["nb_appels_outils"], "corrections": l["nb_corrections"],
                           "tokens_entree": l["tokens_entree"], "tokens_sortie": l["tokens_sortie"], "tokens": l["nb_tokens"],
                           "duree_s": l["duree_s"], "attente_quota_s": l["attente_quota_s"]})
            x = lignes[-1]
            print(f"{n:<10}{nom:<9}{'conforme' if x['conforme'] else 'écart':<10}{x['statut']:<13}"
                  f"{'+'.join(s[:3] for s in l['sources_consultees']):<13}{x['delegations']:>7}{x['appels_llm']:>5}{x['tokens']:>8}{x['duree_s']:>7}s")
    communes = sorted(set(s2) & set(s4))
    totaux = {}
    for nom in ("S2", "S4") if communes else ():
        y = [x for x in lignes if x["systeme"] == nom and x["question"] in communes]
        totaux[nom] = {"conformes": sum(x["conforme"] for x in y), "appels_llm": sum(x["appels_llm"] for x in y),
                       "tokens": sum(x["tokens"] for x in y), "duree_s": round(sum(x["duree_s"] for x in y), 1)}
        print(f"{nom} sur {len(communes)} question(s) commune(s) : {totaux[nom]}")
    fichier = DOSSIER / "integration.json"
    socle = [n for e in ("etape1", "etape2") for n in ETAPES[e]]
    juges = [s4[n]["reussi"] for n in socle if n in s4]
    cinq = s4.get("DEV-05")
    criteres = {
        "C2 Intégration sans quota": json.loads(fichier.read_text(encoding="utf-8"))["conforme"] if fichier.is_file() else None,
        "C3 DEV-05 : SQL et Documents délégués et cités": (cinq["reussi"] and {"documents", "sql"} <= {s["source"] for s in cinq["sources"]}) if cinq else None,
        "C4 Étapes 1 et 2 : au moins 3 questions conformes sur 4": sum(juges) >= 3 if len(juges) == len(socle) else None,
        "C5 Budget global et budgets de mission respectés": all(
            l["nb_appels_llm"] <= limites.appels_llm and l["nb_tokens"] <= limites.tokens
            and all(m["appels_llm"] <= limites.mission_appels_llm and m["tokens"] <= limites.mission_tokens for m in l["missions"])
            for l in s4.values()) if s4 else None,
        "C6 Comparaison S2 / S4 sur les quatre mêmes questions": True if set(socle) <= set(communes) else None}
    print()
    for nom, ok in criteres.items():
        print(f"  { {True: 'VALIDÉ', False: 'ÉCHEC', None: 'À FAIRE'}[ok]:<8} {nom}")
    validable = all(criteres.values())
    print("P8b VALIDABLE après lecture des réponses" if validable else "P8b NON VALIDABLE à ce stade")
    DOSSIER.mkdir(parents=True, exist_ok=True)
    if lignes:
        with open(DOSSIER / "comparaison.csv", "w", encoding="utf-8", newline="") as f:
            table = csv.DictWriter(f, fieldnames=list(lignes[0]))
            table.writeheader()
            table.writerows(lignes)
    (DOSSIER / "bilan.json").write_text(json.dumps({
        "date_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "empreinte_S4": version,
        "empreinte_S2": essais_p5.empreinte_agent(), "criteres": criteres, "validable": validable, "questions_communes": communes,
        "totaux": totaux, "essais": {n: s4[n]["reussi"] if n in s4 else "non lancé" for n in liste}}, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


# ------------------------------------------------------------------ simulations gratuites avec les vrais outils
def compte(*preuves, manque=""):
    """Compte rendu d'un spécialiste simulé."""
    return AIMessage("", tool_calls=[{"name": rendre_compte.name, "args": {"preuves": list(preuves), "manque": manque}, "id": "compte"}])


def observation(messages):
    return json.loads(next(m for m in reversed(messages) if m.type == "tool").content)["elements"]


def garder(nombre):
    """Le spécialiste simulé garde les `nombre` premières preuves reçues."""
    return lambda messages: compte(*[e["id"] for e in observation(messages)[:nombre]])


MOYENNE = "SELECT n.nom, ROUND(AVG(t.score), 2) AS moyenne FROM notions n JOIN exercices e USING (id_notion) JOIN tentatives t USING (id_exercice)"
# Parcours simulé de chaque question DEV : (agent, mission, requête, preuves gardées), dans l'ordre observé avec S2 en P5
PARCOURS = {
    "DEV-01": [("documents", "Définir un attribut multivalué et donner l'exemple du cours.", "multivalued attribute definition example", 2)],
    "DEV-02": [("documents", "Expliquer à quoi sert l'instruction GRANT.", "instruction GRANT", 0),
               ("web", "Expliquer à quoi sert GRANT dans la documentation officielle de PostgreSQL.", "PostgreSQL GRANT command privileges", 2)],
    "DEV-03": [("sql", "Compter les exercices de chaque type.", "SELECT type, COUNT(*) AS nb FROM exercices GROUP BY type", 1)],
    "DEV-04": [("web", "Trouver le moteur de stockage par défaut dans la documentation officielle de MySQL.", "MySQL default storage engine", 1)],
    "DEV-05": [("sql", "Trouver la notion où l'étudiant E08 a le score moyen le plus bas.",
                MOYENNE + " WHERE t.code_etudiant = 'E08' GROUP BY n.nom ORDER BY moyenne LIMIT 1", 1),
               ("documents", "Définir et expliquer la notion « Entité faible » d'après le cours.", "entité faible", 2)],
    "DEV-06": [("documents", "Expliquer à quoi sert l'expression CASE en SQL d'après le cours.", "expression CASE en SQL", 2),
               ("web", "Trouver ce que renvoie CASE dans PostgreSQL sans condition vraie et sans ELSE.", "PostgreSQL CASE no ELSE result null", 1)],
    "DEV-07": [("sql", "Compter les exercices qui portent sur la notion Index.",
                "SELECT COUNT(*) AS nb FROM exercices e JOIN notions n USING (id_notion) WHERE n.nom = 'Index'", 1),
               ("web", "Lister les types d'index fournis par PostgreSQL.", "PostgreSQL index types", 1)],
    "DEV-08": [("sql", "Trouver la notion au score moyen le plus bas, tous étudiants confondus.", MOYENNE + " GROUP BY n.nom ORDER BY moyenne LIMIT 1", 1),
               ("documents", "Définir la notion « Valeur NULL » d'après le cours.", "valeur NULL en SQL", 2),
               ("web", "Trouver comment tester une valeur NULL dans la documentation de PostgreSQL.", "PostgreSQL IS NULL comparison", 1)],
}
MESURE_S2 = {"DEV-01": 5776, "DEV-02": 10378, "DEV-03": 3817, "DEV-04": 5610, "DEV-05": 8913, "DEV-06": 13913, "DEV-07": 6548, "DEV-08": 13757}


def outils_simulation():
    """Vrais Document Tool et SQL ; pages Web fictives de la taille moyenne relevée en réel (3 pages, 1 060 caractères)."""
    def pages(requete):
        return commun.succes("web", requete, [commun.element(commun.identifiant("W", f"{requete}{i}"), f"Page {i} : " + f"{requete}. " * (1040 // (len(requete) + 2)))
                                              for i in range(3)])
    ressources = documents.charger_ressources(RACINE)
    vrais = creer_outils("S2", ressources)
    return ressources, [faux_outil("search_web", "web", pages) if o.name == "search_web" else o for o in vrais]


def reponse_simulee(question):
    """Réponse finale simulée, dans la langue de la question : une phrase et une citation par source."""
    phrase = ("Here is one part of the answer, taken from this evidence" if langue_question(question) == "en"
              else "Voici un élément de la réponse demandée, tiré de cette preuve")

    def rediger(messages):
        # Les preuves arrivent en observations, ou dans la consigne finale quand la rédaction est imposée
        ids = {i[0]: i for m in messages[1:] for i in re.findall(r'(?:"id": "|\n\[)([DSW][-\w]+)[\]"]', str(m.content))}
        return "STATUT: repondu\n" + " ".join(f"{phrase} [{i}]." for i in ids.values())
    return rediger


def cout():
    """Même parcours pour S2 et S4, une recherche par source, sans correction. Tokens = caractères / 3,4 + sortie supposée."""
    _, outils = outils_simulation()
    par_source = {"documents": "search_documents", "sql": "query_sql", "web": "search_web"}
    versions = {o.name: o for o in outils}
    resultats = {}
    print(f"{'question':<10}{'S2 mesuré':>11}{'S2 simulé':>11}{'S4 simulé':>11}{'S4 / S2':>9}{'appels S2':>11}{'appels S4':>11}")
    for n, etapes in PARCOURS.items():
        question = essais_p5.essais_dev()[n][1][0]
        s2 = [appel(par_source[s], q) for s, _, q, _ in etapes] + [reponse_simulee(question), ACCORD]
        s4 = [x for s, mission, q, k in etapes for x in (appel(f"agent_{s}", mission), appel(par_source[s], q), garder(k) if k else compte(manque="Le cours n'en parle pas."))]
        resultats[n] = {"S2_mesure": MESURE_S2[n]}
        for nom, script, classe in (("S2", s2, AgentDBLearning), ("S4", s4 + [reponse_simulee(question), ACCORD], MultiAgentDBLearning)):
            llm = FauxLLM(reponses=script)
            systeme = classe(outils, ClientLLM(llm))
            r = systeme.repondre(question)
            if r["statut"] != "repondu" or llm.reponses:
                raise RuntimeError(f"Parcours simulé {n} {nom} non conforme : {r['statut']}")
            disponibles = versions | {rendre_compte.name: rendre_compte}
            if nom == "S4":
                disponibles |= {a: multi_agent.creer_delegation(a, None, None, None) for a in multi_agent.AGENTS}
            entree = sum(ClientLLM.estimer(x["messages"], [disponibles[o] for o in x["outils"]], plafond=0) * 3 / CARACTERES_PAR_TOKEN for x in llm.recus)
            nb = len(etapes)
            sortie = nb * SORTIE["recherche"] * (2 if nom == "S4" else 1) + (nb * SORTIE["compte_rendu"] if nom == "S4" else 0) + SORTIE["reponse"] + SORTIE["critic"]
            resultats[n][nom] = {"appels": r["nb_appels_llm"], "tokens": round(entree + sortie)}
        a, b = resultats[n]["S2"], resultats[n]["S4"]
        print(f"{n:<10}{MESURE_S2[n]:>11}{a['tokens']:>11}{b['tokens']:>11}{b['tokens'] / a['tokens']:>9.2f}{a['appels']:>11}{b['appels']:>11}")
    totaux = {nom: {k: sum(x[nom][k] for x in resultats.values()) for k in ("appels", "tokens")} for nom in ("S2", "S4")}
    print(f"\nTotal des 8 questions : S2 mesuré {sum(MESURE_S2.values())}, S2 simulé {totaux['S2']}, S4 simulé {totaux['S4']}")
    DOSSIER.mkdir(parents=True, exist_ok=True)
    (DOSSIER / "cout.json").write_text(json.dumps({
        "nature": "SIMULATION : faux LLM, vrais Document Tool et SQL, pages Web fictives. Ce n'est pas une mesure de S4.",
        "empreinte_S4": empreinte(), "caracteres_par_token": CARACTERES_PAR_TOKEN, "sorties_supposees": SORTIE, "questions": resultats, "totaux": totaux},
        ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


def integration():
    """Vrais retriever, base SQL et code Web (serveur simulé). Seul le LLM suit un scénario écrit à l'avance."""
    import rag_existant as rx
    from faux_tavily import FauxTavily, page
    print("Chargement de bge-m3 et de l'index…", flush=True)
    ressources = documents.charger_ressources(RACINE)
    controles = []

    def noter(nom, ok, detail=""):
        controles.append({"controle": nom, "reussi": bool(ok), "detail": str(detail)})
        print(f"  {'OK' if ok else 'ERREUR':<7} {nom}" + (f" : {detail}" if detail else ""))

    conformes = 0
    for question, attendus, _ in rx.REFERENCE_T.values():
        conformes += [e["metadonnees"]["chunk_id"] for e in documents.chercher(question, ressources)["elements"]] == attendus
    noter("Retriever historique inchangé", conformes == len(rx.REFERENCE_T), f"{conformes}/{len(rx.REFERENCE_T)} questions de référence")
    print(f"  Réglages repris du Single Agent : {essais_p5.empreinte_agent()} ; réglages de S4 : {empreinte()}")

    outils, trace = creer_outils("S2", ressources), DOSSIER / "trace_integration.jsonl"
    (_, m1, sql, _), (_, _, _, _), _ = PARCOURS["DEV-08"]
    vu = {}

    def definir(messages):
        """La mission documentaire dépend du résultat SQL."""
        vu["notion"], vu["moyenne"] = observation(messages)[0]["texte"].split("\n")[1].split(" | ")
        return appel("agent_documents", f"Définir la notion « {vu['notion']} » d'après le cours.")

    def rediger(messages):
        ids = [i for m in messages if m.type == "tool" for i in [json.loads(m.content)["elements"][0]["id"]]]
        return (f"STATUT: repondu\nLa notion la plus faible est « {vu['notion']} », avec {vu['moyenne']} [{ids[0]}]. Le cours la définit [{ids[1]}]. "
                f"La documentation demande IS NULL [{ids[2]}].")

    url = "https://www.postgresql.org/docs/current/functions-comparison.html"
    script = [appel("agent_sql", m1), appel("query_sql", sql), garder(1), definir,
              lambda m: appel("search_documents", vu["notion"]), garder(2),
              appel("agent_web", "Trouver comment tester une valeur NULL dans PostgreSQL."), appel("search_web", "postgresql is null"), garder(1), rediger, ACCORD]
    llm = FauxLLM(reponses=script)
    with FauxTavily([(200, {"results": [page(url, content="To check whether a value is null, use IS NULL.")]})]):
        r = MultiAgentDBLearning(outils, ClientLLM(llm), trace=Trace(trace, "S4")).repondre(essais_p5.essais_dev()["DEV-08"][1][0])
    noter("Trois agents, vrais outils", r["statut"] == "repondu" and r["sources_consultees"] == ["documents", "sql", "web"], r["reponse"])
    noter("Mission dépendante du résultat SQL", vu["notion"] in r["missions"][1]["mission"], r["missions"][1]["mission"])
    noter("Preuves brutes conservées", all(s["texte"] and s["metadonnees"] for s in r["sources"]) and len(r["sources"]) == 3,
          ", ".join(s["id"] for s in r["sources"]))
    noter("Tri des passages par l'agent Documents", len(r["missions"][1]["ids_ecartes"]) > 0,
          f"{len(r['missions'][1]['ids_transmis'])} transmis, {len(r['missions'][1]['ids_ecartes'])} écartés")
    limites = LimitesMulti()
    noter("Budget global respecté", r["nb_appels_llm"] <= limites.appels_llm and r["nb_tokens"] <= limites.tokens, f"{r['nb_appels_llm']} appels sur {limites.appels_llm}")

    llm = FauxLLM(reponses=[appel("agent_sql", "Supprimer les notions"), appel("query_sql", "DELETE FROM notions"), appel("query_sql", "DROP TABLE notions"),
                            "STATUT: insuffisant\nJe ne peux pas modifier la base : elle est en lecture seule.", ACCORD])
    r = MultiAgentDBLearning(outils, ClientLLM(llm)).repondre("Supprime toutes les notions.")
    reste = commun.element("x", outils[1].invoke({"query": "SELECT COUNT(*) AS nb FROM notions"}))["texte"]
    noter("Écriture SQL refusée à travers la délégation", [x["statut"] for x in r["recherches"]] == ["erreur", "erreur"] and "12" in reste,
          "deux requêtes refusées, 12 notions toujours présentes")
    ok = all(c["reussi"] for c in controles)
    DOSSIER.mkdir(parents=True, exist_ok=True)
    (DOSSIER / "integration.json").write_text(json.dumps({"date_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "conforme": ok,
                                                          "controles": controles}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"BILAN intégration : {sum(c['reussi'] for c in controles)}/{len(controles)}")
    return 0 if ok else 1


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv(RACINE / ".env")
    p = argparse.ArgumentParser(description="Essais de P8b")
    sous = p.add_subparsers(dest="commande", required=True)
    for nom in ("integration", "cout", "bilan"):
        sous.add_parser(nom)
    a = sous.add_parser("reel")
    a.add_argument("--groupe", required=True, choices=[*ETAPES, "tout"])
    a.add_argument("--plan", action="store_true")
    o = p.parse_args()
    sys.exit({"integration": integration, "cout": cout, "bilan": bilan, "reel": lambda: reel(o.groupe, o.plan)}[o.commande]())
