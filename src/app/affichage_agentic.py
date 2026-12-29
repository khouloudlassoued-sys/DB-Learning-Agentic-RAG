"""Mise en forme du résultat de AgentDBLearning.repondre(), sans Streamlit, sans réseau et sans LLM.

Complète app.affichage (interface du RAG), dont les fonctions de nettoyage, d'aide et d'export sont réutilisées telles quelles.
"""
import re

from agentic.llm import sans_secret
from app.affichage import _pages, exporter_historique, message_aide, nettoyer_markdown

STATUTS = {                                               # statut de l'agent -> libellés et couleur du badge
    "repondu": ("Répondu", "Answered", "green"),
    "partiel": ("Réponse partielle", "Partial answer", "orange"),
    "insuffisant": ("Information insuffisante", "Insufficient information", "blue"),
    "hors_perimetre": ("Hors périmètre", "Out of scope", "gray"),
    "conversation": ("Conversation", "Conversation", "gray"),
    "erreur": ("Service indisponible", "Service unavailable", "red"),
}
SOURCES = {"documents": ("Documents du cours", "Course documents"), "sql": ("Base de suivi (SQL)", "Learning database (SQL)"),
           "web": ("Web, documentation officielle", "Web, official documentation")}
AGENTS = {"agent_documents": ("Agent Documents", "Documents agent"), "agent_sql": ("Agent SQL", "SQL agent"),
          "agent_web": ("Agent Web", "Web agent"), "superviseur": ("Superviseur", "Supervisor")}          # Multi-Agent, S4
RESULTATS = {"ok": ("résultat reçu", "result received"), "vide": ("aucun résultat", "no result"), "erreur": ("échec", "failed"),
             "refuse": ("refusé par un garde-fou", "blocked by a guardrail")}
PROBLEMES = {"aucun": ("réponse acceptée", "answer accepted"), "non_verifie": ("Critic indisponible, contrôles Python réussis",
             "Critic unavailable, Python checks passed"), "forme": ("défaut de citation ou de forme", "citation or format issue"),
             "non_soutenu": ("affirmation non soutenue par une preuve", "claim not supported by evidence"),
             "incomplet": ("réponse incomplète", "incomplete answer"), "hors_sujet": ("réponse hors sujet", "off-topic answer")}
ACTIONS = {"publier": ("publiée", "published"), "corriger": ("correction demandée à l'agent", "correction requested"),
           "limiter": ("publiée avec réserve, ou abstention", "published with a warning, or withheld")}
METRIQUES = ("nb_appels_llm", "nb_appels_outils", "nb_corrections", "tokens_entree", "tokens_sortie", "duree_s", "attente_quota_s")
_CODE = re.compile(r"(```.*?```|`[^`\n]*`)", re.DOTALL)
_ID = re.compile(r"\[((?:[DSW][\w-]*\d\w*)(?:\s*,\s*[DSW][\w-]*)*)\]")


def _choix(table, cle, langue):
    valeurs = table.get(cle)
    return valeurs[langue == "en"] if valeurs else str(cle)


def badge(statut, langue="fr"):
    """(libellé, couleur). Le libellé suffit : la couleur n'est jamais la seule information."""
    return _choix(STATUTS, statut, langue), STATUTS.get(statut, ("", "", "gray"))[2]


def nom_source(source, langue="fr"):
    return _choix(SOURCES, source, langue)


def nom_agent(agent, langue="fr"):
    return _choix(AGENTS, agent, langue)


def texte_reponse(reponse):
    """Réponse affichable : HTML, images et liens neutralisés (fonction du RAG), « $ » protégé, citations en évidence."""
    morceaux = _CODE.split(nettoyer_markdown(reponse))
    morceaux[::2] = [_ID.sub(r"**[\1]**", m.replace("$", r"\$")) for m in morceaux[::2]]
    return "".join(morceaux)


def texte_simple(texte):
    """Titre ou extrait venu d'une source : aucun caractère n'est interprété comme du Markdown."""
    return re.sub(r"([\\`*_\[\]#$~|<>])", r"\\\1", nettoyer_markdown(texte)).replace("\n", " ")


# ------------------------------------------------------------------ sources
def grouper(sources):
    """{source: preuves}, dans l'ordre des citations : un seul titre par source."""
    groupes = {}
    for s in sources:
        groupes.setdefault(s["source"], []).append(s)
    return groupes


