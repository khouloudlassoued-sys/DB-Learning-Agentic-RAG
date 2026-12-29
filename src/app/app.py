"""DB Learning AI — Assistant RAG Bases de données (NB08).

Point d'entrée Streamlit. N'appelle que :
  - qa.charger_pipeline / qa.charger_generation / qa.answer_question
  - generation.CacheExperimental
  - app.affichage (mise en forme, validation, historique, export)

Aucune logique RAG ici. Aucun appel direct à Groq.
Règle absolue : src/rag/ n'est jamais modifié par ce fichier.
"""
import datetime
import json
import os
import sys
from pathlib import Path

import streamlit as st

# ---------------------------------------------------------------------------
# 0. Résolution de la racine du projet
# ---------------------------------------------------------------------------
def _racine() -> Path:
    """Remonte depuis src/app/ jusqu'au dossier projet, ou lit PROJECT_ROOT."""
    env = os.environ.get("PROJECT_ROOT")
    if env:
        p = Path(env).resolve()
        if p.is_dir():
            return p
    # src/app/app.py -> src/app -> src -> racine
    return Path(__file__).resolve().parent.parent.parent


RACINE = _racine()

# Ajoute src/ au chemin Python pour que `from rag import ...` fonctionne.
_src = str(RACINE / "src")
if _src not in sys.path:
    sys.path.insert(0, _src)

