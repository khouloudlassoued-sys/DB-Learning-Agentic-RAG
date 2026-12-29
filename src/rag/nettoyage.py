"""Nettoyage des blocs extraits par pymupdf4llm (NB02) : seulement les défauts observés en NB01."""
import re
from collections import defaultdict

MOTIF_PUCE_WATT = re.compile(r"(?m)^(- )?u (?=\S)")      # puce de Watt décodée en « u »
MOTIF_IMAGE_OMISE = re.compile(r"^\W*picture\b.*\bomitted\W*$", re.I | re.S)
MOTIF_LEGENDE = re.compile(r"^\s*((?:Table|Tableau|Figure|Fig\.)\s*\d+(?:\.\d+)*)\.\s")   # « Table 7.1. Terms… »


def texte_ou_vide(valeur):
    """Valeur lue par pandas : texte, None ou NaN -> texte."""
    return valeur if isinstance(valeur, str) else ""


def forme(texte):
    """Texte comparable d'une page à l'autre : chiffres -> #, espaces simplifiés."""
    return " ".join(re.sub(r"\d+", "#", texte).split())


def formes_repetees(blocs, min_pages=3):
    """Formes d'en-tête ou de pied présentes sur au moins min_pages pages d'un même livre."""
    pages = defaultdict(set)
    for b in blocs:
        if b["type"] in ("entete", "pied"):
            pages[b["doc_id"], forme(texte_ou_vide(b["texte"]))].add(b["page_lecteur"])
    return {cle for cle, p in pages.items() if len(p) >= min_pages}


def nettoyer_texte(texte, garder_espaces=False):
    """Retirer les balises <br> et, hors code, les espaces en double."""
    texte = texte.replace("-<br>", "")                 # césure dans une cellule : « sur-<br>face » -> « surface »
    texte = texte.replace("<br>", " ")
    if not garder_espaces:
        texte = re.sub(r"[^\S\n]+", " ", texte)
    return texte.strip()


def nettoyer_bloc(bloc, repetees):
    """Renvoyer (copie nettoyée du bloc ou None, motif)."""
    texte = texte_ou_vide(bloc["texte"])
    if bloc["type"] in ("entete", "pied") and (bloc["doc_id"], forme(texte)) in repetees:
        return None, "en-tête ou pied répété"
    if bloc["type"] == "figure" and (not texte.strip() or MOTIF_IMAGE_OMISE.match(texte.strip())):
        return None, "figure sans texte (légende gardée à part)"
    bloc = dict(bloc)
    if bloc["doc_id"] == "watt_en" and bloc["type"] not in ("code", "tableau"):
        texte = MOTIF_PUCE_WATT.sub(r"\1", texte)
    if bloc["type"] == "tableau" and isinstance(bloc.get("cellules"), list):
        bloc["cellules"] = [[nettoyer_texte(texte_ou_vide(c)) for c in rangee] for rangee in bloc["cellules"]]
        texte = "\n".join(" | ".join(rangee) for rangee in bloc["cellules"])
    bloc["texte"] = nettoyer_texte(texte, garder_espaces=bloc["type"] == "code")
    if not bloc["texte"]:
        return None, "bloc vide"
    if bloc["type"] == "texte" and not isinstance(bloc.get("repere_figure"), str):
        legende = MOTIF_LEGENDE.match(bloc["texte"])
        if legende:                                     # légende lue comme texte (Watt : Table 7.1, 7.2)
            bloc["repere_figure"] = legende.group(1)
    return bloc, "gardé"
