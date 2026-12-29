"""Pont entre l'agent et les scripts de mesure de P4 : même agent, résultat converti au format commun de l'évaluation."""
from pathlib import Path

from agentic.budgets import BudgetAtteint
from agentic.config import SOURCE_DE
from agentic.graphe import AgentDBLearning
from agentic.llm import ClientLLM, creer_modele
from agentic.outils.documents import charger_ressources
from agentic.outils.fabrique import SYSTEMES, creer_outils
from agentic.trace import Trace


def convertir(r, modele):
    """Résultat de AgentDBLearning.repondre -> champs attendus par evaluation.systemes. Un quota atteint interrompt la série."""
    if r["arret"] == "quota":
        raise BudgetAtteint(r["erreurs"][-1])
    return {"statut": r["statut"], "reponse": r["reponse"],
            # Toutes les preuves reçues, citées ou non, comme S0 : sinon la validité des citations vaudrait toujours 1
            "preuves": [{k: p[k] for k in ("id", "texte", "metadonnees")} for p in r["preuves_recues"]],
            # Un nom d'outil inventé par le modèle est refusé par le graphe : il reste dans la trace, pas dans les mesures
            "appels": [{"outil": a["outil"], "arguments": {"query": a["requete"]}, "statut": a["statut"], "duree_s": a["duree_s"]}
                       for a in r["appels"] if a["outil"] in SOURCE_DE],
            "iterations": r["nb_decisions"], "appels_llm": r["nb_appels_llm"],
            "tokens_entree": r["tokens_entree"], "tokens_sortie": r["tokens_sortie"],
            "attente_quota_s": float(r["attente_quota_s"]), "modele": modele, "erreur": " ; ".join(r["erreurs"])}


def creer(systeme, racine, journal, llm=None, ressources=None):
    """Charge l'agent une fois. llm et ressources ne servent qu'aux tests. Chaque question ouvre une conversation neuve."""
    if systeme not in SYSTEMES:
        raise NotImplementedError(f"Système {systeme} : prévu en P8, après la validation du Single Agent.")
    ressources = ressources or charger_ressources(racine)
    ressources["vectoriser"]("préchauffage")                    # le premier encodage, plus lent, n'est pas mesuré
    client = ClientLLM(llm or creer_modele(), journal)
    agent = AgentDBLearning(creer_outils(systeme, ressources), client, trace=Trace(Path(racine) / "results" / "evaluation" / "trace.jsonl", systeme))
    return lambda question: convertir(agent.repondre(question), client.modele)
