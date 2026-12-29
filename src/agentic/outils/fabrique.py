"""Fabrique d'outils : le seul endroit qui sait quel système est lancé et par quel chemin passe le SQL."""

SYSTEMES = {"S1": ("documents",), "S2": ("documents", "sql", "web")}


def creer_outils(systeme="S2", ressources=None, acces_sql="direct"):
    """Outils d'un système. ressources : pipeline rendu par documents.charger_ressources().

    acces_sql="mcp" est réservé à la phase P8a : le client MCP rendra un outil de même nom et de même contrat.
    """
    outils = []
    for source in SYSTEMES[systeme]:
        if source == "documents":
            if ressources is None:
                raise ValueError("L'outil Documents a besoin des données du RAG : charger_ressources(racine).")
            from .documents import creer_outil
            outils.append(creer_outil(ressources))
        elif source == "sql":
            if acces_sql != "direct":
                raise NotImplementedError("L'accès SQL par MCP est prévu en P8a.")
            from .sql import query_sql
            outils.append(query_sql)
        else:
            from .web import search_web
            outils.append(search_web)
    return outils
