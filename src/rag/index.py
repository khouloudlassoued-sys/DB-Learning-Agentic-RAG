"""Index vectoriel des chunks (NB05, décision D-07).

Deux candidats avec les mêmes fonctions publiques : FAISS (IndexFlatIP, recherche exacte) et Chroma (collection persistante, HNSW).
Vecteurs normalisés : produit scalaire = similarité cosinus. Score renvoyé = cosinus (Chroma : 1 - distance cosinus).
Filtre commun : None, {"langue": "fr"}, {"document": "watt_ch7"}, {"doc_id": "watt_en", "page": 38} (combinaison = ET).
"""
# Organisation du fichier : fonctions communes, puis fonctions faiss_*, puis chroma_*, puis
# l'interface publique
# (construire_index, charger_index, rechercher…) qui appelle la bonne fonction selon la
# technologie choisie.
# Remarque : les commentaires des fonctions faiss_* et chroma_* sont placés AU-DESSUS de chaque «
# def » ; ainsi le
# comptage indicatif des lignes de code de chaque candidat (cellule 4.7) reste celui qui a été
# mesuré.
import json
from pathlib import Path

import numpy

# Métadonnées gardées pour citer une source (CDC §3 étape 8, fiche-réponse Q8)
CHAMPS_CITATION = ("document", "doc_id", "langue", "fichier", "pages", "pages_imprimees", "section", "chapitre")
NOM_COLLECTION = "chunks_c2"   # nom de la collection Chroma (au moins 3 caractères, exigence de Chroma)


def fiche_chunk(chunk):
    """Métadonnées de citation d'un chunk (sans le texte ni le vecteur).

    Paramètre : chunk = dictionnaire lu dans chunks.jsonl. Retour : {champ: valeur} pour CHAMPS_CITATION.
    Rôle : ce qui est stocké avec chaque vecteur pour pouvoir citer document, pages et section (NB07).
    """
    return {cle: chunk[cle] for cle in CHAMPS_CITATION}


def respecte_filtre(meta, filtre):
    """Vrai si les métadonnées satisfont toutes les conditions du filtre ; « page » cherche dans la liste des pages.

    Paramètres : meta = métadonnées d'un chunk ; filtre = None ou {champ: valeur} (toutes les conditions = ET).
    Utilisée par FAISS, qui n'a pas de filtre natif.
    """
    if not filtre:
        return True
    return all((valeur in meta["pages"]) if cle == "page" else meta[cle] == valeur for cle, valeur in filtre.items())


# ---------------------------------------------------------------- FAISS
# faiss_construire(vecteurs, chunks, dossier) -> base
# IndexFlatIP = comparaison de la question à TOUS les vecteurs par produit scalaire (recherche
# exacte).
# FAISS ne stocke que des vecteurs : textes et métadonnées sont gardés dans une table JSON dont
# la ligne i
#   correspond au vecteur i (c'est ce « code maison » qui est compté en D2).
#   ascontiguousarray(float32) : FAISS exige un tableau float32 contigu en mémoire.
def faiss_construire(vecteurs, chunks, dossier):
    """IndexFlatIP (exact) + table JSON des textes et métadonnées, alignée sur l'ordre des vecteurs ; écrit dans dossier."""
    import faiss
    index = faiss.IndexFlatIP(vecteurs.shape[1])
    index.add(numpy.ascontiguousarray(vecteurs, dtype="float32"))
    table = [{"chunk_id": c["chunk_id"], "texte": c["texte"], **fiche_chunk(c)} for c in chunks]
    base = {"index": index, "table": table, "dossier": Path(dossier)}
    faiss_sauvegarder(base)
    return base


# faiss_sauvegarder(base) : ÉCRITURE des deux fichiers qui doivent rester cohérents (index.faiss
# + metadonnees.json)
def faiss_sauvegarder(base):
    import faiss
    base["dossier"].mkdir(parents=True, exist_ok=True)
    faiss.write_index(base["index"], str(base["dossier"] / "index.faiss"))
    (base["dossier"] / "metadonnees.json").write_text(json.dumps(base["table"], ensure_ascii=False), encoding="utf-8")


