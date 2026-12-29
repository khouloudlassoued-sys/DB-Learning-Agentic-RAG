"""Document Tool : expose le retriever validé du RAG historique, sans le modifier et sans second LLM.

Chemin repris tel quel : normaliser_question -> vectoriser -> retrouver (D-08) -> construire_passages.
Le LLM ne contrôle que la requête : ni k, ni budget, ni filtre.
"""
import shutil
import tempfile
from pathlib import Path
from threading import Lock
from typing import Annotated

from langchain_core.tools import tool
from pydantic import Field

from .commun import element, erreur, succes, texte_pour_llm, vide

NOM = "search_documents"
REQUETE_MAX = 500
# Empreintes gelées (passation, version CPU du 19/12/2026) : tout écart bloque le démarrage
EMPREINTES = {
    "chunks": "d3a1c24702f7c62b3f0962866e2286358b4482553c1a8d0963423d95706434c1",
    "recherche_config": "84c26a9d3a5d7212329c0171fe77d74cdd64dc5d5baf454cc5030390bb261c02",
    "index_c2": "3abd258ef5ba7b0d09789c90c8c5c452bbd98dac36b700b5ed3358ea55538533",
}
DESCRIPTION = """Cherche dans les deux livres du cours de bases de données (français et anglais) et renvoie des passages avec leurs pages.
À utiliser pour une définition, une explication, une règle ou un exemple pédagogique : clés, normalisation, entités, attributs, SQL de base.
Ne contient ni les scores ni les exercices des étudiants : pour cela, utiliser query_sql. Ne contient pas l'actualité des logiciels."""
DESCRIPTION_QUERY = "Question ou notion à chercher, complète et autonome, en français ou en anglais."


def charger_ressources(racine, appareil="cpu"):
    """Charge le pipeline du RAG sur une COPIE des données : Chroma peut écrire dans son fichier à l'ouverture."""
    from rag import qa

    copie = Path(tempfile.mkdtemp(prefix="rag_"))
    shutil.copytree(Path(racine) / "data" / "rag", copie / "data" / "rag")
    pipeline = qa.charger_pipeline(copie, appareil=appareil)
    ecarts = [nom for nom, attendu in EMPREINTES.items() if pipeline["shas"][nom] != attendu]
    if ecarts:
        raise RuntimeError(f"Données du RAG non conformes : {', '.join(ecarts)}. Réinstaller rag_runtime.zip.")
    return pipeline


def chercher(query, pipeline):
    """Passages du corpus au format commun des preuves. Ne lève pas d'exception."""
    from rag import generation

    requete = generation.normaliser_question(query) if isinstance(query, str) else ""
    if not requete:
        return erreur("documents", requete, "Requête vide.")
    if len(requete) > REQUETE_MAX:
        return erreur("documents", requete[:REQUETE_MAX], f"Requête trop longue : maximum {REQUETE_MAX} caractères.")
    try:
        contexte = pipeline["retrouver"](requete, pipeline["vectoriser"](requete))
        passages = generation.construire_passages(contexte, pipeline["fiches"], pipeline["titres"])
    except Exception as e:                                  # modèle, index ou fichier : une observation, pas un arrêt
        return erreur("documents", requete, f"Recherche documentaire indisponible ({type(e).__name__}).")
    if not passages:
        return vide("documents", requete, "Aucun passage trouvé dans le cours.")
    elements = []
    for rang, p in enumerate(passages, 1):
        pages = generation.pages_en_texte(p["pages_imprimees"])
        # Identifiant fixe : position du passage dans chunks.jsonl, de D1 à D91
        elements.append(element(
            f"D{pipeline['position'][p['chunk_id']] + 1}", f"{p['titre']}, p. {pages}, section « {p['section']} »\n{p['texte']}",
            rang=rang, score=p["score_dense"],
            **{c: p[c] for c in ("chunk_id", "document", "titre", "fichier", "section", "pages_imprimees", "pages_pdf")}))
    return succes("documents", requete, elements)


def creer_outil(pipeline):
    """Outil LangChain search_documents. Le verrou évite deux accès simultanés à Chroma et au modèle."""
    verrou = Lock()

    @tool(NOM, description=DESCRIPTION, response_format="content_and_artifact")
    def search_documents(query: Annotated[str, Field(description=DESCRIPTION_QUERY)]):
        with verrou:
            resultat = chercher(query, pipeline)
        return texte_pour_llm(resultat), resultat

    return search_documents
