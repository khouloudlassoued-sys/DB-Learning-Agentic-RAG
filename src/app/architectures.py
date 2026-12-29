"""Les cinq architectures proposées par l'interface, assemblées avec les moteurs validés. Aucun affichage et aucun moteur ici.

    S0  RAG classique             rag.qa.answer_question, appel Groq protégé de P7
    S1  Single Agent, Documents   agent de P5, un seul outil
    S2  Single Agent, 3 sources   agent de P5, assemblé par ressources_agentic comme dans P6
    S3  SQL via MCP               agent de P5, outil query_sql servi par le pont de P8a
    S4  Multi-Agent               superviseur et trois spécialistes de P8b

creer_agent() renvoie toujours un objet avec repondre(question, conversation) et trace. Chaque architecture a son propre espace
de conversation : changer d'architecture ne transmet ni historique ni mémoire.
"""
import html
import json
import os
import re
import sys
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

from langchain_core.messages import AIMessage

from agentic.budgets import BudgetAtteint
from agentic.config import MESSAGES
from agentic.graphe import AgentDBLearning
from agentic.llm import sans_secret
from agentic.simulation import appel
from app import ressources_agentic as res
from app import simulation_agentic as simulation
from rag import qa

DEFAUT = "S2"
TROIS_SOURCES = ("documents", "sql", "web")


@dataclass(frozen=True)
class Architecture:
    noms: tuple                 # français, anglais
    sources: tuple
    descriptions: tuple         # affichées sous le titre
    details: tuple              # affichés sous le sélecteur
    memoire: bool = True


ARCHITECTURES = {
    "S0": Architecture(
        ("RAG classique", "Classic RAG"), ("documents",),
        ("Posez une question sur le cours. Le RAG cherche une fois dans les documents, puis rédige une réponse citée.",
         "Ask a question about the course. The RAG searches the documents once, then writes a cited answer."),
        ("Une recherche, un appel au modèle. Pas d'agent, de Critic ni de mémoire.",
         "One search, one model call. No agent, no Critic, no memory."), memoire=False),
    "S1": Architecture(
        ("Single Agent, Documents", "Single Agent, Documents"), ("documents",),
        ("Posez une question sur le cours. L'agent cherche dans les documents, reformule si besoin, vérifie sa réponse et cite ses preuves.",
         "Ask a question about the course. The agent searches the documents, rephrases if needed, checks its answer and cites its evidence."),
        ("Agent avec un seul outil : les documents du cours.", "Agent with a single tool: the course documents.")),
    "S2": Architecture(
        ("Single Agent, trois sources", "Single Agent, three sources"), TROIS_SOURCES, (),
        ("Un agent choisit entre Documents, SQL et Web.", "One agent chooses between Documents, SQL and Web.")),
    "S3": Architecture(
        ("Single Agent, SQL via MCP", "Single Agent, SQL through MCP"), TROIS_SOURCES, (),
        ("Même agent que S2 ; l'outil SQL est servi par un serveur MCP.", "Same agent as S2; the SQL tool is served by an MCP server.")),
    "S4": Architecture(
        ("Multi-Agent", "Multi-Agent"), TROIS_SOURCES,
        ("Posez une question sur les bases de données. Un superviseur confie des missions à trois agents spécialisés, puis rédige et vérifie la réponse.",
         "Ask a question about databases. A supervisor assigns missions to three specialised agents, then writes and checks the answer."),
        ("Un superviseur et trois spécialistes. Jusqu'à 16 appels et 40 000 tokens par question : le plus coûteux.",
         "One supervisor and three specialists. Up to 16 calls and 40,000 tokens per question: the most expensive.")),
}


def selecteur_actif():
    """Vrai si la page est lancée avec le sélecteur. Sinon elle reste celle de P6 : S2 seulement."""
    return os.environ.get("DB_LEARNING_ARCHITECTURES", "") == "1"


def nom(code, langue="fr"):
    return f"{code} — {ARCHITECTURES[code].noms[langue == 'en']}"


# ------------------------------------------------------------------ une conversation par architecture
ESPACE = ("historique", "conversation", "agent", "agent_documents", "relais", "interrompue")


def changer(session, code):
    """Range l'espace de l'architecture quittée et reprend celui de la nouvelle. Retour : vrai si celui-ci existait déjà."""
    espaces = session.setdefault("espaces", {})
    espaces[session["architecture"]] = {c: session[c] for c in ESPACE if c in session}
    for c in ESPACE:
        if c in session:
            del session[c]
    session["architecture"] = code
    ancien = espaces.pop(code, {})
    for c, valeur in ancien.items():
        session[c] = valeur
    return bool(ancien)


