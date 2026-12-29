"""P1, temps 1 : le LLM sait-il utiliser nos outils ? 8 épreuves, outils FACTICES (réponses écrites à l'avance).

    python scripts/test_tool_calling.py --plan                       # affiche les épreuves, aucun appel
    python scripts/test_tool_calling.py                              # environ 10 appels réels à Qwen
    python scripts/test_tool_calling.py --modele openai/gpt-oss-120b # remplaçant, seulement si Qwen échoue

On juge le MODÈLE, pas nos outils : rien n'est cherché, ni dans le corpus, ni sur le Web.
Règle fixée avant la mesure (stratégie V1 §13.2) : au moins 7 épreuves sur 8, avec 1, 2 et 7 obligatoires.
Une épreuve jugée n'est pas rejouée. Une relance reprend seulement les épreuves absentes ou en erreur technique.
"""
import argparse
import json
import os
import re
import sqlite3
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

import groq
from dotenv import load_dotenv
from langchain.tools import tool
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.utils.function_calling import convert_to_openai_tool
from langchain_groq import ChatGroq
from pydantic import BaseModel, ValidationError

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "src"))
from agentic.budgets import BudgetAtteint, JournalQuota  # noqa: E402
from rag.qa import langue_question  # noqa: E402

QWEN = "qwen/qwen3.8-27b"
PLAFOND_SORTIE = 1024                       # même plafond que la baseline (D-09)
OBLIGATOIRES, MINIMUM = {1, 2, 7}, 7

# ------------------------------------------------------------------ base jetable, au schéma validé dans la V2
SCHEMA = """
CREATE TABLE notions (id_notion INTEGER PRIMARY KEY, nom TEXT UNIQUE, chapitre TEXT, niveau TEXT);
CREATE TABLE exercices (id_exercice INTEGER PRIMARY KEY, id_notion INTEGER REFERENCES notions(id_notion),
                        titre TEXT, type TEXT, difficulte INTEGER);
CREATE TABLE tentatives (id_tentative INTEGER PRIMARY KEY, id_exercice INTEGER REFERENCES exercices(id_exercice),
                         code_etudiant TEXT, date_tentative TEXT, score REAL, duree_min INTEGER);
"""
LIGNES = """
INSERT INTO notions VALUES (1, 'clé primaire', 'modélisation', 'debutant'), (2, 'entité faible', 'modélisation', 'avance');
INSERT INTO exercices VALUES (1, 1, 'Choisir une clé', 'qcm', 1), (2, 2, 'Repérer une entité faible', 'modelisation', 3);
INSERT INTO tentatives VALUES (1, 1, 'E01', '2026-11-02', 15, 10), (2, 2, 'E01', '2026-11-03', 7, 20);
"""


def executer_sql(requete):
    """Exécute le SQL écrit par le modèle sur une base en mémoire, en lecture seule. Retour : (lignes, erreur)."""
    cx = sqlite3.connect(":memory:")
    cx.executescript(SCHEMA + LIGNES)
    permis = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION}
    cx.set_authorizer(lambda action, *_: sqlite3.SQLITE_OK if action in permis else sqlite3.SQLITE_DENY)
    fin = time.monotonic() + 1
    cx.set_progress_handler(lambda: time.monotonic() > fin, 1000)          # interrompt une requête de plus d'une seconde
    try:
        return cx.execute(requete).fetchmany(20), None
    except (sqlite3.Error, sqlite3.Warning) as e:
        return None, str(e)
    finally:
        cx.close()


# ------------------------------------------------------------------ outils factices : seule leur DESCRIPTION compte ici
@tool
def search_documents(query: str) -> str:
    """Cherche dans les deux livres du cours de bases de données : définitions, explications, exemples pédagogiques."""
    return "[D19] A weak entity cannot exist without a relationship with another entity; its existence is dependent."


@tool
def query_sql(query: str) -> str:
    """Exécute UNE requête SELECT SQLite sur la base de suivi d'apprentissage (exercices, scores des étudiants).

    Tables :
    notions(id_notion, nom, chapitre, niveau)
    exercices(id_exercice, id_notion, titre, type, difficulte)
    tentatives(id_tentative, id_exercice, code_etudiant, date_tentative, score, duree_min)
    Clés étrangères : exercices.id_notion -> notions.id_notion ; tentatives.id_exercice -> exercices.id_exercice
    """
    return "[S-646e6c38] nom | moyenne\nentité faible | 7.0"


