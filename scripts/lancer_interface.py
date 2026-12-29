"""Lance l'interface sur cet ordinateur, à l'adresse http://localhost:8501. Arrêt : Ctrl+C dans le terminal.

    python scripts/lancer_interface.py                 # systèmes réels, sélecteur S0 à S4 : clés dans le fichier .env
    python scripts/lancer_interface.py --simulation    # sans clé, sans quota, sans modèle à télécharger
    python scripts/lancer_interface.py --p6            # page de P6 : Single Agent S2, sans sélecteur (se combine avec --simulation)
    python scripts/lancer_interface.py --classique     # interface du RAG d'origine, pour la comparaison avant et après
"""
import argparse
import os
import subprocess
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]


def commande(page, port, sans_navigateur=False):
    """fileWatcherType=none : Streamlit n'inspecte pas les modules de PyTorch, ce qui ralentit et affiche de fausses erreurs."""
    return [sys.executable, "-m", "streamlit", "run", str(RACINE / "src" / "app" / page), "--server.port", str(port),
            "--server.address", "localhost", "--server.fileWatcherType", "none", "--browser.gatherUsageStats", "false", "--client.toolbarMode", "viewer",
            "--server.headless", str(sans_navigateur).lower()]


def main():
    p = argparse.ArgumentParser(description="Interface DB Learning AI")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--simulation", action="store_true")
    mode.add_argument("--classique", action="store_true")
    p.add_argument("--p6", action="store_true", help="page de P6, sans le sélecteur d'architecture")
    p.add_argument("--port", type=int, default=8501)
    p.add_argument("--sans-navigateur", action="store_true", help="n'ouvre pas le navigateur")
    o = p.parse_args()
    from dotenv import load_dotenv
    load_dotenv(RACINE / ".env")
    environnement = os.environ | {"DB_LEARNING_SIMULATION": "1" if o.simulation else "0", "PYTHONUTF8": "1",
                                  "DB_LEARNING_ARCHITECTURES": "0" if o.p6 else "1"}
    page = "app.py" if o.classique else "app_agentic.py"
    try:
        return subprocess.run(commande(page, o.port, o.sans_navigateur), cwd=RACINE, env=environnement).returncode
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
