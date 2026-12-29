"""Assemblage du Single Agent validé en P5 pour l'interface. Aucune logique d'agent et aucun affichage ici.

    lire_etat(racine)            ce qui est présent : clés API et données du cours (gratuit, aucun appel)
    charger_documents(racine)    outil search_documents (lent la première fois : modèle bge-m3)
    creer_agent(outils, ...)     un agent par session de navigateur, donc une mémoire par utilisateur
"""
import os
from pathlib import Path

from agentic import config
from agentic.budgets import JournalQuota
from agentic.graphe import AgentDBLearning
from agentic.llm import ClientLLM, creer_modele
from agentic.outils import documents
from agentic.outils.sql import query_sql
from agentic.outils.web import search_web
from agentic.trace import Trace

JOURNAL = Path("results") / "quota_groq.jsonl"          # même journal que les scripts : un seul compte par ordinateur
TRACE = Path("results") / "p6" / "trace.jsonl"
PIPELINES = {}                                          # dossier du projet -> pipeline du RAG, réutilisé par S0 sans second chargement


class TraceObservee(Trace):
    """Trace de P5, plus un observateur : l'interface affiche chaque étape au moment où elle est notée."""

    def __init__(self, fichier=None, systeme="S2"):
        super().__init__(fichier, systeme)
        self.observateur = None

    def noter(self, type_, etat, **details):
        super().noter(type_, etat, **details)
        if self.observateur:
            self.observateur(self.evenements[-1])


def simulation_demandee():
    return os.environ.get("DB_LEARNING_SIMULATION", "") == "1"


def lire_etat(racine):
    """Présence des clés et des données. Les valeurs des clés ne sont jamais renvoyées."""
    return {"groq": bool(os.environ.get("GROQ_API_KEY", "").strip()), "tavily": bool(os.environ.get("TAVILY_API_KEY", "").strip()),
            "documents": (Path(racine) / "data" / "rag" / "chunks.jsonl").is_file()}


def charger_documents(racine):
    """(outil search_documents, nombre de passages). Lève une exception si les données sont absentes ou non conformes."""
    pipeline = documents.charger_ressources(racine)
    pipeline["vectoriser"]("préchauffage")               # la première question n'attend pas le premier encodage
    PIPELINES[str(racine)] = pipeline
    return documents.creer_outil(pipeline), len(pipeline["chunks"])


def composants(racine, outil_documents=None, attendre=None):
    """(outils, client du LLM, trace), réels ou simulés. Sans outil Documents, il reste SQL et Web.

    attendre(secondes) remplace time.sleep pendant une attente de quota : l'interface y affiche un compte à rebours.
    """
    trace = TraceObservee(Path(racine) / TRACE)
    options = {"attendre": attendre} if attendre else {}
    if simulation_demandee():
        from app import simulation_agentic as simulation
        trace.fichier = None
        return simulation.outils(), ClientLLM(simulation.LLMSimule(), simulation.journal(**options)), trace
    outils = ([outil_documents] if outil_documents else []) + [query_sql, search_web]
    return outils, ClientLLM(creer_modele(), JournalQuota(Path(racine) / JOURNAL, **options)), trace


def creer_agent(racine, outil_documents=None, attendre=None):
    """Agent S2 de P5, avec ses consignes et ses limites gelées."""
    outils, client, trace = composants(racine, outil_documents, attendre)
    return AgentDBLearning(outils, client, trace=trace)


def consommation(racine):
    """Consommation Groq des 24 dernières heures vue par le journal de cet ordinateur."""
    journal = JournalQuota(Path(racine) / JOURNAL)
    tokens, requetes = journal.consommation(config.MODELE)
    return {"tokens": tokens, "requetes": requetes, "tokens_jour": journal.tokens_jour, "requetes_jour": journal.requetes_jour}