# ---------------------------------------------------------------------------
# 1. Textes de l'interface (FR / EN)
# ---------------------------------------------------------------------------
_UI = {
    "fr": {
        "titre": "DB Learning AI",
        "sous_titre": "Assistant RAG — Bases de données",
        "description": (
            "Posez une question sur le cours de bases de données. "
            "L'assistant retrouve les passages pertinents dans le corpus "
            "et génère une réponse citée."
        ),
        "pipeline_ok": "Pipeline validé",
        "pipeline_ko": "Pipeline indisponible",
        "sidebar_modele": "Modèle",
        "sidebar_regle": "Règle d'abstention",
        "sidebar_langue": "Langue de l'interface",
        "sidebar_diag": "Mode diagnostic",
        "sidebar_cache": "Contourner le cache",
        "sidebar_effacer": "Effacer l'historique",
        "sidebar_session": "Questions cette session",
        "corpus_titre": "Corpus documentaire",
        "suggestions_titre": "Exemples de questions",
        "saisie_label": "Votre question",
        "saisie_placeholder": "Ex. : Qu'est-ce qu'une clé primaire ?",
        "bouton_envoyer": "Envoyer",
        "generation_en_cours": "Recherche documentaire et génération de la réponse en cours…",
        "sources_titre": "Sources documentaires",
        "diag_titre": "Diagnostics",
        "export_label": "Télécharger l'historique (JSON)",
        "export_nom": "historique_session.json",
        "pied_de_page": (
            "Projet universitaire — pipeline RAG validé (NB07) — "
            "données : corpus CC BY / CC BY-NC-SA"
        ),
        "erreur_racine": "Racine du projet introuvable. Définissez PROJECT_ROOT.",
        "erreur_config_absente": "generation_config.json absent : mode provisoire refusé.",
        "erreur_empreinte": "Empreinte incorrecte pour {}. Pipeline refusé.",
        "erreur_cle_absente": "Clé GROQ_API_KEY absente. Ajoutez-la dans les secrets Streamlit ou la variable d'environnement.",
        "erreur_index": "Index Chroma introuvable ({}).",
        "erreur_embeddings": "Échec du chargement des embeddings : {}.",
        "erreur_provisoire": (
            "Le pipeline a démarré en mode PROVISOIRE "
            "(generation_config.json absent ou empreinte incorrecte). "
            "L'application requiert le mode validé."
        ),
        "question_vide": "La question est vide.",
        "question_trop_longue": "La question dépasse {} caractères.",
        "plafond_atteint": "Plafond de {} questions atteint pour cette session.",
        "cache_hit": "HIT",
        "cache_miss": "MISS",
        "cache_bypass": "CONTOURNÉ",
        "cache_off": "DÉSACTIVÉ",
        "tokens_prompt": "Tokens prompt",
        "tokens_sortie": "Tokens générés",
        "latence": "Latence",
        "cache_statut": "Cache",
        "tentatives": "Tentatives",
        "modele_renvoye": "Modèle renvoyé",
        "score_top1": "Score similarité (top-1)",
        "caracteres_contexte": "Caractères transmis (contexte)",
        "diag_passage": "Passage",
        "diag_rang": "Rang",
        "diag_chunk": "Chunk",
        "diag_score": "Score cosinus",
        "diag_doc": "Document",
        "diag_section": "Section",
        "diag_pages": "Pages",
        "diag_chars": "Caractères",
        "diag_cite": "Cité",
        "non_disponible": "Non disponible",
        "aide_diag": "Aide (erreur HTTP)",
        "cache_note": "⚠ Cache désactivé (plusieurs sessions Streamlit détectées — risque de cohérence).",
    },
    "en": {
        "titre": "DB Learning AI",
        "sous_titre": "RAG Assistant — Databases",
        "description": (
            "Ask a question about the database course. "
            "The assistant retrieves relevant passages from the corpus "
            "and generates a cited answer."
        ),
        "pipeline_ok": "Validated pipeline",
        "pipeline_ko": "Pipeline unavailable",
        "sidebar_modele": "Model",
        "sidebar_regle": "Abstention rule",
        "sidebar_langue": "Interface language",
        "sidebar_diag": "Diagnostic mode",
        "sidebar_cache": "Bypass cache",
        "sidebar_effacer": "Clear history",
        "sidebar_session": "Questions this session",
        "corpus_titre": "Document corpus",
        "suggestions_titre": "Sample questions",
        "saisie_label": "Your question",
        "saisie_placeholder": "E.g.: What is a primary key?",
        "bouton_envoyer": "Send",
        "generation_en_cours": "Retrieving documents and generating answer…",
        "sources_titre": "Document sources",
        "diag_titre": "Diagnostics",
        "export_label": "Download history (JSON)",
        "export_nom": "session_history.json",
        "pied_de_page": (
            "University project — validated RAG pipeline (NB07) — "
            "data: CC BY / CC BY-NC-SA corpus"
        ),
        "erreur_racine": "Project root not found. Set PROJECT_ROOT.",
        "erreur_config_absente": "generation_config.json missing: provisional mode refused.",
        "erreur_empreinte": "Incorrect checksum for {}. Pipeline refused.",
        "erreur_cle_absente": "GROQ_API_KEY missing. Add it to Streamlit secrets or environment variable.",
        "erreur_index": "Chroma index not found ({}).",
        "erreur_embeddings": "Failed to load embeddings: {}.",
        "erreur_provisoire": (
            "Pipeline started in PROVISIONAL mode "
            "(generation_config.json missing or incorrect checksum). "
            "The application requires validated mode."
        ),
        "question_vide": "Question is empty.",
        "question_trop_longue": "Question exceeds {} characters.",
        "plafond_atteint": "Session limit of {} questions reached.",
        "cache_hit": "HIT",
        "cache_miss": "MISS",
        "cache_bypass": "BYPASSED",
        "cache_off": "DISABLED",
        "tokens_prompt": "Prompt tokens",
        "tokens_sortie": "Generated tokens",
        "latence": "Latency",
        "cache_statut": "Cache",
        "tentatives": "Attempts",
        "modele_renvoye": "Model returned",
        "score_top1": "Similarity score (top-1)",
        "caracteres_contexte": "Characters sent (context)",
        "diag_passage": "Passage",
        "diag_rang": "Rank",
        "diag_chunk": "Chunk",
        "diag_score": "Cosine score",
        "diag_doc": "Document",
        "diag_section": "Section",
        "diag_pages": "Pages",
        "diag_chars": "Characters",
        "diag_cite": "Cited",
        "non_disponible": "Not available",
        "aide_diag": "Help (HTTP error)",
        "cache_note": "⚠ Cache disabled (multiple Streamlit sessions detected — consistency risk).",
    },
}

# ---------------------------------------------------------------------------
# 2. Suggestions de questions pédagogiques
# ---------------------------------------------------------------------------
_SUGGESTIONS = {
    "fr": [
        "Quelle est la différence entre une clé primaire et une clé étrangère ?",
        "Comment fonctionne le bloc SELECT-FROM-WHERE en SQL ?",
        "Qu'est-ce qu'une relation dans le modèle relationnel ?",
        "Explique le modèle Entité-Association et son lien avec le modèle relationnel.",
    ],
    "en": [
        "What is the difference between a primary key and a foreign key?",
        "How does the SELECT-FROM-WHERE block work in SQL?",
        "What is a relation in the relational model?",
        "Explain the Entity-Relationship model and its connection to the relational model.",
    ],
}