# ------------------------------------------------------------------ assemblage
def creer_agent(code, racine, outil_documents=None, attendre=None, pont=None):
    """Système demandé, avec ses consignes et ses budgets validés. pont : session MCP ouverte, pour S3 seulement."""
    outils, client, trace = res.composants(racine, outil_documents, attendre)
    if code == "S2":
        return AgentDBLearning(outils, client, trace=trace)
    trace.systeme = code
    if trace.fichier:
        trace.fichier = trace.fichier.with_name(f"trace_{code}.jsonl")      # la trace de P6 ne reçoit que S2
    if res.simulation_demandee():
        client.llm = LLMSimuleMulti() if code == "S4" else LLMSimuleDocuments() if code == "S1" else client.llm
    if code == "S0":
        return creer_rag_classique(racine, client.journal, trace)
    if code == "S1":
        return AgentDBLearning([o for o in outils if o.name == "search_documents"], client, trace=trace)
    if code == "S3":
        from agentic.outils.pont_mcp import avec_sql_mcp
        return AgentDBLearning(avec_sql_mcp(outils, pont), client, trace=trace)
    from agentic.multi_agent import MultiAgentDBLearning
    return MultiAgentDBLearning(outils, client, trace=trace)


# ------------------------------------------------------------------ S0 : même contrat de résultat que l'agent
def creer_rag_classique(racine, journal, trace):
    """Pipeline du RAG déjà chargé pour l'outil Documents, et compteur protégé des mesures de P7."""
    if str(racine) not in sys.path:
        sys.path.append(str(racine))                                         # le paquet evaluation est à la racine du projet
    from evaluation.campagne import CompteurProtege

    if res.simulation_demandee():
        return RAGClassique(ressources_simulees(CompteurProtege(journal, groq_simule)), trace)
    import requests
    from rag import generation
    pipeline = res.PIPELINES[str(racine)]
    compteur = CompteurProtege(journal, lambda m, modele, p: generation.appeler_groq(m, modele, p, os.environ["GROQ_API_KEY"], requests.post))
    ressources, controles = qa.charger_generation(Path(racine), pipeline, compteur, cache=None)
    if ressources["mode"] != "valide" or any(statut == "ERREUR" for _, statut, _ in controles):
        raise RuntimeError("Configuration du RAG non conforme.")
    return RAGClassique(ressources | {"position": pipeline["position"]}, trace)


