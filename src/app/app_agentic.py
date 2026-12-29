"""DB Learning AI : interface Streamlit. Un sélecteur propose les cinq architectures, S0 à S4 ; sans lui, c'est la page de P6 (S2).

    python scripts/lancer_interface.py                 # Groq et Tavily réels
    python scripts/lancer_interface.py --simulation    # gratuit : sans clé, sans quota, sans modèle à télécharger
    python scripts/lancer_interface.py --p6            # page de P6, sans sélecteur

Réutilise l'interface du RAG (app.app et app.affichage : textes, style, sources documentaires, code d'accès, export) et le moteur
de P5 (AgentDBLearning.repondre). Aucune logique d'agent ici.
"""
import datetime
import math
import sys
import threading
import time
import uuid
from pathlib import Path

import pandas as pd
import streamlit as st
from dotenv import load_dotenv
from streamlit.runtime.scriptrunner import add_script_run_ctx, get_script_run_ctx

RACINE = Path(__file__).resolve().parents[2]
if sys.path[0] != str(RACINE / "src"):                    # « app » doit désigner le paquet src/app, pas le fichier app.py voisin
    sys.path.insert(0, str(RACINE / "src"))
load_dotenv(RACINE / ".env")

from agentic import config  # noqa: E402
from app import affichage as rag  # noqa: E402
from app import affichage_agentic as aff  # noqa: E402
from app import app as interface_rag  # noqa: E402
from app import architectures as arch  # noqa: E402
from app import ressources_agentic as res  # noqa: E402

