"""Systèmes à évaluer et format commun de leurs résultats.

Un adaptateur est une fonction creer(systeme, racine, journal) qui charge le système UNE fois et renvoie
repondre(question) -> dict contenant exactement les champs de CHAMPS_REPONSE. S0 est fourni ici ; S1 à S4 viennent de
l'agent (P5, P8a, P8b), dans src/agentic/adaptateur_evaluation.py.
"""
import importlib
import os
import re
import sys
import time

from evaluation import commun as c

ADAPTATEURS = {"S0": "evaluation.systemes:creer_s0"} | {s: "agentic.adaptateur_evaluation:creer" for s in c.SYSTEMES[1:]}
CHAMPS_REPONSE = {"statut": str, "reponse": str, "preuves": list, "appels": list, "appels_llm": int, "tokens_entree": int,
                  "tokens_sortie": int, "attente_quota_s": (int, float), "modele": str, "erreur": str}


def defauts(rep):
    """Écarts au format commun (liste vide si tout est conforme)."""
    trouves = [f"champ {k} absent ou de type incorrect" for k, t in CHAMPS_REPONSE.items()
               if not isinstance(rep.get(k), t) or isinstance(rep.get(k), bool)]
    if trouves:
        return trouves
    if rep["statut"] not in c.STATUTS:
        trouves.append(f"statut inconnu : {rep['statut']}")
    trouves += ["preuve sans id, texte ou metadonnees" for p in rep["preuves"] if not {"id", "texte", "metadonnees"} <= set(p)]
    for a in rep["appels"]:
        if a.get("outil") not in c.OUTIL_SOURCE or not isinstance(a.get("arguments"), dict) or "statut" not in a:
            trouves.append(f"appel d'outil mal formé : {a}")
    return trouves


def charger(systeme, racine, journal, adaptateur=None):
    module, fonction = (adaptateur or ADAPTATEURS[systeme]).split(":")
    if str(racine / "src") not in sys.path:
        sys.path.insert(0, str(racine / "src"))
    return getattr(importlib.import_module(module), fonction)(systeme, racine, journal)


# ------------------------------------------------------------------ S0 : RAG classique, code inchangé
class CompteurGroq:
    """Appel Groq du RAG, avec budget contrôlé avant et consommation enregistrée après chaque requête."""

    def __init__(self, journal, appel_http):
        self.journal, self.appel_http = journal, appel_http
        self.remettre_a_zero()

    def remettre_a_zero(self):
        self.appels, self.entree, self.sortie, self.attente = 0, 0, 0, 0.0

    def __call__(self, messages, modele, parametres):
        estimation = sum(len(m["content"]) for m in messages) // 3 + parametres["max_completion_tokens"]
        self.attente += self.journal.autoriser(modele, estimation)
        res = self.appel_http(messages, modele, parametres)
        usage = res.get("usage") or {}
        entree, sortie = usage.get("prompt_tokens") or 0, usage.get("completion_tokens") or 0
        # Refus 429 : rien n'est consommé. Autre échec sans usage : l'estimation est comptée, par prudence.
        reel = entree + sortie or (0 if res.get("http") == 429 else estimation)
        self.journal.enregistrer(modele, reel, "evaluation S0")
        self.appels, self.entree, self.sortie = self.appels + 1, self.entree + entree, self.sortie + sortie
        return res


def convertir_s0(resultat, compteur, position, modele):
    """Résultat de answer_question -> format commun. [P1] devient [D19] : même notation que l'agent, annotation aveugle."""
    noms = {f"P{i}": f"D{position[ch['chunk_id']] + 1}" for i, ch in enumerate(resultat["chunks"], 1)}
    statut = resultat["statut"] if resultat["statut"] in ("repondu", "insuffisant") else "erreur"
    preuves = [{"id": noms[f"P{i}"], "texte": ch["texte"], "metadonnees": {"chunk_id": ch["chunk_id"], "section": ch["section"]}}
               for i, ch in enumerate(resultat["chunks"], 1)]
    reponse = re.sub(r"\bP(\d+)\b", lambda m: noms.get(m.group(0), m.group(0)), resultat["reponse"])
    reponse = re.sub(r"\[(D\d+(?:\s*,\s*D\d+)+)\]", lambda m: "".join(f"[{x.strip()}]" for x in m.group(1).split(",")), reponse)
    return {"statut": statut, "reponse": reponse, "preuves": preuves, "appels": [], "appels_llm": compteur.appels,
            "tokens_entree": compteur.entree, "tokens_sortie": compteur.sortie, "attente_quota_s": round(compteur.attente, 2),
            "modele": modele, "erreur": " ; ".join(map(str, resultat["diagnostics"]["erreurs"])) if statut == "erreur" else ""}


def creer_s0(_systeme, racine, journal):
    import requests
    from rag import generation, qa
    if not os.environ.get("GROQ_API_KEY"):
        raise SystemExit("GROQ_API_KEY absente de l'environnement.")
    pipeline = qa.charger_pipeline(racine)
    compteur = CompteurGroq(journal, lambda m, modele, p: generation.appeler_groq(m, modele, p, os.environ["GROQ_API_KEY"],
                                                                                 requests.post))
    ressources, controles = qa.charger_generation(racine, pipeline, compteur, cache=None)
    echecs = [nom for nom, statut, _ in controles if statut == "ERREUR"]
    if echecs or ressources["mode"] != "valide":
        raise SystemExit(f"Configuration du RAG non conforme : {echecs or ressources['mode']}")
    pipeline["vectoriser"]("préchauffage")                       # le premier encodage, plus lent, n'est pas mesuré

    def repondre(question):
        compteur.remettre_a_zero()
        resultat = qa.answer_question(question, ressources=ressources, contourner_cache=True)
        return convertir_s0(resultat, compteur, pipeline["position"], ressources["modele"])
    return repondre


def executer_une(repondre, question):
    """Mesure la latence complète, attentes de quota retirées."""
    debut = time.perf_counter()
    rep = repondre(question)
    ecarts = defauts(rep)
    if ecarts:
        raise ValueError("Résultat hors format : " + " ; ".join(ecarts))
    return rep | {"latence_s": round(time.perf_counter() - debut - rep["attente_quota_s"], 2)}
