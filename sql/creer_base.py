"""Crée et alimente la base SQLite de suivi d'apprentissage, avec des données fictives reproductibles.

    python sql/creer_base.py              crée la base, ou la contrôle si elle existe déjà
    python sql/creer_base.py --recreer    la reconstruit

La graine est fixe : les mêmes lignes sont produites sur toutes les machines. Le contrôle porte sur l'empreinte du
CONTENU, car SQLite inscrit son numéro de version dans le fichier : deux fichiers aux lignes identiques peuvent différer.
"""
import argparse
import hashlib
import json
import random
import sqlite3
import sys
from collections import defaultdict
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path

DOSSIER = Path(__file__).resolve().parent
SCHEMA = DOSSIER / "schema.sql"
BASE = DOSSIER / "suivi_apprentissage.sqlite"
GRAINE = 20260022   # retenue car elle donne des réponses uniques (voir egalites) et trois notions sous 10 de moyenne
EMPREINTE_CONTENU = "038e50ebe738da6674a0e54d33a47446b3572fdfd47c53686230b792aee0818f"

TABLES = {
    "notions": ("id_notion", "nom", "chapitre", "niveau"),
    "exercices": ("id_exercice", "id_notion", "titre", "type", "difficulte"),
    "tentatives": ("id_tentative", "id_exercice", "code_etudiant", "date_tentative", "score", "duree_min"),
}

# (nom, chapitre, niveau, maîtrise moyenne visée sur 20)
NOTIONS = [
    ("Clé primaire", "Modèle relationnel", "debutant", 15.5),
    ("Clé étrangère", "Modèle relationnel", "intermediaire", 12.5),
    ("Première forme normale", "Modèle relationnel", "intermediaire", 12.0),
    ("Clause WHERE", "Langage SQL", "debutant", 16.5),
    ("Valeur NULL", "Langage SQL", "intermediaire", 8.0),
    ("Jointure", "Langage SQL", "intermediaire", 11.5),
    ("Entité faible", "Modèle entité-association", "avance", 10.0),
    ("Attribut multivalué", "Modèle entité-association", "intermediaire", 13.0),
    ("Association plusieurs-à-plusieurs", "Modèle entité-association", "intermediaire", 13.5),
    ("Index", "Performance et transactions", "avance", 11.0),
    ("Transaction", "Performance et transactions", "avance", 9.5),
    ("Trigger", "Performance et transactions", "avance", 10.5),
]

# (notion, titre, type, difficulté)
EXERCICES = [
    ("Clé primaire", "Reconnaître une clé primaire", "qcm", 1),
    ("Clé primaire", "Choisir une clé pour la table Livre", "modelisation", 2),
    ("Clé étrangère", "Reconnaître une clé étrangère", "qcm", 1),
    ("Clé étrangère", "Relier les tables Client et Commande", "modelisation", 2),
    ("Clé étrangère", "Prévoir l'effet d'une suppression", "qcm", 3),
    ("Première forme normale", "Repérer une valeur non atomique", "qcm", 1),
    ("Première forme normale", "Mettre une table en première forme normale", "modelisation", 2),
    ("Clause WHERE", "Filtrer les livres par année", "requete_sql", 1),
    ("Clause WHERE", "Combiner AND et OR", "requete_sql", 2),
    ("Clause WHERE", "Rechercher un motif avec LIKE", "requete_sql", 2),
    ("Valeur NULL", "Tester l'absence de valeur", "requete_sql", 1),
    ("Valeur NULL", "Prévoir le résultat d'une comparaison avec NULL", "qcm", 2),
    ("Valeur NULL", "Compter les lignes malgré les NULL", "requete_sql", 3),
    ("Jointure", "Joindre deux tables", "requete_sql", 1),
    ("Jointure", "Joindre trois tables", "requete_sql", 2),
    ("Jointure", "Trouver les clients sans commande", "requete_sql", 3),
    ("Jointure", "Comparer jointure interne et externe", "qcm", 2),
    ("Entité faible", "Identifier une entité faible", "qcm", 2),
    ("Entité faible", "Modéliser les chambres d'un hôtel", "modelisation", 3),
    ("Attribut multivalué", "Reconnaître un attribut multivalué", "qcm", 1),
    ("Attribut multivalué", "Représenter plusieurs numéros de téléphone", "modelisation", 2),
    ("Association plusieurs-à-plusieurs", "Créer une table d'association", "modelisation", 2),
    ("Association plusieurs-à-plusieurs", "Modéliser les inscriptions aux cours", "modelisation", 3),
    ("Index", "Choisir la colonne à indexer", "qcm", 2),
    ("Index", "Créer un index composé", "requete_sql", 3),
    ("Index", "Lire un plan d'exécution", "qcm", 3),
    ("Transaction", "Reconnaître les propriétés ACID", "qcm", 2),
    ("Transaction", "Annuler un virement avec ROLLBACK", "requete_sql", 3),
    ("Trigger", "Prévoir le déclenchement d'un trigger", "qcm", 2),
    ("Trigger", "Écrire un trigger d'historique", "requete_sql", 3),
]
SANS_TENTATIVE = {"Combiner AND et OR", "Lire un plan d'exécution", "Écrire un trigger d'historique"}

