"""Lance S4 avec le script de mesure commun, evaluation/executer.py, dont il garde tous les contrôles (gel du TEST, --mesure-finale).

    python scripts/executer_s4.py --systeme S4 --jeu test --plan                 # gratuit
    python scripts/executer_s4.py --systeme S4 --jeu test --mesure-finale        # CONSOMME DU QUOTA, après le gel de S4
"""
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RACINE), str(RACINE / "src")]
from evaluation import executer, systemes  # noqa: E402

systemes.ADAPTATEURS["S4"] = "agentic.multi_agent:creer"        # les autres systèmes gardent leur adaptateur
if __name__ == "__main__":
    executer.main()