PAUSE_DOUBLE_CLIC_S = 0.4
TEXTES = {
    "fr": {
        "_langue": "fr", "sep": "\u00a0:", "pages": "p. {} (PDF : {})",
        "sous_titre": "Assistant Agentic RAG : cours, base de suivi et Web",
        "description": ("Posez une question sur les bases de données. L'agent choisit ses sources, enchaîne les recherches, "
                        "vérifie sa réponse et cite ses preuves."),
        "simulation": "Mode simulation : réponses écrites à l'avance, aucun appel à Groq ni à Tavily. Seule la base SQL est réelle.",
        "sources_etat": "Sources disponibles", "disponible": "disponible", "indisponible": "indisponible", "simulee": "simulé",
        "chargement": "Chargement du modèle d'embeddings et de l'index (plus long au premier lancement)…",
        "docs_absents": ("Documents du cours indisponibles ({}). L'agent répond avec la base SQL et le Web. "
                         "Installation des données : docs/P6.md."),
        "web_absent": "Recherche Web indisponible : ajoutez TAVILY_API_KEY dans le fichier .env.",
        "cle_absente": ("Clé GROQ_API_KEY absente. Ajoutez-la dans le fichier .env, puis relancez l'interface. "
                        "Pour l'essayer sans clé : python scripts/lancer_interface.py --simulation"),
        "quota_titre": "Quota Groq, 24 dernières heures", "quota_tokens": "{} / {} tokens", "quota_requetes": "{} / {} requêtes",
        "quota_note": "Compté sur cet ordinateur seulement. Arrêt automatique à 90\u00a0%.",
        "nouvelle": "Nouvelle conversation", "nouvelle_aide": "Efface l'historique et la mémoire de l'agent.",
        "memoire": "Mémoire : les {} derniers échanges",
        "en_cours": "L'agent travaille…", "attente": "Limite par minute de Groq : reprise automatique dans {} s. Les recherches faites sont conservées.",
        "termine": "Terminé", "patience": "Une réponse prend de quelques secondes à quelques minutes, selon le quota par minute de Groq.",
        "deroulement": "Déroulement : {} recherche(s), {} appel(s) au modèle", "requete": "Requête", "aucune": "Aucune recherche.",
        "sources_titre": "Sources citées", "sql_requete": "Voir la requête SQL", "sql_tronque": "Résultat limité aux premières lignes.",
        "suspect": "Un passage de cette page ressemblait à un ordre donné au modèle : il a été retiré.",
        "appels": "Appels au modèle", "outils": "Recherches", "corrections": "Corrections", "duree": "Durée hors attente",
        "attente_quota": "Attente de quota", "entree": "Tokens d'entrée", "sortie": "Tokens de sortie",
        "trace": "Trace", "preuves": "Preuves reçues par le modèle", "reposer": "Reposer la question", "interrompre": "Interrompre",
        "interrompue": "La question précédente a été interrompue. Une nouvelle conversation a été ouverte dans la mémoire de l'agent.",
        "architecture": "Architecture", "sans_memoire": "Sans mémoire : chaque question est indépendante.",
        "architecture_aide": "Chaque architecture garde sa propre conversation et sa propre mémoire.",
        "cours_requis": "Cette architecture utilise seulement les documents du cours, qui sont indisponibles ({}). Installation des données : docs/P6.md.",
        "mcp": " via MCP", "mcp_absent": "Serveur MCP indisponible : {}. Choisissez une autre architecture, ou réessayez.", "reessayer": "Réessayer",
        "missions": "Délégations du superviseur",
        "placeholder": "Votre question",
        "pied_de_page": "Projet universitaire. Corpus : P. Rigaux (CC BY-NC-SA 4.0), A. Watt et N. Eng (CC BY 4.0). Une réponse peut contenir des erreurs : vérifiez les sources.",
    },
    "en": {
        "_langue": "en", "sep": ":", "pages": "p. {} (PDF: {})",
        "sous_titre": "Agentic RAG assistant: course, learning database and Web",
        "description": ("Ask a question about databases. The agent chooses its sources, chains searches, "
                        "checks its answer and cites its evidence."),
        "simulation": "Simulation mode: pre-written answers, no call to Groq or Tavily. Only the SQL database is real.",
        "sources_etat": "Available sources", "disponible": "available", "indisponible": "unavailable", "simulee": "simulated",
        "chargement": "Loading the embedding model and the index (longer the first time)…",
        "docs_absents": "Course documents unavailable ({}). The agent answers with the SQL database and the Web. Data setup: docs/P6.md.",
        "web_absent": "Web search unavailable: add TAVILY_API_KEY to the .env file.",
        "cle_absente": ("GROQ_API_KEY is missing. Add it to the .env file, then restart the interface. "
                        "To try it without a key: python scripts/lancer_interface.py --simulation"),
        "quota_titre": "Groq quota, last 24 hours", "quota_tokens": "{} / {} tokens", "quota_requetes": "{} / {} requests",
        "quota_note": "Counted on this computer only. Automatic stop at 90%.",
        "nouvelle": "New conversation", "nouvelle_aide": "Clears the history and the agent's memory.",
        "memoire": "Memory: the last {} exchanges",
        "en_cours": "The agent is working…", "attente": "Groq per-minute limit: resuming automatically in {} s. Completed searches are kept.",
        "termine": "Done", "patience": "An answer takes from a few seconds to a few minutes, depending on Groq's per-minute quota.",
        "deroulement": "Steps: {} search(es), {} model call(s)", "requete": "Query", "aucune": "No search.",
        "sources_titre": "Cited sources", "sql_requete": "Show the SQL query", "sql_tronque": "Result limited to the first rows.",
        "suspect": "A passage of this page looked like an instruction to the model: it was removed.",
        "appels": "Model calls", "outils": "Searches", "corrections": "Corrections", "duree": "Time excluding waits",
        "attente_quota": "Quota wait", "entree": "Input tokens", "sortie": "Output tokens",
        "trace": "Trace", "preuves": "Evidence received by the model", "reposer": "Ask again", "interrompre": "Interrupt",
        "interrompue": "The previous question was interrupted. A new conversation was opened in the agent's memory.",
        "architecture": "Architecture", "sans_memoire": "No memory: each question is independent.",
        "architecture_aide": "Each architecture keeps its own conversation and its own memory.",
        "cours_requis": "This architecture only uses the course documents, which are unavailable ({}). Data setup: docs/P6.md.",
        "mcp": " through MCP", "mcp_absent": "MCP server unavailable: {}. Choose another architecture, or try again.", "reessayer": "Try again",
        "missions": "Supervisor's delegations",
        "placeholder": "Your question",
        "pied_de_page": "University project. Corpus: P. Rigaux (CC BY-NC-SA 4.0), A. Watt and N. Eng (CC BY 4.0). Answers may contain errors: check the sources.",
    },
}
SUGGESTIONS = {                                           # une question par source, puis une combinaison
    "fr": ("D'après le cours, qu'est-ce qu'une clé candidate ?",
           "Dans la base de suivi, quelle notion a le score moyen le plus bas ?",
           "Quelle est la dernière version stable de PostgreSQL ?",
           "Dans la base de suivi, quelle notion a le score moyen le plus bas ? Explique ensuite cette notion d'après le cours."),
    "en": ("According to the course, what is a candidate key?",
           "In the learning database, which concept has the lowest average score?",
           "What is the latest stable version of PostgreSQL?",
           "In the learning database, which concept has the lowest average score? Then explain this concept using the course."),
}