# faiss_charger(dossier) -> base : LECTURE des deux fichiers, sans reconstruction.
# Le contrôle ntotal == len(table) refuse un index désaligné (sinon un résultat citerait le
# mauvais chunk).
def faiss_charger(dossier):
    import faiss
    dossier = Path(dossier)
    index = faiss.read_index(str(dossier / "index.faiss"))
    table = json.loads((dossier / "metadonnees.json").read_text(encoding="utf-8"))
    if index.ntotal != len(table):
        raise ValueError(f"index ({index.ntotal}) et table ({len(table)}) désalignés")
    return {"index": index, "table": table, "dossier": dossier}


# faiss_rechercher(base, vecteurs_questions, k, filtre) -> [[(chunk_id, score), ...] par question]
# Filtre : on calcule nous-mêmes les positions autorisées (respecte_filtre), puis IDSelectorBatch
# limite la
#   recherche à ces positions. k est réduit si le sous-ensemble filtré contient moins de k chunks.
#   FAISS renvoie -1 quand il manque des résultats : ces positions sont ignorées (p >= 0).
def faiss_rechercher(base, vecteurs_questions, k, filtre=None):
    import faiss
    questions = numpy.ascontiguousarray(numpy.atleast_2d(vecteurs_questions), dtype="float32")
    params = None
    if filtre:
        ids = numpy.array([i for i, m in enumerate(base["table"]) if respecte_filtre(m, filtre)], dtype="int64")
        if len(ids) == 0:
            return [[] for _ in questions]
        params = faiss.SearchParameters(sel=faiss.IDSelectorBatch(ids))
        k = min(k, len(ids))
    k = min(k, base["index"].ntotal)
    scores, positions = base["index"].search(questions, k, params=params)
    return [[(base["table"][p]["chunk_id"], float(s)) for p, s in zip(lp, ls) if p >= 0] for lp, ls in zip(positions, scores)]


# faiss_lire_tout(base) : relit texte, métadonnées et vecteur de chaque chunk (contrôles E3, E4
# et 6.2).
#   reconstruct_n redonne les vecteurs stockés dans l'index.
def faiss_lire_tout(base):
    """{chunk_id: (texte, métadonnées, vecteur)} relu depuis l'index et la table."""
    vecteurs = base["index"].reconstruct_n(0, base["index"].ntotal)
    return {m["chunk_id"]: (m["texte"], {c: m[c] for c in CHAMPS_CITATION}, v) for m, v in zip(base["table"], vecteurs)}


# faiss_compter(base) : nombre de vecteurs dans l'index
def faiss_compter(base):
    return base["index"].ntotal


# faiss_supprimer(base, chunk_id) : retire le vecteur ET la ligne de table correspondante, puis
# réécrit les fichiers
def faiss_supprimer(base, chunk_id):
    position = [m["chunk_id"] for m in base["table"]].index(chunk_id)
    base["index"].remove_ids(numpy.array([position], dtype="int64"))   # IndexFlat : les positions suivantes reculent d'un rang
    del base["table"][position]                                         # même décalage dans la table
    faiss_sauvegarder(base)


# faiss_ajouter(base, chunk, vecteur) : ajoute en dernière position dans l'index et dans la table
# (alignement conservé)
def faiss_ajouter(base, chunk, vecteur):
    base["index"].add(numpy.ascontiguousarray(numpy.atleast_2d(vecteur), dtype="float32"))
    base["table"].append({"chunk_id": chunk["chunk_id"], "texte": chunk["texte"], **fiche_chunk(chunk)})
    faiss_sauvegarder(base)


