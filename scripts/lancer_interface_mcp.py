"""Lance l'interface avec le SQL Tool servi par MCP (S3), à l'adresse http://localhost:8502. Arrêt : Ctrl+C dans le terminal.

    python scripts/lancer_interface_mcp.py                 # agent réel : clés dans le fichier .env
    python scripts/lancer_interface_mcp.py --simulation    # sans clé ni quota ; serveur MCP et base SQL réels

L'interface habituelle (SQL direct) reste lancée par scripts/lancer_interface.py. Les deux peuvent être ouvertes ensemble.
"""
import argparse
import os
import subprocess
import sys

from dotenv import load_dotenv
from lancer_interface import RACINE, commande


def main():
    p = argparse.ArgumentParser(description="Interface DB Learning AI, SQL via MCP")
    p.add_argument("--simulation", action="store_true")
    p.add_argument("--port", type=int, default=8502)
    p.add_argument("--sans-navigateur", action="store_true", help="n'ouvre pas le navigateur")
    o = p.parse_args()
    load_dotenv(RACINE / ".env")
    environnement = os.environ | {"DB_LEARNING_SIMULATION": "1" if o.simulation else "0", "PYTHONUTF8": "1"}
    try:
        return subprocess.run(commande("app_agentic_mcp.py", o.port, o.sans_navigateur), cwd=RACINE, env=environnement).returncode
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
