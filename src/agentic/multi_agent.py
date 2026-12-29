"""Multi-Agent (S4) : un superviseur et trois agents spécialisés, Documents, SQL et Web.

Superviseur : le graphe de P5, sans modification. Ses trois outils sont des agents : il délègue une mission, lit le résultat, décide
de la suite, rédige, et sa réponse passe par la même Reflection que le Single Agent.
Spécialiste : un petit StateGraph, decider <-> rechercher, puis conclure. Il écrit sa recherche, juge le résultat, reformule au besoin et
choisit les preuves à transmettre. Les preuves brutes gardent leur identifiant : une citation reste vérifiable.
"""
import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated, TypedDict

from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import tool
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from pydantic import Field

from agentic import garde_fous as gf
from agentic import prompts_multi as pm
from agentic import verification
from agentic.budgets import BudgetAtteint
from agentic.config import SOURCE_DE, Limites
from agentic.graphe import AgentDBLearning
from agentic.llm import ErreurLLM
from agentic.outils.commun import defauts, erreur, succes, texte_pour_llm, vide
from agentic.trace import Trace

AGENTS = {"agent_documents": "documents", "agent_sql": "sql", "agent_web": "web"}
# Le graphe de P5 lit ce dictionnaire pour relier un outil à sa source. Les entrées existantes ne changent pas.
SOURCE_DE.update(AGENTS)


# ------------------------------------------------------------------ budgets : local, puis partagé
@dataclass(frozen=True)
class LimitesMulti:
    """Global = enveloppe du superviseur + réserve commune aux spécialistes. Aucune des deux ne peut entamer l'autre."""
    appels_llm: int = 16                    # tout le système, pour une question
    tokens: int = 40_000
    mission_appels_llm: int = 3             # budget local : chercher, reformuler, conclure
    mission_recherches: int = 2
    mission_tokens: int = 9_000
    plafond_specialiste: int = 400          # tokens de sortie : une requête ou un compte rendu, jamais une rédaction


# Mêmes limites que S2 : 8 appels et 25 000 tokens. Seul le nombre de délégations est réduit à 4 (3 sources et une reprise).
LIMITES_SUPERVISEUR = Limites(appels_outils=4)


@dataclass
class Reserve:
    """Budget commun aux trois spécialistes, contrôlé avant et compté après chaque appel LLM."""
    appels_llm: int
    tokens: int
    missions: list = field(default_factory=list)        # une fiche par mission de la question en cours

    @property
    def appels_utilises(self):
        return sum(m["appels_llm"] for m in self.missions)

    @property
    def tokens_utilises(self):
        return sum(m["tokens"] for m in self.missions)

    def motif_refus(self, mission, estimation, limites):
        """Raison de ne pas lancer l'appel, ou chaîne vide. Local d'abord, réserve commune ensuite."""
        if mission["appels_llm"] >= limites.mission_appels_llm or mission["tokens"] + estimation > limites.mission_tokens:
            return "budget de la mission atteint"
        if self.appels_utilises >= self.appels_llm or self.tokens_utilises + estimation > self.tokens:
            return "réserve commune des spécialistes atteinte"
        return ""


# ------------------------------------------------------------------ un spécialiste
@tool
def rendre_compte(preuves: Annotated[list[str], Field(description="Identifiants exacts des preuves utiles, du plus utile au moins utile. "
                                                                   "Liste vide si aucune ne convient.")],
                  manque: Annotated[str, Field(description="Une phrase courte : ce qui n'a pas été trouvé. Vide si la mission est remplie.")] = ""):
    """Termine la mission : transmet les preuves choisies au superviseur."""


class EtatSpecialiste(TypedDict):
    """State local. Le superviseur n'en voit que le résultat final."""
    mission: str
    fiche: dict                 # consommation et recherches de cette mission, partagée avec la réserve
    messages: Annotated[list, add_messages]
    preuves: dict               # identifiant -> élément au format commun
    choix: dict                 # ids retenus et note, quand l'agent a conclu
    arret: str                  # budget, quota ou llm