# faiss_modifier_metadonnees(base, chunk_id, changements) : modifie la table seulement (le
# vecteur ne change pas)
def faiss_modifier_metadonnees(base, chunk_id, changements):
    for m in base["table"]:
        if m["chunk_id"] == chunk_id:
            m.update(changements)
    faiss_sauvegarder(base)


# faiss_fermer(base) : rien à fermer (FAISS ne garde aucun fichier ouvert) ; présente pour
# l'interface commune
def faiss_fermer(base):
    pass


# faiss_type_index(base) : description affichée dans les tableaux (ici « IndexFlatIP (exacte,
# produit scalaire) »)
def faiss_type_index(base):
    return f"{type(base['index']).__name__} (exacte, produit scalaire)"


# ---------------------------------------------------------------- Chroma
def _chroma_liberer(dossier):
    """Chroma garde en mémoire, pour tout le processus, une base ouverte par CHEMIN (cache SharedSystemClient).
    Si le dossier a été archivé, déplacé ou remplacé, ce cache pointe encore vers l'ancienne base : une nouvelle
    construction au même chemin y trouverait « chunks_c2 » (« Collection already exists ») ou un fichier disparu
    (« unable to open database file »). On arrête et on oublie donc la base mémorisée pour CE chemin seulement
    (les autres chemins restent ouverts). API interne de chromadb 1.5.9 (version figée dans requirements.txt)."""
    from chromadb.api.shared_system_client import SharedSystemClient
    # Le chemin peut avoir été mémorisé tel quel ou sous sa forme absolue : on traite les deux
    # écritures
    for cle in {str(dossier), str(Path(dossier).resolve())}:
        SharedSystemClient._identifier_to_refcount.pop(cle, None)          # oublie le nombre d'utilisateurs de la base
        systeme = SharedSystemClient._identifier_to_system.pop(cle, None)  # retire la base du cache
        if systeme is not None:
            systeme.stop()                                                  # ferme ses fichiers (SQLite, index HNSW)


def _chroma_client(dossier):
    """Client neuf, qui lit toujours ce qui est réellement sur le disque à ce chemin.

    anonymized_telemetry=False : aucune statistique d'usage n'est envoyée par Chroma.
    """
    import chromadb
    from chromadb.config import Settings
    _chroma_liberer(dossier)
    return chromadb.PersistentClient(path=str(dossier), settings=Settings(anonymized_telemetry=False))


# chroma_construire(vecteurs, chunks, dossier) -> base
#   PersistentClient écrit la collection sur disque (SQLite + index HNSW) dans `dossier`.
# space "cosine" : Chroma mesure une distance cosinus (= 1 - cosinus) ; embedding_function=None :
# Chroma ne
# calcule AUCUN vecteur, il stocke ceux de NB04 (D-06). Identifiants, textes et métadonnées sont
# stockés
#   avec chaque vecteur : c'est ce qui rend les besoins B3/B5/B6 « natifs » (D2).
#   Création (et non get_or_create) : une collection déjà présente provoque une erreur visible.
def chroma_construire(vecteurs, chunks, dossier):
    """Collection persistante (espace cosinus) : identifiants, vecteurs, textes et métadonnées ensemble."""
    client = _chroma_client(dossier)
    collection = client.create_collection(NOM_COLLECTION, configuration={"hnsw": {"space": "cosine"}}, embedding_function=None)
    collection.add(ids=[c["chunk_id"] for c in chunks], embeddings=numpy.asarray(vecteurs, dtype="float32"),
                   documents=[c["texte"] for c in chunks], metadatas=[fiche_chunk(c) for c in chunks])
    return {"client": client, "collection": collection, "dossier": Path(dossier)}


# chroma_charger(dossier) -> base : LECTURE de la collection existante, sans reconstruction
#   (get_collection échoue si elle n'existe pas : rien n'est créé par erreur)
def chroma_charger(dossier):
    client = _chroma_client(dossier)
    return {"client": client, "collection": client.get_collection(NOM_COLLECTION, embedding_function=None),
            "dossier": Path(dossier)}


