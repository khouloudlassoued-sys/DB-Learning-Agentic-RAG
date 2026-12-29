"""Mode simulation : essayer l'interface sans clé, sans quota et sans modèle à télécharger.

Le graphe de P5, le contrôle des citations et la base SQL sont réels. Le LLM, les passages du cours et la page Web sont écrits
à l'avance. Ces réponses ne servent jamais de mesure : l'interface affiche un bandeau permanent.
"""
import json
import tempfile
import time
from pathlib import Path

import groq
import httpx
from pydantic import Field

from agentic.budgets import JournalQuota
from agentic.outils.commun import element, identifiant, succes
from agentic.outils.sql import query_sql
from agentic.simulation import FauxLLM, appel, faux_outil

SQL = ("SELECT n.nom, ROUND(AVG(t.score), 2) AS moyenne FROM notions n JOIN exercices e USING (id_notion) "
       "JOIN tentatives t USING (id_exercice) GROUP BY n.nom ORDER BY moyenne LIMIT 3")
URL = "https://dev.mysql.com/doc/refman/9.4/en/storage-engines.html"
DELAI_S = 0.6                                             # durée fictive d'un appel, pour voir défiler les étapes
ATTENTE_S = 8                                             # délai annoncé par le faux refus de Groq
ACCORD = '{"probleme": "aucun", "sources_manquantes": [], "retour": ""}'

# Questions proposées en simulation. Chaque scénario : outils demandés, puis texte rédigé avec les identifiants reçus.
DOCUMENTS = "D'après le cours, que représente la valeur NULL ?"
BASE = "Dans la base de suivi, quelles notions ont le score moyen le plus bas ?"
WEB = "According to the official MySQL documentation, what is the default storage engine?"
TROIS = "Quelle notion est la moins réussie ? Explique-la, puis donne le moteur par défaut de MySQL."
ATTENTE = "Montrer une attente de quota"
QUOTA = "Montrer un quota atteint"
QUESTIONS = (DOCUMENTS, BASE, WEB, TROIS, ATTENTE, QUOTA)


def _premiere_notion(vues):
    return vues["query_sql"]["texte"].split("\n")[1].split(" | ")


def _texte_base(v):
    lignes = [l.split(" | ") for l in v["query_sql"]["texte"].split("\n")[1:4]]
    return "Les trois notions les moins réussies sont :\n\n" + "\n".join(f"- {n} : {m}/20 [{v['query_sql']['id']}]" for n, m in lignes)


def _texte_cours(v):
    return f"La valeur NULL représente une donnée absente ou inconnue ; elle diffère de zéro et d'une chaîne vide [{v['search_documents']['id']}]."


SCENARIOS = {
    DOCUMENTS: ([("search_documents", "valeur NULL")], _texte_cours),
    BASE: ([("query_sql", SQL)], _texte_base),
    WEB: ([("search_web", "MySQL default storage engine")], lambda v: f"InnoDB is the default storage engine in MySQL 9.7 [{v['search_web']['id']}]."),
    TROIS: ([("query_sql", SQL), ("search_documents", "valeur NULL"), ("search_web", "MySQL default storage engine")],
            lambda v: "La notion la moins réussie est « {} », avec {}/20 de moyenne [{}].".format(*_premiere_notion(v), v["query_sql"]["id"])
            + f"\n\n{_texte_cours(v)}\n\nLe moteur de stockage par défaut de MySQL 9.7 est InnoDB [{v['search_web']['id']}]."),
}
SCENARIOS[ATTENTE] = SCENARIOS[BASE]


def _refus_429(entetes, message):
    reponse = httpx.Response(429, headers=entetes, request=httpx.Request("POST", "http://simulation"))
    return groq.APIStatusError(message, response=reponse, body=None)


class LLMSimule(FauxLLM):
    """Faux LLM de P5 qui choisit sa réponse d'après la question et les observations reçues."""
    refus: list = Field(default_factory=list)

    def _generate(self, messages, stop=None, run_manager=None, **options):
        time.sleep(DELAI_S)
        self.reponses[:] = [self._repondre(messages)]
        try:
            return super()._generate(messages, stop, run_manager, **options)
        finally:
            self.recus.clear()

    def _repondre(self, messages):
        if messages[0].content.startswith("Tu vérifies"):                       # appel du Critic
            return ACCORD
        question = [m.content for m in messages if m.type == "human" and not m.content.startswith("[Suivi")][-1]
        observations = [m for m in messages if m.type == "tool"]
        if question == QUOTA:
            return _refus_429({}, "Rate limit reached (simulation). Please try again in 7m12s.")
        if question == ATTENTE and len(observations) == 1 and not self._deja_refuse():
            return _refus_429({"retry-after": str(ATTENTE_S)}, "Rate limit reached (simulation).")
        if question not in SCENARIOS:
            return ("STATUT: conversation\nMode simulation : seules les questions d'exemple ont une réponse écrite à l'avance. "
                    "Cliquez sur l'une d'elles, ou relancez l'interface sans simulation.")
        demandes, rediger = SCENARIOS[question]
        if len(observations) < len(demandes):
            return appel(*demandes[len(observations)])
        return "STATUT: repondu\n" + rediger({m.name: json.loads(m.content)["elements"][0] for m in observations})

    def _deja_refuse(self):
        """Le premier appel est refusé, sa reprise est acceptée. `refus` est partagé par les copies que crée bind_tools."""
        self.refus.append(True)
        return len(self.refus) % 2 == 0


def _cours(requete):
    return succes("documents", requete, [element(
        "D27", "Passage simulé, p. 1, section « Valeurs NULL »\nNULL représente une donnée absente ou inconnue. "
               "NULL est différent de zéro et de la chaîne vide.",
        titre="Passage simulé (hors corpus)", section="Valeurs NULL", pages_imprimees=[1], pages_pdf=[1], score=0.7)])


def _web(requete):
    return succes("web", requete, [element(
        identifiant("W", URL), "MySQL :: MySQL 9.7 Reference Manual :: Storage Engines (dev.mysql.com, version 9.7)\n"
                               "InnoDB is the default storage engine.",
        titre="MySQL :: MySQL 9.7 Reference Manual :: Storage Engines (page simulée)", url=URL, domaine="dev.mysql.com", version="9.7",
        developpement=False, date_publication=None, date_consultation="2026-12-24", alerte_injection=False)])


def outils():
    return [faux_outil("search_documents", "documents", _cours), query_sql, faux_outil("search_web", "web", _web)]


def journal(**options):
    """Journal temporaire, sans limite utile : la simulation ne touche pas au compte réel."""
    fichier = Path(tempfile.mkdtemp(prefix="simulation_")) / "journal.jsonl"
    return JournalQuota(fichier, tokens_jour=10**9, requetes_jour=10**6, tokens_minute=10**6, requetes_minute=10**6, **options)
