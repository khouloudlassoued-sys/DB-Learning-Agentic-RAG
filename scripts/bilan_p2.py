"""Bilan de P2 : contrôle la base, lance les tests, écrit results/p2/bilan.json et affiche les critères. Aucun quota.

    python scripts/bilan_p2.py
"""
import json
import platform
import sqlite3
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "sql"))
import creer_base  # noqa: E402

SORTIE = RACINE / "results" / "p2" / "bilan.json"
CRITERES = {
    "TestFormat": "C2 Format commun des preuves",
    "TestRequetes": "C3 Résultats SQL égaux aux références Python",
    "TestSecurite": "C4 Attaques refusées, base intacte",
    "TestLimites": "C5 Limites et erreurs gérées",
    "TestOutil": "C6 Outil LangChain fidèle au noyau",
}


def lancer_tests():
    """Lance pytest et relit son rapport XML : une entrée par test."""
    with tempfile.TemporaryDirectory() as dossier:
        rapport = Path(dossier) / "tests.xml"
        subprocess.run([sys.executable, "-m", "pytest", "tests/test_p2.py", "-q", "--color=no", f"--junitxml={rapport}"], cwd=RACINE)
        cas = ET.parse(rapport).getroot().iter("testcase") if rapport.is_file() else []
        return [{"groupe": c.get("classname").split(".")[-1], "test": c.get("name"), "duree_s": float(c.get("time")),
                 "resultat": "réussi" if len([e for e in c if e.tag in ("failure", "error", "skipped")]) == 0 else "échec"}
                for c in cas]


def main():
    if not creer_base.BASE.exists():
        creer_base.creer()
    with closing(sqlite3.connect(f"{creer_base.BASE.as_uri()}?mode=ro", uri=True)) as connexion:
        anomalies = creer_base.controler(connexion)
    tests = lancer_tests()
    total = Counter(t["groupe"] for t in tests)
    reussis = Counter(t["groupe"] for t in tests if t["resultat"] == "réussi")
    criteres = [("C1 Base conforme, contraintes actives", not anomalies and 0 < total["TestBase"] == reussis["TestBase"],
                 f"{reussis['TestBase']}/{total['TestBase']}")]
    criteres += [(nom, 0 < total[g] == reussis[g], f"{reussis[g]}/{total[g]}") for g, nom in CRITERES.items()]
    complet = all(ok for _, ok, _ in criteres) and sum(total.values()) == sum(reussis.values())
    for nom, ok, detail in criteres:
        print(f"  {'VALIDÉ' if ok else 'ÉCHEC':<8} {nom} : {detail}")
    SORTIE.parent.mkdir(parents=True, exist_ok=True)
    SORTIE.write_text(json.dumps({
        "date": datetime.now(timezone.utc).isoformat(timespec="seconds"), "python": platform.python_version(),
        "sqlite": sqlite3.sqlite_version, "empreinte_contenu": creer_base.EMPREINTE_CONTENU, "anomalies_base": anomalies,
        "criteres": [{"nom": n, "valide": ok, "tests": d} for n, ok, d in criteres], "tests": tests,
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    print("P2 VALIDABLE" if complet else "P2 INCOMPLÈTE", f"({sum(reussis.values())}/{sum(total.values())} tests)")
    return 0 if complet else 1


if __name__ == "__main__":
    sys.exit(main())