def construire_specialiste(nom, outil, client, reserve, limites, trace):
    """Agent spécialisé : ses consignes, son seul outil et son propre contexte."""
    source = AGENTS[nom]
    role, consigne = pm.SPECIALITES[source]
    systeme = SystemMessage(pm.PROMPT_SPECIALISTE.format(role=role, outil=outil.name, consigne=consigne))

    def contexte():
        """Conversation et exécution du superviseur, lues dans son premier événement."""
        return trace.evenements[0] if trace.evenements else {}

    def decider(etat):
        """Décision du LLM : chercher, reformuler ou conclure. Le dernier appel permis sert toujours à conclure."""
        fiche = etat["fiche"]
        messages = [systeme, HumanMessage(f"Mission : {etat['mission']}"), *etat["messages"]]
        options = {"plafond": limites.plafond_specialiste}
        appels_restants = min(limites.mission_appels_llm - fiche["appels_llm"], reserve.appels_llm - reserve.appels_utilises)
        refuse = any(r["statut"] == "refuse" for r in fiche["recherches"])
        peut_chercher = (len(gf.executes(fiche["recherches"])) < limites.mission_recherches and appels_restants >= 2 and not refuse)
        outils = [outil] * peut_chercher + [rendre_compte] * bool(fiche["recherches"])
        estimation = client.estimer(messages, outils, **options)
        motif = reserve.motif_refus(fiche, estimation, limites) if outils else "réserve commune des spécialistes atteinte"
        arret, detail = ("budget", motif) if motif else ("", "")
        if not motif:
            try:
                r = client.appeler(messages, f"{contexte().get('execution', '')} {nom}", outils=outils, **options)
            except BudgetAtteint as e:
                arret, detail = "quota", str(e)
            except ErreurLLM as e:
                arret, detail = "llm", str(e)
        if arret:
            fiche["arret"] = arret
            trace.noter("llm", contexte(), role=nom, statut="erreur", motif=arret, erreur=detail)
            return {"arret": arret}
        fiche["appels_llm"] += 1
        fiche["tokens"] += r.tokens
        trace.noter("llm", contexte(), role=nom, statut="ok", outils_demandes=[a["name"] for a in r.message.tool_calls],
                    tokens_estimes=estimation, tokens_entree=r.tokens_entree, tokens_sortie=r.tokens_sortie, plafond_sortie=r.plafond,
                    duree_s=r.duree_s, attente_quota_s=r.attente_s)
        return {"messages": [r.message]} | _lire_choix(r.message, etat["preuves"])

    def _lire_choix(message, preuves):
        """Conclusion de l'agent, si le message en est une. Un identifiant inconnu est ignoré."""
        fin = next((a for a in message.tool_calls if a["name"] == rendre_compte.name), None)
        if message.tool_calls and not fin:
            return {}
        if fin:
            demandes, note = fin["args"].get("preuves") or [], str(fin["args"].get("manque") or "")
            demandes = verification.MOTIF_RESSEMBLE.findall(" ".join(map(str, demandes if isinstance(demandes, list) else [demandes])))
            tout = bool(demandes)                       # il voulait garder des preuves, mais n'a donné aucun identifiant exact
        else:                                           # conclusion en texte libre
            demandes, note, tout = verification.ids_cites(message.text), message.text, True
        ids = [i for i in dict.fromkeys(demandes) if i in preuves] or (list(preuves) if tout else [])
        return {"choix": {"ids": ids, "note": " ".join(note.split())[:300]}}

    def rechercher(etat):
        """Exécute la recherche demandée. Une recherche identique est refusée ; toute demande reçoit une réponse."""
        fiche, preuves, messages = etat["fiche"], dict(etat["preuves"]), []
        for demande in etat["messages"][-1].tool_calls:
            requete, debut = str(demande["args"].get("query", demande["args"])), time.perf_counter()
            permis = [outil.name] if len(gf.executes(fiche["recherches"])) < limites.mission_recherches else []
            motif = gf.motif_refus(demande["name"], requete, fiche["recherches"], permis)
            if motif:
                resultat, statut, ids, observation = None, "refuse", [], json.dumps({"statut": "refuse", "message": motif}, ensure_ascii=False)
            else:
                resultat = _executer(demande, requete)
                statut, ids, observation = resultat["statut"], [e["id"] for e in resultat["elements"]], texte_pour_llm(resultat)
                preuves |= {e["id"]: e for e in resultat["elements"]}
            recherche = {"agent": nom, "outil": demande["name"], "source": source, "requete": requete, "statut": statut, "ids": ids,
                         "message": motif or resultat["message"], "duree_s": round(time.perf_counter() - debut, 3)}
            fiche["recherches"].append(recherche)
            messages.append(ToolMessage(observation, tool_call_id=demande["id"], name=demande["name"]))
            trace.noter("recherche", contexte(), **recherche)
        return {"messages": messages, "preuves": preuves}

    def _executer(demande, requete):
        """Outil de P1, P2 ou P3, appelé tel quel. Une exception devient une observation."""
        try:
            resultat = outil.invoke({**demande, "type": "tool_call"}).artifact
        except Exception as e:
            return erreur(source, requete, f"Appel invalide : {type(e).__name__}.")
        return resultat if not defauts(resultat) else erreur(source, requete, "Résultat hors format.")

    def conclure(etat):
        """Compte rendu au format commun des preuves, celui des outils directs. Aucun appel LLM."""
        fiche, preuves = etat["fiche"], etat["preuves"]
        faites = gf.executes(fiche["recherches"])
        # Arrêt imprévu avec des preuves : elles sont transmises sans tri plutôt que perdues
        choix = etat["choix"] or {"ids": list(preuves), "note": "arrêt avant le tri des preuves" if preuves else ""}
        gardees = [preuves[i] for i in choix["ids"]]
        requetes = " ; ".join(r["requete"] for r in faites if not gardees or set(r["ids"]) & set(choix["ids"]))
        messages = " ".join(r["message"] for r in faites if r["message"])
        if gardees:
            resultat = succes(source, requetes, gardees) | {"message": f"note de l'agent : {choix['note']}" if choix["note"] else ""}
        elif etat["arret"] and not faites or faites and all(r["statut"] == "erreur" for r in faites):
            resultat = erreur(source, requetes, messages or f"Agent {role} indisponible.")
        else:
            resultat = vide(source, requetes, choix["note"] or messages or "Aucune preuve utile trouvée.")
        fiche |= {"statut": resultat["statut"], "ids_transmis": choix["ids"], "ids_ecartes": [i for i in preuves if i not in choix["ids"]],
                  "note": choix["note"]}
        trace.noter("compte_rendu", contexte(), **{k: v for k, v in fiche.items() if k != "recherches"}, nb_recherches=len(faites))
        return {"choix": choix | {"resultat": resultat}}

    def apres_decision(etat):
        return "conclure" if etat["arret"] or etat["choix"] else "rechercher"

    def apres_recherche(etat):
        """Toutes les recherches permises ont échoué ou sont vides : rien à trier, le dernier appel LLM est économisé."""
        fini = len(gf.executes(etat["fiche"]["recherches"])) >= limites.mission_recherches
        return "conclure" if fini and not etat["preuves"] else "decider"

    graphe = StateGraph(EtatSpecialiste)
    for etape, noeud in (("decider", decider), ("rechercher", rechercher), ("conclure", conclure)):
        graphe.add_node(etape, noeud)
    graphe.add_edge(START, "decider")
    graphe.add_conditional_edges("decider", apres_decision, ["rechercher", "conclure"])
    graphe.add_conditional_edges("rechercher", apres_recherche, ["decider", "conclure"])
    graphe.add_edge("conclure", END)
    # Sans checkpointer : un spécialiste ne garde aucun souvenir d'une mission à l'autre
    return graphe.compile(checkpointer=False, name=nom)


