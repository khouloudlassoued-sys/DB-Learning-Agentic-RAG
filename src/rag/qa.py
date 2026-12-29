"""Question -> réponse citée : la fonction answer_question() et la règle d'abstention D-15 (NB07, utilisé en NB08).

Contrat de sortie (méthodologie NB07 §5.5, à conserver en NB08) :
  {"statut": "repondu" | "insuffisant" | "sortie_invalide" | "erreur_technique",
   "reponse": texte affiché, "citations": [...], "chunks": [...], "diagnostics": {...}}
Règle : une sortie invalide n'est JAMAIS montrée à l'utilisateur ; seul un message fixe est affiché.
"""
import re
import unicodedata

from rag import generation as g

STRATEGIES_D15 = ("A", "A+C", "A+B", "A+B+C")      # méthodologie §8 ; A (consigne du prompt) est toujours présente
STATUTS_SORTIE = ("repondu", "insuffisant", "sortie_invalide", "erreur_technique")

# --------------------------------------------------------------------------------------------
# 1. Abstention D-15 : effets de A, B et C séparés, sur la sortie brute ET sur la sortie finale
# --------------------------------------------------------------------------------------------


def declencheurs(validation, score_top1, seuil):
    """Ce que chaque mécanisme d'abstention ferait, pris SEUL, sur UNE sortie (précision n° 6 de l'étudiante).

    validation : diagnostic de valider_sortie (sortie brute du 1er appel, ou sortie finale après correction).
    Retour : {"A": le modèle a répondu « insuffisant » dans une sortie syntaxiquement lisible,
              "B": cosinus du 1er chunk < seuil (None si aucun seuil),
              "C": sortie lisible (niveau 1) mais références invalides (niveau 2)}.
    """
    objet = validation.get("objet") if validation else None
    a = bool(validation and validation["niveau1"] and objet.get("statut") == "insuffisant")
    b = None if seuil is None else bool(score_top1 is not None and score_top1 < seuil)
    c = bool(validation and validation["niveau1"] and not validation["niveau2"])
    return {"A": a, "B": b, "C": c}


def decider(etat, validation, score_top1, strategie, seuil=None):
    """Statut affiché selon une stratégie D-15. Retour : un des STATUTS_SORTIE.

    Ordre des règles :
    1. B (si la stratégie l'inclut et qu'un seuil existe) : score du 1er chunk < seuil -> « insuffisant » (en NB08,
       ce refus a lieu AVANT l'appel au LLM) ;
    2. erreur technique (aucune sortie) -> « erreur_technique » ;
    3. sortie valide : le statut du modèle (A) -> « repondu » ou « insuffisant » ;
    4. sortie invalide : avec C, des références invalides dans un JSON lisible -> « insuffisant » ; sinon (ou sortie
       illisible, tronquée, refusée par le schéma) -> « sortie_invalide ». Elle n'est jamais affichée.
    """
    assert strategie in STRATEGIES_D15, strategie
    if "B" in strategie and seuil is not None and score_top1 is not None and score_top1 < seuil:
        return "insuffisant"
    if etat in ("erreur_recuperable", "erreur_definitive"):
        return "erreur_technique"
    if validation["niveau1"] and validation["niveau2"]:
        return validation["objet"]["statut"]
    tronquee = etat == "invalide_definitif" and validation.get("_tronquee")
    if "C" in strategie and validation["niveau1"] and not tronquee:
        return "insuffisant"
    return "sortie_invalide"


