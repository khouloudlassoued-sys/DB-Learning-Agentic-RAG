"""Noyau SQL : execute_sql_readonly(), la seule porte d'accès à la base. Ni LangChain, ni MCP ici.

L'outil direct (outils/sql.py), le futur serveur MCP et le futur agent SQL appellent cette fonction sans rien y ajouter.
Le LLM écrit la requête entière : la défense n'est donc pas l'échappement des valeurs, mais la limitation des droits.
"""
import math
import re
import sqlite3
import time
from contextlib import closing
from pathlib import Path

from .commun import element, erreur, identifiant, succes, vide

BASE = Path(__file__).resolve().parents[3] / "sql" / "suivi_apprentissage.sqlite"

TABLES = frozenset({"notions", "exercices", "tentatives"})
FONCTIONS = frozenset({
    "count", "sum", "total", "avg", "min", "max", "group_concat",          # agrégats
    "row_number", "rank", "dense_rank",                                    # classements (fonctions de fenêtre)
    "round", "abs", "coalesce", "ifnull", "nullif", "iif",                 # nombres et valeurs manquantes
    "lower", "upper", "length", "substr", "trim", "like",                  # textes (LIKE est une fonction pour SQLite)
    "date", "strftime",                                                    # dates
})
LIGNES_MAX = 20
REQUETE_MAX = 2_000       # caractères de SQL
TEXTE_MAX = 4_000         # caractères du tableau transmis au LLM
VALEUR_MAX = 10_000       # octets par valeur ou par ligne, imposé par SQLite
COLONNES_MAX = 30         # les trois tables réunies en comptent 15
DELAI_S = 1.0

# Vus par le LLM. Définis ici pour être identiques en accès direct et via MCP.
NOM = "query_sql"
DESCRIPTION = """Interroge la base SQLite de suivi d'apprentissage : exercices, scores et progression des étudiants.
À utiliser pour des données chiffrées ou des listes : combien, quelle moyenne, quel étudiant, quels exercices.
Ne contient aucune définition ni explication de cours : pour cela, utiliser search_documents.

Tables :
notions(id_notion, nom, chapitre, niveau) ; niveau : 'debutant', 'intermediaire', 'avance'
exercices(id_exercice, id_notion, titre, type, difficulte) ; type : 'qcm', 'requete_sql', 'modelisation' ; difficulte : 1 à 3
tentatives(id_tentative, id_exercice, code_etudiant, date_tentative, score, duree_min) ; code_etudiant : 'E01' à 'E08' ; \
date_tentative : 'AAAA-MM-JJ' ; score : 0 à 20
Clés étrangères : exercices.id_notion -> notions.id_notion ; tentatives.id_exercice -> exercices.id_exercice
Valeurs de notions.nom : 'Clé primaire', 'Clé étrangère', 'Première forme normale', 'Clause WHERE', 'Valeur NULL', \
'Jointure', 'Entité faible', 'Attribut multivalué', 'Association plusieurs-à-plusieurs', 'Index', 'Transaction', 'Trigger'
Règles : une seule requête SELECT ; 20 lignes au plus ; préférer un agrégat et ORDER BY à une longue liste."""
DESCRIPTION_QUERY = "Une seule requête SELECT en dialecte SQLite."

COMMENTAIRES_DEBUT = re.compile(r"(?:\s|--[^\n]*(?:\n|$)|/\*.*?\*/)*", re.DOTALL)


def _controle_texte(query):
    """Premier filtre : il donne un message clair. La sécurité, elle, repose sur les droits de la connexion."""
    if not query:
        return "Requête refusée : elle est vide."
    if len(query) > REQUETE_MAX:
        return f"Requête refusée : {len(query)} caractères, maximum {REQUETE_MAX}."
    debut = query[COMMENTAIRES_DEBUT.match(query).end():]
    if not re.match(r"(?:select|with)\b", debut, re.IGNORECASE):
        return "Requête refusée : seule une consultation commençant par SELECT ou WITH est autorisée."
    return ""


def _ouvrir(base):
    """Connexion en lecture seule, avec des tailles limitées. Renvoie aussi le nom des objets réels de la base."""
    connexion = sqlite3.connect(f"{Path(base).resolve().as_uri()}?mode=ro", uri=True, timeout=DELAI_S)
    try:
        connexion.execute("PRAGMA query_only = ON")
        objets = {nom.lower() for (nom,) in connexion.execute("SELECT name FROM sqlite_master")}
        connexion.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, VALEUR_MAX)
        connexion.setlimit(sqlite3.SQLITE_LIMIT_COLUMN, COLONNES_MAX)
        connexion.setlimit(sqlite3.SQLITE_LIMIT_ATTACHED, 0)
    except sqlite3.Error:
        connexion.close()
        raise
    return connexion, objets