# code : (nombre de tentatives, écart au niveau moyen). Total : 150 tentatives.
ETUDIANTS = {"E01": (24, 2.0), "E02": (21, -1.5), "E03": (20, 0.5), "E04": (19, -3.0),
             "E05": (18, 3.0), "E06": (17, 0.0), "E07": (16, -0.5), "E08": (15, 1.0)}
DEBUT, NB_JOURS = date(2026, 9, 14), 96   # du 14 septembre au 18 décembre 2026
DUREE_TYPE = {"qcm": 6, "requete_sql": 14, "modelisation": 18}


def generer_donnees(graine=GRAINE):
    """Renvoie {table: [lignes]}. N'utilise que random(), dont la suite est garantie stable entre versions de Python."""
    alea = random.Random(graine)

    def entre(bas, haut):
        return bas + (haut - bas) * alea.random()

    id_notion = {n[0]: i for i, n in enumerate(NOTIONS, 1)}
    maitrise = {n[0]: n[3] for n in NOTIONS}
    disponibles = [i for i, e in enumerate(EXERCICES) if e[1] not in SANS_TENTATIVE]
    brutes = []
    for code, (nombre, ecart) in ETUDIANTS.items():
        essais = defaultdict(int)
        for jour in sorted(int(entre(0, NB_JOURS)) for _ in range(nombre)):
            faits = [i for i in disponibles if essais[i]]
            nouveaux = [i for i in disponibles if not essais[i]]
            choix = faits if faits and alea.random() < 0.2 else nouveaux     # parfois, l'exercice est refait
            i = choix[int(alea.random() * len(choix))]
            notion, _, type_, difficulte = EXERCICES[i]
            # Score : notion, étudiant, difficulté, progrès si l'exercice est refait, puis variation du jour
            score = maitrise[notion] + ecart - 1.5 * (difficulte - 2) + 2.5 * essais[i] + entre(-3.5, 3.5)
            score = min(20.0, max(0.0, round(score * 2) / 2))
            duree = max(2, round(DUREE_TYPE[type_] * (0.5 + 0.35 * difficulte) * entre(0.7, 1.4)))
            essais[i] += 1
            brutes.append(((DEBUT + timedelta(days=jour)).isoformat(), code, i + 1, score, duree))
    brutes.sort(key=lambda t: t[:2])         # tri stable : l'ordre des essais d'un même jour est conservé
    return {
        "notions": [(i, *n[:3]) for i, n in enumerate(NOTIONS, 1)],
        "exercices": [(i, id_notion[e[0]], *e[1:]) for i, e in enumerate(EXERCICES, 1)],
        "tentatives": [(i, ex, code, jour, score, duree) for i, (jour, code, ex, score, duree) in enumerate(brutes, 1)],
    }