def lignes_d15(enreg, score_top1, seuil=None):
    """Pour un enregistrement du benchmark : déclencheurs et décisions des 4 stratégies, AVANT correction (sortie brute
    du 1er appel) et APRÈS correction (sortie finale). Aucun nouvel appel : mêmes sorties pour toutes les stratégies.
    """
    ligne = {"etat": enreg["etat"], "score_top1": score_top1}
    for moment, cle_v in (("brut", "validation_1"), ("final", "validation_final")):
        v = enreg.get(cle_v)
        if v is not None:
            v = {**v, "_tronquee": enreg.get("finish_reason") == "length" or enreg.get("motif_invalide", "").startswith("réponse tronquée")}
        etat = enreg["etat"]
        if moment == "brut" and v is not None:      # la sortie brute est jugée seule, comme si aucune correction n'existait
            etat = "termine" if (v["niveau1"] and v["niveau2"]) else "invalide_definitif"
        for nom, val in declencheurs(v, score_top1, seuil).items():
            ligne[f"declencheur_{nom}_{moment}"] = val
        for s in STRATEGIES_D15:
            ligne[f"{s}_{moment}"] = (decider(etat, v, score_top1, s, seuil) if v is not None
                                      else decider(etat, {"niveau1": False, "niveau2": False}, score_top1, s, seuil))
    return ligne
# --------------------------------------------------------------------------------------------
# 2. answer_question : retrieval D-08 -> prompt gelé -> LLM -> validation -> D-15 -> contrat
# --------------------------------------------------------------------------------------------


# Messages affichés par l'APPLICATION (jamais écrits par le LLM), dans la langue de la question.
# Le texte français est le message imposé (inchangé) ; l'anglais en est la traduction.
MESSAGES_AFFICHES = {
    "fr": {"insuffisant": g.MESSAGE_ABSTENTION, "sortie_invalide": g.MESSAGE_INVALIDE, "erreur": g.MESSAGE_ERREUR},
    "en": {"insuffisant": "The retrieved passages do not contain enough information to answer this question.",
           "sortie_invalide": "The generated answer could not be verified; no answer is displayed.",
           "erreur": "The generation service is not responding at the moment; no answer is displayed."},
}
# Mots outils des questions (heuristique simple ; vérifiée sur les 31 questions du projet, langue connue)
MOTS_QUESTION_FR = {"que", "qu", "quel", "quelle", "quels", "quelles", "comment", "pourquoi", "quand", "où", "est", "sont",
                    "le", "la", "les", "des", "une", "un", "du", "de", "dans", "et", "à", "peut", "on", "il", "elle", "fait",
                    "ce", "donne", "définis", "explique", "décris", "cite", "exemple", "entre"}
MOTS_QUESTION_EN = {"what", "which", "how", "why", "when", "where", "who", "is", "are", "the", "a", "an", "of", "does", "do",
                    "can", "in", "and", "to", "between", "give", "it", "its", "on", "be", "called", "each", "define",
                    "explain", "describe", "list", "compare", "example", "show", "difference"}


def langue_question(texte):
    """« fr » ou « en » d'après les mots outils et les accents de la question ; « fr » si aucun indice (cas ambigu)."""
    t = unicodedata.normalize("NFC", texte).lower()
    mots = re.findall(r"[a-zàâçéèêëîïôûùüÿœ]+", t)
    fr = sum(m in MOTS_QUESTION_FR for m in mots) + 2 * bool(re.search(r"[àâçéèêëîïôûùüÿœ]", t))
    en = sum(m in MOTS_QUESTION_EN for m in mots)
    return "en" if en > fr else "fr"


def langue_affichage(question, langue=None):
    """Langue des messages de l'application : celle demandée (NB08, choix de l'utilisateur) ou celle détectée."""
    return langue if langue in MESSAGES_AFFICHES else langue_question(question)


def reponse_affichee(statut, objet, langue="fr"):
    """Texte montré à l'utilisateur. Une sortie invalide ou une erreur ne montre jamais la sortie du modèle.

    langue : « fr » ou « en » ; seuls les messages de l'application sont traduits (la réponse du LLM est montrée telle quelle).
    """
    messages = MESSAGES_AFFICHES.get(langue, MESSAGES_AFFICHES["fr"])
    if statut == "repondu":
        return objet["reponse"]
    if statut in ("insuffisant", "sortie_invalide"):
        return messages[statut]
    return messages["erreur"]


