"""Single Agent : un StateGraph à cinq nœuds, entree -> agent <-> outils, puis verifier -> finaliser.

Le LLM choisit les outils, écrit les requêtes et rédige. Python applique les limites, repère les répétitions et contrôle les
preuves. construire_graphe(outils, client) ne sait pas d'où viennent les outils : SQL direct, MCP ou futurs agents spécialisés.
"""
import json
import time
import uuid

from langchain_core.messages import AIMessage, HumanMessage, RemoveMessage, SystemMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode

from agentic import garde_fous as gf
from agentic import prompts, verification
from agentic.budgets import BudgetAtteint
from agentic.config import MESSAGES, PLAFOND_CRITIC, SOURCE_DE, Limites
from agentic.llm import ErreurLLM
from agentic.outils.commun import defauts, erreur, texte_pour_llm
from agentic.trace import Trace
from rag.qa import langue_question


class EtatAgent(MessagesState):
    """State : tout ce que les nœuds partagent. Seul `messages` survit d'une question à l'autre (mémoire)."""
    conversation: str
    execution: str
    question: str
    appels: list                # recherches demandées : outil, source, requete, statut, ids, sterile, message
    preuves: dict               # preuves transmises au LLM : identifiant -> texte, source, requete, metadonnees
    nb_decisions: int           # appels du nœud agent
    nb_appels_llm: int          # agent + Critic
    nb_corrections: int
    nb_tokens: int
    verdict: dict               # résultat de la Reflection, avec les sources manquantes et l'action décidée
    erreurs: list
    arret: str                  # raison d'un arrêt anticipé : question, budget, quota ou llm
    statut: str                 # repondu, partiel, insuffisant, hors_perimetre, conversation ou erreur
    reponse: str


def etat_initial(question, conversation):
    """Valeurs du début de tour : les compteurs et les preuves de la question précédente sont effacés."""
    return {"messages": [HumanMessage(question)], "conversation": conversation, "execution": uuid.uuid4().hex[:12],
            "question": question, "appels": [], "preuves": {}, "nb_decisions": 0, "nb_appels_llm": 0, "nb_corrections": 0,
            "nb_tokens": 0, "verdict": {}, "erreurs": [], "arret": "", "statut": "", "reponse": ""}


def _separer(messages):
    """(échanges précédents, messages du tour). Le tour commence au dernier message de l'utilisateur."""
    debut = max(i for i, m in enumerate(messages) if isinstance(m, HumanMessage))
    return messages[:debut], messages[debut:]


def _resume_appels(appels):
    lignes = [f"- {a['outil']}({json.dumps(a['requete'], ensure_ascii=False)}) : {a['statut']}"
              + (f", preuves {', '.join(a['ids'])}" if a["ids"] else "") + (f", {a['message']}" if a["message"] else "")
              for a in appels]
    return "\n".join(lignes) or "- aucune"


def _valeurs(preuve):
    """Contenu comparé pour repérer un résultat déjà connu : les lignes en SQL (les titres de colonnes peuvent changer)."""
    lignes = preuve["metadonnees"].get("lignes")
    return json.dumps(lignes, ensure_ascii=False, default=str) if lignes else preuve["texte"]