# ---------------------------------------------------------------------------
# 3. Clé API
# ---------------------------------------------------------------------------
def _lire_cle() -> str | None:
    """Lit GROQ_API_KEY depuis st.secrets ou l'environnement. Ne l'affiche jamais."""
    try:
        cle = st.secrets.get("GROQ_API_KEY") or st.secrets.get("groq_api_key")
        if cle:
            return str(cle).strip()
    except Exception:
        pass
    return os.environ.get("GROQ_API_KEY", "").strip() or None


# ---------------------------------------------------------------------------
# 4. Chargement des ressources (une seule fois par processus Streamlit)
# ---------------------------------------------------------------------------
@st.cache_resource(show_spinner=False)
def _charger_ressources_cached(racine_str: str):
    """Charge pipeline + ressources de génération. Bloque si mode ≠ validé.

    Le cache st.cache_resource est lié au processus Streamlit : index en mémoire
    partagé entre sessions dans le même processus, rechargé si le processus redémarre.
    """
    from pathlib import Path as _Path
    import importlib

    # Imports internes (disponibles une fois sys.path correctement rempli)
    from rag import qa
    from rag import generation as gen

    racine = _Path(racine_str)
    erreurs = []

    # -- Vérification des prérequis ------------------------------------------
    gen_cfg = racine / "data" / "rag" / "generation_config.json"
    if not gen_cfg.exists():
        erreurs.append(("config_absente", str(gen_cfg)))
        return None, erreurs

    chroma_dir = racine / "data" / "rag" / "index" / "chroma_c2"
    if not chroma_dir.exists():
        erreurs.append(("index_absent", str(chroma_dir)))
        return None, erreurs

    cle = _lire_cle()
    if not cle:
        erreurs.append(("cle_absente", None))
        return None, erreurs

    # -- Fonction d'appel Groq -----------------------------------------------
    import requests as _req

    def appeler(messages, modele, parametres):
        """Appel HTTP Groq — même interface qu'en NB07."""
        from rag.generation import appeler_groq
        return appeler_groq(messages, modele, parametres, cle, _req.post)

    # -- Chargement du pipeline ----------------------------------------------
    try:
        pipeline = qa.charger_pipeline(racine)
    except FileNotFoundError as exc:
        erreurs.append(("index_absent", str(exc)))
        return None, erreurs
    except Exception as exc:
        erreurs.append(("embeddings_echec", str(type(exc).__name__)))
        return None, erreurs

    # -- Cache applicatif (N2) -----------------------------------------------
    # Un seul CacheExperimental par processus : l'index est partagé entre sessions
    # via @st.cache_resource. Les écritures sont thread-safe grâce à append-only
    # JSONL + un verrou threading.
    import threading
    _verrou_cache = threading.Lock()

    cache_chemin = racine / "results" / "nb08" / "cache_application.jsonl"
    cache_chemin.parent.mkdir(parents=True, exist_ok=True)

    class _CacheSur(gen.CacheExperimental):
        """Sous-classe sûre pour les écritures concurrentes entre threads Streamlit."""
        def ecrire(self, cle, composantes, enreg):
            with _verrou_cache:
                ok = super().ecrire(cle, composantes, enreg)
            return ok

    cache = _CacheSur(cache_chemin)

    # -- Ressources de génération --------------------------------------------
    ressources, controles = qa.charger_generation(racine, pipeline, appeler, cache=cache)

    # Vérification mode strict
    if ressources.get("mode") != "valide":
        erreurs.append(("mode_provisoire", None))
        return None, erreurs

    # Vérification des empreintes
    echecs = [(nom, detail) for nom, statut, detail in controles if statut == "ERREUR"]
    if echecs:
        erreurs.append(("empreinte", echecs[0][0]))
        return None, erreurs

    return {"ressources": ressources, "controles": controles, "pipeline": pipeline}, erreurs