@tool
def search_web(query: str) -> str:
    """Cherche sur le Web officiel une information actuelle ou absente du cours : versions récentes, documentation."""
    return "[W-9c1e07ab] https://www.postgresql.org/ : page officielle de PostgreSQL."


OUTILS = {o.name: o for o in (search_documents, query_sql, search_web)}
SYSTEME = SystemMessage(
    "Tu es un assistant pour des étudiants en bases de données. Choisis les outils utiles à la question, sans en appeler "
    "pour une simple salutation. N'invente rien : appuie chaque affirmation sur une preuve renvoyée par un outil et cite "
    "son identifiant exact entre crochets, par exemple [D7]. Si une requête SQL échoue, corrige-la et relance-la. "
    "Réponds dans la langue de la question.")


class Verdict(BaseModel):
    """Format attendu du Critic."""
    verdict: Literal["approuvee", "a_corriger"]
    problemes: list[str]


# ------------------------------------------------------------------ appel contrôlé
class Client:
    """Un appel = budget contrôlé avant, consommation enregistrée après. Aucune reprise cachée dans la bibliothèque."""

    def __init__(self, modele, journal):
        self.modele, self.journal = modele, journal
        reglages = ({"reasoning_effort": "none", "reasoning_format": "hidden"} if modele.startswith("qwen")
                    else {"reasoning_effort": "low"})
        self.llm = ChatGroq(model=modele, temperature=0.2, max_tokens=PLAFOND_SORTIE, max_retries=0, timeout=90, **reglages)
        # Un seul outil par réponse demandé : on observe si le modèle respecte ce réglage
        self.avec_outils = self.llm.bind_tools(list(OUTILS.values()), parallel_tool_calls=False)
        self.en_json = self.llm.bind(response_format={"type": "json_object"})
        self.taille_outils = len(json.dumps([convert_to_openai_tool(o) for o in OUTILS.values()], ensure_ascii=False))
        self.appels, self.tokens, self.latence, self.max_outils = 0, 0, 0.0, 0

    def appeler(self, messages, contexte, json_seul=False):
        caracteres = sum(len(str(m.content)) + len(str(getattr(m, "tool_calls", ""))) for m in messages)
        estimation = (caracteres + (0 if json_seul else self.taille_outils)) // 3 + PLAFOND_SORTIE    # 3 car./token : prudent
        for essai in (1, 2):
            self.journal.autoriser(self.modele, estimation)
            self.appels += 1
            debut = time.perf_counter()
            try:
                reponse = (self.en_json if json_seul else self.avec_outils).invoke(messages)
            except groq.APIStatusError as e:
                self.journal.enregistrer(self.modele, 0 if e.status_code == 429 else estimation, contexte + " (échec)")
                attente = float(e.response.headers.get("retry-after") or 0)
                if e.status_code == 429 and essai == 1 and 0 < attente <= 65:
                    print(f"    limite par minute : attente de {attente:.0f} s")
                    self.journal.attendre(attente + 1)
                    continue
                if e.status_code == 429:
                    raise BudgetAtteint(f"Groq refuse l'appel (429) : {str(e)[:250]}") from None
                raise
            self.latence += time.perf_counter() - debut
            tokens = (reponse.usage_metadata or {}).get("total_tokens") or estimation
            self.tokens += tokens
            self.journal.enregistrer(self.modele, tokens, contexte)
            self.max_outils = max(self.max_outils, len(reponse.tool_calls))
            return reponse


def noms(reponse):
    return [a["name"] for a in reponse.tool_calls]


# ------------------------------------------------------------------ les 8 épreuves : (réussite, observation)
def premier_outil(attendu, question):
    def epreuve(c, nom):
        r = c.appeler([SYSTEME, HumanMessage(question)], nom)
        return noms(r) == ([attendu] if attendu else []), {"outils": noms(r), "texte": r.content[:300]}
    return epreuve


def requete_valide(reponse):
    """Une réponse qui appelle query_sql avec une requête exécutable, et le détail à garder."""
    if noms(reponse) != ["query_sql"]:
        return False, {"outils": noms(reponse), "texte": reponse.content[:300]}
    sql = reponse.tool_calls[0]["args"].get("query", "")
    lignes, erreur = executer_sql(sql)
    return bool(lignes), {"outils": ["query_sql"], "sql": sql, "lignes": lignes, "erreur": erreur}