def citation_document(source):
    """Preuve Documents -> titre, section, pages et début du passage, comme dans l'interface du RAG."""
    m = source["metadonnees"]
    extrait = source["texte"].partition("\n")[2] or source["texte"]       # la première ligne répète le titre et les pages
    return {"id": source["id"], "document": texte_simple(m.get("titre") or "?"), "section": texte_simple(m.get("section") or ""),
            "pages_imprimees": _pages(m.get("pages_imprimees")), "pages_pdf": _pages(m.get("pages_pdf")),
            "extrait": texte_simple(extrait[:300]) + ("…" if len(extrait) > 300 else "")}


def tableau_sql(source):
    """(colonnes, lignes) du résultat SQL. Les noms répétés sont numérotés : un tableau exige des noms uniques."""
    colonnes, vues = [], {}
    for nom in source["metadonnees"].get("colonnes") or []:
        vues[nom] = vues.get(nom, 0) + 1
        colonnes.append(nom if vues[nom] == 1 else f"{nom} ({vues[nom]})")
    return colonnes, [list(l) for l in source["metadonnees"].get("lignes") or []]


def page_web(source, langue="fr"):
    """Titre, adresse et précisions d'une page. La version affichée est celle du contenu lu, pas celle de l'adresse."""
    m, anglais = source["metadonnees"], langue == "en"
    url, version = m.get("url") or "", m.get("version")
    details = [m.get("domaine")]
    if version:
        details.append(f"version {version}")
    if m.get("developpement"):
        details.append("development version" if anglais else "version de développement")
    if m.get("date_publication"):
        details.append(("published or updated on " if anglais else "publiée ou mise à jour le ") + m["date_publication"])
    if m.get("date_consultation"):
        details.append(("accessed on " if anglais else "consultée le ") + m["date_consultation"])
    dans_url = re.search(r"/v?(\d+\.\d+)(?:/|$)", url)
    alerte = ""
    if version and dans_url and re.match(r"\d", version) and dans_url.group(1) != version:
        alerte = (f"The address contains {dans_url.group(1)}, but the page read is version {version}." if anglais else
                  f"L'adresse contient {dans_url.group(1)}, mais la page lue est la version {version}.")
    return {"titre": texte_simple(m.get("titre") or url), "url": url.replace("(", "%28").replace(")", "%29"),
            "adresse": texte_simple(url), "details": ", ".join(d for d in details if d), "alerte": alerte,
            "contenu_suspect": bool(m.get("alerte_injection")), "extrait": texte_simple(source["texte"].partition("\n")[2])}


# ------------------------------------------------------------------ déroulement
def etape_terminee(evenement, langue="fr"):
    """Événement de la trace -> phrase courte, ou None si l'utilisateur n'a pas besoin de le voir."""
    e, anglais = evenement, langue == "en"
    sep = ":" if anglais else "\u00a0:"
    if e.get("outil") in AGENTS and e["statut"] != "refuse":
        return None                                       # mission S4 : déjà décrite par la délégation et le compte rendu
    if e["type"] == "llm" and e["statut"] == "ok" and e["outils_demandes"] and e["outils_demandes"][0] in AGENTS:
        nom = nom_agent(e["outils_demandes"][0], langue)
        return f"Supervisor: mission given to the {nom}" if anglais else f"Superviseur\u00a0: mission confiée à l'{nom[0].lower() + nom[1:]}"
    if e["type"] == "compte_rendu":
        n, m = len(e["ids_transmis"]), len(e["ids_ecartes"])
        detail = f"{n} evidence item(s) sent, {m} discarded" if anglais else f"{n} preuve(s) transmise(s), {m} écartée(s)"
        return f"{nom_agent(e['agent'], langue)}, {'report' if anglais else 'compte rendu'}{sep} {detail}"
    if e["type"] == "recherche":
        return f"{nom_agent(e['agent'], langue)}, {'search' if anglais else 'recherche'}{sep} {_choix(RESULTATS, e['statut'], langue)}"
    if e["type"] == "outil":
        texte = f"{nom_source(e['source'], langue)}{sep} {_choix(RESULTATS, e['statut'], langue)}"
        if e["statut"] == "ok":
            n = len(e["ids_preuves"])
            texte += f" ({n} {'evidence item' if anglais else 'preuve'}{'s' if n > 1 else ''})"
        return texte
    if e["type"] == "verification":
        return f"{'Verification' if anglais else 'Vérification'}{sep} {_choix(PROBLEMES, e['probleme'], langue)}, {_choix(ACTIONS, e['action'], langue)}"
    if e["type"] == "llm" and e["statut"] == "erreur":
        return "The language model call was stopped" if anglais else "Appel au modèle arrêté"
    return None


