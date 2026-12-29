"""Pont client MCP : lance le serveur SQL, découvre son outil et le rend utilisable par le graphe. Aucune logique SQL ici.

    with PontMCP() as pont:
        outils = avec_sql_mcp(outils_directs, pont)      # même liste, query_sql passe maintenant par MCP

Le client MCP est asynchrone ; le graphe et Streamlit sont synchrones. Le pont garde donc une boucle asyncio dans un thread et
une seule session ouverte. Une panne devient une observation au format commun : il n'y a jamais de retour silencieux à l'accès direct.
"""
import asyncio
import atexit
import json
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from fastmcp import Client
from fastmcp.client.transports import StdioTransport
from langchain_core.tools import StructuredTool
from langchain_core.utils.function_calling import convert_to_openai_tool
from mcp.shared.exceptions import ConnectionClosedError, MCPError

from .commun import defauts, erreur, texte_pour_llm
from .sql import query_sql

RACINE = Path(__file__).resolve().parents[3]
SERVEUR = RACINE / "mcp_serveur" / "serveur_sql.py"
DOSSIER = RACINE / "results" / "p8a"                        # journaux de P8a
# Délais emboîtés : SQLite s'arrête après 1 s, le client MCP après 5 s, le pont après 8 s
DELAI_APPEL, DELAI_PONT, DELAI_DEMARRAGE, DELAI_ARRET = 5.0, 8.0, 30.0, 10.0


class ErreurMCP(RuntimeError):
    """Le serveur MCP ne démarre pas, ou n'offre pas l'outil attendu."""


def _nouvelle_boucle():
    # Sous Windows, Streamlit choisit une boucle qui ne sait pas lancer de processus : on demande explicitement la bonne
    return asyncio.ProactorEventLoop() if sys.platform == "win32" else asyncio.new_event_loop()


def _contrat(description, schema):
    """Ce que le LLM lit d'un outil. Les détails propres à chaque bibliothèque (additionalProperties, titres) sont écartés."""
    champs = {n: {k: p.get(k) for k in ("type", "description")} for n, p in schema.get("properties", {}).items()}
    return {"description": description, "champs": champs, "obligatoires": sorted(schema.get("required", []))}


