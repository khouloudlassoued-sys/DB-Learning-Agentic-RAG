"""Mise en forme de ce que renvoie answer_question, sans Streamlit et sans réseau.

Ces fonctions ne cherchent pas, ne génèrent pas et n'appellent pas Groq. Elles préparent seulement
l'affichage : texte sûr, sources, tableau de diagnostic, aide en cas d'erreur, historique exportable.
"""
import json
import re

# Plafonds proposés pour l'interface (question trop longue, session exposée par un tunnel).
LONGUEUR_MAX_QUESTION = 1000
PLAFOND_QUESTIONS_SESSION = 30
BUDGET_CARACTERES = 6000

# Préfixe des clés Groq, construit pour ne pas écrire le motif en clair dans le dépôt.
_PREFIXE_CLE_GROQ = "gsk" + "_"

# Balises dont le contenu ne doit pas rester (un script n'est pas du texte à montrer).
_BLOC_RETIRE = re.compile(r"<(script|style)\b[^>]*>.*?</\1>", re.IGNORECASE | re.DOTALL)
_COMMENTAIRE_HTML = re.compile(r"<!--.*?-->", re.DOTALL)
# Une balise commence par une lettre : « a < b » dans du SQL n'est pas une balise.
_BALISE_HTML = re.compile(r"</?[A-Za-z][^>]*>")
_IMAGE_MD = re.compile(r"!\[([^\]]*)\]\([^)]*\)")
_LIEN_MD = re.compile(r"\[([^\]]*)\]\([^)]*\)")

LIBELLES_STATUT = {
    "repondu": {"fr": "Répondu", "en": "Answered"},
    "insuffisant": {"fr": "Information insuffisante", "en": "Insufficient information"},
    "sortie_invalide": {"fr": "Réponse non vérifiable", "en": "Unverifiable answer"},
    "erreur_technique": {"fr": "Service indisponible", "en": "Service unavailable"},
}
COULEURS_STATUT = {
    "repondu": "green",
    "insuffisant": "blue",
    "sortie_invalide": "orange",
    "erreur_technique": "red",
}
COLONNES_CHUNKS = (
    "Passage", "Rang", "Chunk", "Score", "Document", "Section", "Pages", "Caractères", "Cité",
)
MESSAGE_ERREUR = {
    "fr": "Le service de génération ne répond pas pour le moment ; aucune réponse n'est affichée.",
    "en": "The generation service is not responding at the moment; no answer is displayed.",
}
# Clés jamais recopiées dans l'export (en-têtes d'authentification, secrets).
_CLES_SENSIBLES = {"authorization", "proxy-authorization", "cookie", "set-cookie", "groq_api_key", "api_key"}


def nettoyer_markdown(texte):
    """Neutralise images, liens et HTML pour que st.markdown n'aille chercher aucune ressource.

    Objectif : garder listes, tableaux et SQL, qui sont du contenu validé, et retirer ce qui
    pourrait être interprété comme une page ou une instruction.
    Paramètres : texte — réponse déjà choisie par le pipeline (chaîne, ou None).
    Retour : chaîne affichable. Une image devient son seul libellé ; un lien, son seul texte.
    Rôle : dernier filtre avant l'affichage d'une réponse de statut « repondu ».
    """
    if texte is None:
        return ""
    propre = str(texte)
    propre = _COMMENTAIRE_HTML.sub("", propre)
    propre = _BLOC_RETIRE.sub("", propre)
    propre = _IMAGE_MD.sub(lambda m: m.group(1).strip() or "(image)", propre)
    propre = _LIEN_MD.sub(lambda m: m.group(1), propre)
    propre = _BALISE_HTML.sub("", propre)
    return propre


def valider_question(question, nombre_deja, longueur_max=LONGUEUR_MAX_QUESTION, plafond=PLAFOND_QUESTIONS_SESSION):
    """Décide si une question peut partir vers answer_question.

    Objectif : refuser le vide, le dépassement de longueur et le plafond de session avant tout appel.
    Paramètres : question — texte saisi ; nombre_deja — échanges déjà enregistrés dans la session ;
    longueur_max et plafond — constantes de l'interface.
    Retour : (accepte, message). message est None quand la question est acceptée.
    Rôle : garde de saisie, en amont du pipeline.
    """
    if question is None or not str(question).strip():
        return False, "La question est vide."
    if len(str(question)) > longueur_max:
        return False, f"La question dépasse {longueur_max} caractères."
    if nombre_deja >= plafond:
        return False, f"Plafond de {plafond} questions atteint pour cette session."
    return True, None


def sources_a_afficher(resultat):
    """Citations à montrer : une par élément reçu, et aucune si le statut n'est pas « repondu ».

    Objectif : ne jamais inventer une source, ni en montrer quand la réponse n'est pas vérifiée.
    Paramètres : resultat — dict au contrat de answer_question.
    Retour : liste des citations (chaque « texte_affiche » vient des métadonnées déjà renvoyées).
    Rôle : liste des sources sous la réponse.
    """
    if resultat.get("statut") != "repondu":
        return []
    return list(resultat.get("citations") or [])


