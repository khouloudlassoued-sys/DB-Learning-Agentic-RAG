"""Serveur MCP du SQL Tool : expose execute_sql_readonly() par le protocole MCP, en stdio. Aucune logique SQL ici.

    python mcp_serveur/serveur_sql.py        # attend un client MCP sur l'entrée standard

Le client (agentic/outils/pont_mcp.py) lance ce programme lui-même. La sortie standard est réservée aux messages du protocole :
tout journal va sur la sortie d'erreur, et aucun print() n'est permis dans ce fichier.
"""
import sys
from pathlib import Path
from typing import Annotated

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from fastmcp import FastMCP  # noqa: E402
from fastmcp.tools import ToolResult  # noqa: E402
from mcp.types import ToolAnnotations  # noqa: E402
from pydantic import Field  # noqa: E402

from agentic.outils.commun import texte_pour_llm  # noqa: E402
from agentic.outils.sql_noyau import DESCRIPTION, DESCRIPTION_QUERY, NOM, execute_sql_readonly  # noqa: E402

NOM_SERVEUR = "db-learning-sql"


def creer_serveur(executer=execute_sql_readonly):
    """Serveur avec un seul outil. executer ne change que dans les tests (base piégée, lenteur, réponse invalide)."""
    serveur = FastMCP(NOM_SERVEUR)

    # readOnlyHint informe le client. La vraie protection est dans execute_sql_readonly().
    @serveur.tool(name=NOM, description=DESCRIPTION, output_schema=None,
                  annotations=ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False))
    def query_sql(query: Annotated[str, Field(description=DESCRIPTION_QUERY)]):
        resultat = executer(query)
        # content : ce que lit le LLM ; structured_content : les preuves complètes, pour la trace et les citations.
        # is_error signale une erreur que le modèle peut corriger (colonne inconnue, requête refusée).
        return ToolResult(content=texte_pour_llm(resultat), structured_content=resultat, is_error=resultat["statut"] == "erreur")

    return serveur


if __name__ == "__main__":
    creer_serveur().run(transport="stdio", show_banner=False)
