"""Transfert et contrôle du RAG existant (P1). Aucun appel LLM, aucune clé nécessaire.

    python scripts/rag_existant.py preparer --source <dossier projet-qcm-rag> --zip <sortie.zip>
    python scripts/rag_existant.py installer --zip <fichier.zip>     # contrôle, puis extraction dans data/ et results/
    python scripts/rag_existant.py verifier                          # empreintes et index, sans charger de modèle
    python scripts/rag_existant.py parite                            # T1–T5 avec bge-m3 : mêmes chunks, même ordre

La source (Google Drive) est seulement lue. Le ZIP suit une LISTE BLANCHE : ce qui n'y figure pas n'est jamais copié
(test_protege/, secrets, PDF, caches, archives...).
Codes de retour : 0 = tout est conforme, 1 = au moins une erreur bloquante.
"""
import argparse
import hashlib
import json
import re
import shutil
import sqlite3
import sys
import tempfile
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

RACINE = Path(__file__).resolve().parents[1]
DOSSIER_INDEX = "data/rag/index/chroma_c2"
NOM_MANIFESTE = "manifeste_rag.json"

# Code gelé, déjà copié du dépôt public dans src/rag/ (passation, §5)
EMPREINTES_CODE = {
    "src/rag/recherche.py": "bd56e85adaf472ac7855398dd277d8a65f8e011a3c2e3b4ec97279f22f8c2ae4",
    "src/rag/generation.py": "baa8c1bfeefb5ea26afdc1cea899df33cdddd59274468b6452eee04e81dea4b4",
    "src/rag/qa.py": "966868faa1ba2718257c7cdc7db31f7c0aea492612fbbd1bb28dbf32761da187",
    "src/rag/embeddings.py": "c534a00da5bdc1bbb5309744191d326086ee3523b0ddd8a3138feee6e42c7af5",
    "src/rag/index.py": "6573b33053f58479e4d4c9d084145a9da8089976f95d127091d358f9e374393e",
    "src/rag/prompts/prompt_rag_v1.txt": "242d8f677d1069164646cca0025468cefee32388a10fb70686f37d2feeda1e19",
}
# Données indispensables, version du 19/12/2026 (recalcul CPU, option B de la passation §11.1).
# corpus_rag.json et bge-m3_C2.json diffèrent du paquet du 17/12 : comparés champ par champ le 24/12, seuls changent la
# date (corpus) et la date, l'appareil et la variante de torch (embeddings). Le contenu utile est identique.
FICHE_EMBEDDINGS = "data/rag/v2/embeddings/bge-m3_C2.json"
EMPREINTES_DONNEES = {
    "data/rag/chunks.jsonl": "d3a1c24702f7c62b3f0962866e2286358b4482553c1a8d0963423d95706434c1",
    "data/rag/corpus_rag.json": "306154af47754d7708f89cf7248e7cd3e03883fd0edbc89f9e8d6a48ec38c69b",
    "data/rag/generation_config.json": "98af445652d9fdbfeb43fe8ccf310df242cda378d3840ecd31fc41de078eeab0",
    "data/rag/index/recherche_config.json": "84c26a9d3a5d7212329c0171fe77d74cdd64dc5d5baf454cc5030390bb261c02",
    "data/rag/index/index_c2.json": "3abd258ef5ba7b0d09789c90c8c5c452bbd98dac36b700b5ed3358ea55538533",
    "data/rag/v2/questions_nb07_v1.json": "2f27e2e3d61701c54d5b4bab01b2407d12f9bc8def7c8f4d0f2f293a29d03304",
    FICHE_EMBEDDINGS: "55c075d654f74e7af5c5602511d3e6dd2cebd9c84e729249cec67871142ba10c",
}
REVISION_BGE_M3 = "5617a9f61b028005a4858fdac845db406aefb181"
# Index GPU du 17/12 : à ne jamais mélanger avec la version CPU du 19/12
SHA_INDEX_GPU = "8baba6732a697a5743666d5e65298d8117ae6528c433b9effb4aaf96077a5c23"
SHA_CHROMA_GPU = "22cadee2bc621a47ad2dd6f12d84840d598dbc38fff9d8ec01a53a7c8373023e"
# Utiles à l'évaluation et au rapport : absents = avertissement, pas blocage
FICHIERS_OPTIONNELS = [
    "data/rag/v2/questions_pilotes_v2.json",
    "data/rag/v2/embeddings/bge-m3_questions_nb07_v1.npy",
    "data/rag/v2/embeddings/bge-m3_questions_nb07_v1.json",
    "results/nb05/rapport_d07.json",
    "results/nb06/rapport_d08.json",
    "results/nb06/comparaison_strategies.csv",
    "results/nb07/tests_T1_T5.jsonl",
    "results/nb07/rapport_d09.json",
    "results/nb07/rapport_d15.json",
    "results/nb07/mesures_humaines_d09.csv",
]
# Référence T1–T5 publiée dans NB07 §12.2 : (question, chunks attendus dans l'ordre, scores arrondis à 3 décimales)
R, W = "rigaux_relationnel_", "watt_modelisation_"
REFERENCE_T = {
    "T1": ("Quand dit-on qu'une relation est en première forme normale ?",
           [R + "009", W + "029", W + "028", R + "008", W + "026", R + "004", W + "033", R + "002", W + "034"],
           [0.730, 0.556, 0.539, 0.539, 0.537, 0.526, 0.525, 0.511, 0.501]),
    "T2": ("What is a derived attribute?",
           [W + "015", W + "012", W + "014", W + "013", W + "010", W + "008", "watt_ch7_009", W + "035", W + "009"],
           [0.738, 0.603, 0.568, 0.565, 0.548, 0.541, 0.541, 0.505, 0.504]),
    "T3": ("What is the difference between a simple attribute and a composite attribute? Give an example of each.",
           [W + "013", W + "012", W + "019", W + "035", "watt_ch7_009", W + "015", W + "010", W + "014", R + "008",
            W + "018", W + "016"],
           [0.695, 0.666, 0.618, 0.544, 0.540, 0.536, 0.531, 0.529, 0.525, 0.523, 0.511]),
    "T4": ("Which kind of entity cannot exist on its own and relies on another table for its meaning?",
           [W + "003", W + "008", W + "005", W + "007", W + "036", W + "035", W + "033"],
           [0.634, 0.629, 0.627, 0.619, 0.600, 0.578, 0.552]),
    "T5": ("Qu'est-ce qu'un déclencheur (trigger) en SQL et quand s'exécute-t-il ?",
           [W + "020", "rigaux_sql_001", "rigaux_sql_011", W + "018", "rigaux_sql_018", "rigaux_sql_004"],
           [0.515, 0.481, 0.465, 0.465, 0.464, 0.459]),
}
TOLERANCE_SCORE = 6e-4          # 0,0005 d'arrondi de la référence + 1e-4 d'écart numérique admis
MOTIF_SECRET = re.compile(rb"(gsk_|hf_|tvly-|ghp_|github_pat_)[A-Za-z0-9_\-]{16,}")