def _pages(pages):
    """[16, 17] -> « 16-17 » ; [16, 18] -> « 16, 18 » ; vide -> « ? »."""
    if not pages:
        return "?"
    try:
        valeurs = sorted(int(p) for p in pages)
    except (TypeError, ValueError):
        return "?"
    if len(valeurs) > 1 and valeurs == list(range(valeurs[0], valeurs[-1] + 1)):
        return f"{valeurs[0]}-{valeurs[-1]}"
    return ", ".join(str(p) for p in valeurs)


def _score(valeur):
    """Score cosinus sur 4 décimales, ou « — » s'il est absent."""
    if valeur is None:
        return "—"
    try:
        return f"{float(valeur):.4f}"
    except (TypeError, ValueError):
        return "—"


def lignes_chunks(resultat):
    """Tableau de diagnostic : mêmes chunks, même ordre, passages P1…Pn.

    Objectif : montrer exactement resultat["chunks"], et marquer « cité » d'après les chunk_id des citations.
    Paramètres : resultat — dict au contrat de answer_question.
    Retour : liste de dicts (colonnes d'affichage + « texte » brut pour un bloc dépliable).
    Rôle : mode diagnostic, sous la réponse.
    """
    citations = resultat.get("citations") or []
    cites = {c.get("chunk_id") for c in citations}
    lignes = []
    for indice, chunk in enumerate(resultat.get("chunks") or [], start=1):
        texte = chunk.get("texte") or ""
        pages = f"{_pages(chunk.get('pages_imprimees'))} (PDF {_pages(chunk.get('pages_pdf'))})"
        lignes.append({
            "Passage": f"P{indice}",
            "Rang": chunk.get("rang"),
            "Chunk": chunk.get("chunk_id"),
            "Score": _score(chunk.get("score_dense")),
            "Document": chunk.get("document"),
            "Section": chunk.get("section"),
            "Pages": pages,
            "Caractères": len(texte),
            "Cité": "oui" if chunk.get("chunk_id") in cites else "non",
            "texte": texte,
        })
    return lignes


def total_caracteres(chunks):
    """Somme des caractères des chunks transmis (le budget validé est 6 000).

    Paramètres : chunks — liste resultat["chunks"].
    Retour : entier.
    """
    return sum(len(c.get("texte") or "") for c in (chunks or []))


def libelle_statut(statut, langue="fr"):
    """Libellé textuel du badge. La couleur seule ne suffit pas (accessibilité).

    Paramètres : statut — une des quatre valeurs du contrat ; langue — « fr » ou « en ».
    Retour : (libellé, couleur streamlit). Un statut inconnu reste lisible, sans couleur vive.
    """
    libelles = LIBELLES_STATUT.get(statut) or {"fr": str(statut), "en": str(statut)}
    return libelles.get(langue, libelles["fr"]), COULEURS_STATUT.get(statut, "gray")


def message_aide(enregistrement, langue="fr"):
    """Aide lisible selon le code HTTP, sans changer de modèle ni de fournisseur.

    Objectif : expliquer 429, 401/403, 404, 5xx et l'absence de réponse réseau.
    Paramètres : enregistrement — dict avec « http » et « entetes » (retry-after éventuel) ;
    langue — « fr » ou « en ».
    Retour : phrase d'aide. Le modèle qwen/qwen3.8-27b n'est cité que pour signaler son absence (404).
    Rôle : complément de resultat["reponse"] quand le statut est « erreur_technique ».
    """
    http = _http(enregistrement)
    entetes = (enregistrement or {}).get("entetes") or {}
    anglais = langue == "en"
    if http == 429:
        delai = entetes.get("retry-after")
        if delai:
            if anglais:
                return f"Request limit reached. Try again after the given delay (retry-after: {delai})."
            return f"Limite de requêtes atteinte. Réessayez après le délai indiqué (retry-after : {delai})."
        if anglais:
            return "Request limit reached. Try again later."
        return "Limite de requêtes atteinte. Réessayez plus tard."
    if http in (401, 403):
        if anglais:
            return "Key rejected: check GROQ_API_KEY."
        return "Clé refusée : vérifiez GROQ_API_KEY."
    if http == 404:
        if anglais:
            return ("Model qwen/qwen3.8-27b is unavailable (preview model, Groq may withdraw it). "
                    "See the README: revalidate D-09 in NB07 section 11. The application does not switch model.")
        return ("Le modèle qwen/qwen3.8-27b est indisponible (modèle preview, possible retrait par Groq). "
                "Voir le README : revalidation de D-09 en NB07 section 11. L'application ne change pas de modèle.")
    if http is None or http >= 500:
        if anglais:
            return "Service or network unavailable. Try again later."
        return "Service ou réseau indisponible : réessayez plus tard."
    if anglais:
        return f"Technical error (HTTP {http}). The application does not switch model."
    return f"Erreur technique (HTTP {http}). L'application ne change pas de modèle."