# chroma_filtre(filtre) -> clause « where » de Chroma
# page : "pages" est une liste, d'où l'opérateur $contains ; plusieurs conditions sont reliées
# par $and.
def chroma_filtre(filtre):
    """Traduction du filtre commun en clause where de Chroma."""
    if not filtre:
        return None
    conditions = [{"pages": {"$contains": v}} if c == "page" else {c: v} for c, v in filtre.items()]
    return conditions[0] if len(conditions) == 1 else {"$and": conditions}


# chroma_rechercher(base, vecteurs_questions, k, filtre) -> [[(chunk_id, score), ...] par question]
# n = nombre de chunks qui passent le filtre : on ne demande jamais plus de résultats qu'il n'en
# existe
# (Chroma signale une erreur sinon). Score = 1 - distance cosinus = cosinus, comparable à FAISS
# et à numpy.
def chroma_rechercher(base, vecteurs_questions, k, filtre=None):
    questions = numpy.atleast_2d(numpy.asarray(vecteurs_questions, dtype="float32"))
    where = chroma_filtre(filtre)
    n = len(base["collection"].get(where=where, include=[])["ids"]) if where else base["collection"].count()
    if n == 0:
        return [[] for _ in questions]
    res = base["collection"].query(query_embeddings=questions, n_results=min(k, n), where=where, include=["distances"])
    return [[(i, 1.0 - float(d)) for i, d in zip(ids, dist)] for ids, dist in zip(res["ids"], res["distances"])]


# chroma_lire_tout(base) : relit identifiants, textes, métadonnées et vecteurs stockés (contrôles
# E3, E4 et 6.2)
def chroma_lire_tout(base):
    g = base["collection"].get(include=["embeddings", "documents", "metadatas"])
    return {i: (t, {c: m.get(c) for c in CHAMPS_CITATION}, numpy.asarray(v))
            for i, t, m, v in zip(g["ids"], g["documents"], g["metadatas"], g["embeddings"])}


# chroma_compter(base) : nombre de vecteurs de la collection
def chroma_compter(base):
    return base["collection"].count()


# chroma_supprimer / chroma_ajouter / chroma_modifier_metadonnees : opérations natives par
# identifiant (D3) ;
#   Chroma enregistre lui-même les changements sur disque
def chroma_supprimer(base, chunk_id):
    base["collection"].delete(ids=[chunk_id])


def chroma_ajouter(base, chunk, vecteur):
    base["collection"].add(ids=[chunk["chunk_id"]], embeddings=numpy.atleast_2d(numpy.asarray(vecteur, dtype="float32")),
                           documents=[chunk["texte"]], metadatas=[fiche_chunk(chunk)])


# Modification : on relit les métadonnées actuelles et on les fusionne avec les changements
# ({**ancien, **nouveau})
def chroma_modifier_metadonnees(base, chunk_id, changements):
    meta = base["collection"].get(ids=[chunk_id], include=["metadatas"])["metadatas"][0]
    base["collection"].update(ids=[chunk_id], metadatas=[{**meta, **changements}])


# chroma_fermer(base) : indispensable avant d'archiver, copier ou reconstruire le dossier (voir
# _chroma_liberer)
def chroma_fermer(base):
    """Ferme le client puis libère la base mémorisée pour ce chemin (fichiers relâchés, dossier archivable)."""
    base["client"].close()
    _chroma_liberer(base["dossier"])


# chroma_type_index(base) : lit l'espace réellement enregistré dans la collection (preuve de la
# configuration)
def chroma_type_index(base):
    espace = base["collection"].configuration_json.get("hnsw", {}).get("space")
    return f"HNSW (approchée), espace {espace}"