# ---------------------------------------------------------------------------
# 5. Helpers d'affichage
# ---------------------------------------------------------------------------
def _lire_secret_acces() -> str | None:
    """Lit ACCESS_CODE depuis st.secrets ou l'environnement.

    Retourne None si absent (protection désactivée).
    Ne jamais afficher, journaliser ni exporter cette valeur.
    """
    try:
        code = st.secrets.get("ACCESS_CODE") or st.secrets.get("access_code")
        if code:
            return str(code).strip()
    except Exception:
        pass
    return os.environ.get("ACCESS_CODE", "").strip() or None


_MAX_TENTATIVES = 5  # Blocage après N tentatives incorrectes par session


def _afficher_mur_acces(ui: dict, code_requis: str):
    """Affiche l'écran de saisie du code d'accès (Protection A).

    Bloque après _MAX_TENTATIVES tentatives pour limiter le bruteforce.
    Le code n'est jamais affiché, journalisé ni exporté.
    """
    st.markdown(f'<p class="header-titre">🗄️ {ui["titre"]}</p>', unsafe_allow_html=True)
    st.markdown(f'<p class="header-sous">{ui["sous_titre"]}</p>', unsafe_allow_html=True)
    st.divider()

    tentatives = st.session_state.tentatives_acces
    if tentatives >= _MAX_TENTATIVES:
        msg = ("Trop de tentatives incorrectes. Rechargez la page pour réessayer."
               if ui.get("_langue") != "en" else
               "Too many incorrect attempts. Reload the page to try again.")
        st.error(msg)
        return

    label = "Code d'accès" if ui.get("_langue") != "en" else "Access code"
    info = ("Cette application est protégée. Contactez l'auteur pour obtenir le code."
            if ui.get("_langue") != "en" else
            "This application is protected. Contact the author for the access code.")
    st.info(info)

    with st.form("form_acces", clear_on_submit=True):
        saisi = st.text_input(label, type="password", max_chars=100)
        soumettre = st.form_submit_button(
            "Accéder" if ui.get("_langue") != "en" else "Access"
        )

    if soumettre:
        if saisi and saisi.strip() == code_requis:
            st.session_state.acces_autorise = True
            st.session_state.tentatives_acces = 0
            st.rerun()
        else:
            st.session_state.tentatives_acces += 1
            restantes = _MAX_TENTATIVES - st.session_state.tentatives_acces
            msg = (f"Code incorrect. {restantes} tentative(s) restante(s)."
                   if ui.get("_langue") != "en" else
                   f"Incorrect code. {restantes} attempt(s) remaining.")
            st.error(msg)
def _ui(langue: str) -> dict:
    return _UI.get(langue, _UI["fr"])


def _fmt_valeur(val, unite="", manquant=None, langue="fr") -> str:
    nd = _UI[langue]["non_disponible"]
    if val is None:
        return manquant if manquant is not None else nd
    if isinstance(val, float):
        return f"{val:.3f}{' ' + unite if unite else ''}"
    return f"{val}{' ' + unite if unite else ''}"


def _afficher_sources(citations: list, ui: dict):
    if not citations:
        return
    st.markdown(f"**{ui['sources_titre']}**")
    for c in citations:
        pages_imp = c.get("pages_imprimees") or []
        pages_pdf = c.get("pages_pdf") or []
        p_imp = ", ".join(str(p) for p in sorted(pages_imp)) if pages_imp else "?"
        p_pdf = ", ".join(str(p) for p in sorted(pages_pdf)) if pages_pdf else "?"
        doc = c.get("document") or "?"
        section = c.get("section") or ""
        texte = c.get("texte_affiche") or ""
        badge = f"`{c.get('id', '?')}`"
        st.markdown(
            f"{badge} **{doc}**"
            + (f" — {section}" if section else "")
            + f"  \np. imprimées : **{p_imp}** (PDF : {p_pdf})"
        )
        if texte:
            st.caption(texte[:300] + ("…" if len(texte) > 300 else ""))