class Bilan:
    """Affiche chaque contrôle et retient s'il y a une erreur bloquante."""

    def __init__(self):
        self.lignes = []

    def noter(self, nom, statut, detail=""):
        self.lignes.append({"controle": nom, "statut": statut, "detail": str(detail)})
        print(f"  {statut:<14} {nom}" + (f" : {detail}" if detail else ""))

    def exiger(self, nom, condition, detail=""):
        self.noter(nom, "OK" if condition else "ERREUR", detail)
        return condition

    @property
    def conforme(self):
        return all(l["statut"] != "ERREUR" for l in self.lignes)

    def conclure(self, etape):
        ok = sum(l["statut"] == "OK" for l in self.lignes)
        err = sum(l["statut"] == "ERREUR" for l in self.lignes)
        print(f"BILAN {etape} : {ok} OK, {err} erreur(s), {len(self.lignes) - ok - err} avertissement(s)")
        return self.conforme


def sha256(chemin):
    return hashlib.sha256(Path(chemin).read_bytes()).hexdigest()


def ecrire_resultat(nom, contenu):
    """Garde une preuve lisible par scripts/bilan_p1.py."""
    dossier = RACINE / "results" / "p1"
    dossier.mkdir(parents=True, exist_ok=True)
    contenu = {"date_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), **contenu}
    (dossier / nom).write_text(json.dumps(contenu, ensure_ascii=False, indent=2), encoding="utf-8")


# ------------------------------------------------------------------ contrôles
def controler_donnees(racine, bilan):
    """Empreintes des données, révision de bge-m3, puis contenu de l'index."""
    for relatif, attendu in EMPREINTES_DONNEES.items():
        chemin = racine / relatif
        if not chemin.is_file():
            bilan.noter(relatif, "ERREUR", "fichier absent")
            continue
        reel = sha256(chemin)
        detail = reel[:16] + "…"
        if reel == SHA_INDEX_GPU:
            detail = "ancien index GPU du 17/12 ; il faut la version CPU du 19/12 (3abd258e…)"
        elif reel != attendu:
            detail = f"attendu {attendu[:16]}…, trouvé {reel[:16]}…"
        bilan.exiger(relatif, reel == attendu, detail)
    fiche = racine / FICHE_EMBEDDINGS
    if fiche.is_file():
        revision = json.loads(fiche.read_text(encoding="utf-8")).get("revision")
        bilan.exiger("révision de bge-m3", revision == REVISION_BGE_M3, revision)
    controler_index(racine, bilan)


def controler_index(racine, bilan):
    """Lit chroma.sqlite3 en lecture seule avec sqlite3 : l'index n'est ni ouvert par Chroma, ni modifié."""
    base = racine / DOSSIER_INDEX / "chroma.sqlite3"
    if not bilan.exiger("index Chroma présent", base.is_file(), DOSSIER_INDEX):
        return
    bilan.exiger("index du 19/12 (pas celui du 17/12)", sha256(base) != SHA_CHROMA_GPU)
    restes = [f.name for f in base.parent.iterdir() if f.name.endswith(("-wal", "-journal")) and f.stat().st_size]
    bilan.exiger("index fermé proprement", not restes, restes and f"{restes} : fermer l'application, puis recommencer")
    try:
        cx = sqlite3.connect(f"{base.resolve().as_uri()}?mode=ro", uri=True)
        try:
            integrite = cx.execute("PRAGMA integrity_check").fetchone()[0]
            collections = cx.execute("SELECT name, dimension FROM collections").fetchall()
            ids = {l[0] for l in cx.execute("SELECT embedding_id FROM embeddings")}
        finally:
            cx.close()
    except sqlite3.Error as e:
        bilan.noter("lecture de l'index", "ERREUR", e)
        return
    bilan.exiger("base de l'index intègre", integrite == "ok", integrite)
    bilan.exiger("collection chunks_c2, dimension 1024", collections == [("chunks_c2", 1024)], collections)
    chunks = racine / "data/rag/chunks.jsonl"
    if chunks.is_file():
        attendus = {json.loads(l)["chunk_id"] for l in chunks.read_text(encoding="utf-8").splitlines() if l.strip()}
        bilan.exiger("91 chunks, mêmes identifiants dans l'index", len(ids) == 91 and ids == attendus,
                     f"index {len(ids)}, chunks.jsonl {len(attendus)}")


def controler_code(bilan):
    for relatif, attendu in EMPREINTES_CODE.items():
        chemin = RACINE / relatif
        bilan.exiger(relatif, chemin.is_file() and sha256(chemin) == attendu, attendu[:16] + "…")


# ------------------------------------------------------------------ commandes
def preparer(source, sortie):
    """Drive -> copie locale -> contrôles -> ZIP avec un manifeste d'empreintes. Refuse de produire un ZIP non conforme."""
    source, sortie = Path(source), Path(sortie)
    bilan = Bilan()
    print(f"SOURCE (lecture seule) : {source}")
    if not (source / "data" / "rag").is_dir():
        print("  ERREUR : ce dossier ne contient pas data/rag/. Vérifier le chemin du projet sur le Drive.")
        return False
    with tempfile.TemporaryDirectory() as tmp:
        copie = Path(tmp)
        relatifs = [*EMPREINTES_DONNEES, *FICHIERS_OPTIONNELS]
        dossier = source / DOSSIER_INDEX
        if dossier.is_dir():
            relatifs += [f.relative_to(source).as_posix() for f in sorted(dossier.rglob("*")) if f.is_file()]
        for relatif in relatifs:
            if (source / relatif).is_file():
                (copie / relatif).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source / relatif, copie / relatif)
            elif relatif in FICHIERS_OPTIONNELS:
                bilan.noter(relatif, "AVERTISSEMENT", "absent, facultatif")
        print("CONTRÔLES")
        controler_donnees(copie, bilan)
        fichiers = sorted(f for f in copie.rglob("*") if f.is_file())
        suspects = [f.relative_to(copie).as_posix() for f in fichiers if MOTIF_SECRET.search(f.read_bytes())]
        bilan.exiger("aucune clé API dans les fichiers", not suspects, suspects or "")
        if not bilan.conclure("préparation"):
            print("ZIP NON CRÉÉ : corriger les erreurs ci-dessus. Ne jamais modifier une empreinte de référence.")
            return False
        manifeste = {f.relative_to(copie).as_posix(): {"octets": f.stat().st_size, "sha256": sha256(f)} for f in fichiers}
        sortie.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(sortie, "w", zipfile.ZIP_DEFLATED) as z:
            for f in fichiers:
                z.write(f, f.relative_to(copie).as_posix())
            z.writestr(NOM_MANIFESTE, json.dumps(manifeste, indent=1))
    print(f"ZIP CRÉÉ : {sortie} ({sortie.stat().st_size / 1e6:.1f} Mo, {len(manifeste)} fichiers + manifeste)")
    print(f"SHA-256 du ZIP : {sha256(sortie)}")
    return True