def etape_suivante(evenement, langue="fr"):
    """Ce que l'agent fait juste après cet événement."""
    e, anglais = evenement, langue == "en"
    if e["type"] == "llm" and e["statut"] == "ok":
        if e["role"] in AGENTS or e["outils_demandes"] and e["outils_demandes"][0] in AGENTS:
            nom = nom_agent(e["role"] if e["role"] in AGENTS else e["outils_demandes"][0], langue)
            return f"{nom}: working on its mission…" if anglais else f"{nom} : mission en cours…"
        if e["outils_demandes"]:
            noms = {"search_documents": "documents", "query_sql": "sql", "search_web": "web"}
            cible = nom_source(noms.get(e["outils_demandes"][0]), langue)
            return f"Searching: {cible}…" if anglais else f"Recherche en cours : {cible}…"
        if e["role"] != "critic":
            return "Checking the answer and its citations…" if anglais else "Vérification de la réponse et des citations…"
    if e["type"] == "outil":
        return "Analysing the result…" if anglais else "Analyse du résultat…"
    if e["type"] == "verification" and e["action"] == "corriger":
        return "Correcting the answer…" if anglais else "Correction de la réponse…"
    if e["type"] == "entree":
        return "Choosing the next action…" if anglais else "Choix de la prochaine action…"
    return None


def lignes_trace(evenements, langue="fr"):
    """Tableau du mode diagnostic : une ligne par événement."""
    lignes = []
    for e in evenements:
        if e["type"] == "llm":
            detail = e.get("erreur") or ", ".join(e["outils_demandes"]) or ("verdict" if e["role"] == "critic" else "rédaction")
        elif e["type"] == "outil":
            detail = e["arguments"]["query"]
        elif e["type"] == "verification":
            detail = f"{e['origine']} : {e['probleme']}, {e['action']}" + (f" ({e['retour']})" if e["retour"] else "")
        elif e["type"] in ("recherche", "compte_rendu"):              # spécialistes du Multi-Agent
            detail = e["requete"] if e["type"] == "recherche" else f"preuves transmises : {', '.join(e['ids_transmis']) or 'aucune'}"
        else:
            detail = e.get("arret") or ""
        lignes.append({"Étape": e["etape"], "Type": e["type"], "Rôle ou outil": e.get("role") or e.get("agent") or e.get("outil") or "",
                       "Statut": e.get("statut") or "", "Détail": detail,
                       "Tokens": str(e["tokens_entree"] + e["tokens_sortie"]) if "tokens_entree" in e else "",
                       "Durée (s)": str(e.get("duree_s", "")), "Attente quota (s)": str(e.get("attente_quota_s", ""))})
    return lignes


def lignes_missions(echange, langue="fr"):
    """Délégations du Multi-Agent, puis le superviseur : qui a fait quoi, avec quelles preuves et à quel coût."""
    titres = (("Agent", "Mission", "Searches", "Evidence sent", "Model calls", "Tokens") if langue == "en" else
              ("Agent", "Mission", "Recherches", "Preuves transmises", "Appels au modèle", "Tokens"))
    lignes = [(nom_agent(m["agent"], langue), m["mission"], str(len(m["recherches"])), ", ".join(m.get("ids_transmis", [])) or "0", m["appels_llm"], m["tokens"])
              for m in echange["missions"]]
    s = echange["par_agent"]["superviseur"]
    lignes.append((nom_agent("superviseur", langue), "Delegation, writing, verification" if langue == "en" else "Délégation, rédaction, vérification",
                   "", "", s["appels_llm"], s["tokens"]))
    return [dict(zip(titres, ligne)) for ligne in lignes]


