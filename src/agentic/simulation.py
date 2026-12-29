"""Faux LLM et faux outils : ils testent le graphe sans quota, sans clé et sans réseau. Jamais utilisés en mesure."""
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.tools import tool
from pydantic import Field

from agentic.outils.commun import element, identifiant, succes, texte_pour_llm


def appel(outil, requete):
    """Message d'un modèle qui demande un outil."""
    return AIMessage("", tool_calls=[{"name": outil, "args": {"query": requete}, "id": f"appel_{identifiant('x', outil + requete)}"}])


class FauxLLM(BaseChatModel):
    """Rend les réponses écrites à l'avance, dans l'ordre. Une réponse peut être un texte, un message, une erreur ou une fonction.

    `recus` garde chaque requête : messages, noms des outils proposés et options. Les tests vérifient ainsi ce que voit le LLM.
    """
    reponses: list = Field(default_factory=list)
    recus: list = Field(default_factory=list)
    outils: list = Field(default_factory=list)

    @property
    def _llm_type(self):
        return "faux"

    def bind_tools(self, tools, **options):
        copie = self.model_copy(update={"outils": [t.name for t in tools]})     # listes partagées avec l'original
        return copie

    def _generate(self, messages, stop=None, run_manager=None, **options):
        self.recus.append({"messages": messages, "outils": list(self.outils), "options": options})
        if not self.reponses:
            raise AssertionError("Le faux LLM a reçu plus d'appels que prévu.")
        reponse = self.reponses.pop(0)
        if callable(reponse) and not isinstance(reponse, (AIMessage, BaseException)):
            reponse = reponse(messages)
        if isinstance(reponse, BaseException):
            raise reponse
        message = AIMessage(reponse) if isinstance(reponse, str) else reponse.model_copy()
        entree = sum(len(str(m.content)) for m in messages) // 4
        message.usage_metadata = {"input_tokens": entree, "output_tokens": 50, "total_tokens": entree + 50}
        return ChatResult(generations=[ChatGeneration(message=message)])


def faux_outil(nom, source, repondre):
    """Outil au format commun. repondre(requete) -> dictionnaire de preuves."""
    @tool(nom, description=f"Outil simulé : {source}.", response_format="content_and_artifact")
    def outil(query: str):
        resultat = repondre(query)
        return texte_pour_llm(resultat), resultat
    return outil


def faux_documents(requete):
    return succes("documents", requete, [
        element("D19", "Database Design, p. 12\nA weak entity cannot exist without a relationship with another entity.", titre="Database Design"),
        element("D20", "Database Design, p. 13\nA derived attribute is computed from other attributes.", titre="Database Design")])


def faux_sql(requete):
    return succes("sql", requete, [element(identifiant("S", requete), "nom | moyenne\nEntité faible | 7.25",
                                           colonnes=["nom", "moyenne"], lignes=[["Entité faible", 7.25]], nb_lignes=1, tronque=False)])


def faux_web(requete):
    url = "https://www.postgresql.org/docs/current/"
    return succes("web", requete, [element(identifiant("W", url), f"PostgreSQL Documentation\n{url}\nCREATE INDEX builds an index.", url=url)])


def faux_outils():
    return [faux_outil("search_documents", "documents", faux_documents), faux_outil("query_sql", "sql", faux_sql),
            faux_outil("search_web", "web", faux_web)]
