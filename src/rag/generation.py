"""Génération de la réponse à partir des passages retrouvés (NB07, étapes 7 et 8 du CDC).

Ce fichier regroupe, dans l'ordre du pipeline :
1. le contexte : échappement des passages et construction du prompt (étape 7, « Context Augmentation ») ;
2. la validation de la sortie du LLM en trois niveaux (syntaxe, références, fidélité laissée à l'humain) ;
3. l'appel au service (Groq, Ollama en secours) avec les reprises contrôlées (429, erreurs réseau) ;
4. la génération d'une réponse avec UNE tentative de correction au plus (étape 8, « Answer Generation ») ;
5. les sources, construites uniquement depuis les métadonnées des chunks ;
6. les clés du cache expérimental et le journal de reprise.

Règle de sécurité : la clé API n'est jamais écrite, affichée ni enregistrée par ces fonctions.
"""
import hashlib
import html
import json
import re
import time
import unicodedata

VERSION_SCHEMA = "reponse_v1"           # version du contrat de sortie du LLM (fait partie de la clé de cache)
STATUTS_LLM = ("repondu", "insuffisant")
MESSAGE_ABSTENTION = ("Les passages retrouvés ne contiennent pas suffisamment d'informations pour répondre à cette "
                      "question.")
MESSAGE_INVALIDE = "La réponse générée n'a pas pu être vérifiée ; aucune réponse n'est affichée."
MESSAGE_ERREUR = "Le service de génération ne répond pas pour le moment ; aucune réponse n'est affichée."
# Schéma JSON de la sortie (mode strict des modèles qui l'acceptent) : tous les champs obligatoires, rien d'autre
SCHEMA_SORTIE = {
    "type": "object",
    "properties": {
        "statut": {"type": "string", "enum": list(STATUTS_LLM)},
        "reponse": {"type": "string"},
        "citations": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["statut", "reponse", "citations"],
    "additionalProperties": False,
}
# --------------------------------------------------------------------------------------------
# 1. Contexte et prompt (étape 7 ; cours P3 p. 7–9)
# --------------------------------------------------------------------------------------------


def echapper(texte):
    """Échappe &, <, > et les guillemets : un passage ou une métadonnée ne peut ni fermer ni ouvrir une balise.

    Pourquoi : un texte récupéré contenant « </passage> » pourrait sinon sortir de sa zone « donnée » (injection
    indirecte, cours P3 p. 16–18). L'échappement réduit ce risque ; il ne le supprime pas (aucune protection absolue).
    """
    return html.escape(str(texte), quote=True)


def pages_en_texte(pages):
    """[16, 17] -> « 16-17 » ; [16, 18] -> « 16, 18 » ; [] -> « ? » (pages lues dans les métadonnées)."""
    pages = sorted(int(p) for p in pages)
    if not pages:
        return "?"
    if pages == list(range(pages[0], pages[-1] + 1)) and len(pages) > 1:
        return f"{pages[0]}-{pages[-1]}"
    return ", ".join(str(p) for p in pages)


def construire_passages(contexte, fiches, titres):
    """Numérote les chunks transmis (P1, P2…) et leur associe les métadonnées réelles.

    Paramètres : contexte = liste rendue par rechercher_question (ordre transmis) ; fiches = {chunk_id: chunk de
    chunks.jsonl} ; titres = {document: titre} (corpus_rag.json).
    Retour : liste de dicts {id, chunk_id, document, titre, fichier, section, pages_imprimees, pages_pdf, score_dense, texte}.
    Rôle : les pages imprimées ET les pages PDF viennent de chunks.jsonl, jamais du texte généré.
    """
    passages = []
    for i, r in enumerate(contexte, 1):
        fiche = fiches[r["chunk_id"]]
        passages.append({"id": f"P{i}", "chunk_id": r["chunk_id"], "document": fiche["document"],
                         "titre": titres.get(fiche["document"], fiche["document"]), "fichier": fiche["fichier"],
                         "section": fiche["section"], "pages_imprimees": list(fiche["pages_imprimees"]),
                         "pages_pdf": list(fiche["pages"]), "score_dense": r.get("score_dense"), "texte": fiche["texte"]})
    return passages


def bloc_documents(passages):
    """Texte <passage …>…</passage> de tous les passages, texte et attributs échappés."""
    blocs = []
    for p in passages:
        entete = (f'<passage id="{p["id"]}" document="{echapper(p["titre"])}" '
                  f'pages_imprimees="{pages_en_texte(p["pages_imprimees"])}" pages_pdf="{pages_en_texte(p["pages_pdf"])}" '
                  f'section="{echapper(p["section"])}">')
        blocs.append(f"{entete}\n{echapper(p['texte'])}\n</passage>")
    return "\n".join(blocs)


def lire_gabarit(texte):
    """Sépare le gabarit en partie système et partie utilisateur (marqueurs « === SYSTEME === » et « === UTILISATEUR === »)."""
    assert "=== SYSTEME ===" in texte and "=== UTILISATEUR ===" in texte, "gabarit sans les deux marqueurs"
    systeme, utilisateur = texte.split("=== UTILISATEUR ===", 1)
    return systeme.replace("=== SYSTEME ===", "").strip(), utilisateur.strip()


def construire_prompt(question, passages, gabarit):
    """Messages envoyés au LLM : [système, utilisateur] (fiche-réponse Q13).

    Les champs {documents} et {question} sont remplacés par str.replace (pas str.format : le texte des passages
    peut contenir des accolades, par exemple du SQL). La question est échappée comme les passages.
    """
    systeme, utilisateur = lire_gabarit(gabarit)
    utilisateur = utilisateur.replace("{documents}", bloc_documents(passages)).replace("{question}", echapper(question))
    return [{"role": "system", "content": systeme}, {"role": "user", "content": utilisateur}]


def sha_texte(texte):
    """Empreinte SHA-256 d'un texte (prompt, gabarit, question)."""
    return hashlib.sha256(texte.encode("utf-8")).hexdigest()


def sha_messages(messages):
    """Empreinte du prompt EFFECTIVEMENT transmis (tous les messages, dans l'ordre)."""
    return sha_texte(json.dumps(messages, ensure_ascii=False, sort_keys=True))
# --------------------------------------------------------------------------------------------
# 2. Validation de la sortie : niveau 1 (syntaxe) et niveau 2 (références) ; le niveau 3 (fidélité) est humain
# --------------------------------------------------------------------------------------------
MOTIF_CITATION = re.compile(r"\[\s*(P\d+(?:\s*[,;]\s*P\d+)*)\s*\]")      # [P1] ou [P1, P2] ou [P1; P3]
MOTIF_ID = re.compile(r"P\d+")
# Abréviations après lesquelles un point NE termine PAS une phrase (français et anglais)
ABREVIATIONS = ("e.g.", "i.e.", "etc.", "ex.", "cf.", "p.", "pp.", "vs.", "fig.", "M.", "Mme.", "Dr.", "n°.", "no.", "approx.")


def ids_cites_dans_texte(texte):
    """Ensemble des identifiants Pn cités dans le texte, quel que soit le format [P1] ou [P1, P2]."""
    return {i for groupe in MOTIF_CITATION.findall(texte) for i in MOTIF_ID.findall(groupe)}


def lire_json(brut):
    """Niveau 1a : lit la sortie brute comme un objet JSON. Retour : (objet ou None, liste d'erreurs).

    Tolérance unique et documentée : un bloc ```json … ``` entourant l'objet est retiré. Aucune autre réparation.
    """
    texte = (brut or "").strip()
    bloc = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", texte, flags=re.S)
    if bloc:
        texte = bloc.group(1)
    try:
        objet = json.loads(texte)
    except (json.JSONDecodeError, TypeError) as e:
        return None, [f"JSON illisible : {str(e)[:80]}"]
    if not isinstance(objet, dict):
        return None, ["la sortie n'est pas un objet JSON"]
    return objet, []


def controler_schema(objet):
    """Niveau 1b : champs attendus, aucun champ en plus, types corrects. Retour : liste d'erreurs (vide = conforme)."""
    erreurs = []
    attendus = set(SCHEMA_SORTIE["required"])
    if set(objet) != attendus:
        erreurs.append(f"champs {sorted(objet)} au lieu de {sorted(attendus)}")
    if not isinstance(objet.get("statut"), str):
        erreurs.append("statut n'est pas un texte")
    if not isinstance(objet.get("reponse"), str):
        erreurs.append("reponse n'est pas un texte")
    if not isinstance(objet.get("citations"), list) or not all(isinstance(c, str) for c in objet.get("citations", [])):
        erreurs.append("citations n'est pas une liste de textes")
    return erreurs


def segments_reponse(texte):
    """Découpe la réponse en BLOCS qui doivent porter au moins une citation, sans faux rejet sur les formes courantes.

    Règles (précision n° 4 de l'étudiante) :
    - un bloc de code ``` … ``` (SQL) est rattaché au bloc qui le précède : il n'a pas besoin de sa propre citation ;
    - un tableau Markdown (lignes « | … | ») forme UN bloc : une citation dans le tableau ou dans sa phrase
      d'introduction suffit ;
    - chaque élément de liste (« - », « * », « 1. ») est un bloc ;
    - un paragraphe est un bloc (les abréviations « e.g. », « p. », « etc. » ne coupent rien, puisqu'on ne coupe pas
      en phrases pour la règle) ;
    - une ligne qui finit par « : » (introduction d'une liste, d'un tableau ou de code) est fusionnée avec la suite.
    Retour : liste de blocs (textes), dans l'ordre.
    """
    sans_code = re.sub(r"```.*?```", " [CODE] ", texte, flags=re.S)
    lignes = [l.rstrip() for l in sans_code.splitlines()]
    blocs, courant, tableau = [], [], []

    def fermer():
        if courant:
            blocs.append(" ".join(courant).strip())
            courant.clear()

    for ligne in lignes + [""]:
        nette = ligne.strip()
        if nette.startswith("|"):                       # ligne de tableau : on accumule
            tableau.append(nette)
            continue
        if tableau:                                     # fin du tableau : un seul bloc (ou fusion avec l'introduction)
            texte_tableau = " ".join(tableau)
            tableau = []
            if courant and courant[-1].endswith(":"):
                courant.append(texte_tableau)
            else:
                fermer()
                blocs.append(texte_tableau)
        if not nette:
            if courant and not courant[-1].endswith(":"):
                fermer()
            continue
        if nette == "[CODE]":                           # code : rattaché au bloc précédent
            if courant:
                courant.append(nette)
            elif blocs:
                blocs[-1] += " " + nette
            else:
                courant.append(nette)
            continue
        element_liste = re.match(r"^([-*•]|\d+[.)])\s+", nette)
        if element_liste and not (courant and courant[-1].endswith(":") and len(courant) == 1):
            fermer()
        courant.append(nette)
        if element_liste:
            fermer()
    fermer()
    # une introduction « … : » restée seule devant une liste est fusionnée avec l'élément suivant
    fusion = []
    for b in blocs:
        if fusion and fusion[-1].endswith(":"):
            fusion[-1] += " " + b
        else:
            fusion.append(b)
    return [b for b in fusion if b and b != "[CODE]"]


def phrases_sans_citation(bloc):
    """Phrases d'un bloc sans citation (information, pas un rejet). Les abréviations ne coupent pas la phrase."""
    protege = bloc
    for i, abr in enumerate(ABREVIATIONS):
        protege = protege.replace(abr, f"§ABR{i}§")
    morceaux = re.split(r"(?<=[.!?])\s+(?=[A-ZÀ-Ý\[(«])", protege)
    phrases = []
    for m in morceaux:
        for i, abr in enumerate(ABREVIATIONS):
            m = m.replace(f"§ABR{i}§", abr)
        phrases.append(m)
    return [p for p in phrases if len(p.split()) >= 3 and not MOTIF_CITATION.search(p) and "[CODE]" not in p]


def valider_sortie(brut, ids_passages):
    """Valide la sortie brute du LLM. Retour : dict de diagnostic.

    Niveau 1 (syntaxe) : JSON lisible, champs et types conformes.
    Niveau 2 (références) : statut autorisé ; « insuffisant » => réponse vide et aucune citation ; « repondu » =>
    réponse non vide, au moins une citation ; chaque Pn existe parmi les passages transmis ; les Pn du texte = la liste
    « citations » ; chaque bloc (paragraphe, élément de liste, tableau) porte au moins une citation.
    Une citation invalide n'est JAMAIS supprimée en gardant la phrase : la sortie entière est déclarée invalide.
    Niveau 3 (fidélité sémantique) : non vérifiable ici, jugé par l'annotation humaine.
    Champs du retour : niveau1, niveau2, erreurs, objet, ids_texte, ids_liste, ids_inexistants, blocs_sans_citation,
    phrases_sans_citation (information).
    """
    objet, erreurs = lire_json(brut)
    diag = {"niveau1": False, "niveau2": False, "erreurs": erreurs, "objet": objet, "ids_texte": [], "ids_liste": [],
            "ids_inexistants": [], "blocs_sans_citation": [], "phrases_sans_citation": []}
    if objet is None:
        return diag
    erreurs += controler_schema(objet)
    if erreurs:
        return diag
    diag["niveau1"] = True
    statut, reponse, liste = objet["statut"], objet["reponse"], objet["citations"]
    ids_texte = ids_cites_dans_texte(reponse)
    ids_liste = {c.strip().strip("[]") for c in liste}
    diag["ids_texte"], diag["ids_liste"] = sorted(ids_texte), sorted(ids_liste)
    diag["ids_inexistants"] = sorted((ids_texte | ids_liste) - set(ids_passages))
    if statut not in STATUTS_LLM:
        erreurs.append(f"statut « {statut} » non autorisé")
    elif statut == "insuffisant":
        if reponse.strip() or liste:
            erreurs.append("statut insuffisant mais réponse ou citations non vides")
    else:
        if not reponse.strip():
            erreurs.append("statut repondu mais réponse vide")
        if not ids_liste:
            erreurs.append("statut repondu sans aucune citation")
        if diag["ids_inexistants"]:
            erreurs.append(f"citations inexistantes : {diag['ids_inexistants']}")
        if ids_texte != ids_liste:
            erreurs.append(f"citations du texte {sorted(ids_texte)} ≠ liste {sorted(ids_liste)}")
        diag["blocs_sans_citation"] = [b[:80] for b in segments_reponse(reponse) if not MOTIF_CITATION.search(b)]
        if diag["blocs_sans_citation"]:
            erreurs.append(f"{len(diag['blocs_sans_citation'])} bloc(s) sans citation")
        diag["phrases_sans_citation"] = [p[:80] for b in segments_reponse(reponse) for p in phrases_sans_citation(b)]
    diag["niveau2"] = not erreurs
    return diag
# --------------------------------------------------------------------------------------------
# 3. Appel du service et reprises contrôlées (Groq ; Ollama en secours)
# --------------------------------------------------------------------------------------------
URL_GROQ = "https://api.groq.com/openai/v1/chat/completions"
URL_OLLAMA = "http://localhost:11434/api/chat"
ENTETES_LIMITES = ("x-ratelimit-limit-requests", "x-ratelimit-limit-tokens", "x-ratelimit-remaining-requests",
                   "x-ratelimit-remaining-tokens", "x-ratelimit-reset-requests", "x-ratelimit-reset-tokens", "retry-after")


def corps_requete(messages, modele, parametres):
    """Corps JSON envoyé à Groq, à partir des paramètres EFFECTIFS (enregistrés avec la réponse).

    parametres : {"temperature", "max_completion_tokens", "mode_sortie" ("json_schema" ou "json_object"),
                  "reasoning_effort" (modèles à raisonnement), "reasoning_format" (Qwen seulement), "seed" (facultatif)}.
    Raisonnement (documentation Groq « Reasoning ») : gpt-oss -> include_reasoning = false ; Qwen -> reasoning_format = « hidden »
    (les deux paramètres sont exclusifs ; avec le mode JSON, Qwen exige « parsed » ou « hidden »).
    """
    corps = {"model": modele, "messages": messages, "temperature": parametres["temperature"],
             "max_completion_tokens": parametres["max_completion_tokens"], "stream": False}
    if parametres["mode_sortie"] == "json_schema":
        corps["response_format"] = {"type": "json_schema",
                                    "json_schema": {"name": "reponse_rag", "strict": True, "schema": SCHEMA_SORTIE}}
    else:
        corps["response_format"] = {"type": "json_object"}
    if parametres.get("reasoning_effort"):
        corps["reasoning_effort"] = parametres["reasoning_effort"]
        if parametres.get("reasoning_format"):
            corps["reasoning_format"] = parametres["reasoning_format"]   # Qwen : « hidden » = raisonnement non renvoyé
        else:
            corps["include_reasoning"] = False            # gpt-oss : le raisonnement n'est ni renvoyé ni stocké
    if parametres.get("seed") is not None:
        corps["seed"] = parametres["seed"]
    return corps


def duree_en_secondes(valeur):
    """« 2m59.56s », « 7.66s », « 120ms » ou « 3 » -> secondes (None si illisible). Format des en-têtes de Groq."""
    if valeur is None:
        return None
    valeur = str(valeur).strip()
    try:
        return float(valeur)
    except ValueError:
        pass
    total, trouve = 0.0, False
    for nombre, unite in re.findall(r"([\d.]+)(ms|h|m|s)", valeur):
        total += float(nombre) * {"ms": 0.001, "s": 1, "m": 60, "h": 3600}[unite]
        trouve = True
    return total if trouve else None


def appeler_groq(messages, modele, parametres, cle, post, delai=90):
    """UN appel HTTP au service Groq. Retour : dict {ok, http, contenu, finish_reason, usage, entetes, latence_s,
    modele_renvoye, system_fingerprint, erreur}. Ne lève pas d'exception : l'erreur est décrite dans le retour.

    post : fonction requests.post (passée en paramètre pour pouvoir tester sans réseau).
    """
    debut = time.perf_counter()
    try:
        r = post(URL_GROQ, headers={"Authorization": f"Bearer {cle}", "Content-Type": "application/json"},
                 json=corps_requete(messages, modele, parametres), timeout=delai)
    except Exception as e:                                     # coupure réseau, délai dépassé…
        return {"ok": False, "http": None, "erreur": f"{type(e).__name__}", "latence_s": time.perf_counter() - debut,
                "entetes": {}}
    latence = time.perf_counter() - debut
    entetes = {k: r.headers.get(k) for k in ENTETES_LIMITES if r.headers.get(k) is not None}
    if r.status_code != 200:
        try:
            err = r.json().get("error", {})
        except Exception:
            err = {"message": r.text}
        # 400 « json_validate_failed » : le modèle n'a pas produit un JSON conforme (méthodologie §6.6 : traité comme une
        # sortie invalide, donc corrigeable une fois). La génération refusée est gardée si Groq la renvoie.
        return {"ok": False, "http": r.status_code, "erreur": str(err.get("message", ""))[:160], "code": err.get("code"),
                "failed_generation": err.get("failed_generation"), "latence_s": latence, "entetes": entetes}
    corps = r.json()
    choix = corps["choices"][0]
    return {"ok": True, "http": 200, "contenu": choix["message"].get("content") or "", "finish_reason": choix.get("finish_reason"),
            "usage": corps.get("usage", {}), "entetes": entetes, "latence_s": latence, "modele_renvoye": corps.get("model"),
            "system_fingerprint": corps.get("system_fingerprint"), "erreur": None}


def appeler_ollama(messages, modele, parametres, post, delai=300):
    """Secours local (Ollama, si Groq est indisponible) : même format de retour que appeler_groq."""
    debut = time.perf_counter()
    corps = {"model": modele, "messages": messages, "stream": False, "format": SCHEMA_SORTIE,
             "options": {"temperature": parametres["temperature"], "num_predict": parametres["max_completion_tokens"]}}
    try:
        r = post(URL_OLLAMA, json=corps, timeout=delai)
    except Exception as e:
        return {"ok": False, "http": None, "erreur": type(e).__name__, "latence_s": time.perf_counter() - debut, "entetes": {}}
    if r.status_code != 200:
        return {"ok": False, "http": r.status_code, "erreur": r.text[:160], "latence_s": time.perf_counter() - debut, "entetes": {}}
    c = r.json()
    fin = "length" if c.get("done_reason") == "length" else "stop"
    return {"ok": True, "http": 200, "contenu": c["message"]["content"], "finish_reason": fin,
            "usage": {"prompt_tokens": c.get("prompt_eval_count"), "completion_tokens": c.get("eval_count")},
            "entetes": {}, "latence_s": time.perf_counter() - debut, "modele_renvoye": c.get("model"),
            "system_fingerprint": None, "erreur": None}


def appeler_avec_reprises(appel, dormir=time.sleep, max_429=3, attentes=(2, 4, 8), attente_max=120):
    """Exécute appel() avec des reprises contrôlées. Retour : (dernier résultat, liste des tentatives).

    429 (limite atteinte) : attente de « retry-after » (ou 10 s si absent), au plus max_429 nouvelles tentatives ;
    si l'attente demandée dépasse attente_max secondes (quota du jour épuisé, par exemple), on n'attend pas : l'erreur
    est rendue tout de suite (récupérable), pour reprendre plus tard sans bloquer le notebook.
    5xx, délai dépassé, coupure réseau : attentes croissantes (2, 4, 8 s), au plus 3 nouvelles tentatives.
    400 (requête ou schéma refusé) et 401/403 (clé) : aucune reprise (une reprise ne changerait rien).
    """
    tentatives, n429, nautres = [], 0, 0
    while True:
        res = appel()
        tentatives.append({k: res.get(k) for k in ("http", "erreur", "latence_s")})
        if res["ok"]:
            return res, tentatives
        if res["http"] == 429 and n429 < max_429:
            attente = duree_en_secondes(res["entetes"].get("retry-after")) or 10.0
            if attente > attente_max:
                res["attente_demandee_s"] = attente
                return res, tentatives
            dormir(attente)
            n429 += 1
            continue
        if (res["http"] is None or res["http"] >= 500) and nautres < len(attentes):
            dormir(attentes[nautres])
            nautres += 1
            continue
        return res, tentatives


def erreur_recuperable(res):
    """Vrai si l'échec peut réussir plus tard (429, 5xx, réseau) ; faux pour 400/401/403 (à corriger, pas à relancer)."""
    return res["http"] is None or res["http"] == 429 or res["http"] >= 500
# --------------------------------------------------------------------------------------------
# 4. Génération d'une réponse : appel, validation, UNE correction au plus (étape 8)
# --------------------------------------------------------------------------------------------
CONSIGNE_CORRECTION = ("Ta sortie précédente ne respecte pas le format demandé. Erreurs : {erreurs}. Renvoie uniquement "
                       "l'objet JSON corrigé, avec le même contenu si possible, en respectant toutes les règles.")


def additionner_usage(a, b):
    """Somme des tokens de deux appels (prompt, sortie, raisonnement si fourni)."""
    total = dict(a or {})
    for k in ("prompt_tokens", "completion_tokens", "total_tokens"):
        total[k] = (total.get(k) or 0) + ((b or {}).get(k) or 0)
    raison = lambda u: ((u or {}).get("completion_tokens_details") or {}).get("reasoning_tokens")
    if raison(a) is not None or raison(b) is not None:
        total["reasoning_tokens"] = (raison(a) or (a or {}).get("reasoning_tokens") or 0) + (raison(b) or 0)
    return total


def sortie_schema_refusee(res):
    """Transforme un 400 « json_validate_failed » en sortie (invalide) au lieu d'une erreur technique.

    Le contenu devient la génération refusée (ou un texte vide) et finish_reason vaut « schema_refuse » : la sortie
    passera par la validation, échouera, et pourra être corrigée une fois, comme toute sortie invalide.
    """
    if not res["ok"] and res.get("http") == 400 and res.get("code") == "json_validate_failed":
        return {**res, "ok": True, "contenu": res.get("failed_generation") or "", "finish_reason": "schema_refuse",
                "usage": {}, "modele_renvoye": None, "system_fingerprint": None}
    return res


def valider_sortie_appel(res, ids_passages):
    """valider_sortie, avec une règle de plus : une sortie refusée par le schéma du service n'est jamais valide."""
    v = valider_sortie(res["contenu"], ids_passages)
    if res.get("finish_reason") == "schema_refuse":
        v["niveau1"], v["niveau2"] = False, False
        v["erreurs"] = ["sortie refusée par le schéma du service (400 json_validate_failed)"] + v["erreurs"]
    return v


def generer_reponse(messages, ids_passages, appeler, dormir=time.sleep, corriger=True):
    """Génère et valide une réponse ; au plus UNE tentative de correction si les niveaux 1–2 échouent.

    appeler(messages) -> résultat au format de appeler_groq. Retour : dict « enregistrement » avec :
      etat : "termine" (sortie valide), "invalide_definitif" (invalide après correction, ou tronquée) ou
             "erreur_recuperable" / "erreur_definitive" (aucune sortie exploitable) ;
      brut_1, validation_1 : sortie BRUTE du premier appel et sa validation (conservées pour D-15) ;
      brut_final, validation_final : après correction éventuelle ; corrige : vrai si une correction a eu lieu ;
      usage (tokens cumulés), latence_s (somme), finish_reason, modele_renvoye, system_fingerprint, entetes, tentatives.
    Une réponse tronquée (finish_reason = "length") n'est ni corrigée ni relancée : elle est invalide.
    """
    res, tentatives = appeler_avec_reprises(lambda: appeler(messages), dormir)
    res = sortie_schema_refusee(res)
    enreg = {"tentatives": tentatives, "corrige": False, "entetes": res.get("entetes", {})}
    if not res["ok"]:
        enreg.update(etat="erreur_recuperable" if erreur_recuperable(res) else "erreur_definitive", erreur=res["erreur"],
                     http=res["http"], latence_s=res["latence_s"], usage={})
        return enreg
    v1 = valider_sortie_appel(res, ids_passages)
    enreg.update(brut_1=res["contenu"], validation_1=v1, finish_reason=res["finish_reason"], usage=res["usage"],
                 latence_s=res["latence_s"], modele_renvoye=res.get("modele_renvoye"),
                 system_fingerprint=res.get("system_fingerprint"), brut_final=res["contenu"], validation_final=v1)
    if res["finish_reason"] == "length":
        enreg["etat"] = "invalide_definitif"
        enreg["motif_invalide"] = "réponse tronquée (plafond de sortie atteint)"
        return enreg
    if v1["niveau1"] and v1["niveau2"]:
        enreg["etat"] = "termine"
        return enreg
    if not corriger:
        enreg["etat"] = "invalide_definitif"
        enreg["motif_invalide"] = "; ".join(v1["erreurs"])
        return enreg
    suite = messages + [{"role": "assistant", "content": res["contenu"]},
                        {"role": "user", "content": CONSIGNE_CORRECTION.format(erreurs="; ".join(v1["erreurs"]))}]
    res2, tent2 = appeler_avec_reprises(lambda: appeler(suite), dormir)
    res2 = sortie_schema_refusee(res2)
    enreg["tentatives"] += tent2
    enreg["corrige"] = True
    if not res2["ok"]:
        enreg.update(etat="erreur_recuperable" if erreur_recuperable(res2) else "erreur_definitive", erreur=res2["erreur"])
        return enreg
    v2 = valider_sortie_appel(res2, ids_passages)
    enreg.update(brut_final=res2["contenu"], validation_final=v2, usage=additionner_usage(res["usage"], res2["usage"]),
                 latence_s=res["latence_s"] + res2["latence_s"], finish_reason=res2["finish_reason"])
    if res2["finish_reason"] == "length" or not (v2["niveau1"] and v2["niveau2"]):
        enreg["etat"] = "invalide_definitif"
        enreg["motif_invalide"] = "tronquée après correction" if res2["finish_reason"] == "length" else "; ".join(v2["erreurs"])
    else:
        enreg["etat"] = "termine"
    return enreg
# --------------------------------------------------------------------------------------------
# 5. Sources affichées : uniquement depuis les métadonnées
# --------------------------------------------------------------------------------------------


def formater_sources(ids_cites, passages):
    """Sources des passages cités, construites depuis les métadonnées (jamais depuis le texte généré).

    Retour : liste de dicts {id, chunk_id, document, titre, fichier, section, pages_imprimees, pages_pdf, texte_affiche}.
    Exemple de texte affiché : « [P1] Rigaux — …, section 2.1.3, p. 16 (PDF 26) ».
    """
    par_id = {p["id"]: p for p in passages}
    sources = []
    for i in sorted(ids_cites, key=lambda x: int(x[1:])):
        p = par_id[i]
        sources.append({"id": i, "chunk_id": p["chunk_id"], "document": p["document"], "titre": p["titre"],
                        "fichier": p["fichier"], "section": p["section"], "pages_imprimees": p["pages_imprimees"],
                        "pages_pdf": p["pages_pdf"],
                        "texte_affiche": f"[{i}] {p['titre']}, section « {p['section']} », p. "
                                         f"{pages_en_texte(p['pages_imprimees'])} (PDF {pages_en_texte(p['pages_pdf'])})"})
    return sources
# --------------------------------------------------------------------------------------------
# 6. Cache expérimental (clé calculable AVANT l'appel) et journal de reprise
# --------------------------------------------------------------------------------------------


def normaliser_question(question):
    """Forme Unicode NFC et espaces extrêmes retirés. La casse n'est PAS modifiée (précision n° 8 de l'étudiante)."""
    return unicodedata.normalize("NFC", question).strip()


def composantes_cle(question, passages, messages, modele, parametres, dependances):
    """Tout ce qui détermine la réponse et qui est connu AVANT l'appel (la clé du cache).

    dependances : {"corpus_sha", "index_sha", "d08_sha", "d15_version", "code_sha", "gabarit_sha"}.
    Les métadonnées connues seulement APRÈS l'appel (system_fingerprint, modèle renvoyé) ne font pas partie de la clé :
    elles sont enregistrées à côté, pour la traçabilité.
    """
    return {"question": normaliser_question(question),
            "contexte": [[p["chunk_id"], sha_texte(p["texte"])] for p in passages],
            "prompt_sha": sha_messages(messages), "modele": modele,
            "parametres": {k: parametres.get(k) for k in sorted(parametres)}, "version_schema": VERSION_SCHEMA,
            **{k: dependances[k] for k in sorted(dependances)}}


def cle_cache(composantes):
    """SHA-256 des composantes (JSON trié) : toute composante modifiée donne une autre clé (invalidation automatique)."""
    return sha_texte(json.dumps(composantes, ensure_ascii=False, sort_keys=True))


def lire_jsonl(chemin):
    """Lignes JSON d'un fichier (liste vide s'il n'existe pas). Une ligne illisible (coupure) est ignorée et comptée."""
    from pathlib import Path
    chemin = Path(chemin)
    if not chemin.exists():
        return []
    lignes = []
    for l in chemin.read_text(encoding="utf-8").splitlines():
        try:
            lignes.append(json.loads(l))
        except json.JSONDecodeError:
            continue
    return lignes


def ajouter_jsonl(chemin, objet):
    """Ajoute une ligne à un fichier JSONL (ajout seul : jamais d'écrasement)."""
    with open(chemin, "a", encoding="utf-8") as f:
        f.write(json.dumps(objet, ensure_ascii=False) + "\n")


class CacheExperimental:
    """Cache des réponses VALIDES (NB07). Une erreur technique, une sortie invalide ou tronquée n'y entre jamais.

    Stockage : un fichier JSONL en ajout seul ; chaque ligne garde la clé, ses composantes en clair et les
    métadonnées d'après l'appel. L'intégration complète dans l'application est faite en NB08.
    """

    def __init__(self, chemin):
        self.chemin = chemin
        self.index = {l["cle"]: l for l in lire_jsonl(chemin)}

    def lire(self, cle):
        """Enregistrement valide pour cette clé, ou None."""
        return self.index.get(cle)

    def ecrire(self, cle, composantes, enreg):
        """Enregistre une réponse seulement si elle est valide (etat = termine)."""
        if enreg.get("etat") != "termine":
            return False
        ligne = {"cle": cle, "composantes": composantes, "enregistrement": enreg,
                 "apres_appel": {"system_fingerprint": enreg.get("system_fingerprint"), "modele_renvoye": enreg.get("modele_renvoye")},
                 "date": time.strftime("%Y-%m-%dT%H:%M:%S")}
        ajouter_jsonl(self.chemin, ligne)
        self.index[cle] = ligne
        return True


class Journal:
    """Journal des expériences (JSONL, ajout seul) pour une reprise autonome sans appel redondant.

    Une expérience = (phase, question, modèle, passe). États :
      « termine »            : sortie valide, résultat définitif -> jamais rejoué ;
      « invalide_definitif » : sortie invalide après correction ou tronquée -> jamais régénérée (précision n° 7) ;
      « erreur_definitive »  : 400/401/403/404 -> pas de reprise automatique dans la même exécution ; rejouée à la
                               relance suivante, une fois la cause corrigée (clé, nom du modèle) : une erreur n'est jamais un résultat ;
      « erreur_recuperable » : 429, 5xx, réseau -> rejoué à la reprise.
    """
    FINAUX = ("termine", "invalide_definitif")

    def __init__(self, chemin):
        self.chemin = chemin
        self.dernier = {}
        for l in lire_jsonl(chemin):
            self.dernier[tuple(l["experience"])] = l

    def etat(self, experience):
        """Dernier état connu de l'expérience (None si jamais lancée)."""
        l = self.dernier.get(tuple(experience))
        return None if l is None else l["etat"]

    def a_faire(self, experience):
        """Vrai si l'expérience doit être (re)lancée : jamais lancée, ou terminée sur une erreur (aucune sortie).

        Seuls « termine » et « invalide_definitif » sont des résultats définitifs, jamais rejoués (précision n° 7).
        """
        return self.etat(experience) not in self.FINAUX

    def enregistrer(self, experience, enreg):
        """Ajoute le résultat d'une expérience (toutes les tentatives restent dans le fichier)."""
        ligne = {"experience": list(experience), "etat": enreg["etat"], "date": time.strftime("%Y-%m-%dT%H:%M:%S"), **enreg}
        ajouter_jsonl(self.chemin, ligne)
        self.dernier[tuple(experience)] = ligne
        return ligne

    def resultat(self, experience):
        """Dernier enregistrement de l'expérience (ou None)."""
        return self.dernier.get(tuple(experience))