def _afficher_diagnostics(diag: dict, chunks: list, echange: dict, ui: dict, langue: str):
    """Tableau de chunks + métriques. N'affiche que des valeurs réelles."""
    nd = ui["non_disponible"]
    # Métriques principales
    col1, col2, col3, col4 = st.columns(4)
    col1.metric(ui["tokens_prompt"], _fmt_valeur(diag.get("tokens_prompt"), manquant=nd))
    col2.metric(ui["tokens_sortie"], _fmt_valeur(diag.get("tokens_sortie"), manquant=nd))
    lat = diag.get("latence_s")
    col3.metric(ui["latence"], f"{lat:.2f} s" if lat is not None else nd)
    cache_val = diag.get("cache", nd)
    cache_libelle = {
        "HIT": ui["cache_hit"], "MISS": ui["cache_miss"],
        "CONTOURNE": ui["cache_bypass"], None: ui["cache_off"],
    }.get(cache_val, str(cache_val))
    col4.metric(ui["cache_statut"], cache_libelle)

    col5, col6, col7 = st.columns(3)
    score_top1 = chunks[0].get("score_dense") if chunks else None
    col5.metric(ui["score_top1"], _fmt_valeur(score_top1, manquant=nd))
    from app.affichage import total_caracteres
    nb_chars = total_caracteres(chunks)
    col6.metric(ui["caracteres_contexte"], str(nb_chars))
    col7.metric(ui["tentatives"], _fmt_valeur(diag.get("tentatives"), manquant=nd))

    # Tableau des chunks
    if chunks:
        from app.affichage import lignes_chunks
        lignes = lignes_chunks({"chunks": chunks, "citations": echange.get("citations", [])})
        import pandas as pd
        colonnes_affichees = ["Passage", "Rang", "Score", "Document", "Section", "Pages", "Caractères", "Cité"]
        df = pd.DataFrame(lignes)[colonnes_affichees] if lignes else pd.DataFrame()
        st.dataframe(df, use_container_width=True, hide_index=True)
        # Textes dépliables
        for ligne in lignes:
            with st.expander(f"{ligne['Passage']} — {ligne['Document']} (cité : {ligne['Cité']})"):
                st.text(ligne.get("texte", ""))

    # Aide en cas d'erreur HTTP
    statut = echange.get("statut")
    if statut == "erreur_technique":
        from app.affichage import message_aide, enregistrement_pour_aide
        enreg_aide = enregistrement_pour_aide(echange)
        aide = message_aide(enreg_aide, langue)
        with st.expander(ui["aide_diag"]):
            st.warning(aide)


def _afficher_echange(echange: dict, ui: dict, langue: str, mode_diag: bool):
    """Affiche un échange (question + réponse + sources + diagnostics)."""
    from app.affichage import nettoyer_markdown, libelle_statut

    statut = echange.get("statut", "erreur_technique")
    libelle, couleur = libelle_statut(statut, langue)

    # Bulle question
    with st.chat_message("user"):
        st.markdown(echange.get("question", ""))

    # Bulle réponse
    with st.chat_message("assistant"):
        # Badge statut
        couleurs_st = {
            "green": "✅", "orange": "⚠️", "blue": "ℹ️", "red": "🔴", "gray": "⬜",
        }
        icone = couleurs_st.get(couleur, "")
        st.markdown(f"{icone} **{libelle}**")

        reponse = echange.get("reponse") or ""
        if statut == "repondu":
            st.markdown(nettoyer_markdown(reponse))
        else:
            st.info(reponse)

        # Sources
        citations = echange.get("citations") or []
        if citations and statut == "repondu":
            _afficher_sources(citations, ui)

        # Diagnostics repliables
        if mode_diag:
            with st.expander(f"🔍 {ui['diag_titre']}"):
                diag = echange.get("diagnostics") or {}
                chunks = echange.get("chunks") or []
                _afficher_diagnostics(diag, chunks, echange, ui, langue)

        # Horodatage
        st.caption(echange.get("horodatage", ""))


