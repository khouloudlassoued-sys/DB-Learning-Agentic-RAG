"""Appels au LLM : quota contrôlé avant, consommation enregistrée après, erreurs Groq traduites en deux cas simples.

Le graphe ne connaît que ClientLLM.appeler(). Dans les tests, un faux modèle remplace ChatGroq sans changer le reste.
"""
import json
import re
import time
from dataclasses import dataclass

import groq
from langchain_core.messages import AIMessage
from langchain_core.utils.function_calling import convert_to_openai_tool

from agentic import config
from agentic.budgets import BudgetAtteint

MOTIF_SECRET = re.compile(r"(gsk_|tvly-|hf_)[A-Za-z0-9_\-]{8,}")
MOTIF_ORGANISATION = re.compile(r"\borg_\w+")
# Groq limite aussi les tokens de SORTIE par minute (OTPM). Une requête jugée trop grande à elle seule ne passera jamais en attendant.
MOTIF_SORTIE_TROP_GRANDE = re.compile(r"Request too large.*?\(OTPM\)(?:: Limit (\d+))?", re.DOTALL)
OTPM_PAR_DEFAUT = 1_000                 # valeur observée pour qwen/qwen3.8-27b, si le message ne la donne pas
ATTENTES_MAX = 2                        # attentes acceptées pour un même appel, après un refus 429


class ErreurLLM(RuntimeError):
    """Le modèle n'a pas pu répondre, même après une reprise."""


@dataclass
class Reponse:
    message: AIMessage
    tokens_entree: int
    tokens_sortie: int
    duree_s: float
    attente_s: float                    # attente due au quota, à exclure des latences
    plafond: int = config.PLAFOND_REPONSE   # plafond de sortie réellement demandé

    @property
    def tokens(self):
        return self.tokens_entree + self.tokens_sortie


def creer_modele(modele=config.MODELE):
    """Qwen via Groq, avec les paramètres du RAG historique. La clé est lue dans la variable GROQ_API_KEY."""
    from langchain_groq import ChatGroq
    raisonnement = ({"reasoning_effort": "none", "reasoning_format": "hidden"} if modele.startswith("qwen")
                    else {"reasoning_effort": "low"})
    return ChatGroq(model=modele, temperature=config.TEMPERATURE, max_tokens=config.PLAFOND_REPONSE, max_retries=0, timeout=90,
                    **raisonnement)


def sans_secret(texte):
    return MOTIF_ORGANISATION.sub("[organisation]", MOTIF_SECRET.sub("[clé masquée]", str(texte)))


class ClientLLM:
    def __init__(self, llm, journal=None, modele=config.MODELE, attente_max=65):
        self.llm, self.journal, self.modele, self.attente_max = llm, journal, modele, attente_max

    @staticmethod
    def estimer(messages, outils=(), plafond=config.PLAFOND_REPONSE):
        """Tokens d'entrée estimés + plafond de sortie : le pire cas, connu avant l'appel."""
        caracteres = sum(len(str(m.content)) + len(json.dumps(getattr(m, "tool_calls", None) or "", ensure_ascii=False))
                         for m in messages)
        caracteres += len(json.dumps([convert_to_openai_tool(o) for o in outils], ensure_ascii=False)) if outils else 0
        return caracteres // config.CARACTERES_PAR_TOKEN + plafond

    def appeler(self, messages, contexte, outils=(), json_seul=False, plafond=config.PLAFOND_REPONSE):
        """Un appel réussi, ou BudgetAtteint / ErreurLLM. Chaque tentative est enregistrée dans le journal.

        Reprises : une après une erreur passagère ; ATTENTES_MAX après un 429 avec un délai court ; une, immédiate et avec un
        plafond de sortie réduit, si Groq juge la sortie demandée trop grande.
        """
        llm = self.llm.bind_tools(list(outils), parallel_tool_calls=False) if outils else self.llm
        options = {"response_format": {"type": "json_object"}} if json_seul else {}
        attente, erreurs, attentes, reduit = 0.0, 0, 0, False
        while True:
            estimation = self.estimer(messages, outils, plafond)
            if self.journal:
                attente += self.journal.autoriser(self.modele, estimation)
            debut = time.perf_counter()
            try:
                message = llm.invoke(messages, max_tokens=plafond, **options)
            except groq.APIStatusError as e:
                # Un 429 ne consomme pas de tokens ; pour les autres refus, on compte l'estimation par prudence
                self._enregistrer(0 if e.status_code == 429 else estimation, contexte + " (échec)")
                trop_grande = MOTIF_SORTIE_TROP_GRANDE.search(str(e)) if e.status_code == 429 else None
                if trop_grande:
                    nouveau = int(0.95 * int(trop_grande.group(1) or OTPM_PAR_DEFAUT))
                    if reduit or nouveau >= plafond:
                        raise BudgetAtteint(f"sortie demandée trop grande pour Groq : {sans_secret(e)[:500]}") from None
                    plafond, reduit = nouveau, True
                    continue
                pause = self._pause(e)
                attentes, erreurs = attentes + (e.status_code == 429), erreurs + (e.status_code != 429)
                if pause is None or attentes > ATTENTES_MAX or erreurs > 1:
                    if e.status_code == 429:
                        raise BudgetAtteint(f"quota Groq atteint : {sans_secret(e)[:500]}") from None
                    raise ErreurLLM(f"Groq {e.status_code} : {sans_secret(e)[:200]}") from None
                if pause:
                    (self.journal.attendre if self.journal else time.sleep)(pause)
                    attente += pause
            except groq.APIError as e:                                  # réseau ou délai dépassé
                self._enregistrer(estimation, contexte + " (échec)")
                erreurs += 1
                if erreurs > 1:
                    raise ErreurLLM(f"{type(e).__name__} : {sans_secret(e)[:200]}") from None
            else:
                usage = message.usage_metadata or {}
                entree = usage.get("input_tokens") or estimation - plafond
                sortie = usage.get("output_tokens") or 0
                self._enregistrer(entree + sortie, contexte)
                return Reponse(message, entree, sortie, round(time.perf_counter() - debut, 3), round(attente, 1), plafond)

    def _enregistrer(self, tokens, contexte):
        if self.journal:
            self.journal.enregistrer(self.modele, tokens, contexte)

    def _pause(self, e):
        """Secondes à attendre avant la reprise ; None si une reprise est inutile."""
        if e.status_code == 429:
            attente = float(e.response.headers.get("retry-after") or 0)
            return attente + 1 if 0 < attente <= self.attente_max else None
        code = e.body.get("error", {}).get("code") if isinstance(e.body, dict) else None
        return 0 if e.status_code >= 500 or code in ("tool_use_failed", "json_validate_failed") else None
