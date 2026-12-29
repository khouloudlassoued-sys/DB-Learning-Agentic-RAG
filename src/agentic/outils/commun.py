"""Format commun des preuves : les trois outils (documents, sql, web) renvoient le même dictionnaire.

    statut   : "ok" | "vide" | "erreur"
    source   : "documents" | "sql" | "web"
    requete  : requête réellement exécutée
    elements : [{"id": "S-646e6c38", "texte": "...", "metadonnees": {...}}]
    message  : explication courte si le statut est "vide" ou "erreur", sinon ""

Le LLM lit texte_pour_llm(resultat) ; la trace et l'interface lisent le dictionnaire complet (artefact).
Ce module n'utilise que la bibliothèque standard : ni LangChain, ni MCP.
"""
import hashlib
import json
import re

STATUTS = ("ok", "vide", "erreur")
SOURCES = ("documents", "sql", "web")
CHAMPS = ("statut", "source", "requete", "elements", "message")
# [D19] : position fixe du passage ; [S-646e6c38] et [W-9c1e07ab] : empreinte de 8 caractères (12 en cas de collision)
MOTIF_ID = re.compile(r"D[1-9]\d*|[SW]-(?:[0-9a-f]{12}|[0-9a-f]{8})")


def identifiant(prefixe, contenu, longueur=8):
    """Identifiant stable : le même contenu (requête SQL pour S, URL pour W) donne toujours le même identifiant."""
    return f"{prefixe}-{hashlib.sha256(contenu.encode('utf-8')).hexdigest()[:longueur]}"


def element(id_preuve, texte, **metadonnees):
    """Une preuve citable. Ce que le LLM doit savoir (titre, pages, URL, date) doit figurer dans le texte."""
    return {"id": id_preuve, "texte": texte, "metadonnees": metadonnees}


def succes(source, requete, elements):
    return {"statut": "ok", "source": source, "requete": requete, "elements": list(elements), "message": ""}


def vide(source, requete, message):
    """La recherche a fonctionné mais n'a rien trouvé : ce n'est pas une erreur."""
    return {"statut": "vide", "source": source, "requete": requete, "elements": [], "message": message}


def erreur(source, requete, message):
    """Échec d'un outil, rendu comme une observation : un outil ne lève jamais d'exception vers l'agent."""
    return {"statut": "erreur", "source": source, "requete": requete, "elements": [], "message": message}


def defauts(resultat):
    """Liste des écarts au format (vide si tout est conforme). Sert aux tests et au futur client MCP."""
    if not isinstance(resultat, dict) or set(resultat) != set(CHAMPS):
        return [f"les champs attendus sont exactement {', '.join(CHAMPS)}"]
    trouves = []
    if resultat["statut"] not in STATUTS:
        trouves.append(f"statut inconnu : {resultat['statut']!r}")
    if resultat["source"] not in SOURCES:
        trouves.append(f"source inconnue : {resultat['source']!r}")
    if not isinstance(resultat["requete"], str) or not isinstance(resultat["message"], str):
        trouves.append("requete et message doivent être des textes")
    elements = resultat["elements"]
    if not isinstance(elements, list):
        return trouves + ["elements doit être une liste"]
    for e in elements:
        if not isinstance(e, dict) or set(e) != {"id", "texte", "metadonnees"}:
            trouves.append("chaque élément contient exactement id, texte et metadonnees")
        elif not (isinstance(e["id"], str) and MOTIF_ID.fullmatch(e["id"])):
            trouves.append(f"identifiant invalide : {e['id']!r}")
        elif not isinstance(e["texte"], str) or not isinstance(e["metadonnees"], dict):
            trouves.append(f"{e['id']} : texte ou metadonnees de type incorrect")
    if resultat["statut"] == "ok" and not elements:
        trouves.append("statut ok sans aucune preuve")
    if resultat["statut"] != "ok" and (elements or not resultat["message"]):
        trouves.append("un statut vide ou erreur demande un message et aucune preuve")
    return trouves


def texte_pour_llm(resultat):
    """Observation compacte envoyée au LLM. Les métadonnées et la requête, déjà connue du LLM, sont omises."""
    vue = {"statut": resultat["statut"], "source": resultat["source"]}
    if resultat["elements"]:
        vue["elements"] = [{"id": e["id"], "texte": e["texte"]} for e in resultat["elements"]]
    if resultat["message"]:
        vue["message"] = resultat["message"]
    return json.dumps(vue, ensure_ascii=False)