def answer_question(question, langue=None, *, ressources, contourner_cache=False):
    """Répond à une question à partir du corpus (pipeline complet), selon le contrat de la méthodologie §5.5.

    Paramètres :
      question : texte de l'utilisateur ;
      langue : « fr », « en » ou None ; choisit la langue des MESSAGES de l'application (abstention, sortie invalide,
               erreur) ; None = langue détectée dans la question. La réponse du LLM suit la langue de la question (prompt) ;
      ressources : dict préparé par le notebook (tout ce qui est validé et chargé une seule fois) :
        vectoriser(question) -> vecteur ; retrouver(question, vecteur) -> contexte (rechercher_question, D-08) ;
        fiches {chunk_id: chunk} ; titres {document: titre} ; gabarit (texte du prompt gelé) ;
        modele ; parametres ; appeler(messages, modele, parametres) -> résultat ; dependances (SHA, clé de cache) ;
        regle_d15 {"strategie", "seuil"} ; config_recherche_sha ; cache (CacheExperimental ou None) ;
        mode ("valide" ou "provisoire") ;
      contourner_cache : vrai pour une nouvelle génération (mesures, 2e passe, sécurité, T1–T5).
    Retour : dict {statut, reponse, citations, chunks, diagnostics}.
    """
    r = ressources
    q = g.normaliser_question(question)
    vecteur = r["vectoriser"](q)
    contexte = r["retrouver"](q, vecteur)
    passages = g.construire_passages(contexte, r["fiches"], r["titres"])
    chunks = [{"rang": c["rang"], "chunk_id": c["chunk_id"], "score_dense": c.get("score_dense"), "document": p["document"],
               "pages_imprimees": p["pages_imprimees"], "pages_pdf": p["pages_pdf"], "section": p["section"], "texte": p["texte"]}
              for c, p in zip(contexte, passages)]
    score_top1 = contexte[0].get("score_dense") if contexte else None
    regle = r["regle_d15"]
    messages = g.construire_prompt(q, passages, r["gabarit"])
    diag = {"modele": r["modele"], "parametres": r["parametres"], "prompt_sha": g.sha_messages(messages),
            "config_recherche_sha": r["config_recherche_sha"], "regle_d15": regle, "langue_demandee": langue,
            "langue_affichage": langue_affichage(q, langue), "mode": r.get("mode", "provisoire"), "tokens_prompt": None, "tokens_sortie": None, "latence_s": None,
            "finish_reason": None, "tentatives": 0, "cache": "CONTOURNE", "erreurs": []}

    # B (si retenu) : refus AVANT l'appel, sans consommer de quota
    if "B" in regle["strategie"] and regle.get("seuil") is not None and (score_top1 is None or score_top1 < regle["seuil"]):
        diag["erreurs"].append(f"refus D-15 B : score du 1er chunk {score_top1} < seuil {regle['seuil']}")
        return {"statut": "insuffisant", "reponse": reponse_affichee("insuffisant", None, diag["langue_affichage"]), "citations": [],
                "chunks": chunks, "diagnostics": diag}

    composantes = g.composantes_cle(q, passages, messages, r["modele"], r["parametres"], r["dependances"])
    cle = g.cle_cache(composantes)
    diag["cle_cache"] = cle
    enreg = None
    if r.get("cache") is not None and not contourner_cache:
        ligne = r["cache"].lire(cle)
        diag["cache"] = "HIT" if ligne else "MISS"
        enreg = ligne["enregistrement"] if ligne else None
    if enreg is None:
        enreg = g.generer_reponse(messages, [p["id"] for p in passages],
                                  lambda m: r["appeler"](m, r["modele"], r["parametres"]))
        if r.get("cache") is not None and not contourner_cache:
            r["cache"].ecrire(cle, composantes, enreg)          # n'écrit que les sorties valides

    v = enreg.get("validation_final") or {"niveau1": False, "niveau2": False, "objet": None, "erreurs": []}
    v = {**v, "_tronquee": enreg.get("finish_reason") == "length"}
    statut = decider(enreg["etat"], v, score_top1, regle["strategie"], regle.get("seuil"))
    usage = enreg.get("usage") or {}
    diag.update(tokens_prompt=usage.get("prompt_tokens"), tokens_sortie=usage.get("completion_tokens"),
                tokens_raisonnement=usage.get("reasoning_tokens") or (usage.get("completion_tokens_details") or {}).get("reasoning_tokens"),
                latence_s=enreg.get("latence_s"), finish_reason=enreg.get("finish_reason"),
                tentatives=len(enreg.get("tentatives", [])), corrige=enreg.get("corrige"), etat_generation=enreg["etat"],
                system_fingerprint=enreg.get("system_fingerprint"), modele_renvoye=enreg.get("modele_renvoye"))
    diag["erreurs"] += list(v.get("erreurs") or []) + ([enreg["erreur"]] if enreg.get("erreur") else [])
    citations = []
    if statut == "repondu":
        citations = [{k: s[k] for k in ("id", "chunk_id", "document", "fichier", "section", "pages_imprimees", "pages_pdf")}
                     | {"texte_affiche": s["texte_affiche"]}
                     for s in g.formater_sources(set(v["ids_liste"]), passages)]
    return {"statut": statut, "reponse": reponse_affichee(statut, v.get("objet"), diag["langue_affichage"]), "citations": citations,
            "chunks": chunks, "diagnostics": diag, "_enregistrement": enreg}