# ------------------------------------------------------------------ ressources et session
@st.cache_resource(show_spinner=False)
def charger_documents(racine):
    """Une seule fois par lancement, partagé entre les sessions. Une exception n'est pas mise en cache : on peut réessayer."""
    return res.charger_documents(racine)


@st.cache_resource(show_spinner=False)
def ouvrir_pont():
    """Serveur SQL de P8a : une seule session MCP pour toute l'application. Une panne n'est pas mise en cache : on peut réessayer."""
    from agentic.outils.pont_mcp import PontMCP
    return PontMCP(journal=RACINE / res.TRACE.with_name("appels_mcp.jsonl")).demarrer()


def nouvelle_session():
    """Historique vide et nouvel identifiant : l'agent ne revoit plus les échanges précédents."""
    st.session_state.historique = rag.effacer_historique()
    st.session_state.conversation = uuid.uuid4().hex


def reprendre():
    """Après une interruption : agent et conversation neufs. Streamlit peut relancer la page avant l'arrêt réel de l'ancien agent,
    qui ne doit plus rien partager avec la suite."""
    st.session_state.pop("agent", None)
    st.session_state.update(conversation=uuid.uuid4().hex, inacheve=False, interrompue=True)


def poser(question):
    """Enregistre la question. Elle est traitée au prochain affichage, quand tous les boutons sont désactivés."""
    st.session_state.question_en_attente = question


def refus(question, ui):
    """Message de refus, ou None. Mêmes règles que l'interface du RAG, textes dans la langue choisie."""
    nombre = len(st.session_state.historique)
    if rag.valider_question(question, nombre)[0]:
        return None
    if not question.strip():
        return ui["question_vide"]
    if len(question) > rag.LONGUEUR_MAX_QUESTION:
        return ui["question_trop_longue"].format(rag.LONGUEUR_MAX_QUESTION)
    return ui["plafond_atteint"].format(rag.PLAFOND_QUESTIONS_SESSION)


# ------------------------------------------------------------------ affichage d'un échange
def afficher_source(source, ui, langue):
    if source["source"] == "documents":
        c = aff.citation_document(source)
        section = f" — {c['section']}" if c["section"] else ""
        st.markdown(f"`{c['id']}` **{c['document']}**{section}  \n" + ui["pages"].format(c["pages_imprimees"], c["pages_pdf"]))
        st.caption(c["extrait"])
        return
    if source["source"] == "sql":
        colonnes, lignes = aff.tableau_sql(source)
        st.markdown(f"`{source['id']}`")
        st.dataframe(pd.DataFrame(lignes, columns=colonnes), hide_index=True, width="content")
        if source["metadonnees"].get("tronque"):
            st.caption(ui["sql_tronque"])
        with st.expander(ui["sql_requete"]):
            st.code(source["requete"], language="sql", wrap_lines=True)
        return
    page = aff.page_web(source, langue)
    st.markdown(f"`{source['id']}` **{page['titre']}**  \n[{page['adresse']}]({page['url']})")
    st.caption(page["details"])
    if page["alerte"]:
        st.caption(f":orange[{page['alerte']}]")
    if page["contenu_suspect"]:
        st.warning(ui["suspect"])


def afficher_deroulement(echange, ui, langue):
    """Actions, observations et décision de vérification : la traçabilité demandée par le cahier des charges."""
    with st.expander(ui["deroulement"].format(echange["nb_appels_outils"], echange["nb_appels_llm"])):
        rang = 0
        for e in echange["trace"]:
            phrase = aff.etape_terminee(e, langue)
            if phrase:
                rang += 1
                st.markdown(f"{rang}. {phrase}")
                if e["type"] == "recherche":
                    st.code(e["requete"], language="sql" if e["source"] == "sql" else None, wrap_lines=True)
                if e["type"] == "outil":
                    st.code(e["arguments"]["query"], language="sql" if e["source"] == "sql" else None, wrap_lines=True)
        if not echange["appels"]:
            st.caption(ui["aucune"])
        if echange.get("missions"):
            st.markdown(f"**{ui['missions']}**")
            st.dataframe(pd.DataFrame(aff.lignes_missions(echange, langue)), hide_index=True, width="stretch")