class RAGClassique:
    """answer_question, sans modification, avec un résultat au format de AgentDBLearning. Aucune mémoire entre deux questions."""

    def __init__(self, ressources, trace):
        self.trace, self.compteur, self.etat = trace, ressources["appeler"], {}
        self.ressources = ressources | {"appeler": self._appeler, "retrouver": self._retrouver}
        self._retrouver_valide = ressources["retrouver"]

    def _identifiants(self, contexte):
        return [f"D{self.ressources['position'][c['chunk_id']] + 1}" for c in contexte]

    def _retrouver(self, question, vecteur):
        debut = time.perf_counter()
        contexte = self._retrouver_valide(question, vecteur)
        self.recherche = {"outil": "retriever", "source": "documents", "requete": question, "statut": "ok" if contexte else "vide",
                          "ids": self._identifiants(contexte), "sterile": False, "message": "", "duree_s": round(time.perf_counter() - debut, 3)}
        self.trace.noter("outil", self.etat, **{k: self.recherche[k] for k in ("outil", "source", "statut", "sterile", "message", "duree_s")},
                         arguments={"query": question}, ids_preuves=self.recherche["ids"])
        return contexte

    def _appeler(self, messages, modele, parametres):
        """Un appel du RAG, noté dans la trace comme ceux de l'agent."""
        c = self.compteur
        avant = c.entree, c.sortie, c.attente
        resultat = c(messages, modele, parametres)
        if resultat["ok"]:
            self.trace.noter("llm", self.etat, role="rag", statut="ok", outils_demandes=[], tokens_entree=c.entree - avant[0],
                             tokens_sortie=c.sortie - avant[1], duree_s=round(resultat.get("latence_s") or 0, 2), attente_quota_s=c.attente - avant[2])
        else:
            self.trace.noter("llm", self.etat, role="rag", statut="erreur", erreur=f"Groq {resultat['http']} : {resultat['erreur']}")
        return resultat

    def repondre(self, question, conversation=None):
        self.etat = {"conversation": conversation or uuid.uuid4().hex, "execution": uuid.uuid4().hex[:12]}
        self.recherche, debut = None, time.perf_counter()
        self.compteur.remettre_a_zero()
        self.trace.debuter()
        self.trace.noter("entree", self.etat, question=question, statut="ok", messages_memoire=0)
        try:
            r = self._convertir(question, qa.answer_question(question, ressources=self.ressources, contourner_cache=True))
        except BudgetAtteint as e:                                          # seuil du journal, ou refus durable de Groq
            r = {"statut": "erreur", "reponse": MESSAGES[qa.langue_question(question)]["quota"], "arret": "quota",
                 "erreurs": [sans_secret(e)], "verdict": {}, "preuves_recues": [], "sources": [], "nb_corrections": 0}
        c, appels = self.compteur, [self.recherche] if self.recherche else []
        r |= self.etat | {"question": question, "appels": appels, "nb_appels_llm": c.appels, "nb_appels_outils": len(appels),
                          "nb_tokens": c.entree + c.sortie, "tokens_entree": c.entree, "tokens_sortie": c.sortie,
                          "attente_quota_s": round(c.attente, 1), "duree_s": round(time.perf_counter() - debut - c.attente, 2)}
        self.trace.noter("final", self.etat, statut=r["statut"], arret=r["arret"], reponse=r["reponse"], tokens=r["nb_tokens"],
                         nb_appels_llm=c.appels, erreurs=r["erreurs"])
        return r

    def _convertir(self, question, resultat):
        """Conversion de P4 ([P1] devient [D19]), complétée par les métadonnées que l'interface affiche."""
        from agentic.verification import ids_cites
        from evaluation.systemes import convertir_s0

        rep = convertir_s0(resultat, self.compteur, self.ressources["position"], self.ressources["modele"])
        preuves = []
        for p, ch in zip(rep["preuves"], resultat["chunks"]):
            titre = self.ressources["titres"].get(ch["document"], ch["document"])
            preuves.append({"id": p["id"], "source": "documents", "requete": question, "texte": f"{titre}\n{p['texte']}", "metadonnees": {
                "titre": titre, "score": ch["score_dense"], **{k: ch[k] for k in ("chunk_id", "section", "pages_imprimees", "pages_pdf")}}})
        brut, enregistrement = resultat["statut"], resultat.get("_enregistrement") or {}
        # Une sortie mal citée n'est jamais montrée : même statut affiché que pour l'agent
        statut = "insuffisant" if brut == "sortie_invalide" else rep["statut"]
        verdict, arret, erreurs = {}, "", []
        if brut == "erreur_technique":
            http = enregistrement.get("http")
            arret = "quota" if http == 429 else "llm"
            erreurs = [sans_secret(f"Groq {http} : {enregistrement.get('erreur')}" if http else f"réseau : {enregistrement.get('erreur')}")]
        else:
            valide = brut != "sortie_invalide"
            verdict = {"origine": "python", "probleme": "aucun" if valide else "forme", "action": "publier" if valide else "limiter",
                       "sources_manquantes": [], "retour": "" if valide else sans_secret(" ; ".join(map(str, resultat["diagnostics"]["erreurs"])))}
            self.trace.noter("verification", self.etat, statut=statut, ids_cites=ids_cites(rep["reponse"]), **verdict)
        par_id = {p["id"]: p for p in preuves}
        return {"statut": statut, "reponse": rep["reponse"], "verdict": verdict, "arret": arret, "erreurs": erreurs, "preuves_recues": preuves,
                "sources": [par_id[i] for i in ids_cites(rep["reponse"]) if i in par_id] if statut == "repondu" else [],
                "nb_corrections": int(bool(enregistrement.get("corrige")))}