# --------------------------------------------------------------------------------------------
# 3. Chargement du pipeline validé (sections autonomes de NB07, puis application NB08)
# --------------------------------------------------------------------------------------------


def charger_pipeline(racine, appareil="cpu", modele_embeddings=None):
    """Charge UNE fois tout ce que la recherche D-08 demande, depuis les fichiers validés (aucun recalcul du corpus).

    Paramètres : racine = dossier du projet (Path) ; appareil = "cuda" ou "cpu" ; modele_embeddings = modèle bge-m3
    déjà chargé (facultatif, pour ne pas le recharger).
    Retour : dict {config, config_sha, chunks, fiches, titres, position, index, vectoriser, retrouver, shas}.
    Rôle : même chemin de code pour la question libre (NB07 §13), T1–T5 (§12) et l'application (NB08).
    """
    import hashlib
    import json
    from rag.embeddings import charger_modele, encoder
    from rag.index import charger_index, rechercher
    from rag.recherche import rechercher_question

    sha = lambda chemin: hashlib.sha256(chemin.read_bytes()).hexdigest()
    rag_dir = racine / "data" / "rag"
    config = json.loads((rag_dir / "index" / "recherche_config.json").read_text(encoding="utf-8"))
    chunks = [json.loads(l) for l in (rag_dir / "chunks.jsonl").read_text(encoding="utf-8").splitlines()]
    corpus = json.loads((rag_dir / "corpus_rag.json").read_text(encoding="utf-8"))
    meta = json.loads((rag_dir / "v2" / "embeddings" / "bge-m3_C2.json").read_text(encoding="utf-8"))
    index = charger_index("chroma", racine / config["index"])
    position = {c["chunk_id"]: i for i, c in enumerate(chunks)}
    modele = modele_embeddings or charger_modele(config["modele_embeddings"], appareil, meta["revision"])

    def vectoriser(question):
        """Vecteur bge-m3 normalisé de la question (même modèle et même révision que le corpus, D-06)."""
        return encoder(modele, config["modele_embeddings"], [question], "question")[0]

    def retrouver(question, vecteur):
        """Chunks transmis au LLM selon D-08 (rechercher_question, configuration validée)."""
        return rechercher_question(question, vecteur, config, index, rechercher, position, chunks)

    shas = {"recherche_config": sha(rag_dir / "index" / "recherche_config.json"), "chunks": sha(rag_dir / "chunks.jsonl"),
            "index_c2": sha(rag_dir / "index" / "index_c2.json")}
    return {"config": config, "config_sha": shas["recherche_config"], "chunks": chunks,
            "fiches": {c["chunk_id"]: c for c in chunks},
            "titres": {d: v["titre"] for d, v in corpus["documents"].items()}, "position": position, "index": index,
            "modele_embeddings": modele, "revision_embeddings": meta["revision"], "vectoriser": vectoriser,
            "retrouver": retrouver, "shas": shas}


