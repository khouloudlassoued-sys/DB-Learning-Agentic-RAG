"""Annotation humaine à l'aveugle : le nom du système n'apparaît pas et l'ordre est mélangé.

    python evaluation/annotation.py preparer --jeu test --resultats results/evaluation/test
    python evaluation/annotation.py fusionner --jeu test --resultats results/evaluation/test

preparer écrit fiches.md (à lire), annotations.csv (à remplir) et cle.json (à ne pas ouvrir avant la fin).
"""
import argparse
import csv
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from evaluation import commun as c  # noqa: E402
from evaluation.mesures import JUGEMENTS  # noqa: E402

COLONNES = ("numero", "jugement", "elements_presents", "pertinence", "affirmations", "affirmations_soutenues", "citations",
            "citations_correctes", "commentaire")
ENTIERS = COLONNES[2:-1]


def a_annoter(q, res):
    """S0 hors documents : contrôle automatique. Seuls ses écarts (autre chose qu'une abstention) sont soumis."""
    if res["systeme"] != "S0" or q["classe"] in ("documents", "documents_absent"):
        return True
    return res["statut"] not in c.ABSTENTIONS


def preparer(fiches, resultats, graine=2026):
    """Retour : (texte des fiches, lignes du CSV, clé {numero: [systeme, question_id]})."""
    choisis = [r for r in resultats if a_annoter(fiches[r["question_id"]], r)]
    random.Random(graine).shuffle(choisis)
    texte, lignes, cle = ["# Réponses à annoter", ""], [], {}
    for n, r in enumerate(choisis, 1):
        q = fiches[r["question_id"]]
        cle[str(n)] = [r["systeme"], r["question_id"]]
        citees = c.citations(r["reponse"])
        attendus = "\n".join(f"{i}. {e['texte']}" for i, e in enumerate(q["elements_obligatoires"], 1))
        preuves = "\n\n".join(f"**[{p['id']}]** {p['texte']}" for p in r["preuves"] if p["id"] in citees) or "Aucune preuve citée."
        texte += [f"## Réponse {n}", "", f"**Question :** {q['question']}", "", f"**Réponse à juger :** {r['reponse']}", "",
                  f"**Référence :** {q['reponse_attendue']}", "", f"**Éléments attendus :**\n{attendus}", "",
                  f"**Preuves citées :**\n\n{preuves}", "", "---", ""]
        lignes.append({k: "" for k in COLONNES} | {"numero": n, "citations": len(citees)})
    return "\n".join(texte), lignes, cle


def controler(lignes, cle, fiches):
    """Retour : (annotations, erreurs). Aucune valeur manquante n'est devinée."""
    annotations, erreurs = [], []
    if sorted(l["numero"] for l in lignes) != sorted(cle):
        erreurs.append("les numéros du fichier ne correspondent pas à la clé")
        return [], erreurs
    for l in lignes:
        systeme, question = cle[l["numero"]]
        a = {"systeme": systeme, "question_id": question, "jugement": l["jugement"].strip(), "commentaire": l["commentaire"],
             "elements_attendus": len(fiches[question]["elements_obligatoires"])}
        try:
            a |= {k: int(l[k]) for k in ENTIERS}
        except ValueError:
            erreurs.append(f"réponse {l['numero']} : un nombre manque")
            continue
        if a["jugement"] not in JUGEMENTS:
            erreurs.append(f"réponse {l['numero']} : jugement attendu parmi {', '.join(JUGEMENTS)}")
        if (not 0 <= a["elements_presents"] <= a["elements_attendus"] or not 0 <= a["pertinence"] <= 2
                or not 0 <= a["affirmations_soutenues"] <= a["affirmations"] or not 0 <= a["citations_correctes"] <= a["citations"]):
            erreurs.append(f"réponse {l['numero']} : une valeur sort de ses bornes")
        annotations.append(a)
    return annotations, erreurs


def main():
    p = argparse.ArgumentParser(description="Annotation à l'aveugle")
    p.add_argument("action", choices=["preparer", "fusionner"])
    p.add_argument("--jeu", choices=list(c.JEUX), required=True)
    p.add_argument("--resultats", required=True)
    o = p.parse_args()
    fiches = {q["id"]: q for q in c.lire_json(c.JEUX[o.jeu])["questions"]}
    dossier = Path(o.resultats) / "annotation"
    grille = dossier / "annotations.csv"
    if o.action == "preparer":
        if grille.exists():
            sys.exit(f"{grille} existe déjà : rien n'est écrasé.")
        resultats = [r for s in c.SYSTEMES for r in c.lire_resultats(o.resultats, s)]
        texte, lignes, cle = preparer(fiches, resultats)
        c.ecrire_json(dossier / "cle.json", cle)
        (dossier / "fiches.md").write_text(texte, encoding="utf-8")
        with open(grille, "w", newline="", encoding="utf-8-sig") as f:      # utf-8-sig : accents corrects dans Excel
            w = csv.DictWriter(f, COLONNES, delimiter=";")
            w.writeheader()
            w.writerows(lignes)
        print(f"{len(lignes)} réponses à annoter dans {dossier}")
        return
    with open(grille, newline="", encoding="utf-8-sig") as f:
        lignes = list(csv.DictReader(f, delimiter=";"))
    annotations, erreurs = controler(lignes, c.lire_json(dossier / "cle.json"), fiches)
    if erreurs:
        sys.exit("Annotation incomplète :\n  " + "\n  ".join(erreurs))
    c.ecrire_json(dossier / "annotations.json", annotations)
    print(f"{len(annotations)} annotations enregistrées dans {dossier / 'annotations.json'}")


if __name__ == "__main__":
    main()