def bilan(echange, langue="fr"):
    """Une ligne sous la réponse : architecture, coût, durée et vérification."""
    anglais = langue == "en"
    tokens = f"{echange['tokens_entree'] + echange['tokens_sortie']:,}".replace(",", "," if anglais else " ")
    duree = f"{echange['duree_s']:.1f}" if anglais else f"{echange['duree_s']:.1f}".replace(".", ",")
    morceaux = [echange["architecture"], f"{echange['nb_appels_llm']} {'model call(s)' if anglais else 'appel(s) au modèle'}", f"{tokens} tokens", f"{duree} s"]
    if echange["verdict"]:
        morceaux.append(f"{'verification' if anglais else 'vérification'}{': ' if anglais else ' : '}{_choix(PROBLEMES, echange['verdict']['probleme'], langue)}")
    morceaux.append(f"{echange['nb_corrections']} correction(s)")
    return " | ".join(morceaux)


def lignes_preuves(echange):
    """Toutes les preuves reçues par le LLM, citées ou non."""
    cites = {s["id"] for s in echange["sources"]}
    return [{"Preuve": p["id"], "Source": p["source"], "Titre ou requête": p["metadonnees"].get("titre") or p["requete"],
             "Pages": _pages(p["metadonnees"].get("pages_imprimees")) if p["source"] == "documents" else "",
             "Score": f"{p['metadonnees']['score']:.3f}" if p["metadonnees"].get("score") is not None else "", "Caractères": len(p["texte"]), "Citée": "oui" if p["id"] in cites else "non"}
            for p in echange["preuves_recues"]]


# ------------------------------------------------------------------ erreurs
def aide_arret(echange, langue="fr"):
    """Explication d'un arrêt anticipé, avec le délai annoncé par Groq s'il est connu. Chaîne vide si tout va bien."""
    arret, anglais = echange.get("arret"), langue == "en"
    detail = sans_secret((echange.get("erreurs") or [""])[-1])
    if arret == "quota":
        delai = re.search(r"try again in ((?:\d+(?:\.\d+)?(?:ms|[hms]))+)", detail)
        if delai:
            return (f"Groq asks to wait {delai.group(1)}. Nothing is lost: ask the question again after this delay." if anglais else
                    f"Groq demande d'attendre {delai.group(1)}. Rien n'est perdu : reposez la question après ce délai.")
        if "24 h" in detail:
            return ("The daily safety threshold (90 % of the Groq quota) is reached. The quota frees up gradually over 24 hours." if anglais else
                    "Le seuil de sécurité du jour (90 % du quota Groq) est atteint. Le quota se libère peu à peu sur 24 heures.")
        return message_aide({"http": 429}, langue)
    if arret == "llm":
        code = re.search(r"Groq (\d{3})", detail)
        return message_aide({"http": int(code.group(1)) if code else None}, langue)
    if arret == "budget" and echange["statut"] != "repondu":
        return ("The limit set for one question was reached. Ask a shorter question, or one part at a time." if anglais else
                "La limite fixée pour une question est atteinte. Posez une question plus courte, ou une partie à la fois.")
    return ""


# ------------------------------------------------------------------ historique
def preparer_echange(question, resultat, evenements, horodatage):
    """Échange conservé dans la session : de quoi réafficher la réponse, ses sources et son déroulement."""
    champs = ("statut", "reponse", "appels", "verdict", "erreurs", "arret", "sources", "preuves_recues", "conversation", "execution",
              *METRIQUES)
    multi = {c: resultat[c] for c in ("missions", "par_agent") if c in resultat}                # Multi-Agent seulement
    return {"horodatage": horodatage, "question": question, **{c: resultat[c] for c in champs}, **multi, "trace": list(evenements)}


def echange_exception(question, exc, langue, horodatage):
    """L'agent a échoué avant de rendre un résultat. Seul le type est gardé : le message brut pourrait contenir un secret."""
    from app.affichage import resultat_exception
    vide = {c: 0 for c in METRIQUES} | {c: [] for c in ("appels", "sources", "preuves_recues")}
    return preparer_echange(question, vide | {"statut": "erreur", "reponse": resultat_exception(exc, langue)["reponse"], "verdict": {},
                                              "erreurs": [type(exc).__name__], "arret": "", "conversation": "", "execution": ""}, [], horodatage)


def exporter(historique):
    """JSON téléchargeable, sans clé API ni identifiant d'organisation."""
    return sans_secret(exporter_historique(historique))
