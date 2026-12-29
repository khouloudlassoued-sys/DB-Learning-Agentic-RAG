"""Découpage structurel (cours RAG, partie 1 : structure-aware chunking) : blocs -> sections -> chunks bornés."""
from langchain_text_splitters import RecursiveCharacterTextSplitter


def est_valeur(x):
    """Vrai si x n'est ni None ni NaN (valeurs lues par pandas)."""
    return x is not None and x == x


def sections(blocs):
    """Couper la suite de blocs en sections : nouveau titre, autre document ou livre, autre passage du tableau (lignes)."""
    groupes, courant, precedent = [], [], None
    for b in blocs:
        rupture = precedent is not None and (
            b["document"] != precedent["document"] or b["doc_id"] != precedent["doc_id"]
            or b["lignes"] != precedent["lignes"])
        nouveau_titre = b["type"] == "titre" and any(x["type"] != "titre" for x in courant)
        if courant and (rupture or nouveau_titre):
            groupes.append(courant)
            courant = []
        courant.append(b)
        precedent = b
    if courant:
        groupes.append(courant)
    return groupes


def morceaux_du_bloc(bloc, taille_max, chevauchement):
    """Texte du bloc, coupé seulement s'il dépasse taille_max."""
    texte = bloc["texte"]
    if len(texte) <= taille_max:
        return [texte]
    if bloc["type"] == "tableau":                      # par groupes de lignes, l'en-tête est répété
        entete, *rangees = texte.split("\n")
        morceaux, courant = [], entete
        for rangee in rangees:
            if courant != entete and len(courant) + 1 + len(rangee) > taille_max:
                morceaux.append(courant)
                courant = entete
            courant += "\n" + rangee
        return morceaux + [courant]
    decoupeur = RecursiveCharacterTextSplitter(chunk_size=taille_max, chunk_overlap=chevauchement)
    return decoupeur.split_text(texte)


def creer_chunk(morceaux, titre_section, numero):
    """morceaux : liste de (bloc, texte). Le titre de la section est rappelé en tête si le chunk ne commence pas par lui."""
    blocs = [b for b, _ in morceaux]
    textes = [t for _, t in morceaux]
    if titre_section and blocs[0]["type"] != "titre":
        textes = [titre_section] + textes
    premier = blocs[0]
    return {
        "chunk_id": f"{premier['document']}_{numero:03d}",
        "document": premier["document"], "doc_id": premier["doc_id"], "langue": premier["langue"],
        "fichier": premier["fichier"],
        "pages": sorted({int(b["page_lecteur"]) for b in blocs}),
        "pages_imprimees": sorted({int(b["numero_imprime"]) for b in blocs if est_valeur(b.get("numero_imprime"))}),
        "section": titre_section or premier.get("signet"),
        "chapitre": premier.get("signet"),
        "lignes": sorted({l for b in blocs for l in b["lignes"]}),
        "rattachement": "ambigu" if any(b["rattachement"] == "ambigu" for b in blocs) else "exact",
        "types": sorted({b["type"] for b in blocs}),
        "figures": sorted({b["repere_figure"] for b in blocs if isinstance(b.get("repere_figure"), str)}),  # D-16
        "bloc_ids": [b["bloc_id"] for b in blocs],
        "texte": "\n\n".join(textes),
    }


def decouper(blocs, taille_max=1200, chevauchement=150):
    """Blocs nettoyés (dans l'ordre du livre) -> liste de chunks avec métadonnées."""
    chunks, numeros = [], {}
    for section in sections(blocs):
        titre = next((b["texte"] for b in section if b["type"] == "titre"), None)
        morceaux = [(b, t) for b in section for t in morceaux_du_bloc(b, taille_max, chevauchement)]
        courant, longueur = [], 0
        for bloc, texte in morceaux:
            titres_seuls = all(b["type"] == "titre" for b, _ in courant)   # un titre ne reste jamais seul
            if courant and not titres_seuls and longueur + len(texte) > taille_max:
                numeros[bloc["document"]] = numeros.get(bloc["document"], 0) + 1
                chunks.append(creer_chunk(courant, titre, numeros[bloc["document"]]))
                courant, longueur = [], len(titre or "")
            courant.append((bloc, texte))
            longueur += len(texte) + 2
        document = courant[0][0]["document"]
        numeros[document] = numeros.get(document, 0) + 1
        chunks.append(creer_chunk(courant, titre, numeros[document]))
    return chunks


# ---------- Comparaison D-05 (version minimale) : C1a taille fixe, C1b récursif ----------

def groupes_de_passage(blocs):
    """Blocs ordonnés -> groupes consécutifs de même document, livre et passage (lignes).
    Les trois stratégies découpent chaque groupe séparément : aucun chunk ne traverse une frontière de passage."""
    groupes, cle_precedente = [], None
    for b in blocs:
        cle = (b["document"], b["doc_id"], tuple(b["lignes"]))
        if cle != cle_precedente:
            groupes.append([])
            cle_precedente = cle
        groupes[-1].append(b)
    return groupes


def texte_avec_positions(groupe):
    """Texte du groupe (blocs séparés par une ligne vide) et position (début, fin) de chaque bloc."""
    morceaux, positions, debut = [], [], 0
    for b in groupe:
        positions.append((b, debut, debut + len(b["texte"])))
        morceaux.append(b["texte"])
        debut += len(b["texte"]) + 2
    return "\n\n".join(morceaux), positions


def spans_fixes(texte, taille_max, chevauchement):
    """C1a : une fenêtre tous les (taille_max - chevauchement) caractères, sans regarder le texte."""
    pas = taille_max - chevauchement
    return [(d, min(d + taille_max, len(texte))) for d in range(0, max(len(texte) - chevauchement, 1), pas)]


def spans_recursifs(texte, taille_max, chevauchement):
    """C1b : RecursiveCharacterTextSplitter (paragraphes, puis lignes, puis mots), positions conservées."""
    decoupeur = RecursiveCharacterTextSplitter(chunk_size=taille_max, chunk_overlap=chevauchement,
                                               add_start_index=True)
    docs = decoupeur.create_documents([texte])
    return [(d.metadata["start_index"], d.metadata["start_index"] + len(d.page_content)) for d in docs]


def chunks_par_positions(groupe, spans, strategie):
    """Chunks d'une stratégie C1 : texte de la fenêtre + métadonnées des blocs qu'elle touche."""
    texte, positions = texte_avec_positions(groupe)
    chunks = []
    for debut, fin in spans:
        touches = [b for b, d, f in positions if d < fin and f > debut]
        chunks.append({
            "strategie": strategie, "document": groupe[0]["document"], "doc_id": groupe[0]["doc_id"],
            "lignes": list(groupe[0]["lignes"]),
            "pages": sorted({int(b["page_lecteur"]) for b in touches}),
            "bloc_ids": [b["bloc_id"] for b in touches],
            "titre_present": any(b["type"] == "titre" for b, d, f in positions if d >= debut and f <= fin),
            "debut": debut, "fin": fin, "texte": texte[debut:fin],
        })
    return chunks


def blocs_coupes(chunks, groupe_positions, types=("code", "tableau")):
    """Blocs des types protégés dont le texte n'est entier dans AUCUN chunk (C1a, C1b)."""
    coupes = []
    for b, d, f in groupe_positions:
        if b["type"] in types and not any(c["debut"] <= d and c["fin"] >= f for c in chunks):
            coupes.append(b["bloc_id"])
    return coupes