# ---------------------------------------------------------------- interface commune
# Table d'aiguillage : la même fonction publique appelle la version FAISS ou Chroma selon
# `technologie`.
# Les notebooks n'utilisent que les fonctions publiques ci-dessous : changer de technologie ne
# change pas leur code.
FONCTIONS = {
    "faiss": {"construire": faiss_construire, "charger": faiss_charger, "rechercher": faiss_rechercher,
              "lire_tout": faiss_lire_tout, "compter": faiss_compter, "supprimer": faiss_supprimer, "ajouter": faiss_ajouter,
              "modifier_metadonnees": faiss_modifier_metadonnees, "fermer": faiss_fermer, "type_index": faiss_type_index},
    "chroma": {"construire": chroma_construire, "charger": chroma_charger, "rechercher": chroma_rechercher,
               "lire_tout": chroma_lire_tout, "compter": chroma_compter, "supprimer": chroma_supprimer, "ajouter": chroma_ajouter,
               "modifier_metadonnees": chroma_modifier_metadonnees, "fermer": chroma_fermer, "type_index": chroma_type_index},
}


def construire_index(technologie, vecteurs, chunks, dossier):
    """Construit l'index et l'écrit dans dossier (étape 5 du CDC : Indexing & Storage).
    Seulement dans un dossier absent ou vide : un index existant n'est jamais complété ni écrasé (l'archiver d'abord).

    Paramètres : technologie = "faiss" ou "chroma" ; vecteurs = tableau (n, 1024) ; chunks = liste de n chunks
    (même ordre que les vecteurs) ; dossier = destination. Retour : base ouverte (à fermer avec `fermer`).
    """
    # Garde-fou : refuser plutôt que mélanger une nouvelle construction avec une ancienne base
    if Path(dossier).exists() and any(Path(dossier).iterdir()):
        raise FileExistsError(f"{dossier} contient déjà un index : l'archiver avant de construire")
    return FONCTIONS[technologie]["construire"](vecteurs, chunks, dossier)


def charger_index(technologie, dossier):
    """Recharge un index sauvegardé, sans le reconstruire. Retour : base ouverte (à fermer avec `fermer`)."""
    return FONCTIONS[technologie]["charger"](dossier)


def rechercher(technologie, base, vecteurs_questions, k, filtre=None):
    """Pour chaque question : liste [(chunk_id, score cosinus)] triée du plus au moins similaire.

    Paramètres : vecteurs_questions = un vecteur ou un tableau (q, 1024) ; k = nombre de résultats voulus ;
    filtre = None ou filtre commun (langue, document, livre + page). Étape 6 du pipeline (utilisée par NB06–NB08).
    """
    return FONCTIONS[technologie]["rechercher"](base, vecteurs_questions, k, filtre)


def lire_tout(technologie, base):
    """{chunk_id: (texte, métadonnées, vecteur)} : tout le contenu stocké, pour les contrôles d'intégrité."""
    return FONCTIONS[technologie]["lire_tout"](base)


def compter(technologie, base):
    """Nombre de vecteurs dans l'index."""
    return FONCTIONS[technologie]["compter"](base)


def supprimer(technologie, base, chunk_id):
    """Retire un chunk de l'index (évolution du corpus, D3)."""
    FONCTIONS[technologie]["supprimer"](base, chunk_id)


def ajouter(technologie, base, chunk, vecteur):
    """Ajoute un chunk et son vecteur (évolution du corpus, D3)."""
    FONCTIONS[technologie]["ajouter"](base, chunk, vecteur)


def modifier_metadonnees(technologie, base, chunk_id, changements):
    """Modifie des métadonnées d'un chunk sans changer son vecteur (D3)."""
    FONCTIONS[technologie]["modifier_metadonnees"](base, chunk_id, changements)


def fermer(technologie, base):
    """Ferme l'index ouvert ; à appeler avant d'archiver, de copier ou de reconstruire son dossier."""
    FONCTIONS[technologie]["fermer"](base)


def type_index(technologie, base):
    """Description du type d'index (affichage et fiche index_c2.json)."""
    return FONCTIONS[technologie]["type_index"](base)