def _installer_droits(connexion, query, objets):
    """SQLite demande l'accord de cette fonction pour chaque action prévue par la requête, AVANT de l'exécuter."""
    refus = []

    def est_cte(nom):
        # COUNT(*) sur une CTE (WITH nom AS ...) est signalé comme la lecture d'une table de ce nom, colonne vide.
        # On l'accepte seulement si la requête définit ce nom et s'il ne désigne aucun objet réel ou interne.
        return (nom not in objets and not nom.startswith(("sqlite_", "pragma_"))
                and re.search(rf"(?<!\w){re.escape(nom)}(?!\w)[\"`\]]?\s*(?:\([^()]*\)\s*)?as\s*(?:(?:not\s+)?materialized\s*)?\(",
                              query, re.IGNORECASE))

    def droits(action, arg1, arg2, _base, _origine):
        if action == sqlite3.SQLITE_SELECT:
            return sqlite3.SQLITE_OK
        if action == sqlite3.SQLITE_READ:
            table = (arg1 or "").lower()
            if table in TABLES or (not arg2 and table and est_cte(table)):
                return sqlite3.SQLITE_OK
            refus.append(f"table « {arg1} » non autorisée (tables : {', '.join(sorted(TABLES))})")
        elif action == sqlite3.SQLITE_FUNCTION:
            if (arg2 or "").lower() in FONCTIONS:
                return sqlite3.SQLITE_OK
            refus.append(f"fonction « {arg2} » non autorisée")
        elif action == sqlite3.SQLITE_RECURSIVE:
            refus.append("requête récursive non autorisée")
        else:
            refus.append("opération autre qu'une lecture")
        return sqlite3.SQLITE_DENY

    connexion.set_authorizer(droits)
    return refus


def _valeur(v):
    """Valeur transportable en JSON, donc identique en accès direct et via MCP."""
    if isinstance(v, bytes):
        return f"<{len(v)} octets>"
    if isinstance(v, float) and not math.isfinite(v):
        return str(v)
    return v


def _cellule(v):
    if v is None:
        return "NULL"
    if isinstance(v, float):
        return f"{v:.10g}"
    return re.sub(r"\s+", " ", str(v)).replace("|", "/")


def _tableau(colonnes, lignes):
    """Texte du tableau, coupé à une ligne entière si TEXTE_MAX est dépassé. Renvoie aussi le nombre de lignes gardées."""
    texte = " | ".join(_cellule(c) for c in colonnes)[:TEXTE_MAX]
    for n, ligne in enumerate(lignes):
        suivante = "\n" + " | ".join(_cellule(v) for v in ligne)
        if len(texte) + len(suivante) > TEXTE_MAX:
            return texte, n
        texte += suivante
    return texte, len(lignes)


def execute_sql_readonly(query, base=BASE):
    """Exécute une requête de consultation et renvoie le format commun des preuves. Ne lève pas d'exception.

    base : fichier SQLite, à ne changer que dans les tests. Le LLM ne contrôle que query.
    """
    # Un caractère Unicode invalide produit par le LLM est remplacé, sinon la trace JSON ne pourrait pas être écrite
    requete = query.strip().encode("utf-8", "replace").decode("utf-8") if isinstance(query, str) else ""
    probleme = _controle_texte(requete)
    if probleme:
        return erreur("sql", requete, probleme)
    if not Path(base).is_file():
        return erreur("sql", requete, "Base SQL indisponible : le fichier est absent.")
    refus, expire = [], []
    try:
        connexion, objets = _ouvrir(base)
        with closing(connexion):
            fin = time.monotonic() + DELAI_S

            def trop_long():
                if time.monotonic() > fin:
                    expire.append(True)
                return bool(expire)          # vrai : SQLite interrompt la requête

            connexion.set_progress_handler(trop_long, 1_000)
            refus = _installer_droits(connexion, requete, objets)
            curseur = connexion.execute(requete)          # une seule instruction acceptée
            colonnes = [c[0] for c in curseur.description or ()]
            lignes = [[_valeur(v) for v in ligne] for ligne in curseur.fetchmany(LIGNES_MAX + 1)]
    except (sqlite3.Error, sqlite3.Warning, ValueError, OverflowError) as e:
        if refus:
            return erreur("sql", requete, f"Requête refusée : {refus[0]}.")
        if expire:
            return erreur("sql", requete, f"Délai dépassé : requête interrompue après {DELAI_S:g} s.")
        if "one statement" in str(e):
            return erreur("sql", requete, "Requête refusée : une seule instruction est autorisée par appel.")
        return erreur("sql", requete, f"Erreur SQL : {e}")

    if all(v is None for ligne in lignes for v in ligne):      # aucune ligne, ou agrégat calculé sur aucune ligne
        return vide("sql", requete, "Aucune donnée ne correspond à cette requête.")
    texte, gardees = _tableau(colonnes, lignes[:LIGNES_MAX])
    if not gardees:
        return erreur("sql", requete, f"Résultat trop volumineux : plus de {TEXTE_MAX} caractères par ligne.")
    tronque = gardees < len(lignes)
    if tronque:
        texte += f"\n(résultat tronqué : {gardees} premières lignes seulement, préciser le filtre ou utiliser un agrégat)"
    return succes("sql", requete, [element(identifiant("S", requete), texte, colonnes=colonnes, lignes=lignes[:gardees],
                                           nb_lignes=gardees, tronque=tronque)])