def construire_graphe(outils, client, prompt=prompts.PROMPT_AGENT, limites=Limites(), trace=None, memoire=None):
    """Compile le graphe. outils : liste d'outils LangChain au format commun des preuves ; client : ClientLLM."""
    par_nom = {o.name: o for o in outils}
    sources = list(dict.fromkeys(SOURCE_DE.get(n, n) for n in par_nom))
    trace = trace or Trace()
    executer = ToolNode(outils, handle_tool_errors=True)

    # ------------------------------------------------------------------ appel LLM commun à l'agent et au Critic
    def appeler_llm(etat, role, messages, **options):
        """Retour : (message ou None, modifications de l'état). Un échec devient une raison d'arrêt, pas une exception."""
        plafonds = {k: v for k, v in options.items() if k in ("outils", "plafond")}
        estimation = client.estimer(messages, **plafonds)
        maj = {"nb_appels_llm": etat["nb_appels_llm"], "nb_tokens": etat["nb_tokens"]}
        motif, detail = "", ""
        if etat["nb_appels_llm"] >= limites.appels_llm or etat["nb_tokens"] + estimation > limites.tokens:
            motif, detail = "budget", f"budget de la question atteint avant l'appel ({etat['nb_tokens']} tokens utilisés)"
        elif estimation > limites.tokens_requete:
            motif, detail = "budget", f"requête trop longue : {estimation} tokens estimés"
        else:
            try:
                r = client.appeler(messages, f"{etat['execution']} {role}", **options)
            except BudgetAtteint as e:
                motif, detail = "quota", str(e)
            except ErreurLLM as e:
                motif, detail = "llm", str(e)
        if motif:
            trace.noter("llm", etat, role=role, statut="erreur", motif=motif, erreur=detail)
            return None, maj | {"arret": motif, "erreurs": etat["erreurs"] + [detail]}
        trace.noter("llm", etat, role=role, statut="ok", outils_demandes=[a["name"] for a in r.message.tool_calls],
                    tokens_estimes=estimation, tokens_entree=r.tokens_entree, tokens_sortie=r.tokens_sortie,
                    plafond_sortie=r.plafond, duree_s=r.duree_s, attente_quota_s=r.attente_s)
        return r.message, {"nb_appels_llm": maj["nb_appels_llm"] + 1, "nb_tokens": maj["nb_tokens"] + r.tokens}

    # ------------------------------------------------------------------ nœuds
    def entree(etat):
        """Garde-fou d'entrée : une question vide ou trop longue ne coûte aucun token."""
        motif = gf.controler_question(etat["question"], limites)
        memoire_courte = _separer(etat["messages"])[0][-2 * limites.echanges_memoire:]
        trace.noter("entree", etat, question=etat["question"][:limites.caracteres_question], statut=motif or "ok",
                    messages_memoire=len(memoire_courte))                # 0 dans une conversation neuve : preuve de l'isolation
        return {"arret": "question", "erreurs": [motif]} if motif else {}

    def agent(etat):
        """Décision du LLM : appeler un outil, reformuler ou rédiger. Sans outil possible, il rédige avec les preuves reçues."""
        disponibles = gf.outils_disponibles(par_nom, etat["appels"], limites)
        avant, tour = _separer(etat["messages"])
        memoire_courte = avant[-2 * limites.echanges_memoire:]
        a_corriger = etat["verdict"].get("action") == "corriger"
        messages = [SystemMessage(prompt), *memoire_courte, *tour]
        if a_corriger:
            consigne = prompts.CONSIGNE_CORRECTION.format(retour=etat["verdict"]["retour"])
        else:
            consigne = prompts.CONSIGNE_STERILE if etat["appels"] and etat["appels"][-1]["sterile"] else prompts.CONSIGNE_SUITE
        if etat["appels"] or a_corriger:
            messages.append(HumanMessage(prompts.SUIVI.format(
                question=etat["question"], appels=_resume_appels(etat["appels"]), outils=", ".join(disponibles), consigne=consigne)))
        lies = [par_nom[n] for n in disponibles]
        estimation = client.estimer(messages, lies)
        bloque = len(etat["appels"]) >= 2 and all(a["sterile"] for a in etat["appels"][-2:])     # deux recherches de suite sans progrès
        synthese = (not disponibles or bloque or etat["nb_decisions"] >= limites.decisions - 1 or estimation > limites.tokens_requete
                    or etat["nb_tokens"] + estimation > limites.part_avant_synthese * limites.tokens)
        if synthese:
            # Ni outils ni historique d'appels : le modèle ne peut plus que rédiger, et la requête est plus courte
            preuves = "\n\n".join(f"[{i}] {p['texte']}" for i, p in etat["preuves"].items()) or "aucune"
            contenu = prompts.SYNTHESE.format(question=etat["question"], appels=_resume_appels(etat["appels"]), preuves=preuves,
                                              correction=f"À corriger : {etat['verdict']['retour']}\n" if a_corriger else "")
            messages, lies = [SystemMessage(prompt), *memoire_courte, HumanMessage(contenu)], []
            if client.estimer(messages) > limites.tokens_requete:
                messages = [messages[0], messages[-1]]                  # la conversation passée cède la place aux preuves
        message, maj = appeler_llm(etat, "synthese" if synthese else "agent", messages, outils=lies)
        maj["nb_decisions"] = etat["nb_decisions"] + 1
        if message is not None:
            maj["messages"] = [message]
        return maj

    def noeud_outils(etat, config):
        """Exécute les appels demandés, un par un, et enregistre les observations. Tout appel reçoit une réponse."""
        appels, preuves, messages = list(etat["appels"]), dict(etat["preuves"]), []
        for demande in etat["messages"][-1].tool_calls:
            nom, requete = demande["name"], str(demande["args"].get("query", demande["args"]))
            source = SOURCE_DE.get(nom, nom)
            motif = gf.motif_refus(nom, requete, appels, gf.outils_disponibles(par_nom, appels, limites))
            debut = time.perf_counter()
            if motif:
                observation = json.dumps({"statut": "refuse", "message": motif}, ensure_ascii=False)
                appel = {"statut": "refuse", "ids": [], "sterile": nom in par_nom, "message": motif}
            else:
                sortie = executer.invoke({"messages": [AIMessage("", tool_calls=[demande])]}, config)["messages"][0]
                resultat = sortie.artifact
                if defauts(resultat):                                   # argument invalide ou outil hors contrat
                    resultat = erreur(source if source in ("documents", "sql", "web") else "documents", requete,
                                      f"Appel invalide : {str(sortie.content)[:200]}")
                observation, appel = _observer(resultat, preuves, appels)
            appel = {"outil": nom, "source": source, "requete": requete, **appel, "duree_s": round(time.perf_counter() - debut, 3)}
            appels.append(appel)
            messages.append(ToolMessage(observation, tool_call_id=demande["id"], name=nom))
            trace.noter("outil", etat, **{k: appel[k] for k in ("outil", "source", "statut", "sterile")}, arguments={"query": requete},
                        ids_preuves=appel["ids"], message=appel["message"], duree_s=appel["duree_s"])
        return {"messages": messages, "appels": appels, "preuves": preuves}

    def _observer(resultat, preuves, appels):
        """Ajoute les preuves nouvelles dans la limite de place. Retour : (texte pour le LLM, fiche de l'appel)."""
        consultees = {a["source"] for a in appels} | {resultat["source"]}
        place = (limites.caracteres_preuves - sum(len(p["texte"]) for p in preuves.values())
                 - limites.reserve_par_source * len([s for s in sources if s not in consultees]))
        connus = {_valeurs(p): i for i, p in preuves.items()}
        gardes, notes = [], [resultat["message"]] if resultat["message"] else []
        deja = [e["id"] for e in resultat["elements"] if e["id"] in preuves]
        nouveaux = [e for e in resultat["elements"] if e["id"] not in preuves]
        jumeaux = [connus[_valeurs(e)] for e in nouveaux if _valeurs(e) in connus]
        for e in nouveaux:
            if len(e["texte"]) > place:                                 # règle du préfixe : une preuve n'est jamais coupée
                notes.append(f"{len(nouveaux) - len(gardes)} preuve(s) non transmise(s), faute de place")
                break
            gardes.append(e)
            place -= len(e["texte"])
            preuves[e["id"]] = {"texte": e["texte"], "source": resultat["source"], "requete": resultat["requete"],
                                "metadonnees": e["metadonnees"]}
        if deja:
            notes.append(f"déjà reçues plus haut : {', '.join(deja)}")
        if jumeaux:
            notes.append(f"résultat identique à {', '.join(jumeaux)}")
        sterile = resultat["statut"] == "ok" and len(gardes) <= len(jumeaux)
        vue = {**resultat, "elements": gardes, "message": " ; ".join(notes)}
        return texte_pour_llm(vue), {"statut": resultat["statut"], "ids": [e["id"] for e in gardes] + deja, "sterile": sterile,
                                     "message": vue["message"]}

    def verifier(etat):
        """Reflection : contrôles Python, puis Critic. Python décide ensuite si une correction est réellement utile."""
        statut, texte = verification.lire_reponse(etat["messages"][-1].text)
        problemes = verification.controler(texte, statut, etat["preuves"], etat["appels"], etat["question"])
        maj = {"statut": statut, "reponse": texte}
        if problemes:
            verdict = {"origine": "python", "probleme": "forme", "sources_manquantes": [], "retour": " ; ".join(problemes)}
        elif not verification.critic_utile(statut):
            verdict = {"origine": "python", "probleme": "aucun", "sources_manquantes": [], "retour": ""}
        else:
            verdict, depense = _critiquer(etat, texte, statut)
            maj |= depense
        verdict["action"] = _action(etat | maj, verdict)
        maj["verdict"] = verdict
        maj["nb_corrections"] = etat["nb_corrections"] + (verdict["action"] == "corriger")
        trace.noter("verification", etat, statut=statut, ids_cites=verification.ids_cites(texte), **verdict)
        return maj

    def _critiquer(etat, texte, statut):
        historique, _ = _separer(etat["messages"])
        messages = verification.messages_critic(etat["question"], texte, statut, etat["preuves"], etat["appels"], sources, historique)
        message, maj = appeler_llm(etat, "critic", messages, json_seul=True, plafond=PLAFOND_CRITIC)
        try:
            v = verification.Verdict.model_validate_json(message.text) if message else None
        except ValueError:
            v = None
        if v is None:       # Critic indisponible ou illisible : les contrôles Python ont réussi, on publie en le signalant
            return {"origine": "critic", "probleme": "non_verifie", "sources_manquantes": [], "retour": ""}, maj | {"arret": ""}
        # Une source que l'agent ne possède pas ne peut pas manquer
        return {"origine": "critic", **v.model_dump(), "sources_manquantes": [s for s in v.sources_manquantes if s in sources]}, maj

    def _action(etat, verdict):
        """publier, corriger ou limiter (réponse étiquetée ou abstention)."""
        if verdict["probleme"] in ("aucun", "non_verifie"):
            return "publier"
        encore = {SOURCE_DE.get(n, n) for n in gf.outils_disponibles(par_nom, etat["appels"], limites)}
        utile = verdict["probleme"] != "incomplet" or bool(encore & set(verdict["sources_manquantes"] or encore))
        possible = etat["nb_corrections"] < limites.corrections and etat["nb_decisions"] < limites.decisions
        return "corriger" if utile and possible else "limiter"

    def finaliser(etat):
        """Publie, étiquette comme partielle, ou s'abstient. Range la mémoire : question et réponse, sans les passages."""
        textes = MESSAGES[langue_question(etat["question"])]
        statut, reponse, verdict = etat["statut"], etat["reponse"], etat["verdict"]
        if etat["arret"] == "question":
            statut, reponse = "erreur", textes[etat["erreurs"][-1]].format(n=limites.caracteres_question)
        elif not verdict:                                               # arrêt avant toute réponse candidate
            statut = "insuffisant" if etat["arret"] == "budget" else "erreur"
            reponse = textes[{"budget": "insuffisant", "quota": "quota"}.get(etat["arret"], "erreur")]
        elif verdict["action"] != "publier":
            # Une réponse mal citée ou hors sujet n'est jamais montrée ; un point incomplet ou non confirmé est signalé
            if verdict["probleme"] in ("incomplet", "non_soutenu") and statut != "insuffisant":
                statut, reponse = "partiel", f"{reponse}\n\n{textes['partiel']}"
            else:
                statut, reponse = "insuffisant", textes["insuffisant"]
        pannes = gf.sources_en_panne(etat["appels"])
        if pannes and statut in ("repondu", "partiel", "insuffisant"):
            reponse += "\n\n" + textes["panne"].format(sources=", ".join(pannes))
            statut = "partiel" if statut == "repondu" else statut
        trace.noter("final", etat, statut=statut, arret=etat["arret"], reponse=reponse, ids_cites=verification.ids_cites(reponse),
                    nb_appels_llm=etat["nb_appels_llm"], nb_appels_outils=len(gf.executes(etat["appels"])),
                    nb_corrections=etat["nb_corrections"], tokens=etat["nb_tokens"], erreurs=etat["erreurs"])
        _, tour = _separer(etat["messages"])
        # Les identifiants sont retirés de la mémoire : les preuves d'un ancien tour ne sont plus citables
        souvenir = AIMessage(verification.MOTIF_CROCHETS.sub("", reponse))
        return {"statut": statut, "reponse": reponse, "messages": [RemoveMessage(m.id) for m in tour[1:]] + [souvenir]}

    # ------------------------------------------------------------------ transitions conditionnelles
    def apres_agent(etat):
        if etat["arret"]:
            return "finaliser"
        return "outils" if etat["messages"][-1].tool_calls else "verifier"

    graphe = StateGraph(EtatAgent)
    for nom, noeud in (("entree", entree), ("agent", agent), ("outils", noeud_outils), ("verifier", verifier), ("finaliser", finaliser)):
        graphe.add_node(nom, noeud)
    graphe.add_edge(START, "entree")
    graphe.add_conditional_edges("entree", lambda e: "finaliser" if e["arret"] else "agent", ["agent", "finaliser"])
    graphe.add_conditional_edges("agent", apres_agent, ["outils", "verifier", "finaliser"])
    graphe.add_edge("outils", "agent")
    graphe.add_conditional_edges("verifier", lambda e: "agent" if e["verdict"]["action"] == "corriger" else "finaliser",
                                 ["agent", "finaliser"])
    graphe.add_edge("finaliser", END)
    return graphe.compile(checkpointer=memoire or InMemorySaver())


