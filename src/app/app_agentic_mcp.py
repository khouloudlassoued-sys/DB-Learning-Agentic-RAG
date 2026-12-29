"""Interface de P6 avec le SQL Tool servi par MCP (système S3).

    python scripts/lancer_interface_mcp.py                 # Groq et Tavily réels
    python scripts/lancer_interface_mcp.py --simulation    # LLM simulé, serveur MCP et base SQL réels

La page de P6 est exécutée telle quelle. Seul l'outil query_sql est remplacé avant son lancement, et la barre latérale l'indique.
"""
import functools
import runpy
import sys
from pathlib import Path

import streamlit as st

RACINE = Path(__file__).resolve().parents[2]
if str(RACINE / "src") not in sys.path:
    sys.path.insert(0, str(RACINE / "src"))

from agentic.outils import pont_mcp  # noqa: E402
from app import ressources_agentic as res  # noqa: E402
from app import simulation_agentic as simulation  # noqa: E402

TEXTES = {"actif": "SQL via MCP : serveur connecté / SQL through MCP: server connected",
          "absent": "SQL via MCP indisponible / SQL through MCP is unavailable", "reessayer": "Réessayer / Retry"}


@st.cache_resource(show_spinner=False)
def ouvrir_pont():
    """Une seule session MCP pour toute l'application, conservée d'un clic à l'autre."""
    return pont_mcp.PontMCP(journal=pont_mcp.DOSSIER / "interface_appels_mcp.jsonl").demarrer()


try:
    pont = ouvrir_pont()
except pont_mcp.ErreurMCP as e:                             # panne visible : jamais de retour silencieux à l'accès direct
    st.error(f"{TEXTES['absent']} : {e}.")
    st.button(TEXTES["reessayer"])
    st.stop()

res.query_sql = simulation.query_sql = pont.outil
res.TRACE = pont_mcp.DOSSIER / "interface_trace.jsonl"
if not isinstance(res.TraceObservee, functools.partial):
    res.TraceObservee = functools.partial(res.TraceObservee, systeme="S3")
st.sidebar.success(TEXTES["actif"])
runpy.run_path(str(Path(__file__).with_name("app_agentic.py")), run_name="__main__")