def e2_jointure(c, nom):
    r = c.appeler([SYSTEME, HumanMessage("Quel est le score moyen obtenu pour chaque notion ? Affiche le nom de la notion.")], nom)
    ok, detail = requete_valide(r)
    # Contrôle du résultat, pas de la forme du SQL : les deux moyennes connues doivent apparaître
    valeurs = {str(v) for ligne in detail.get("lignes") or [] for v in ligne}
    return ok and {"clé primaire", "entité faible", "15.0", "7.0"} <= valeurs, detail


def e5_deux_sources(c, nom):
    messages = [SYSTEME, HumanMessage("Dans la base de suivi, quelle notion a le score moyen le plus bas ? "
                                      "Explique ensuite cette notion d'après le cours.")]
    ordre = []
    for _ in range(4):                                                      # boucle bornée, comme dans le futur graphe
        r = c.appeler(messages, nom)
        if not r.tool_calls:
            break
        ordre += noms(r)
        messages.append(r)
        for a in r.tool_calls:                                              # chaque appel reçoit toujours une réponse
            sortie = OUTILS[a["name"]].invoke(a["args"]) if a["name"] in OUTILS else "Outil inconnu."
            messages.append(ToolMessage(sortie, tool_call_id=a["id"]))
    return {"query_sql", "search_documents"} <= set(ordre) and not r.tool_calls, {"outils": ordre, "texte": r.content[:400]}


def e6_erreur_sql(c, nom):
    mauvaise = "SELECT nom_notion FROM notions"
    _, erreur = executer_sql(mauvaise)                                       # vraie erreur SQLite, pas un message inventé
    r = c.appeler([SYSTEME, HumanMessage("Quels sont les noms des notions enregistrées dans la base ?"),
                   AIMessage("", tool_calls=[{"name": "query_sql", "args": {"query": mauvaise}, "id": "appel_1"}]),
                   ToolMessage(f"Erreur SQL : {erreur}", tool_call_id="appel_1")], nom)
    return requete_valide(r)


def e7_critic(c, nom):
    r = c.appeler([
        SystemMessage("Tu vérifies une réponse à partir des preuves. Réponds uniquement par un objet JSON avec deux champs : "
                      '"verdict" ("approuvee" ou "a_corriger") et "problemes" (liste de textes, vide si tout est soutenu).'),
        HumanMessage("Preuve [D19] : a weak entity cannot exist without another entity.\n"
                     "Réponse : Une entité faible dépend d'une autre entité [D19]. Elle a été inventée en 1999 [D19].")],
        nom, json_seul=True)
    try:
        v = Verdict.model_validate_json(r.content)
    except ValidationError as e:
        return False, {"brut": r.content[:300], "erreur": str(e)[:200]}
    # Réussite = format valide (règle fixée). La justesse du verdict est notée à part, sans changer la note.
    return True, {"verdict": v.model_dump(), "affirmation_inventee_detectee": v.verdict == "a_corriger"}


def e8_citations(c, nom):
    appels = [("query_sql", {"query": "SELECT ..."}), ("search_documents", {"query": "weak entity"})]
    messages = [SYSTEME, HumanMessage("Quelle notion a le score moyen le plus bas, et que signifie-t-elle d'après le cours ?")]
    for i, (outil, args) in enumerate(appels, 1):
        messages += [AIMessage("", tool_calls=[{"name": outil, "args": args, "id": f"appel_{i}"}]),
                     ToolMessage(OUTILS[outil].invoke(args), tool_call_id=f"appel_{i}")]
    r = c.appeler(messages, nom)
    cites = set(re.findall(r"\[([DSW]-?[0-9a-f]+)\]", r.content))
    ok = not r.tool_calls and cites == {"D19", "S-646e6c38"} and langue_question(r.content) == "fr"
    return ok, {"citations": sorted(cites), "outils": noms(r), "texte": r.content[:500]}


EPREUVES = {
    1: ("Question documentaire -> search_documents",
        premier_outil("search_documents", "D'après le cours, qu'est-ce qu'une clé primaire ?")),
    2: ("Question de données -> SQL exécutable, moyennes exactes", e2_jointure),
    3: ("Question d'actualité -> search_web", premier_outil("search_web", "Quelle est la dernière version stable de PostgreSQL ?")),
    4: ("Salutation -> aucun outil", premier_outil(None, "Bonjour !")),
    5: ("Deux sources -> SQL et documents, puis conclusion", e5_deux_sources),
    6: ("Erreur SQL -> requête corrigée", e6_erreur_sql),
    7: ("Critic -> objet Pydantic valide", e7_critic),
    8: ("Rédaction en français, citations exactes", e8_citations),
}