def afficher_diagnostic(echange, ui):
    with st.expander(ui["diag_titre"]):
        valeurs = [(ui["entree"], echange["tokens_entree"]), (ui["sortie"], echange["tokens_sortie"]),
                   (ui["duree"], f"{echange['duree_s']:.1f} s"), (ui["attente_quota"], f"{echange['attente_quota_s']:.0f} s"),
                   (ui["appels"], echange["nb_appels_llm"]), (ui["outils"], echange["nb_appels_outils"]),
                   (ui["corrections"], echange["nb_corrections"])]
        for debut in (0, 4):
            for colonne, (nom, valeur) in zip(st.columns(4), valeurs[debut:debut + 4]):
                colonne.metric(nom, valeur)
        for titre, lignes in ((ui["trace"], aff.lignes_trace(echange["trace"])), (ui["preuves"], aff.lignes_preuves(echange))):
            if lignes:
                st.markdown(f"**{titre}**")
                st.dataframe(pd.DataFrame(lignes), hide_index=True, width="stretch")
        st.caption(f"{ui['sidebar_modele']}{ui['sep']} {'simulation' if res.simulation_demandee() else config.MODELE} | conversation {echange['conversation'][:8]} | exécution {echange['execution']}")


def afficher_echange(echange, ui, langue, diagnostic):
    with st.chat_message("user"):
        st.markdown(aff.texte_simple(echange["question"]))
    with st.chat_message("assistant"):
        libelle, couleur = aff.badge(echange["statut"], langue)
        st.badge(libelle, color=couleur)
        if echange["statut"] in ("erreur", "insuffisant"):
            st.info(aff.texte_reponse(echange["reponse"]))
        else:
            st.markdown(aff.texte_reponse(echange["reponse"]))
        aide = aff.aide_arret(echange, langue)
        if aide:
            st.warning(aide)
        if echange["sources"]:
            with st.container(border=True):
                st.markdown(f"##### {ui['sources_titre']}")
                for nom, sources in aff.grouper(echange["sources"]).items():
                    st.markdown(f"**{aff.nom_source(nom, langue)}**")
                    for source in sources:
                        afficher_source(source, ui, langue)
        if echange["trace"]:
            afficher_deroulement(echange, ui, langue)
        if diagnostic:
            afficher_diagnostic(echange, ui)
        if "architecture" in echange:
            st.caption(aff.bilan(echange, langue))
        st.caption(echange["horodatage"])


# ------------------------------------------------------------------ traitement d'une question
def traiter(question, outil_documents, ui, langue, pont=None):
    """Interroge l'agent et montre chaque étape en direct, attentes de quota comprises."""
    with st.chat_message("user"):
        st.markdown(aff.texte_simple(question))
    with st.chat_message("assistant"):
        suivi = st.status(ui["en_cours"], expanded=True)
        with suivi:
            st.caption(ui["patience"])
            etapes = st.container()
            courante = st.empty()
        st.button(ui["interrompre"])                      # tout clic relance la page, ce qui arrête l'agent à sa prochaine étape

    page = get_script_run_ctx()

    def observer(evenement):
        add_script_run_ctx(threading.current_thread(), page)      # S4 : un spécialiste travaille dans un autre thread que la page
        phrase = aff.etape_terminee(evenement, langue)
        if phrase:
            etapes.markdown(f"- {phrase}")
        prochaine = aff.etape_suivante(evenement, langue)
        if prochaine:
            courante.markdown(f"*{prochaine}*")

    def attendre(secondes):
        """Même durée que time.sleep(secondes), avec un compte à rebours."""
        add_script_run_ctx(threading.current_thread(), page)
        fin = time.monotonic() + secondes
        while (reste := fin - time.monotonic()) > 0:
            courante.info(ui["attente"].format(math.ceil(reste)))
            time.sleep(min(1.0, reste))
        courante.empty()

    session = st.session_state
    if "agent" not in session or session.agent_documents is not outil_documents:
        # Le compte à rebours change à chaque question : l'agent passe par ce relais pour trouver celui du moment
        relais = {}
        session.agent = arch.creer_agent(session.architecture, RACINE, outil_documents, lambda s: relais["attendre"](s), pont)
        session.agent_documents, session.relais = outil_documents, relais
    session.relais["attendre"], session.agent.trace.observateur = attendre, observer
    session.inacheve = True                               # reste vrai si la page est relancée avant la fin : voir reprendre()
    horodatage = f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S}"
    try:
        resultat = session.agent.repondre(question, session.conversation)
        echange = aff.preparer_echange(question, resultat, session.agent.trace.evenements, horodatage)
    except Exception as exc:                              # une panne imprévue ne doit pas fermer la page
        echange = aff.echange_exception(question, exc, langue, horodatage)
        session.conversation = uuid.uuid4().hex           # le tour inachevé ne doit pas rester dans la mémoire
    if arch.selecteur_actif():
        echange["architecture"] = session.architecture
    session.inacheve = False
    suivi.update(label=ui["termine"], state="complete", expanded=False)
    session.historique = rag.ajouter_echange(session.historique, echange)