def creer_delegation(nom, specialiste, reserve, limites):
    """« Agent as a Tool » : le superviseur appelle le spécialiste comme un outil, avec le contrat commun des preuves."""
    source = AGENTS[nom]

    # Le paramètre s'appelle query, comme pour les outils directs : le graphe de P5 reste inchangé
    @tool(nom, description=pm.DESCRIPTIONS[source], response_format="content_and_artifact")
    def deleguer(query: Annotated[str, Field(description=pm.DESCRIPTION_MISSION)]):
        fiche = {"agent": nom, "mission": query, "appels_llm": 0, "tokens": 0, "recherches": [], "arret": ""}
        if reserve.appels_llm - reserve.appels_utilises < 2:
            # Il faut au moins un appel pour chercher et un pour conclure
            resultat = erreur(source, query, "Mission refusée : la réserve d'appels des spécialistes est épuisée.")
            fiche |= {"arret": "budget", "statut": "erreur", "ids_transmis": [], "ids_ecartes": [], "note": ""}
            reserve.missions.append(fiche)
        else:
            reserve.missions.append(fiche)
            etat = specialiste.invoke({"mission": query, "fiche": fiche, "messages": [], "preuves": {}, "choix": {}, "arret": ""},
                                      {"recursion_limit": 2 * limites.mission_appels_llm + 4})
            resultat = etat["choix"]["resultat"]
        return texte_pour_llm(resultat), resultat

    return deleguer


