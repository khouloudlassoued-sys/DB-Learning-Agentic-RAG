"""Prépare le dossier à publier sur GitHub, à partir des archives du projet. Ne publie rien et ne modifie aucune source.

    python scripts/preparer_depot.py assembler --sortie DEPOT ARCHIVE.zip [ARCHIVE2.zip ...]
    python scripts/preparer_depot.py controler DEPOT
    python scripts/preparer_depot.py resumer --sortie DEPOT/docs/resultats/P5_essais.csv P5_essais_reels.jsonl

assembler : extrait les archives dans l'ordre (la suivante remplace la précédente), puis retire ce qui ne se publie pas.
controler : cherche les secrets, identifiants de compte, données privées et questions TEST. Code de sortie 1 s'il en trouve.
resumer   : tableau des essais SANS le texte des preuves (droits des pages Web, identifiants de compte).
"""
import argparse
import csv
import json
import re
import sys
import zipfile
from pathlib import Path, PurePosixPath

RACINE_ZIP = "DB-Learning-Agentic-RAG"
TEST = "test_v1.json"
PRIVES_RACINE = {"data", "results", "archives"}
PRIVES_PARTOUT = {"test_protege", "TEST_RESERVE", ".git", ".venv", "__pycache__", ".pytest_cache"}
FICHIERS_EXCLUS = {".env", "secrets.toml", "quota_groq.jsonl"}
# Contient des pages Web reçues par Tavily, non redistribuables ; le script et son test ne fonctionnent pas sans ce fichier
PREUVES_WEB = {"essais_critic_preuves.json", "essais_critic.py", "test_essais_critic.py"}
EXTENSIONS_EXCLUES = {".pdf", ".zip", ".npy", ".log", ".pyc", ".key", ".pem"}
TAILLE_MAX = 20 * 1024 * 1024

# Une valeur trouvée n'est jamais affichée en entier : le rapport de contrôle peut être partagé
MOTIFS = {
    "clé Groq": r"gsk_[A-Za-z0-9]{20,}",
    "clé Tavily": r"tvly-[A-Za-z0-9-]{20,}",
    "jeton Hugging Face": r"\bhf_[A-Za-z0-9]{30,}",
    "jeton GitHub": r"\b(?:ghp|gho|ghs)_[A-Za-z0-9]{30,}|github_pat_\w{30,}",
    "identifiant d'organisation Groq": r"\borg_[A-Za-z0-9]{12,}",
    "adresse de tunnel": r"https://[a-z0-9-]+\.trycloudflare\.com",
    "dossier personnel Windows": r"[A-Za-z]:\\{1,2}Users\\{1,2}(?!<)\w+",
    "adresse électronique personnelle": r"[\w.+-]+@(?:gmail|hotmail|outlook|yahoo|polytechnicien)\.[a-z]+",
}


def exclu(chemin, inclure_test=False):
    """Raison de ne pas publier ce fichier, ou None."""
    p = PurePosixPath(chemin)
    # data/, results/ et archives/ sont privés à la racine seulement : docs/resultats/ se publie
    if p.parts[0] in PRIVES_RACINE or set(p.parts[:-1]) & PRIVES_PARTOUT:
        return "dossier privé ou généré"
    if p.name in FICHIERS_EXCLUS or (p.name.startswith(".env.") and p.name != ".env.example"):
        return "secret ou compteur"
    if p.name in PREUVES_WEB:
        return "preuves Web brutes ou fichier qui en dépend"
    if p.suffix.lower() in EXTENSIONS_EXCLUES:
        return f"type {p.suffix}"
    if p.name.startswith("test_v1") and p.suffix == ".json" and not inclure_test:
        return "questions TEST, réservées jusqu'à la fin des mesures"
    return None


