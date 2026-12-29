"""Réglages de l'agent : modèle gelé, limites par question, textes affichés par l'application.

Les limites viennent de la stratégie V2 (§2.3). Elles se règlent sur le DEV, puis sont gelées avant le TEST.
"""
from dataclasses import dataclass

MODELE = "qwen/qwen3.8-27b"
TEMPERATURE = 0.2                       # paramètres de génération du RAG historique (D-09), conservés
PLAFOND_REPONSE = 1024                  # tokens de sortie, décision D-09
PLAFOND_CRITIC = 300                    # le verdict est un petit objet JSON
CARACTERES_PAR_TOKEN = 3                # estimation prudente, faite avant chaque appel

# Outil -> source de preuves. Un outil absent de ce dictionnaire (futur agent spécialisé) est sa propre source.
SOURCE_DE = {"search_documents": "documents", "query_sql": "sql", "search_web": "web"}


@dataclass(frozen=True)
class Limites:
    """Bornes d'UNE question. Python les applique ; le LLM n'en décide pas."""
    decisions: int = 6                  # appels du nœud agent
    appels_llm: int = 8                 # agent + Critic
    appels_outils: int = 5
    appels_par_outil: int = 2           # une recherche et une reformulation
    corrections: int = 1
    caracteres_preuves: int = 12_000
    reserve_par_source: int = 1_500     # place gardée pour chaque source pas encore consultée
    tokens: int = 25_000
    tokens_requete: int = 6_000         # entrée estimée + plafond de sortie, sous les 8 000 tokens par minute de Groq
    part_avant_synthese: float = 0.8    # au-delà, l'agent rédige avec les preuves déjà réunies
    caracteres_question: int = 1_000
    echanges_memoire: int = 3
    recursion: int = 25


MESSAGES = {
    "fr": {
        "vide": "La question est vide.",
        "longue": "La question dépasse {n} caractères.",
        "insuffisant": "Les sources consultées ne contiennent pas assez d'informations fiables pour répondre à cette question.",
        "erreur": "Le service de génération ne répond pas pour le moment. Aucune réponse n'est affichée.",
        "quota": "Le quota du modèle est atteint pour le moment. Aucune réponse n'est affichée.",
        "partiel": "Réponse partielle : la vérification signale un point incomplet ou non confirmé.",
        "panne": "Source indisponible pendant la recherche : {sources}.",
    },
    "en": {
        "vide": "The question is empty.",
        "longue": "The question is longer than {n} characters.",
        "insuffisant": "The sources consulted do not contain enough reliable information to answer this question.",
        "erreur": "The generation service is not responding at the moment. No answer is displayed.",
        "quota": "The model quota has been reached for now. No answer is displayed.",
        "partiel": "Partial answer: the verification step reports an incomplete or unconfirmed point.",
        "panne": "Source unavailable during the search: {sources}.",
    },
}