# ------------------------------------------------------------------ le système complet
class MultiAgentDBLearning:
    """Même point d'entrée et même résultat que AgentDBLearning, avec le détail des missions en plus."""

    def __init__(self, outils, client, limites=LIMITES_SUPERVISEUR, limites_multi=LimitesMulti(), trace=None):
        self.limites, self.limites_multi, self.trace = limites, limites_multi, trace or Trace(systeme="S4")
        self.reserve = Reserve(limites_multi.appels_llm - limites.appels_llm, limites_multi.tokens - limites.tokens)
        if self.reserve.appels_llm < 2 or self.reserve.tokens <= 0:
            raise ValueError("Le budget global ne laisse rien aux spécialistes.")
        agents = {source: nom for nom, source in AGENTS.items()}
        self.specialistes = {agents[SOURCE_DE[o.name]]: construire_specialiste(agents[SOURCE_DE[o.name]], o, client, self.reserve,
                                                                               limites_multi, self.trace) for o in outils}
        delegations = [creer_delegation(nom, s, self.reserve, limites_multi) for nom, s in self.specialistes.items()]
        self.superviseur = AgentDBLearning(delegations, client, limites, self.trace, pm.PROMPT_SUPERVISEUR)

    def repondre(self, question, conversation=None):
        self.reserve.missions.clear()
        r = self.superviseur.repondre(question, conversation)
        missions = [dict(m) for m in self.reserve.missions]
        recherches = [x for m in missions for x in m["recherches"]]
        par_agent = {"superviseur": {"appels_llm": r["nb_appels_llm"], "tokens": r["nb_tokens"]}}
        for m in missions:
            a = par_agent.setdefault(m["agent"], {"appels_llm": 0, "tokens": 0, "missions": 0, "recherches": 0})
            a["appels_llm"] += m["appels_llm"]
            a["tokens"] += m["tokens"]
            a["missions"] += 1
            a["recherches"] += len(gf.executes(m["recherches"]))
        quota = not r["arret"] and any(m["arret"] == "quota" for m in missions)
        r |= {"nb_appels_llm": r["nb_appels_llm"] + self.reserve.appels_utilises, "nb_tokens": r["nb_tokens"] + self.reserve.tokens_utilises,
              "nb_delegations": r["nb_appels_outils"], "nb_appels_outils": len(gf.executes(recherches)),
              "missions": missions, "recherches": recherches, "par_agent": par_agent}
        if quota:                                       # un spécialiste privé de quota : la réponse ne mesure pas l'architecture
            r |= {"arret": "quota", "erreurs": r["erreurs"] + ["quota Groq atteint pendant la mission d'un spécialiste"]}
        self.trace.noter("bilan", r, par_agent=par_agent, nb_appels_llm=r["nb_appels_llm"], tokens=r["nb_tokens"],
                         nb_delegations=r["nb_delegations"], nb_appels_outils=r["nb_appels_outils"])
        return r


def creer(systeme, racine, journal, llm=None, ressources=None):
    """Adaptateur S4 des scripts de mesure de P4 : même contrat que agentic.adaptateur_evaluation.creer."""
    from agentic.adaptateur_evaluation import convertir
    from agentic.llm import ClientLLM, creer_modele
    from agentic.outils.documents import charger_ressources
    from agentic.outils.fabrique import creer_outils

    if systeme != "S4":
        raise ValueError(f"Cet adaptateur ne lance que S4, pas {systeme}.")
    ressources = ressources or charger_ressources(racine)
    ressources["vectoriser"]("préchauffage")
    client = ClientLLM(llm or creer_modele(), journal)
    agent = MultiAgentDBLearning(creer_outils("S2", ressources), client,
                                 trace=Trace(Path(racine) / "results" / "evaluation" / "trace.jsonl", "S4"))

    def repondre(question):
        r = agent.repondre(question)
        # Les mesures comptent les vraies recherches, comme pour S2 ; les délégations restent dans la trace
        return convertir(r | {"appels": r["recherches"]}, client.modele)
    return repondre