def charger_generation(racine, pipeline, appeler, cache=None, modele_provisoire=None):
    """Prépare les ressources de answer_question à partir de la configuration VALIDÉE (ou, à défaut, provisoire).

    Paramètres : racine (Path) ; pipeline = charger_pipeline(...) ; appeler(messages, modele, parametres) -> résultat ;
    cache = CacheExperimental ou None ; modele_provisoire = modèle à utiliser AVANT la validation de D-09 (mode provisoire).
    Retour : (ressources, controles) ; controles = liste (contrôle, statut, détail) à afficher.
    Règle : avec data/rag/generation_config.json, toute empreinte différente est une ERREUR (refus de démarrer, comme en
    NB08). Sans ce fichier, le mode « provisoire » exige le gel du prompt (gel_generation.json) et un modèle choisi.
    """
    import hashlib
    import json
    sha = lambda chemin: hashlib.sha256(chemin.read_bytes()).hexdigest()
    fichier = racine / "data" / "rag" / "generation_config.json"
    controles = []
    if fichier.exists():
        cfg = json.loads(fichier.read_text(encoding="utf-8"))
        mode, modele, parametres = "valide", cfg["modele"], cfg["parametres"]
        regle = cfg["regle_d15"]
        gabarit_chemin = racine / cfg["prompt_fichier"]
        attendus = {"recherche_config": cfg["sha256"]["recherche_config"], "chunks": cfg["sha256"]["chunks"]}
        for nom, valeur in attendus.items():
            controles.append((f"{nom} = empreinte validée", "OK" if pipeline["shas"][nom] == valeur else "ERREUR", valeur[:16] + "…"))
        for nom in ("generation.py", "qa.py"):
            reel = sha(racine / "src" / "rag" / nom)
            controles.append((f"{nom} = empreinte validée", "OK" if reel == cfg["sha256"][nom] else "ERREUR", reel[:16] + "…"))
        controles.append(("prompt = empreinte validée", "OK" if sha(gabarit_chemin) == cfg["prompt_sha256"] else "ERREUR",
                          cfg["prompt_fichier"]))
    else:
        gel = json.loads((racine / "results" / "nb07" / "gel_generation.json").read_text(encoding="utf-8"))
        mode, modele = "provisoire", modele_provisoire
        assert modele in gel["parametres_par_modele"], "mode provisoire : choisir un des modèles du gel"
        parametres = gel["parametres_par_modele"][modele]
        regle = {"strategie": "A", "seuil": None, "version": "provisoire (A seule, D-15 non validée)"}
        gabarit_chemin = racine / gel["prompt_fichier"]
        controles.append(("generation_config.json", "AVERTISSEMENT", "absent : mode PROVISOIRE (D-09 / D-15 non validées)"))
        controles.append(("prompt = gel", "OK" if sha(gabarit_chemin) == gel["prompt_sha256"] else "ERREUR", gel["prompt_fichier"]))
    gabarit = gabarit_chemin.read_text(encoding="utf-8")
    dependances = {"corpus_sha": pipeline["shas"]["chunks"], "index_sha": pipeline["shas"]["index_c2"],
                   "d08_sha": pipeline["shas"]["recherche_config"], "d15_version": regle.get("version", regle["strategie"]),
                   "code_sha": sha(racine / "src" / "rag" / "generation.py") + sha(racine / "src" / "rag" / "qa.py"),
                   "gabarit_sha": sha(gabarit_chemin)}
    ressources = {"vectoriser": pipeline["vectoriser"], "retrouver": pipeline["retrouver"], "fiches": pipeline["fiches"],
                  "titres": pipeline["titres"], "gabarit": gabarit, "modele": modele, "parametres": parametres,
                  "appeler": appeler, "dependances": dependances, "regle_d15": regle,
                  "config_recherche_sha": pipeline["config_sha"], "cache": cache, "mode": mode}
    return ressources, controles
