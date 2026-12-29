"""Accès SQL direct : adaptateur LangChain de execute_sql_readonly(). Aucune logique SQL ici.

Le LLM reçoit le texte ; l'artefact (dictionnaire complet) est conservé dans le ToolMessage pour la trace et l'interface.
"""
from typing import Annotated

from langchain_core.tools import tool
from pydantic import Field

from .commun import texte_pour_llm
from .sql_noyau import DESCRIPTION, DESCRIPTION_QUERY, NOM, execute_sql_readonly


@tool(NOM, description=DESCRIPTION, response_format="content_and_artifact")
def query_sql(query: Annotated[str, Field(description=DESCRIPTION_QUERY)]):
    resultat = execute_sql_readonly(query)
    return texte_pour_llm(resultat), resultat