# ------------------------------------------------------------------ page
def barre_laterale(ui, langue, etat, occupe):
    """Langue, sources, quota et réglages. Retour : (outil Documents ou None, motif d'absence, mode diagnostic)."""
    simulation, outil, passages, motif = res.simulation_demandee(), None, None, ""
    with st.sidebar:
        choix = st.selectbox(ui["sidebar_langue"], ["fr", "en"], index=int(langue == "en"), disabled=occupe,
                             format_func={"fr": "Français", "en": "English"}.get)
        if choix != langue:
            st.session_state.langue = choix
            st.rerun()
        code = st.session_state.architecture
        architecture = arch.ARCHITECTURES[code]
        if arch.selecteur_actif():
            codes = list(arch.ARCHITECTURES)
            choix = st.selectbox(ui["architecture"], codes, index=codes.index(code), disabled=occupe, help=ui["architecture_aide"],
                                 format_func=lambda c: arch.nom(c, langue))
            if choix != code:
                if not arch.changer(st.session_state, choix):
                    nouvelle_session()
                st.rerun()
            st.caption(architecture.details[langue == "en"])
        st.divider()
        if not simulation and etat["documents"]:
            with st.spinner(ui["chargement"]):
                try:
                    outil, passages = charger_documents(str(RACINE))
                except Exception as exc:
                    motif = type(exc).__name__
        elif not simulation:
            motif = "data/rag"
        st.markdown(f"**{ui['sources_etat']}**")
        presentes = {"documents": simulation or outil is not None, "sql": True, "web": simulation or etat["tavily"]}
        for source in architecture.sources:
            presente = presentes[source]
            detail = f" ({passages} passages)" if source == "documents" and passages else ""
            classe = "statut-valide" if presente else "statut-ko"
            mot = "simulee" if simulation and source != "sql" else "disponible" if presente else "indisponible"
            if source == "sql" and code == "S3":
                detail = ui["mcp"]
            st.markdown(f"{aff.nom_source(source, langue)}{detail}{ui['sep']} <span class='{classe}'>{ui[mot]}</span>",
                        unsafe_allow_html=True)
        st.caption(f"{ui['sidebar_modele']}{ui['sep']} {'simulation' if simulation else config.MODELE}")
        if not simulation:
            st.divider()
            c = res.consommation(RACINE)
            st.markdown(f"**{ui['quota_titre']}**")
            st.progress(min(1.0, c["tokens"] / c["tokens_jour"]))
            st.caption(ui["quota_tokens"].format(f"{c['tokens']:,}".replace(",", " "), f"{c['tokens_jour']:,}".replace(",", " ")) + "  \n"
                       + ui["quota_requetes"].format(c["requetes"], c["requetes_jour"]) + "  \n" + ui["quota_note"])
        st.divider()
        diagnostic = st.checkbox(ui["sidebar_diag"], key="mode_diag", disabled=occupe)
        st.caption(f"{ui['sidebar_session']}{ui['sep']} **{len(st.session_state.historique)}**  \n"
                   + (ui["memoire"].format(config.Limites().echanges_memoire) if architecture.memoire else ui["sans_memoire"]))
        if st.button(ui["nouvelle"], help=ui["nouvelle_aide"], disabled=occupe, width="stretch"):
            nouvelle_session()
            st.rerun()
        if st.session_state.historique:
            st.download_button(ui["export_label"], aff.exporter(st.session_state.historique), ui["export_nom"], "application/json",
                               disabled=occupe, width="stretch")
        st.divider()
        st.caption(ui["pied_de_page"])
    return outil, motif, diagnostic


