"""Calcule les résultats SQL attendus d'un jeu NON GELÉ à partir de la base de P2.

    python evaluation/references_sql.py --jeu dev --base sql/suivi_apprentissage.sqlite

Chaque requête de référence est écrite à la main ; ce script n'enregistre que son résultat et l'empreinte de la base.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from evaluation import commun as c  # noqa: E402


def calculer(jeu, base):
    """Complète le jeu en place. Retour : nombre de requêtes calculées."""
    nb = 0
    for q in jeu["questions"]:
        for ref in q.get("references_sql", []):
            ref["colonnes"], ref["resultat"] = c.executer_lecture(base, ref["requete"])
            nb += 1
    jeu["base_contenu_sha256"] = c.empreinte_base(base)
    return nb


def main():
    p = argparse.ArgumentParser(description="Calcul des références SQL")
    p.add_argument("--jeu", choices=list(c.JEUX), required=True)
    p.add_argument("--base", default=str(c.BASE))
    o = p.parse_args()
    if c.MANIFESTE.exists() and o.jeu in c.lire_json(c.MANIFESTE)["jeux_geles"]:
        sys.exit(f"Le jeu {o.jeu} est gelé : ses références ne se recalculent plus.")
    jeu = c.lire_json(c.JEUX[o.jeu])
    nb = calculer(jeu, o.base)
    c.ecrire_json(c.JEUX[o.jeu], jeu)
    print(f"{nb} références calculées pour {o.jeu}, base {jeu['base_contenu_sha256'][:12]}")


if __name__ == "__main__":
    main()