class PontMCP:
    """Une session MCP. Utilisable avec `with`, ou par demarrer() et fermer()."""

    def __init__(self, serveur=SERVEUR, journal=None, delai_appel=DELAI_APPEL, delai_pont=DELAI_PONT, delai_demarrage=DELAI_DEMARRAGE):
        """serveur : script lancé avec le Python courant. journal : fichier JSONL facultatif, une ligne par appel MCP."""
        self.serveur, self.journal = Path(serveur), Path(journal) if journal else None
        self.delai_appel, self.delai_pont, self.delai_demarrage = delai_appel, delai_pont, delai_demarrage
        self.appels, self.redemarrages, self.outil = [], 0, None
        self._boucle = self._client = None
        self._ferme = True
        self._verrou = threading.RLock()                    # un appel à la fois, comme dans le graphe

    # ------------------------------------------------------------------ cycle de vie
    def demarrer(self):
        """Lance la boucle et le serveur, puis découvre l'outil. Lève ErreurMCP si le contrat n'est pas respecté."""
        with self._verrou:
            if self._client:
                return self
            if not self.serveur.is_file():
                raise ErreurMCP(f"serveur MCP introuvable : {self.serveur.name}")
            self._ferme = False
            if not self._boucle:
                self._boucle = _nouvelle_boucle()
                threading.Thread(target=self._boucle.run_forever, name="pont-mcp", daemon=True).start()
                atexit.register(self.fermer)
            try:
                self._executer(self._ouvrir(), self.delai_demarrage)
            except ErreurMCP:
                self._arreter()
                raise
            except Exception as e:
                self._arreter()
                raise ErreurMCP(f"le serveur MCP ne démarre pas ({type(e).__name__})") from e
            return self

    def fermer(self):
        """Arrête le serveur et la boucle. Sans effet si le pont est déjà fermé."""
        with self._verrou:
            self._ferme = True
            self._arreter()

    def _arreter(self):
        self._deconnecter()
        if self._boucle:
            try:
                self._executer(self._annuler_taches(), DELAI_ARRET)      # un serveur bloqué au démarrage est arrêté lui aussi
            except Exception:
                pass
            self._boucle.call_soon_threadsafe(self._boucle.stop)
            self._boucle = None
            atexit.unregister(self.fermer)

    __enter__ = demarrer

    def __exit__(self, *_):
        self.fermer()

    def _deconnecter(self):
        client, self._client = self._client, None
        if client:
            try:
                self._executer(client.__aexit__(None, None, None), DELAI_ARRET)
            except Exception:                               # le serveur est peut-être déjà mort : il n'y a rien à sauver
                pass

    @staticmethod
    async def _annuler_taches():
        taches = asyncio.all_tasks() - {asyncio.current_task()}
        for tache in taches:
            tache.cancel()
        await asyncio.gather(*taches, return_exceptions=True)

    def _executer(self, coroutine, delai):
        """Exécute une coroutine dans la boucle du pont et attend son résultat depuis le thread appelant."""
        futur = asyncio.run_coroutine_threadsafe(coroutine, self._boucle)
        try:
            return futur.result(delai)
        except TimeoutError:
            futur.cancel()
            raise

    async def _ouvrir(self):
        DOSSIER.mkdir(parents=True, exist_ok=True)
        # Le SDK ne transmet au serveur que quelques variables système : aucune clé API ne lui parvient
        client = Client(StdioTransport(sys.executable, [str(self.serveur)], env={"PYTHONUTF8": "1"}, keep_alive=False,
                                       log_file=DOSSIER / "serveur_mcp.log"))
        await client.__aenter__()
        self._client = client
        self.outil = self._creer_outil(await client.list_tools())

    # ------------------------------------------------------------------ découverte
    def _creer_outil(self, decouverts):
        """Outil LangChain construit avec la définition reçue du serveur, après comparaison avec le contrat de l'accès direct."""
        if [o.name for o in decouverts] != [query_sql.name]:
            raise ErreurMCP(f"outils inattendus : {', '.join(o.name for o in decouverts) or 'aucun'}")
        recu = decouverts[0]
        direct = convert_to_openai_tool(query_sql)["function"]
        if _contrat(recu.description, recu.input_schema) != _contrat(direct["description"], direct["parameters"]):
            raise ErreurMCP("la description ou le schéma de query_sql diffère du contrat validé")

        def appeler(query):
            return self.appeler(query)

        # Contrat identique : on garde le validateur de l'accès direct, donc les mêmes messages pour un argument oublié
        return StructuredTool.from_function(appeler, name=recu.name, description=recu.description, args_schema=query_sql.args_schema,
                                            response_format="content_and_artifact")

    # ------------------------------------------------------------------ appel
    def appeler(self, query):
        """(texte pour le LLM, preuves). Ne lève pas d'exception. Un serveur arrêté est relancé une seule fois."""
        with self._verrou:
            # Un caractère Unicode invalide fermerait la connexion : même remplacement que dans le noyau SQL
            requete = str(query).encode("utf-8", "replace").decode("utf-8")
            debut, relance = time.perf_counter(), False
            texte, preuves = self._panne(requete, "pont fermé") if self._ferme else self._essayer(requete)
            if preuves is None:                             # connexion perdue ; relancer est sans risque, tout est en lecture seule
                relance = True
                self._deconnecter()
                try:
                    self.demarrer()
                    self.redemarrages += 1
                    texte, preuves = self._essayer(requete)
                except ErreurMCP:
                    pass
            if preuves is None:
                texte, preuves = self._panne(requete, "serveur arrêté")
            self._noter(preuves, time.perf_counter() - debut, relance)
            return texte, preuves

    def _essayer(self, requete):
        """(None, None) si la connexion est perdue ; sinon un résultat, éventuellement une panne décrite."""
        if not self._client:
            return None, None
        try:
            r = self._executer(self._client.call_tool_mcp(query_sql.name, {"query": requete}, timeout=self.delai_appel), self.delai_pont)
        except ConnectionClosedError:
            return None, None
        except (MCPError, TimeoutError) as e:
            delai = isinstance(e, TimeoutError) or "timed out" in str(e).lower()
            return self._panne(requete, f"pas de réponse après {self.delai_appel:g} s" if delai else "erreur du protocole")
        except Exception as e:
            return self._panne(requete, type(e).__name__)
        texte = r.content[0].text if len(r.content) == 1 and r.content[0].type == "text" else None
        if texte is None or defauts(r.structured_content) or r.structured_content["source"] != "sql":
            return self._panne(requete, "réponse invalide")
        return texte, r.structured_content

    @staticmethod
    def _panne(requete, motif):
        preuves = erreur("sql", requete, f"SQL via MCP indisponible : {motif}.")
        return texte_pour_llm(preuves), preuves

    def _noter(self, preuves, duree, relance):
        ligne = {"date_utc": datetime.now(timezone.utc).isoformat(timespec="milliseconds"), "outil": query_sql.name, "transport": "mcp-stdio",
                 "requete": preuves["requete"], "statut": preuves["statut"], "ids": [e["id"] for e in preuves["elements"]],
                 "message": preuves["message"], "duree_ms": round(duree * 1000, 2), "relance_serveur": relance}
        self.appels.append(ligne)
        if self.journal:
            self.journal.parent.mkdir(parents=True, exist_ok=True)
            with open(self.journal, "a", encoding="utf-8") as f:
                f.write(json.dumps(ligne, ensure_ascii=False) + "\n")


def avec_sql_mcp(outils, pont):
    """Même liste d'outils, où query_sql passe par MCP. Convient au Single Agent comme à un futur agent SQL."""
    if query_sql.name not in [o.name for o in outils]:
        raise ValueError("La liste ne contient pas query_sql.")
    return [pont.outil if o.name == query_sql.name else o for o in outils]