def installer(chemin_zip):
    """Extrait dans un dossier temporaire, compare au manifeste, puis installe. N'écrase jamais des données présentes."""
    bilan = Bilan()
    if (RACINE / "data" / "rag").exists():
        print("data/rag/ existe déjà : rien n'est écrasé. Lancer « verifier », ou renommer data/ pour réinstaller.")
        return False
    with tempfile.TemporaryDirectory(dir=RACINE) as tmp:
        tmp = Path(tmp)
        with zipfile.ZipFile(chemin_zip) as z:
            noms = [n for n in z.namelist() if not n.endswith("/")]
            # Protection contre un chemin qui sortirait du projet (« zip slip »)
            sains = all(n == NOM_MANIFESTE or (n.startswith(("data/rag/", "results/")) and "\\" not in n
                        and ".." not in PurePosixPath(n).parts) for n in noms)
            if not bilan.exiger("chemins du ZIP autorisés", sains) or not bilan.exiger("manifeste présent", NOM_MANIFESTE in noms):
                return bilan.conclure("installation")
            z.extractall(tmp)
        manifeste = json.loads((tmp / NOM_MANIFESTE).read_text(encoding="utf-8"))
        bilan.exiger("liste des fichiers = manifeste", set(noms) - {NOM_MANIFESTE} == set(manifeste))
        differents = [r for r, m in manifeste.items() if not (tmp / r).is_file() or sha256(tmp / r) != m["sha256"]]
        bilan.exiger(f"{len(manifeste)} empreintes = manifeste", not differents, differents or "")
        controler_donnees(tmp, bilan)
        if not bilan.conclure("installation"):
            return False
        for relatif in manifeste:
            (RACINE / relatif).parent.mkdir(parents=True, exist_ok=True)
            shutil.move(tmp / relatif, RACINE / relatif)
    print("INSTALLÉ dans data/ et results/. Garder le ZIP intact : c'est le témoin de l'index avant sa première ouverture.")
    return True


