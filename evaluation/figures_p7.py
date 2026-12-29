"""Graphiques de P7, à partir de evaluation.csv et bilan.json. Aucune valeur n'est saisie à la main.

    python evaluation/figures_p7.py results/evaluation            # matplotlib est fourni par Colab

Une figure n'est tracée que si ses données existent. Couleur fixe par système, valeurs écrites, effectif dans le titre.
"""
import csv
import statistics
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

COULEURS = {"S0": "#257de0", "S1": "#f47230", "S2": "#00b894"}
NOMS = {"S0": "S0 RAG classique", "S1": "S1 agent, documents", "S2": "S2 agent, trois sources"}
ENCRE, GRIS, GRILLE, AXE = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
CLASSES = {"documents": "Documents", "documents_absent": "Documents, absent", "sql": "SQL", "web": "Web", "documents_sql": "Documents + SQL",
           "documents_web": "Documents + Web", "sql_web": "SQL + Web", "documents_sql_web": "Trois sources"}
COMMUNES = ("documents", "documents_absent")


def lire(fichier):
    with open(fichier, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f, delimiter=";"))


def nombre(v):
    return {"True": 1.0, "False": 0.0}.get(v, None if v in ("", None) else float(v) if v not in ("True", "False") else None)


def communes(lignes, systemes, classes=None):
    """Lignes des questions répondues par tous les systèmes comparés."""
    ids = set.intersection(*({l["question_id"] for l in lignes if l["systeme"] == s} for s in systemes))
    return [l for l in lignes if l["question_id"] in ids and l["systeme"] in systemes and (classes is None or l["classe"] in classes)]


def habiller(ax, titre, sous_titre):
    ax.set_title(titre, loc="left", fontsize=12, color=ENCRE, pad=24, fontweight="bold")
    ax.text(0, 1.03, sous_titre, transform=ax.transAxes, fontsize=9, color=GRIS)
    for cote in ("top", "right", "left"):
        ax.spines[cote].set_visible(False)
    ax.spines["bottom"].set_color(AXE)
    ax.tick_params(colors=GRIS, labelsize=9, length=0)


