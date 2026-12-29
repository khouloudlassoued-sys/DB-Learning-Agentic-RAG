"""Embeddings des chunks et des questions (NB04, D-06)."""
from sentence_transformers import SentenceTransformer

# Préfixes exigés par les fiches officielles des modèles (e5 : « query: » / « passage: » ; BGE-M3 : aucun)
PREFIXES = {"intfloat/multilingual-e5-base": {"question": "query: ", "passage": "passage: "}}


def charger_modele(nom, appareil=None, revision=None):
    """Modèle Sentence Transformers à une révision (commit Hugging Face) donnée."""
    return SentenceTransformer(nom, device=appareil, revision=revision)


def avec_prefixe(nom, textes, role):
    prefixe = PREFIXES.get(nom, {}).get(role, "")
    return [prefixe + t for t in textes]


def encoder(modele, nom, textes, role, batch_size=16):
    """Vecteurs normalisés (norme 1) : produit scalaire = similarité cosinus."""
    return modele.encode(avec_prefixe(nom, textes, role), batch_size=batch_size, normalize_embeddings=True,
                         convert_to_numpy=True, show_progress_bar=False)


def longueurs_tokens(modele, nom, textes):
    """Longueur de chaque passage après tokenisation (préfixe et jetons spéciaux compris, sans troncature)."""
    return [len(modele.tokenizer(t)["input_ids"]) for t in avec_prefixe(nom, textes, "passage")]


def troncature(modele, nom, texte):
    """(jetons avant, jetons gardés, texte perdu) pour un passage ; texte perdu vide s'il n'y a pas de troncature."""
    prefixe = avec_prefixe(nom, [""], "passage")[0]
    enc = modele.tokenizer(prefixe + texte, return_offsets_mapping=True)
    n, limite = len(enc["input_ids"]), modele.max_seq_length
    if n <= limite:
        return n, n, ""
    # gardés : jeton de début + (limite - 2) jetons de contenu + jeton de fin
    coupe = enc["offset_mapping"][limite - 2][1] - len(prefixe)
    return n, limite, texte[coupe:]
