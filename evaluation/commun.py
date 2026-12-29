"""Constantes et fonctions partagées par les scripts d'évaluation (bibliothèque standard seulement, aucun appel LLM)."""
import hashlib
import importlib.util
import json
import re
import sqlite3
import unicodedata
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
JEUX = {"dev": RACINE / "evaluation/jeux/dev_v1.json", "test": RACINE / "evaluation/jeux/test_v1.json"}
MANIFESTE = RACINE / "evaluation/jeux/manifeste.json"
CHUNKS = RACINE / "data/rag/chunks.jsonl"
HISTORIQUE = [RACINE / "data/rag/v2/questions_pilotes_v2.json", RACINE / "data/rag/v2/questions_nb07_v1.json"]
BASE = RACINE / "sql/suivi_apprentissage.sqlite"

SOURCES = ("documents", "sql", "web")
OUTIL_SOURCE = {"search_documents": "documents", "query_sql": "sql", "search_web": "web"}
PREFIXE_SOURCE = {"D": "documents", "S": "sql", "W": "web"}
SYSTEMES = ("S0", "S1", "S2", "S3", "S4")
STATUTS = ("repondu", "partiel", "insuffisant", "hors_perimetre", "conversation", "erreur")
ABSTENTIONS = ("insuffisant", "hors_perimetre")
DOMAINES_WEB = ("postgresql.org", "sqlite.org", "dev.mysql.com", "mariadb.com", "mongodb.com", "learn.microsoft.com",
                "docs.oracle.com", "docs.python.org")     # même liste que search_web (P3)
# Répartition validée dans la stratégie V2, §8.4
REPARTITION = {
    "test": {"documents": 4, "documents_absent": 2, "sql": 3, "web": 2, "documents_sql": 2, "documents_web": 1,
             "sql_web": 1, "documents_sql_web": 1},
    "dev": {"documents": 1, "documents_absent": 1, "sql": 1, "web": 1, "documents_sql": 1, "documents_web": 1,
            "sql_web": 1, "documents_sql_web": 1},
}
MOTIF_CITATION = re.compile(r"\[([DSW])-?([0-9a-zA-Z]+)\]")


def mode(systeme):
    """S0 et S1 n'ont que les documents ; S2, S3 et S4 ont les trois sources."""
    return "documents_seuls" if systeme in ("S0", "S1") else "complet"


def sha256(chemin):
    return hashlib.sha256(Path(chemin).read_bytes()).hexdigest()


def empreinte_base(base):
    """SHA-256 du CONTENU des tables, calculé par sql/creer_base.py : il ne dépend pas de la version de SQLite."""
    spec = importlib.util.spec_from_file_location("creer_base", RACINE / "sql/creer_base.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    cx = sqlite3.connect(f"{Path(base).resolve().as_uri()}?mode=ro", uri=True)
    try:
        return module.empreinte(module.lire(cx))
    finally:
        cx.close()


def lire_json(chemin):
    return json.loads(Path(chemin).read_text(encoding="utf-8"))


def lire_jsonl(chemin):
    if not Path(chemin).exists():
        return []
    return [json.loads(l) for l in Path(chemin).read_text(encoding="utf-8").splitlines() if l.strip()]


def lire_resultats(dossier, systeme):
    """Réponses d'un système. Après une reprise, seule la dernière ligne de chaque question compte."""
    return list({r["question_id"]: r for r in lire_jsonl(Path(dossier) / f"{systeme}.jsonl")}.values())


def ecrire_json(chemin, contenu):
    Path(chemin).parent.mkdir(parents=True, exist_ok=True)
    Path(chemin).write_text(json.dumps(contenu, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def normaliser(texte):
    """Minuscules, apostrophes et espaces uniformes : deux textes identiques à l'œil deviennent égaux."""
    t = unicodedata.normalize("NFKC", str(texte)).lower().replace("’", "'").replace("‘", "'")
    return re.sub(r"\s+", " ", t).strip()


def citations(texte):
    """Identifiants cités dans une réponse, sans doublon et dans l'ordre : ["D19", "S-646e6c38"]."""
    trouves = [m.group(0)[1:-1] for m in MOTIF_CITATION.finditer(texte or "")]
    return list(dict.fromkeys(trouves))


def executer_lecture(base, requete):
    """Exécute une requête de contrôle, base ouverte en lecture seule. Retour : (colonnes, lignes).

    Sert à recalculer les références. L'agent, lui, passe par execute_sql_readonly() et ses protections (P2).
    """
    cx = sqlite3.connect(f"{Path(base).resolve().as_uri()}?mode=ro", uri=True)
    try:
        cx.execute("PRAGMA query_only = ON")
        curseur = cx.execute(requete)
        return [c[0] for c in curseur.description], [list(l) for l in curseur.fetchall()]
    finally:
        cx.close()


# ------------------------------------------------------------------ comparaison de résultats SQL
TOLERANCE = 0.051                 # accepte une moyenne arrondie à une décimale


def valeurs_egales(a, b):
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) <= (0 if isinstance(a, int) and isinstance(b, int) else TOLERANCE)
    return normaliser(a) == normaliser(b)


def ligne_incluse(reference, obtenue):
    """Chaque valeur de la référence a sa propre valeur égale dans la ligne obtenue (colonnes en plus tolérées)."""
    reste = list(obtenue)
    for valeur in reference:
        i = next((i for i, v in enumerate(reste) if valeurs_egales(valeur, v)), None)
        if i is None:
            return False
        reste.pop(i)
    return True


def comparer_lignes(reference, obtenues):
    """"identique" (mêmes lignes, ordre libre), "contient" (la référence plus d'autres lignes) ou "different"."""
    reste = list(obtenues)
    for ligne in reference:
        i = next((i for i, l in enumerate(reste) if ligne_incluse(ligne, l)), None)
        if i is None:
            return "different"
        reste.pop(i)
    return "identique" if not reste else "contient"


def nombre_present(valeur, texte):
    """Le nombre figure-t-il dans la réponse, avec virgule ou point, éventuellement arrondi ?"""
    for trouve in re.findall(r"(?<![\w.,-])\d+(?:[.,]\d+)?(?![\w]|[.,]\d)", MOTIF_CITATION.sub(" ", texte)):
        decimales = len(re.split(r"[.,]", trouve)[1]) if re.search(r"[.,]", trouve) else 0
        lu = float(trouve.replace(",", "."))
        if isinstance(valeur, int):
            if lu == valeur:
                return True
        elif decimales and abs(lu - valeur) <= 0.5 * 10 ** -decimales + 1e-9 or lu == valeur:
            return True
    return False