def _http(enregistrement):
    """Code HTTP entier, ou None si l'appel n'a pas abouti."""
    if not enregistrement:
        return None
    valeur = enregistrement.get("http")
    if valeur is None or valeur == "":
        return None
    try:
        return int(valeur)
    except (TypeError, ValueError):
        return None


def resultat_exception(exc, langue="fr"):
    """Transforme une exception en résultat affichable, sans message brut (il pourrait contenir un secret).

    Paramètres : exc — exception levée autour de answer_question ; langue — « fr » ou « en ».
    Retour : dict au contrat, statut « erreur_technique », citations vides. Seul le type est conservé.
    Rôle : le pipeline a échoué avant de rendre son contrat ; l'historique garde quand même l'échange.
    """
    return {
        "statut": "erreur_technique",
        "reponse": MESSAGE_ERREUR.get(langue, MESSAGE_ERREUR["fr"]),
        "citations": [],
        "chunks": [],
        "diagnostics": {"erreurs": [type(exc).__name__], "langue_affichage": langue if langue in MESSAGE_ERREUR else "fr"},
        "_enregistrement": {"http": None, "entetes": {}},
    }


def _quota_affichable(entetes):
    """Ne garde que les compteurs de quota et retry-after, jamais l'autorisation."""
    entetes = entetes or {}
    gardes = ("x-ratelimit-remaining-requests", "x-ratelimit-remaining-tokens", "retry-after")
    return {cle: entetes[cle] for cle in gardes if entetes.get(cle) is not None}


def preparer_echange(question, resultat, horodatage):
    """Un échange de session, sans l'enregistrement brut (en-têtes HTTP compris).

    Objectif : de quoi réafficher la discussion, et rien qui ressemble à une clé.
    Paramètres : question — texte saisi ; resultat — retour de answer_question ou resultat_exception ;
    horodatage — chaîne déjà formatée par l'interface.
    Retour : dict {horodatage, question, statut, reponse, citations, chunks, diagnostics}.
    Rôle : élément de st.session_state["historique"].
    """
    diagnostics = dict(resultat.get("diagnostics") or {})
    enregistrement = resultat.get("_enregistrement") or {}
    quota = _quota_affichable(enregistrement.get("entetes"))
    if quota:
        diagnostics["quota"] = quota
    if resultat.get("statut") == "erreur_technique":
        diagnostics["http"] = enregistrement.get("http")
    return {
        "horodatage": horodatage,
        "question": question,
        "statut": resultat.get("statut"),
        "reponse": resultat.get("reponse"),
        "citations": list(resultat.get("citations") or []),
        "chunks": list(resultat.get("chunks") or []),
        "diagnostics": diagnostics,
    }


def ajouter_echange(historique, echange):
    """Ajoute un échange. L'historique reste en mémoire : rien n'est écrit sur le disque ici.

    Paramètres : historique — liste actuelle ; echange — dict préparé.
    Retour : nouvelle liste (l'ancienne n'est pas modifiée).
    """
    return list(historique or []) + [echange]


def effacer_historique(_historique=None):
    """Oublie les échanges de la session. Retour : liste vide."""
    return []


def _valeur_secrete(valeur):
    """Vrai si une chaîne ressemble à une clé ou à un en-tête Bearer."""
    if not isinstance(valeur, str):
        return False
    bas = valeur.lower()
    return _PREFIXE_CLE_GROQ in bas or bas.startswith("bearer ")


def _purger(valeur):
    """Retire clés et jetons, à toute profondeur, avant un export JSON."""
    if isinstance(valeur, dict):
        propre = {}
        for cle, contenu in valeur.items():
            if str(cle).lower().replace("_", "-") in _CLES_SENSIBLES or "authorization" in str(cle).lower():
                continue
            if _valeur_secrete(str(cle)):
                continue
            propre[cle] = _purger(contenu)
        return propre
    if isinstance(valeur, list):
        return [_purger(element) for element in valeur]
    if _valeur_secrete(valeur):
        return "[retiré]"
    return valeur


def exporter_historique(historique):
    """JSON de l'historique, sans clé API et sans en-tête Authorization.

    Paramètres : historique — liste d'échanges de la session.
    Retour : chaîne JSON (indentée, Unicode conservé).
    Rôle : contenu du bouton de téléchargement, jamais un fichier écrit par l'application.
    """
    return json.dumps(_purger(list(historique or [])), ensure_ascii=False, indent=2)


def enregistrement_pour_aide(echange):
    """Reconstitue le minimum utile à message_aide depuis un résultat frais ou un échange stocké.

    Un échange de session n'a pas _enregistrement : le code HTTP et retry-after ont été copiés
    dans diagnostics au moment de preparer_echange.
    """
    if echange.get("_enregistrement") is not None:
        brut = echange.get("_enregistrement") or {}
        return {"http": brut.get("http"), "entetes": brut.get("entetes") or {}}
    diagnostics = echange.get("diagnostics") or {}
    return {"http": diagnostics.get("http"), "entetes": diagnostics.get("quota") or {}}
