"""Contrôles du quota commun à P8a et P8b. Aucun appel à Groq : les réponses HTTP sont fabriquées localement."""
import json
import sys
from pathlib import Path

import httpx
import pytest

RACINE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RACINE), str(RACINE / "src"), str(RACINE / "scripts")]
import lancer_avec_quota as q  # noqa: E402
from agentic import budgets  # noqa: E402
from agentic.budgets import BudgetAtteint, JournalQuota  # noqa: E402
from agentic.config import MODELE  # noqa: E402
from agentic.llm import ClientLLM, creer_modele  # noqa: E402
from evaluation import campagne  # noqa: E402

T0 = 1_800_000_000.0


def ecrire(fichier, appels):
    fichier.write_text("".join(json.dumps({"instant": i, "modele": MODELE, "tokens": t, "contexte": ""}) + "\n" for i, t in appels))
    return fichier


@pytest.fixture
def bloque(tmp_path):
    """Même total que le blocage du 26/12 : 111 requêtes et 229 386 tokens sur 24 heures."""
    appels = [(T0 - 23 * 3600 + i * 15 * 3600 / 110, 2_066) for i in range(110)] + [(T0 - 8 * 3600, 2_126)]
    return ecrire(tmp_path / "j.jsonl", appels)


def reponse(statut=200, **entetes):
    return httpx.Response(statut, headers={k.replace("_", "-"): v for k, v in entetes.items()})


def observateur(tmp_path, reste=None):
    o = q.Observateur(tmp_path / "entetes.jsonl", horloge=lambda: T0)
    if reste is not None:
        o(reponse(x_ratelimit_limit_requests="100", x_ratelimit_remaining_requests=str(reste)))
    return o


def test_compteurs_existants_reutilises():
    assert q.COMPTEURS == {"prudent": JournalQuota, "continu": campagne.JournalContinu}


def test_blocage_reproduit_puis_explique(bloque):
    prudent, continu = (c(bloque, horloge=lambda: T0) for c in q.COMPTEURS.values())
    assert prudent.consommation(MODELE) == (229_386, 111)
    assert q.disponible(continu, MODELE)[0] >= 19_000 and q.disponible(continu, MODELE)[1] >= 8


def test_journal_jamais_modifie_par_la_lecture(bloque, capsys):
    avant = bloque.read_bytes()
    q.afficher_etat(bloque)
    assert bloque.read_bytes() == avant
    assert "prudent" in capsys.readouterr().out


def test_ouverture_prudente(bloque):
    instant = q.ouverture_prudente(bloque, 19_000, 8, T0)
    assert instant > T0
    libre = lambda t: q.disponible(JournalQuota(bloque, horloge=lambda: t), MODELE)  # noqa: E731
    assert libre(instant)[0] >= 19_000 and libre(instant)[1] >= 8
    assert libre(instant - 5)[0] < 19_000 or libre(instant - 5)[1] < 8


@pytest.mark.parametrize("compteur", list(q.COMPTEURS))
def test_groq_plus_severe_l_emporte(tmp_path, compteur):
    j = q.compteur_observe(q.COMPTEURS[compteur], observateur(tmp_path, reste=5))(ecrire(tmp_path / "j", [(T0, 100)]), horloge=lambda: T0)
    assert j.consommation(MODELE) == (100, 95)
    with pytest.raises(BudgetAtteint):
        j.autoriser(MODELE, 100)


def test_groq_moins_severe_ne_desserre_rien(tmp_path):
    fichier = ecrire(tmp_path / "j", [(T0 - 100, 10)] * 50)
    j = q.compteur_observe(JournalQuota, observateur(tmp_path, reste=99))(fichier, horloge=lambda: T0)
    assert j.consommation(MODELE) == (500, 50)
    assert j.consommation(MODELE, budgets.MINUTE) == (0, 0)       # la limite par minute n'est pas touchée


def test_seuil_garde_avec_le_compteur_continu(tmp_path):
    j = q.compteur_observe(campagne.JournalContinu, observateur(tmp_path))(ecrire(tmp_path / "j", [(T0, 179_000)]), horloge=lambda: T0)
    with pytest.raises(BudgetAtteint):
        j.autoriser(MODELE, 1_500)


def test_attente_apres_un_refus(tmp_path):
    o = observateur(tmp_path)
    assert q.attente_restante(o.fichier, T0) == 0
    o(reponse(429, retry_after="432"))
    assert q.attente_restante(o.fichier, T0 + 32) == 400
    assert q.attente_restante(o.fichier, T0 + 500) == 0
    o(reponse(429, retry_after="432"))
    o(reponse(200))
    assert q.attente_restante(o.fichier, T0) == 0


def client_local(tmp_path, monkeypatch, statut, entetes, corps):
    """Vrai ChatGroq et vrai ClientLLM ; seul le transport réseau est remplacé. Retour : client, journal, requêtes reçues, observateur."""
    monkeypatch.setenv("GROQ_API_KEY", "cle-de-test")
    o, recues = observateur(tmp_path), []
    modele = o.brancher(creer_modele)()

    def repondre(requete):
        recues.append(json.loads(requete.content))
        return httpx.Response(statut, headers=entetes, json=corps)
    modele.client._client._client._transport = httpx.MockTransport(repondre)
    modele.client._client._client._mounts = {}
    journal = q.compteur_observe(campagne.JournalContinu, o)(tmp_path / "journal.jsonl")
    return ClientLLM(modele, journal), journal, recues, o


def test_appel_reussi_enregistre_et_requete_inchangee(tmp_path, monkeypatch):
    corps = {"id": "x", "object": "chat.completion", "created": 0, "model": MODELE, "usage": {"prompt_tokens": 90, "completion_tokens": 10, "total_tokens": 100},
             "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "ok"}}]}
    entetes = {"x-ratelimit-limit-requests": "100", "x-ratelimit-remaining-requests": "40"}
    client, journal, recues, o = client_local(tmp_path, monkeypatch, 200, entetes, corps)
    from langchain_core.messages import HumanMessage
    assert client.appeler([HumanMessage("bonjour")], "test").tokens == 100
    assert journal.consommation(MODELE) == (100, 60)
    assert len(journal.fichier.read_text().splitlines()) == len(recues) == 1
    assert recues[0]["model"] == MODELE and recues[0]["messages"] == [{"role": "user", "content": "bonjour"}]
    assert "cle-de-test" not in o.fichier.read_text()


def test_refus_du_jour_un_seul_appel(tmp_path, monkeypatch):
    client, journal, recues, _ = client_local(tmp_path, monkeypatch, 429, {"retry-after": "432"}, {"error": {"message": "Rate limit reached (TPD)"}})
    from langchain_core.messages import HumanMessage
    with pytest.raises(BudgetAtteint):
        client.appeler([HumanMessage("bonjour")], "test")
    assert len(recues) == 1
    assert json.loads(journal.fichier.read_text())["tokens"] == 0