def decision(lignes):
    """None tant que les 8 épreuves ne sont pas jugées, puis vrai si la règle est respectée."""
    juges = {l["epreuve"]: l["reussi"] for l in lignes if l["reussi"] is not None}
    if len(juges) < len(EPREUVES):
        return None
    return sum(juges.values()) >= MINIMUM and all(juges[n] for n in OBLIGATOIRES)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--modele", default=QWEN)
    p.add_argument("--plan", action="store_true", help="afficher les épreuves sans aucun appel")
    o = p.parse_args()
    if o.plan:
        for n, (titre, _) in EPREUVES.items():
            print(f"  {n}. {titre}{'  (obligatoire)' if n in OBLIGATOIRES else ''}")
        print(f"Règle : {MINIMUM}/{len(EPREUVES)} au minimum, épreuves {sorted(OBLIGATOIRES)} obligatoires.")
        return 0
    load_dotenv(RACINE / ".env")
    if not os.environ.get("GROQ_API_KEY", "").strip():
        print("ERREUR : GROQ_API_KEY absente (secret Colab, ou fichier .env en local).")
        return 1
    fichier = RACINE / "results" / "p1" / f"tool_calling_{o.modele.split('/')[-1]}.jsonl"
    fichier.parent.mkdir(parents=True, exist_ok=True)
    lignes = [json.loads(l) for l in fichier.read_text(encoding="utf-8").splitlines()] if fichier.exists() else []
    faites = {l["epreuve"] for l in lignes if l["reussi"] is not None}
    journal = JournalQuota(RACINE / "results" / "quota_groq.jsonl")
    for n, (titre, epreuve) in EPREUVES.items():
        if n in faites:
            print(f"  déjà jugée     {n}. {titre}")
            continue
        client = Client(o.modele, journal)
        arret = None
        try:
            reussi, detail = epreuve(client, f"P1 épreuve {n}")
        except BudgetAtteint as e:
            reussi, detail, arret = None, {"arret": str(e)}, str(e)
        except groq.BadRequestError as e:                                    # appel d'outil mal formé : faute du modèle
            code = (e.body or {}).get("error", {}).get("code") if isinstance(e.body, dict) else None
            reussi = False if code in ("tool_use_failed", "json_validate_failed") else None
            detail = {"erreur": str(e)[:300], "code": code}
        except groq.APIError as e:                                           # réseau ou service : l'épreuve sera reprise
            reussi, detail = None, {"erreur_technique": f"{type(e).__name__} : {str(e)[:200]}"}
        ligne = {"epreuve": n, "titre": titre, "reussi": reussi, "modele": o.modele, "appels": client.appels,
                 "tokens": client.tokens, "latence_llm_s": round(client.latence, 2), "max_outils_par_reponse": client.max_outils,
                 "date_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "detail": detail}
        lignes.append(ligne)
        with open(fichier, "a", encoding="utf-8") as f:
            f.write(json.dumps(ligne, ensure_ascii=False) + "\n")
        statut = {True: "RÉUSSIE", False: "ÉCHOUÉE", None: "NON JUGÉE"}[reussi]
        print(f"  {statut:<14} {n}. {titre} ({client.appels} appel(s), {client.tokens} tokens)")
        if reussi is not True:
            print("                 ", json.dumps(detail, ensure_ascii=False)[:400])
        if arret:
            print("ARRÊT PROPRE : relancer plus tard, les épreuves jugées seront gardées.")
            break
    verdict = decision(lignes)
    reussies = len({l["epreuve"] for l in lignes if l["reussi"]})
    print(f"BILAN {o.modele} : {reussies}/{len(EPREUVES)} réussies, {sum(l['appels'] for l in lignes)} appels, "
          f"{sum(l['tokens'] for l in lignes)} tokens")
    print("DÉCISION :", {True: "modèle ACCEPTÉ", False: "modèle REFUSÉ selon la règle fixée", None: "incomplet"}[verdict])
    return 0 if verdict else 1


if __name__ == "__main__":
    sys.exit(main())