def assembler(archives, sortie, inclure_test=False):
    """Retour : {chemin exclu: raison}. La sortie doit être absente ou vide : rien n'est écrasé."""
    sortie = Path(sortie)
    if sortie.exists() and any(sortie.iterdir()):
        raise SystemExit(f"{sortie} n'est pas vide : choisir un autre dossier.")
    exclus = {}
    for archive in archives:
        with zipfile.ZipFile(archive) as z:
            for info in z.infolist():
                chemin = PurePosixPath(info.filename.replace("\\", "/"))
                if info.is_dir():
                    continue
                if chemin.is_absolute() or ".." in chemin.parts:
                    raise SystemExit(f"Chemin dangereux dans {archive} : {info.filename}")
                if chemin.parts[0] == RACINE_ZIP:
                    chemin = PurePosixPath(*chemin.parts[1:])
                raison = exclu(chemin, inclure_test)
                if raison:
                    exclus[str(chemin)] = raison
                    continue
                cible = sortie / chemin
                cible.parent.mkdir(parents=True, exist_ok=True)
                cible.write_bytes(z.read(info))         # octets identiques : les empreintes de src/rag/ sont contrôlées
    return exclus


def controler(depot, inclure_test=False):
    """Liste de problèmes « fichier : raison », vide si le dossier peut être publié."""
    depot, problemes = Path(depot), []
    for f in sorted(depot.rglob("*")):
        relatif = f.relative_to(depot).as_posix()
        if not f.is_file() or relatif.startswith(".git/"):
            continue
        raison = exclu(relatif, inclure_test)
        if raison:
            problemes.append(f"{relatif} : {raison}")
            continue
        if f.stat().st_size > TAILLE_MAX:
            problemes.append(f"{relatif} : plus de 20 Mo")
        texte = f.read_bytes().decode("utf-8", errors="ignore")
        for nom, motif in MOTIFS.items():
            trouves = set(re.findall(motif, texte))
            if trouves:
                problemes.append(f"{relatif} : {nom} ({len(trouves)}), commence par « {sorted(trouves)[0][:6]}… »")
    return problemes


COLONNES = ("essai", "reussi", "statut", "sources_consultees", "nb_appels_llm", "nb_appels_outils", "nb_corrections",
            "tokens_entree", "tokens_sortie", "nb_tokens", "duree_s", "attente_quota_s", "empreinte_agent", "modele", "date_utc")


def resumer(jsonl, sortie):
    """Un essai par ligne, essais remplacés compris. Aucun texte : ni question, ni réponse, ni preuve, ni message d'erreur."""
    lignes = [json.loads(l) for l in Path(jsonl).read_text(encoding="utf-8").splitlines() if l.strip()]
    sortie = Path(sortie)
    sortie.parent.mkdir(parents=True, exist_ok=True)
    with sortie.open("w", encoding="utf-8", newline="") as f:
        table = csv.writer(f, lineterminator="\n")
        table.writerow(COLONNES)
        for l in lignes:
            table.writerow(["+".join(v) if isinstance(v := l.get(c, ""), list) else v for c in COLONNES])
    return len(lignes)


def main(arguments=None):
    p = argparse.ArgumentParser(description="Prépare et contrôle le dépôt public")
    sous = p.add_subparsers(dest="action", required=True)
    a = sous.add_parser("assembler")
    a.add_argument("archives", nargs="+")
    a.add_argument("--sortie", required=True)
    a.add_argument("--inclure-test", action="store_true", help="seulement après la mesure finale de P7 et P8b")
    c = sous.add_parser("controler")
    c.add_argument("depot")
    c.add_argument("--inclure-test", action="store_true")
    r = sous.add_parser("resumer")
    r.add_argument("jsonl")
    r.add_argument("--sortie", required=True)
    o = p.parse_args(arguments)
    if o.action == "resumer":
        print(f"{resumer(o.jsonl, o.sortie)} essais résumés dans {o.sortie}")
        return 0
    if o.action == "assembler":
        for chemin, raison in sorted(assembler(o.archives, o.sortie, o.inclure_test).items()):
            print(f"exclu : {chemin} ({raison})")
    problemes = controler(o.sortie if o.action == "assembler" else o.depot, o.inclure_test)
    print("\n".join(problemes) or "Aucun secret ni fichier privé trouvé. Relire quand même la liste des fichiers avant de publier.")
    return 1 if problemes else 0


if __name__ == "__main__":
    sys.exit(main())