class AgentDBLearning:
    """Point d'entrée unique : notebook, scripts d'évaluation et interface appellent repondre()."""

    def __init__(self, outils, client, limites=Limites(), trace=None, prompt=prompts.PROMPT_AGENT):
        self.trace, self.limites = trace or Trace(), limites
        self.graphe = construire_graphe(outils, client, prompt, limites, self.trace)

    def repondre(self, question, conversation=None):
        """Une question -> un dictionnaire. Même `conversation` : l'agent se souvient ; autre identifiant : mémoire séparée."""
        from rag.generation import normaliser_question

        conversation = conversation or uuid.uuid4().hex
        reglages = {"configurable": {"thread_id": conversation}, "recursion_limit": self.limites.recursion, "max_concurrency": 1}
        self.trace.debuter()
        debut, parcours = time.perf_counter(), []
        try:
            for etape in self.graphe.stream(etat_initial(normaliser_question(question), conversation), reglages, stream_mode="updates"):
                parcours += list(etape)
        except GraphRecursionError:
            # Filet de sécurité : les limites ci-dessus arrêtent normalement le graphe bien avant
            etat = self.graphe.get_state(reglages).values
            self.graphe.update_state(reglages, {**etat, "messages": [], "arret": "budget", "verdict": {}}, as_node="agent")
            for etape in self.graphe.stream(None, reglages, stream_mode="updates"):
                parcours += list(etape)
        etat = self.graphe.get_state(reglages).values
        llm = [e for e in self.trace.evenements if e["type"] == "llm" and e["statut"] == "ok"]
        attente = sum(e["attente_quota_s"] for e in llm)
        return {
            **{k: etat[k] for k in ("question", "conversation", "execution", "statut", "reponse", "appels", "verdict", "erreurs",
                                    "arret", "nb_appels_llm", "nb_decisions", "nb_corrections", "nb_tokens")},
            "preuves_recues": [{"id": i, **p} for i, p in etat["preuves"].items()],      # tout ce que le LLM a reçu, cité ou non
            "sources": [{"id": i, **etat["preuves"][i]} for i in verification.ids_cites(etat["reponse"]) if i in etat["preuves"]],
            "sources_consultees": sorted({a["source"] for a in gf.executes(etat["appels"])}),
            "nb_appels_outils": len(gf.executes(etat["appels"])), "parcours": parcours,
            "messages_memoire": self.trace.evenements[0]["messages_memoire"],
            "tokens_entree": sum(e["tokens_entree"] for e in llm), "tokens_sortie": sum(e["tokens_sortie"] for e in llm),
            "attente_quota_s": round(attente, 1), "duree_s": round(time.perf_counter() - debut - attente, 2)}
