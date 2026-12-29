"""Garde-fous d'entrée et d'action : fonctions Python pures, testables sans LLM.

Elles ne choisissent jamais un outil à la place du LLM. Elles refusent un appel inutile et retirent un outil épuisé.
"""
import re

from agentic.config import SOURCE_DE


def controler_question(question, limites):
    """Retour : None si la question est acceptée, sinon la clé du message à afficher."""
    if not question.strip():
        return "vide"
    return "longue" if len(question) > limites.caracteres_question else None


def normaliser_requete(requete, outil=""):
    """Forme comparée pour repérer une répétition : espaces et point-virgule final ignorés.

    La casse est ignorée aussi, sauf en SQL : nom = 'index' et nom = 'Index' ne donnent pas le même résultat.
    """
    forme = re.sub(r"\s+", " ", str(requete)).strip().rstrip(";").strip()
    return forme if outil == "query_sql" else forme.casefold()


def executes(appels, outil=None):
    return [a for a in appels if a["statut"] != "refuse" and outil in (None, a["outil"])]


def motif_refus(outil, requete, appels, disponibles):
    """Raison de ne pas exécuter un appel demandé par le LLM, ou None si l'appel est permis."""
    if outil not in SOURCE_DE and outil not in disponibles:
        return "outil inconnu"
    cle = normaliser_requete(requete, outil)
    for a in executes(appels, outil):
        # Une panne passagère (Web, documents) peut être retentée ; le même SQL redonnerait toujours la même erreur
        if normaliser_requete(a["requete"], outil) == cle and (a["statut"] != "erreur" or a["source"] == "sql"):
            return "recherche identique déjà faite : utilise son résultat, change de source ou réponds"
    if outil not in disponibles:
        return "limite atteinte pour cet outil : utilise les preuves reçues ou une autre source"
    return None


def outils_disponibles(noms, appels, limites):
    """Outils encore proposés au LLM. Un outil sort de la liste à sa limite, ou après un appel stérile.

    Appel stérile : recherche identique refusée, ou recherche différente qui ne rapporte aucune preuve nouvelle. C'est la
    réponse à l'épreuve 5 de P1, où query_sql a été appelé quatre fois pour le même résultat.
    """
    if len(executes(appels)) >= limites.appels_outils:
        return []
    return [n for n in noms if len(executes(appels, n)) < limites.appels_par_outil
            and not any(a["outil"] == n and a["sterile"] for a in appels)]


def sources_en_panne(appels):
    """Sources dont tous les appels exécutés ont fini en erreur."""
    statuts = {}
    for a in executes(appels):
        statuts.setdefault(a["source"], []).append(a["statut"])
    return [s for s, liste in statuts.items() if set(liste) == {"erreur"}]