def enregistrer(fig, dossier, nom):
    dossier.mkdir(parents=True, exist_ok=True)
    fig.savefig(dossier / f"{nom}.png", dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return nom


def barres_groupees(dossier, nom, titre, sous_titre, groupes, series, texte, maximum=None):
    """series : {systeme: [(valeur, étiquette) ou None, ...]}, une valeur par groupe."""
    fig, ax = plt.subplots(figsize=(max(6.4, 1.6 * len(groupes) + 2), 3.8))
    largeur = 0.8 / len(series)
    for i, (s, valeurs) in enumerate(series.items()):
        for g, v in enumerate(valeurs):
            if v is None:
                continue
            x = g - 0.4 + largeur * (i + 0.5)
            ax.bar(x, v[0], width=largeur * 0.9, color=COULEURS[s], label=NOMS[s] if s not in ax.get_legend_handles_labels()[1] else None)
            ax.annotate(v[1], (x, v[0]), ha="center", va="bottom", xytext=(0, 3), textcoords="offset points", fontsize=8.5, color=ENCRE)
    ax.set_xticks(range(len(groupes)), groupes)
    ax.set_ylabel(texte, fontsize=9, color=GRIS)
    ax.set_ylim(0, maximum)
    ax.margins(y=0.15)
    ax.yaxis.grid(True, color=GRILLE, linewidth=0.8)
    ax.set_axisbelow(True)
    habiller(ax, titre, sous_titre)
    ax.yaxis.set_major_formatter(lambda v, _: f"{v:,.10g}".replace(",", " ").replace(".", ","))
    if len(series) == 1:                                                        # une seule série : le titre suffit
        return enregistrer(fig, dossier, nom)
    poignees, noms = ax.get_legend_handles_labels()
    uniques = dict(zip(noms, poignees))
    ax.legend(uniques.values(), uniques.keys(), frameon=False, fontsize=9, labelcolor=ENCRE, loc="upper center", bbox_to_anchor=(0.5, -0.12),
              ncols=len(uniques))
    return enregistrer(fig, dossier, nom)


def part(lignes, champ):
    """(proportion, « réussites/effectif »), ou None si la métrique est sans objet ou non renseignée."""
    v = [nombre(l[champ]) for l in lignes if nombre(l[champ]) is not None]
    return (sum(v) / len(v), f"{sum(v):g}/{len(v)}") if v else None


def moyenne(lignes, champ, forme="{:.0f}"):
    v = [nombre(l[champ]) for l in lignes if nombre(l[champ]) is not None]
    return (statistics.mean(v), forme.format(statistics.mean(v)).replace(",", " ").replace(".", ",")) if v else None


def tracer(resultats):
    """Retour : noms des figures produites."""
    resultats, produites = Path(resultats), []
    if not (resultats / "evaluation.csv").exists():
        return produites
    lignes, dossier = lire(resultats / "evaluation.csv"), resultats / "figures"
    presents = [s for s in COULEURS if any(l["systeme"] == s for l in lignes)]
    de = lambda s, x: [l for l in x if l["systeme"] == s]                         # noqa: E731

    doc = communes(lignes, presents, COMMUNES)
    n = len({l["question_id"] for l in doc})
    if n:
        champs = {"exactitude": "Exactitude", "completude": "Complétude", "fidelite": "Fidélité", "citations_correctes": "Citations\nqui soutiennent"}
        qualite = {s: [moyenne(de(s, doc), k, "{:.2f}") for k in champs] for s in presents}
        if any(v for valeurs in qualite.values() for v in valeurs):               # seulement après l'annotation validée
            produites.append(barres_groupees(dossier, "qualite_documentaire", "Qualité des réponses, questions documentaires",
                                             f"{n} questions communes, moyenne (0 à 1), notes proposées par une IA puis validées", list(champs.values()), qualite, "Note", 1.15))
        couts = {s: [moyenne(de(s, doc), "tokens", "{:,.0f}")] for s in presents}
        produites.append(barres_groupees(dossier, "tokens_documentaire", "Tokens par question", f"{n} questions communes, moyenne", ["Entrée + sortie"],
                                         couts, "Tokens"))
        temps = {s: [moyenne(de(s, doc), k, "{:.1f}") for k in ("latence_s", "temps_percu_s")] for s in presents}
        produites.append(barres_groupees(dossier, "temps_documentaire", "Temps par question", f"{n} questions communes, moyenne en secondes",
                                         ["Calcul et réseau", "Perçu, attentes\nde quota comprises"], temps, "Secondes"))
    if {"S0", "S2"} <= set(presents):
        tout = communes(lignes, ("S0", "S2"))
        classes = [k for k in CLASSES if any(l["classe"] == k for l in tout)]
        repondu = {s: [part([l | {"r": str(l["statut"] == "repondu")} for l in de(s, tout) if l["classe"] == k], "r") for k in classes] for s in ("S0", "S2")}
        produites.append(barres_groupees(dossier, "reponses_par_classe", "Questions ayant reçu une réponse, par classe",
                                         f"{len({l['question_id'] for l in tout})} questions ; une réponse partielle n'est pas comptée, et S0 n'a ni SQL ni Web",
                                         [CLASSES[k].replace(" + ", " +\n").replace(", ", ",\n") for k in classes], repondu, "Part des questions", 1.15))
    couverture = [l for l in lignes if l["systeme"] == "S2"]
    if couverture:
        classes = [k for k in CLASSES if any(l["classe"] == k and nombre(l["couverture_sources"]) is not None for l in couverture)]
        valeurs = {"S2": [moyenne([l for l in couverture if l["classe"] == k], "couverture_sources", "{:.2f}") for k in classes]}
        produites.append(barres_groupees(dossier, "couverture_s2", "Sources nécessaires citées par S2", f"{len(couverture)} questions, moyenne par classe",
                                         [CLASSES[k].replace(" + ", " +\n").replace(", ", ",\n") for k in classes], valeurs, "Part des sources", 1.15))
    return produites


if __name__ == "__main__":
    faites = tracer(sys.argv[1])
    print("Figures :", ", ".join(faites) if faites else "aucune, résultats absents")
