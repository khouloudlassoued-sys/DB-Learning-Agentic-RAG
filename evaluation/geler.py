"""Gel d'un jeu : manifeste SHA-256, écrit seulement si tous les contrôles passent et si le jeu a été relu.

    python evaluation/geler.py --jeu test --relu-par koukou
    python evaluation/geler.py --verifier
"""
import argparse
import datetime
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from evaluation import commun as c  # noqa: E402
from evaluation.valider import valider  # noqa: E402


def fichiers_lies():
    """Tout ce dont dépend une mesure : si l'un change, les résultats ne sont plus comparables."""
    return [c.JEUX["dev"], c.JEUX["test"], c.CHUNKS, *c.HISTORIQUE, c.RACINE / "evaluation/commun.py",
            c.RACINE / "evaluation/mesures.py"]


def geler(nom, relu_par, base):
    """Retour : liste des raisons de refus (vide = gelé)."""
    jeux = {j: c.lire_json(f)["questions"] for j, f in c.JEUX.items() if f.exists()}
    if nom not in jeux:
        return [f"jeu {nom} absent"]
    r = valider(jeux, base)
    refus = [f"{l['controle']} : {l['detail']}" for l in r.lignes if l["statut"] in ("ERREUR", "EN ATTENTE")]
    if not relu_par:
        refus.append("aucune relecture humaine déclarée (--relu-par)")
    ancien = c.lire_json(c.MANIFESTE) if c.MANIFESTE.exists() else {"jeux_geles": {}}
    if nom in ancien["jeux_geles"]:
        refus.append(f"{nom} est déjà gelé")
    if refus:
        return refus
    geles = ancien["jeux_geles"] | {nom: {"date": datetime.datetime.now().isoformat(timespec="seconds"), "relu_par": relu_par}}
    absents = [f for f in fichiers_lies() if not f.exists()]
    if absents:
        return [f"fichier absent : {f}" for f in absents]
    empreintes = {Path(f).resolve().relative_to(c.RACINE).as_posix(): c.sha256(f) for f in fichiers_lies()}
    c.ecrire_json(c.MANIFESTE, {"version": "v1", "jeux_geles": geles, "sha256": empreintes,
                                "base_contenu_sha256": c.empreinte_base(base)})
    return []


def verifier(base=None):
    """Retour : liste des écarts entre le manifeste et les fichiers présents."""
    if not c.MANIFESTE.exists():
        return ["aucun manifeste : le jeu n'est pas gelé"]
    ecarts, manifeste, base = [], c.lire_json(c.MANIFESTE), base or c.BASE
    if not Path(base).exists() or c.empreinte_base(base) != manifeste["base_contenu_sha256"]:
        ecarts.append("base SQL absente ou contenu modifié")
    for relatif, attendu in manifeste["sha256"].items():
        f = c.RACINE / relatif
        if not f.exists():
            ecarts.append(f"{relatif} absent")
        elif c.sha256(f) != attendu:
            ecarts.append(f"{relatif} modifié")
    return ecarts


def main():
    p = argparse.ArgumentParser(description="Gel des datasets")
    p.add_argument("--jeu", choices=list(c.JEUX))
    p.add_argument("--relu-par", default="")
    p.add_argument("--base", default=str(c.BASE))
    p.add_argument("--verifier", action="store_true")
    o = p.parse_args()
    if not o.verifier and not o.jeu:
        p.error("indiquer --jeu ou --verifier")
    problemes = verifier(o.base) if o.verifier else geler(o.jeu, o.relu_par, o.base)
    for x in problemes:
        print("  REFUS " if not o.verifier else "  ÉCART ", x)
    if not problemes:
        print("Empreintes conformes." if o.verifier else f"Jeu {o.jeu} gelé : {c.MANIFESTE.relative_to(c.RACINE)}")
    sys.exit(1 if problemes else 0)


if __name__ == "__main__":
    main()