# ------------------------------------------------------------------ simulation de S0, S1 et S4 (S2 et S3 : celle de P6)
def ressources_simulees(compteur):
    """Un seul passage écrit à l'avance. Le prompt, le contrôle des citations et la décision du RAG sont réels."""
    e = simulation.outils()[0].invoke({"name": "search_documents", "args": {"query": "NULL"}, "id": "x", "type": "tool_call"}).artifact["elements"][0]
    m = e["metadonnees"]
    fiche = {"chunk_id": "simulation", "document": "simulation", "fichier": "", "section": m["section"], "pages": m["pages_pdf"],
             "pages_imprimees": m["pages_imprimees"], "texte": e["texte"].partition("\n")[2]}
    gabarit = (Path(qa.__file__).parent / "prompts" / "prompt_rag_v1.txt").read_text(encoding="utf-8")
    return {"vectoriser": lambda q: [], "retrouver": lambda q, v: [{"rang": 1, "chunk_id": "simulation", "score_dense": m["score"]}],
            "fiches": {"simulation": fiche}, "titres": {"simulation": m["titre"]}, "gabarit": gabarit, "modele": "simulation",
            "parametres": {"max_completion_tokens": 1024}, "appeler": compteur, "dependances": {}, "regle_d15": {"strategie": "A", "seuil": None},
            "config_recherche_sha": "", "cache": None, "mode": "simulation", "position": {"simulation": int(e["id"][1:]) - 1}}


def groq_simule(messages, _modele, _parametres):
    """Réponse HTTP écrite à l'avance, au format de rag.generation.appeler_groq."""
    time.sleep(simulation.DELAI_S)
    demande = html.unescape(messages[-1]["content"])                      # le prompt du RAG échappe la question
    if simulation.QUOTA in demande:
        return {"ok": False, "http": 429, "erreur": "Simulation. Please try again in 7m12s.", "latence_s": 0, "entetes": {"retry-after": "432"}}
    connue = simulation.DOCUMENTS in demande
    contenu = {"statut": "repondu" if connue else "insuffisant", "citations": ["P1"] if connue else [],
               "reponse": simulation._texte_cours({"search_documents": {"id": "P1"}}) if connue else ""}
    return {"ok": True, "http": 200, "contenu": json.dumps(contenu, ensure_ascii=False), "finish_reason": "stop", "entetes": {}, "erreur": None,
            "latence_s": simulation.DELAI_S, "usage": {"prompt_tokens": sum(len(m["content"]) for m in messages) // 4, "completion_tokens": 50}}


ABSENT = {"fr": "Le cours ne contient pas cette information.", "en": "The course does not contain this information."}


class LLMSimuleDocuments(simulation.LLMSimule):
    """S1 : une question qui demande une autre source finit par une abstention, après une recherche dans le cours."""

    def _repondre(self, messages):
        question = [m.content for m in messages if m.type == "human" and not m.content.startswith("[Suivi")][-1]
        demandes, _ = simulation.SCENARIOS.get(question, ([], None))
        if messages[0].content.startswith("Tu vérifies") or all(outil == "search_documents" for outil, _ in demandes):
            return super()._repondre(messages)
        if not any(m.type == "tool" for m in messages):
            return appel("search_documents", question)
        if question == simulation.ATTENTE and not self._deja_refuse():
            return simulation._refus_429({"retry-after": str(simulation.ATTENTE_S)}, "Rate limit reached (simulation).")
        return "STATUT: insuffisant\n" + ABSENT[qa.langue_question(question)]


MISSIONS = {"query_sql": ("agent_sql", "Donne les trois notions au score moyen le plus bas."),
            "search_documents": ("agent_documents", "Explique ce que représente la valeur NULL."),
            "search_web": ("agent_web", "Trouve le moteur de stockage par défaut de MySQL.")}
REQUETES = {"query_sql": simulation.SQL, "search_documents": "valeur NULL", "search_web": "MySQL default storage engine"}


class LLMSimuleMulti(simulation.LLMSimule):
    """S4 : le superviseur suit les scénarios de P6 en déléguant ; chaque spécialiste cherche une fois, puis rend compte."""

    def _repondre(self, messages):
        if messages[0].content.startswith("Tu es l'agent"):
            return self._specialiste(messages)
        outils = {agent: outil for outil, (agent, _) in MISSIONS.items()}
        reponse = super()._repondre([m.model_copy(update={"name": outils.get(m.name, m.name)}) if m.type == "tool" else m for m in messages])
        return appel(*MISSIONS[reponse.tool_calls[0]["name"]]) if isinstance(reponse, AIMessage) else reponse

    def _specialiste(self, messages):
        observations = [m for m in messages if m.type == "tool"]
        if not observations:
            return appel(self.outils[0], REQUETES[self.outils[0]])
        ids = re.findall(r'"id": "([DSW][\w-]*)"', observations[-1].content)
        return AIMessage("", tool_calls=[{"name": "rendre_compte", "args": {"preuves": ids}, "id": f"compte_{'_'.join(ids)}"}])
