"""Reflection en deux temps : contrôles Python gratuits, puis Critic (LLM séparé, sortie Pydantic).

Limite : le Critic utilise le même modèle que l'agent. Il réduit le risque d'erreur, il ne garantit pas la vérité.
"""
import re
from typing import Literal

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from agentic import prompts
from agentic.outils.commun import MOTIF_ID
from rag.qa import langue_question

STATUTS_AGENT = ("repondu", "partiel", "insuffisant", "hors_perimetre", "conversation")
SANS_PREUVE = ("hors_perimetre", "conversation")
MOTIF_STATUT = re.compile(r"^[\s*_#]*STATUT[\s*_]*:[\s*_]*([a-zé_]+)[\s*_.]*", re.IGNORECASE)
MOTIF_CROCHETS = re.compile(r"\[([^\[\]]+)\]")
MOTIF_RESSEMBLE = re.compile(r"\b(?:[DP]\d+|[SW]-\w+)\b")           # ce qui a l'allure d'un identifiant, même mal formé
# Échelle des scores de la base : « 8,33/20 », « 8,33 (sur 20) », « de 0 à 20 », mais pas « sur 20 tentatives »
MOTIF_ECHELLE = re.compile(r"(?<=[\d*])\s*/\s*20\b|\b0\s*(?:à|to)\s*20\b|(?<=[\d*])\s*\(?(?:sur|out of)\s+20\b"
                           r"(?!\**\s+(?:tentative|exercice|étudiant|notion|attempt|exercise|student|concept))", re.IGNORECASE)
MOTIF_NOMBRE = re.compile(r"(?<![\w.,-])\d+(?:[.,]\d+)?(?![\w-])")


class Verdict(BaseModel):
    """Décision structurée du Critic. `approuve` se déduit de `probleme` : les deux ne peuvent pas se contredire."""
    probleme: Literal["aucun", "non_soutenu", "incomplet", "hors_sujet"]
    sources_manquantes: list[Literal["documents", "sql", "web"]] = Field(default_factory=list)
    retour: str = ""

    @property
    def approuve(self):
        return self.probleme == "aucun"


def lire_reponse(texte):
    """« STATUT: repondu\\n... » -> ("repondu", texte sans la ligne). Sans ligne lisible, on exige des preuves (repondu)."""
    texte = (texte or "").strip()
    m = MOTIF_STATUT.match(texte)
    if not m:
        return "repondu", texte
    statut = m.group(1).lower().replace("é", "e")
    return (statut if statut in STATUTS_AGENT else "repondu"), texte[m.end():].strip()


def sans_code(texte):
    return re.sub(r"```.*?```", " ", texte, flags=re.S)


def ids_cites(texte):
    """Identifiants écrits entre crochets, dans l'ordre et sans doublon : [D7], [D7, S-1a2b3c4d]."""
    trouves = [i for bloc in MOTIF_CROCHETS.findall(sans_code(texte)) for i in MOTIF_RESSEMBLE.findall(bloc)]
    return list(dict.fromkeys(trouves))


def nombres_non_soutenus(texte, preuves, question):
    """Nombres d'un paragraphe qui cite seulement du SQL, mais absents des résultats cités (arrondi accepté)."""
    absents = []
    for bloc in re.split(r"\n+", sans_code(texte)):
        cites = [i for i in ids_cites(bloc) if i in preuves]
        if not cites or any(not i.startswith("S-") for i in cites):
            continue
        source = question + " " + " ".join(preuves[i]["texte"] + " " + preuves[i]["requete"] for i in cites)
        connus = {float(n.replace(",", ".")) for n in re.findall(r"\d+(?:[.,]\d+)?", source)}
        connus |= {float(len(preuves[i]["metadonnees"].get("lignes") or [])) for i in cites
                   if isinstance(preuves[i]["metadonnees"].get("lignes"), list)}
        nu = re.sub(r"^\s*\d+[.)]\s", " ", MOTIF_CROCHETS.sub(" ", bloc))        # numéros de liste et citations retirés
        nu = MOTIF_ECHELLE.sub(" ", nu) if "score" in source.lower() else nu
        for n in MOTIF_NOMBRE.findall(nu):
            decimales = len(re.split(r"[.,]", n)[1]) if re.search(r"[.,]", n) else 0
            valeur = float(n.replace(",", "."))
            if not any(abs(valeur - c) <= 0.5 * 10 ** -decimales + 1e-9 for c in connus):
                absents.append(n)
    return absents


def controler(texte, statut, preuves, appels, question):
    """Temps 1. Retour : liste de défauts, écrits comme des consignes de correction (vide si tout est conforme)."""
    defauts = []
    if not texte:
        return ["la réponse est vide : rédige le texte après la ligne STATUT"]
    cites = ids_cites(texte)
    inconnus = [i for i in cites if not (MOTIF_ID.fullmatch(i) and i in preuves)]
    if inconnus:
        defauts.append(f"identifiants inexistants : {', '.join(inconnus)} ; utilise seulement ceux des preuves reçues")
    if statut in ("repondu", "partiel") and not cites:
        defauts.append("aucune citation : appuie la réponse sur une preuve et cite son identifiant, ou déclare STATUT: insuffisant")
    if statut == "insuffisant" and not appels:
        defauts.append("aucune recherche faite : consulte une source avant de conclure que l'information manque")
    absents = nombres_non_soutenus(texte, preuves, question)
    if absents:
        defauts.append(f"nombres absents du résultat SQL cité : {', '.join(absents)}")
    prose = MOTIF_CROCHETS.sub(" ", sans_code(texte))
    if len(prose.split()) >= 12 and langue_question(prose) != langue_question(question):
        defauts.append("réponds dans la langue de la question")
    return defauts


def critic_utile(statut):
    """Une salutation ou un refus hors périmètre ne contient aucune affirmation à vérifier."""
    return statut not in SANS_PREUVE


def messages_critic(question, texte, statut, preuves, appels, sources, historique=(), caracteres_max=9_000):
    """Temps 2 : question, réponse et preuves CITÉES. Sans citation (abstention), les premières preuves reçues sont jointes."""
    choisies = [i for i in ids_cites(texte) if i in preuves] or list(preuves)
    blocs, total = [], 0
    for i in choisies:
        if total + len(preuves[i]["texte"]) > caracteres_max:
            blocs.append(f"[{i}] non jointe, faute de place : ne la juge pas")
            continue
        blocs.append(f"[{i}] {preuves[i]['texte']}")
        total += len(preuves[i]["texte"])
    contexte = "\n".join(f"{'Question' if m.type == 'human' else 'Réponse'} précédente : {str(m.content)[:300]}" for m in historique[-2:])
    recherches = "\n".join(f"- {a['source']} : {a['statut']}" for a in appels) or "- aucune"
    contenu = (f"{contexte}\n\n" if contexte else "") + (
        f"QUESTION\n{question}\n\nRECHERCHES FAITES\n{recherches}\n\nPREUVES\n" + ("\n\n".join(blocs) or "aucune")
        + f"\n\nRÉPONSE À VÉRIFIER (statut annoncé : {statut})\n{texte}")
    return [SystemMessage(prompts.PROMPT_CRITIC.format(sources=", ".join(sources))), HumanMessage(contenu)]