def egalites(donnees):
    """Ex æquo qui rendraient une question ambiguë (liste vide attendue). Calcul en Python, sans SQL."""
    notion_de = {e[0]: e[1] for e in donnees["exercices"]}
    difficulte_de = {e[0]: e[4] for e in donnees["exercices"]}
    groupes = defaultdict(lambda: defaultdict(list))
    for _, ex, code, _, score, duree in donnees["tentatives"]:
        groupes["score par notion"][notion_de[ex]].append(score)
        groupes["score par étudiant"][code].append(score)
        groupes[f"score par notion de {code}"][notion_de[ex]].append(score)
        groupes[f"durée des exercices de difficulté {difficulte_de[ex]}"][ex].append(duree)
        groupes["tentatives par exercice"][ex].append(1)
    trouvees = []
    for nom, valeurs in groupes.items():
        mesure = len if nom.startswith("tentatives") else (lambda v: sum(v) / len(v))
        moyennes = sorted(mesure(v) for v in valeurs.values())
        if moyennes[-1] - moyennes[-2] < 0.01:
            trouvees.append(f"{nom} : maximum non unique")
        if nom.startswith("score") and moyennes[1] - moyennes[0] < 0.01:
            trouvees.append(f"{nom} : minimum non unique")
    return trouvees


def empreinte(donnees):
    """SHA-256 du contenu, indépendant de la version de SQLite et du système."""
    texte = json.dumps({t: [list(l) for l in donnees[t]] for t in TABLES}, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(texte.encode("utf-8")).hexdigest()


def creer_tables(connexion):
    connexion.execute("PRAGMA foreign_keys = ON")   # désactivé par défaut dans SQLite, à refaire à chaque connexion
    connexion.executescript(SCHEMA.read_text(encoding="utf-8"))


def inserer(connexion, donnees):
    """Insère les parents avant les enfants, dans une seule transaction : tout ou rien."""
    with connexion:
        for table, colonnes in TABLES.items():
            marques = ", ".join("?" * len(colonnes))
            connexion.executemany(f"INSERT INTO {table} ({', '.join(colonnes)}) VALUES ({marques})", donnees[table])


def lire(connexion):
    return {t: connexion.execute(f"SELECT {', '.join(c)} FROM {t} ORDER BY 1").fetchall() for t, c in TABLES.items()}


def controler(connexion):
    """Liste des anomalies d'une base existante (vide si elle est conforme)."""
    anomalies = []
    if connexion.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
        anomalies.append("fichier endommagé")
    if connexion.execute("PRAGMA foreign_key_check").fetchall():
        anomalies.append("clé étrangère sans parent")
    if empreinte(lire(connexion)) != EMPREINTE_CONTENU:
        anomalies.append("contenu différent de la référence")
    return anomalies


def creer(chemin=BASE):
    """Construit la base dans un fichier provisoire, la contrôle, puis remplace l'ancienne."""
    chemin = Path(chemin)
    donnees = generer_donnees()
    if egalites(donnees):
        raise ValueError(f"Données ambiguës : {egalites(donnees)}")
    provisoire = chemin.with_name(chemin.name + ".tmp")
    provisoire.unlink(missing_ok=True)
    with closing(sqlite3.connect(provisoire)) as connexion:
        creer_tables(connexion)
        inserer(connexion, donnees)
        anomalies = controler(connexion)
    if anomalies:
        provisoire.unlink()
        raise ValueError(f"Base non conforme : {anomalies}")
    provisoire.replace(chemin)
    return chemin


def main():
    analyseur = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    analyseur.add_argument("--recreer", action="store_true")
    if analyseur.parse_args().recreer or not BASE.exists():
        creer()
        print("Base créée :", BASE.name)
    with closing(sqlite3.connect(f"{BASE.as_uri()}?mode=ro", uri=True)) as connexion:
        try:
            anomalies = controler(connexion)
            lignes = {t: len(l) for t, l in lire(connexion).items()}
        except sqlite3.DatabaseError as e:
            anomalies, lignes = [str(e)], {}
    print("Lignes :", ", ".join(f"{t} {n}" for t, n in lignes.items()))
    print("Empreinte du contenu :", EMPREINTE_CONTENU)
    print("Base conforme" if not anomalies else f"ANOMALIES : {anomalies}. Reconstruire avec --recreer")
    return 1 if anomalies else 0


if __name__ == "__main__":
    sys.exit(main())