# ---------------------------------------------------------------------------
# 6. Application principale
# ---------------------------------------------------------------------------
def main():
    # -- Configuration de la page --------------------------------------------
    st.set_page_config(
        page_title="DB Learning AI",
        page_icon="🗄️",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    # CSS statique chargé depuis src/app/style.css.
    # Path basé sur __file__ : fonctionne quel que soit le répertoire courant
    # (Windows, Colab, lancement depuis la racine ou depuis src/app/).
    _css_path = Path(__file__).resolve().parent / "style.css"
    st.markdown(f"<style>{_css_path.read_text(encoding='utf-8')}</style>",
                unsafe_allow_html=True)

    # -- Initialisation de session_state -------------------------------------
    if "historique" not in st.session_state:
        st.session_state.historique = []
    if "en_cours" not in st.session_state:
        st.session_state.en_cours = False
    if "langue" not in st.session_state:
        st.session_state.langue = "fr"
    if "question_en_attente" not in st.session_state:
        st.session_state.question_en_attente = None
    # Protection A — code d'accès
    if "acces_autorise" not in st.session_state:
        st.session_state.acces_autorise = False
    if "tentatives_acces" not in st.session_state:
        st.session_state.tentatives_acces = 0

    langue = st.session_state.langue
    ui = _ui(langue)

    # -- Protection A : code d'accès -----------------------------------------
    # Vérifié AVANT le chargement du pipeline (ressources lourdes).
    # ACCESS_CODE lu depuis les secrets Streamlit ou la variable d'environnement.
    # Absent = protection désactivée (développement local sans secret configuré).
    _code_requis = _lire_secret_acces()
    if _code_requis and not st.session_state.acces_autorise:
        _afficher_mur_acces(ui, _code_requis)
        st.stop()

    # -- Barre latérale ------------------------------------------------------
    with st.sidebar:
        # Sélecteur de langue
        langue_choisie = st.selectbox(
            ui["sidebar_langue"],
            options=["fr", "en"],
            index=0 if langue == "fr" else 1,
            key="select_langue",
        )
        if langue_choisie != langue:
            st.session_state.langue = langue_choisie
            st.rerun()
        langue = st.session_state.langue
        ui = _ui(langue)

        st.divider()

        # Chargement du pipeline (spinner dans la sidebar)
        with st.spinner("Chargement du pipeline…" if langue == "fr" else "Loading pipeline…"):
            charge, erreurs = _charger_ressources_cached(str(RACINE))

        # Indicateur de disponibilité
        if charge is not None:
            st.markdown(f'<span class="statut-valide">🟢 {ui["pipeline_ok"]}</span>', unsafe_allow_html=True)
            ressources = charge["ressources"]
            st.caption(f"{ui['sidebar_modele']} : `{ressources.get('modele', '?')}`")
            regle = ressources.get("regle_d15", {})
            st.caption(f"{ui['sidebar_regle']} : {regle.get('strategie', '?')}")
        else:
            st.markdown(f'<span class="statut-ko">🔴 {ui["pipeline_ko"]}</span>', unsafe_allow_html=True)

        st.divider()

        mode_diag = st.checkbox(ui["sidebar_diag"], value=False, key="mode_diag")
        contourner_cache = st.checkbox(ui["sidebar_cache"], value=False, key="contourner_cache")

        st.divider()

        nb_q = len(st.session_state.historique)
        st.caption(f"{ui['sidebar_session']} : **{nb_q}**")

        if st.button(ui["sidebar_effacer"], use_container_width=True):
            from app.affichage import effacer_historique
            st.session_state.historique = effacer_historique()
            st.rerun()

    # -- En-tête principal ---------------------------------------------------
    st.markdown(f'<p class="header-titre">🗄️ {ui["titre"]}</p>', unsafe_allow_html=True)
    st.markdown(f'<p class="header-sous">{ui["sous_titre"]}</p>', unsafe_allow_html=True)
    st.markdown(ui["description"])

    # -- Blocage si pipeline indisponible ------------------------------------
    if charge is None:
        for code, detail in erreurs:
            if code == "config_absente":
                st.error(ui["erreur_config_absente"])
            elif code == "index_absent":
                st.error(ui["erreur_index"].format(detail or ""))
            elif code == "cle_absente":
                st.error(ui["erreur_cle_absente"])
            elif code == "empreinte":
                st.error(ui["erreur_empreinte"].format(detail or ""))
            elif code == "mode_provisoire":
                st.error(ui["erreur_provisoire"])
            elif code == "embeddings_echec":
                st.error(ui["erreur_embeddings"].format(detail or ""))
            else:
                st.error(f"Erreur : {code}")
        st.stop()

    ressources = charge["ressources"]

    # -- Corpus documentaire -------------------------------------------------
    with st.expander(f"📚 {ui['corpus_titre']}", expanded=False):
        corpus_path = RACINE / "data" / "rag" / "corpus_rag.json"
        if corpus_path.exists():
            corpus = json.loads(corpus_path.read_text(encoding="utf-8"))
            docs = corpus.get("documents", {})
            sources = corpus.get("sources", {})
            # Sources bibliographiques
            for src_id, src_info in sources.items():
                st.markdown(
                    f"**{src_info.get('titre', src_id)}**  \n"
                    f"*{src_info.get('auteur', '')}* — "
                    f"[{src_info.get('url', '')}]({src_info.get('url', '')}) — "
                    f"{src_info.get('licence', '')}"
                )
            st.divider()
            # Sections indexées
            cols = st.columns(2)
            for i, (doc_id, doc) in enumerate(docs.items()):
                with cols[i % 2]:
                    st.markdown(
                        f"**{doc.get('titre', doc_id)}**  \n"
                        f"{doc.get('nb_chunks', '?')} chunks"
                    )

    # -- Historique ----------------------------------------------------------
    for echange in st.session_state.historique:
        _afficher_echange(echange, ui, langue, mode_diag)

    # -- Suggestions de questions --------------------------------------------
    suggestions = _SUGGESTIONS.get(langue, _SUGGESTIONS["fr"])
    if not st.session_state.historique:
        st.markdown(f"**{ui['suggestions_titre']}**")
        cols = st.columns(2)
        for i, sugg in enumerate(suggestions):
            if cols[i % 2].button(sugg, key=f"sugg_{i}_{langue}", use_container_width=True):
                st.session_state.question_en_attente = sugg
                st.rerun()

    # -- Zone de saisie ------------------------------------------------------
    # Protection C : détecter un 429 sur le dernier échange pour désactiver temporairement.
    _dernier_429 = False
    _retry_after = None
    if st.session_state.historique:
        _dernier = st.session_state.historique[-1]
        if _dernier.get("statut") == "erreur_technique":
            from app.affichage import enregistrement_pour_aide
            _enreg = enregistrement_pour_aide(_dernier)
            if _enreg.get("http") == 429:
                _dernier_429 = True
                _retry_after = (_enreg.get("entetes") or {}).get("retry-after")

    with st.form("form_question", clear_on_submit=True):
        question_saisie = st.text_area(
            ui["saisie_label"],
            placeholder=ui["saisie_placeholder"],
            height=80,
            max_chars=1000,
            key="saisie_question",
            disabled=_dernier_429,
        )
        envoyer = st.form_submit_button(
            ui["bouton_envoyer"],
            use_container_width=True,
            disabled=_dernier_429,
        )

    if _dernier_429:
        from app.affichage import message_aide, enregistrement_pour_aide
        _enreg = enregistrement_pour_aide(st.session_state.historique[-1])
        st.warning(message_aide(_enreg, langue))

    # Récupération de la question (saisie ou suggestion cliquée)
    question_a_traiter = None
    if envoyer and question_saisie and question_saisie.strip():
        question_a_traiter = question_saisie.strip()
    elif st.session_state.question_en_attente:
        question_a_traiter = st.session_state.question_en_attente
        st.session_state.question_en_attente = None

    # -- Traitement ----------------------------------------------------------
    if question_a_traiter and not st.session_state.en_cours:
        from app.affichage import (
            valider_question, preparer_echange, ajouter_echange,
            resultat_exception
        )

        # Validation locale avant appel
        accepte, msg_refus = valider_question(
            question_a_traiter,
            len(st.session_state.historique),
        )
        if not accepte:
            st.warning(msg_refus)
        else:
            st.session_state.en_cours = True
            horodatage = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            with st.spinner(ui["generation_en_cours"]):
                try:
                    from rag import qa as _qa
                    resultat = _qa.answer_question(
                        question_a_traiter,
                        langue=langue,
                        ressources=ressources,
                        contourner_cache=st.session_state.get("contourner_cache", False),
                    )
                except Exception as exc:
                    from app.affichage import resultat_exception as _re
                    resultat = _re(exc, langue)
                finally:
                    st.session_state.en_cours = False

            echange = preparer_echange(question_a_traiter, resultat, horodatage)
            st.session_state.historique = ajouter_echange(st.session_state.historique, echange)
            st.rerun()

    # -- Export de l'historique ----------------------------------------------
    if st.session_state.historique:
        from app.affichage import exporter_historique
        st.download_button(
            label=ui["export_label"],
            data=exporter_historique(st.session_state.historique),
            file_name=ui["export_nom"],
            mime="application/json",
        )

    # -- Pied de page --------------------------------------------------------
    st.markdown(f'<p class="pied">{ui["pied_de_page"]}</p>', unsafe_allow_html=True)


if __name__ == "__main__":
    main()