def main():
    st.set_page_config(page_title="DB Learning AI", layout="wide", initial_sidebar_state="expanded")
    # Style du RAG, plus deux règles : Streamlit 1.52 réduit le titre à la taille d'un paragraphe ; son bouton Stop, remplacé par
    # Interrompre, arrêterait la page en laissant la saisie désactivée
    style = (Path(__file__).parent / "style.css").read_text(encoding="utf-8")
    style += "\np.header-titre { font-size: 2rem !important; }\n[data-testid='stStatusWidget'] { display: none; }"
    st.markdown(f"<style>{style}</style>", unsafe_allow_html=True)
    session = st.session_state
    session.setdefault("architecture", arch.DEFAUT)
    if "historique" not in session:
        nouvelle_session()
    for nom, valeur in (("langue", "fr"), ("question_en_attente", None), ("interrompue", False), ("inacheve", False),
                        ("acces_autorise", False), ("tentatives_acces", 0)):
        session.setdefault(nom, valeur)
    if session.inacheve:
        reprendre()
    langue = session.langue
    ui = interface_rag._ui(langue) | TEXTES[langue]

    code = interface_rag._lire_secret_acces()             # facultatif : ACCESS_CODE absent, pas de contrôle
    if code and not session.acces_autorise:
        interface_rag._afficher_mur_acces(ui, code)
        st.stop()

    if arch.selecteur_actif():
        ui["sous_titre"] = arch.nom(session.architecture, langue)
    question = session.question_en_attente
    occupe = question is not None
    simulation, etat = res.simulation_demandee(), res.lire_etat(RACINE)
    outil_documents, motif, diagnostic = barre_laterale(ui, langue, etat, occupe)

    st.markdown(f'<p class="header-titre">{ui["titre"]}</p><p class="header-sous">{ui["sous_titre"]}</p>', unsafe_allow_html=True)
    architecture = arch.ARCHITECTURES[session.architecture]
    st.markdown(architecture.descriptions[langue == "en"] if architecture.descriptions else ui["description"])
    if simulation:
        st.warning(ui["simulation"])
    else:
        if not etat["groq"]:
            st.error(ui["cle_absente"])
            st.stop()
        if motif and architecture.sources == ("documents",):
            st.error(ui["cours_requis"].format(motif))
            st.stop()
        if motif:
            st.warning(ui["docs_absents"].format(motif))
        if not etat["tavily"] and "web" in architecture.sources:
            st.warning(ui["web_absent"])
    pont = None
    if session.architecture == "S3":
        try:
            pont = ouvrir_pont()
        except Exception as exc:                          # panne visible : jamais de retour silencieux à l'accès direct
            st.error(ui["mcp_absent"].format(type(exc).__name__))
            st.button(ui["reessayer"])
            st.stop()

    for echange in session.historique:
        afficher_echange(echange, ui, langue, diagnostic)
    # Emplacements fixes, vides pendant le travail de l'agent : sans eux, Streamlit garde les anciens boutons cliquables jusqu'à la fin
    # du calcul, et un second clic interromprait l'agent pour tout relancer, donc pour payer deux fois
    avis, accueil = st.empty(), st.empty()
    if session.interrompue and not occupe:
        avis.warning(ui["interrompue"])
    if not session.historique and not occupe:
        from app.simulation_agentic import QUESTIONS
        with accueil.container():
            st.markdown(f"**{ui['suggestions_titre']}**")
            colonnes = st.columns(2)
            for i, exemple in enumerate(QUESTIONS if simulation else SUGGESTIONS[langue]):
                if colonnes[i % 2].button(exemple, key=f"exemple_{i}", width="stretch"):
                    poser(exemple)
                    st.rerun()
    elif session.historique and session.historique[-1]["statut"] == "erreur" and not occupe:
        if accueil.button(ui["reposer"]):
            poser(session.historique[-1]["question"])
            st.rerun()

    zone = st.container()
    saisie = st.chat_input(ui["placeholder"], max_chars=rag.LONGUEUR_MAX_QUESTION, disabled=occupe)
    if occupe:
        time.sleep(PAUSE_DOUBLE_CLIC_S)                   # le second clic d'un double clic relance la page ici, avant tout appel payant :
        zone.empty()                                      # la question est encore en attente, donc rien n'est perdu
        session.question_en_attente, session.interrompue = None, False
        with zone:
            traiter(question, outil_documents, ui, langue, pont)
        st.rerun()
    if saisie is not None:
        motif_refus = refus(saisie, ui)
        if motif_refus:
            zone.warning(motif_refus)
        else:
            poser(saisie.strip())
            st.rerun()


main()