def verifier():
    bilan = Bilan()
    print("CODE GELÉ (src/rag)")
    controler_code(bilan)
    print("DONNÉES")
    controler_donnees(RACINE, bilan)
    conforme = bilan.conclure("empreintes")
    ecrire_resultat("empreintes.json", {"conforme": conforme, "controles": bilan.lignes})
    return conforme


def comparer(contexte, attendus, scores):
    """Compare un résultat du retriever à la référence : identifiants, ordre et scores."""
    ids = [c["chunk_id"] for c in contexte]
    ecart = max((abs(c["score_dense"] - s) for c, s in zip(contexte, scores)), default=None) if ids == attendus else None
    return ids == attendus and ecart <= TOLERANCE_SCORE, ids, ecart


def parite(appareil="cpu"):
    """T1–T5 avec le code existant, inchangé : normaliser_question -> vectoriser -> retrouver."""
    sys.path.insert(0, str(RACINE / "src"))
    from rag import generation, qa
    from rag.index import compter, fermer

    debut = time.perf_counter()
    print("Chargement de bge-m3 et de l'index (environ 2,3 Go au premier téléchargement)…")
    pipeline = qa.charger_pipeline(RACINE, appareil=appareil)
    chargement = round(time.perf_counter() - debut, 1)
    resultats = []
    try:
        nb = compter("chroma", pipeline["index"])
        for nom, (question, attendus, scores) in REFERENCE_T.items():
            debut = time.perf_counter()
            q = generation.normaliser_question(question)
            contexte = pipeline["retrouver"](q, pipeline["vectoriser"](q))
            duree = round(time.perf_counter() - debut, 2)
            ok, ids, ecart = comparer(contexte, attendus, scores)
            caracteres = sum(len(c["texte"]) for c in contexte)
            ok = ok and caracteres <= pipeline["config"]["budget"]
            resultats.append({"test": nom, "conforme": ok, "chunks": ids, "ecart_score_max": ecart, "caracteres": caracteres,
                              "duree_s": duree})
            print(f"  {'OK' if ok else 'ERREUR':<7} {nom} : {len(ids)} chunks, {caracteres} caractères, écart {ecart}, {duree} s")
            if ids != attendus:
                print(f"          attendu {attendus}\n          obtenu  {ids}")
    finally:
        fermer("chroma", pipeline["index"])
    reussis = sum(r["conforme"] for r in resultats)
    conforme = nb == 91 and reussis == len(REFERENCE_T)
    print(f"BILAN parité : {reussis}/{len(REFERENCE_T)}, {nb} vecteurs, chargement {chargement} s")
    ecrire_resultat("parite.json", {"conforme": conforme, "reussis": reussis, "vecteurs": nb, "chargement_s": chargement,
                                    "appareil": appareil, "tests": resultats})
    return conforme


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Transfert et contrôle du RAG existant")
    sous = p.add_subparsers(dest="commande", required=True)
    a = sous.add_parser("preparer")
    a.add_argument("--source", required=True)
    a.add_argument("--zip", required=True)
    sous.add_parser("installer").add_argument("--zip", required=True)
    sous.add_parser("verifier")
    sous.add_parser("parite").add_argument("--appareil", default="cpu", choices=["cpu", "cuda"])
    o = p.parse_args()
    actions = {"preparer": lambda: preparer(o.source, o.zip), "installer": lambda: installer(o.zip), "verifier": verifier,
               "parite": lambda: parite(o.appareil)}
    sys.exit(0 if actions[o.commande]() else 1)
