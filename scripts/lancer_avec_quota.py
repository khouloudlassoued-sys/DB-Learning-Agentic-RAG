"""Gestion commune du quota Groq pour les essais réels de P8a et de P8b.

    python scripts/lancer_avec_quota.py etat                     # gratuit : les deux estimations, aucun appel
    python scripts/lancer_avec_quota.py lancer --compteur continu --autoriser-appels scripts/essais_p8a.py reel --questions DEV-03 --lancer
    python scripts/lancer_avec_quota.py lancer --compteur prudent --autoriser-appels scripts/essais_p8b.py reel --groupe etape1

Aucun fichier existant n'est modifié et aucun nouveau calcul de quota n'est écrit ici :
- compteur « prudent » : agentic/budgets.py, celui que P8a et P8b utilisent déjà (24 heures glissantes) ;
- compteur « continu » : evaluation/campagne.py, celui de P7. La recharge continue est une HYPOTHÈSE, non documentée par Groq.
Le compteur choisi remplace celui du script seulement pendant ce lancement. Le journal results/quota_groq.jsonl reste commun.

En plus, les en-têtes de quota envoyés par Groq sont notés. Pour la journée, Groq ne donne que les REQUÊTES restantes : le
nombre de requêtes retenu est donc le plus sévère entre le compteur local et Groq. Pour les tokens, les en-têtes ne donnent
que la minute : le total du jour reste une estimation locale.
"""
import argparse
import json
import runpy
import sys
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

RACINE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RACINE), str(RACINE / "src"), str(RACINE / "scripts")]
from agentic import budgets, llm  # noqa: E402
from agentic.budgets import JOUR, JournalQuota  # noqa: E402
from agentic.config import MODELE  # noqa: E402
from evaluation.campagne import JournalContinu, disponible  # noqa: E402

JOURNAL = RACINE / "results" / "quota_groq.jsonl"
COMPTEURS = {"prudent": JournalQuota, "continu": JournalContinu}
SCRIPTS = {"essais_p8a.py": "p8a", "essais_p8b.py": "p8b"}
# Marge demandée avant une question par les scripts eux-mêmes (tokens, requêtes)
MARGES = {"P8a, DEV-03": (19_000, 8), "P8b, DEV-05": (20_994, 16)}
AVANT_APPEL = "Quota confirmé par Groq : inconnu avant le premier appel. Les requêtes restantes du jour seront lues dans sa réponse."
ENTETES = ("limit-requests", "remaining-requests", "reset-requests", "limit-tokens", "remaining-tokens", "reset-tokens")


# ------------------------------------------------------------------ informations envoyées par Groq
class Observateur:
    """Lit les en-têtes de chaque réponse de Groq, sans rien changer à la requête ni à la réponse."""

    def __init__(self, fichier, horloge=time.time):
        self.fichier, self.horloge, self.dernier = Path(fichier), horloge, None

    def __call__(self, reponse):
        ligne = {"instant": self.horloge(), "http": reponse.status_code, "retry_after": reponse.headers.get("retry-after")}
        ligne |= {nom: reponse.headers.get(f"x-ratelimit-{nom}") for nom in ENTETES}
        self.fichier.parent.mkdir(parents=True, exist_ok=True)
        with open(self.fichier, "a", encoding="utf-8") as f:
            f.write(json.dumps(ligne) + "\n")
        if nombre(ligne["remaining-requests"]) is not None:
            self.dernier = ligne

    def requetes_utilisees(self):
        """Requêtes du jour déjà comptées par Groq, ou 0 si Groq n'a encore rien indiqué pendant ce lancement."""
        limite, reste = (nombre((self.dernier or {}).get(n)) for n in ("limit-requests", "remaining-requests"))
        return limite - reste if limite is not None and reste is not None else 0

    def brancher(self, creer_modele):
        def creer(*args, **options):
            modele = creer_modele(*args, **options)
            modele.client._client._client.event_hooks["response"].append(self)
            return modele
        return creer


def nombre(texte):
    try:
        return int(float(texte))
    except (TypeError, ValueError):
        return None


def attente_restante(fichier, maintenant):
    """Secondes à attendre encore, si la dernière réponse de Groq était un refus 429 avec un délai."""
    lignes = Path(fichier).read_text(encoding="utf-8").splitlines() if Path(fichier).is_file() else []
    if not lignes:
        return 0
    derniere = json.loads(lignes[-1])
    delai = nombre(derniere["retry_after"]) if derniere["http"] == 429 else None
    return max(0, round(derniere["instant"] + (delai or 0) - maintenant))


# ------------------------------------------------------------------ compteurs
def compteur_observe(classe, observateur):
    """Le compteur choisi, avec un seul ajout : les requêtes du jour ne sont jamais estimées plus bas que chez Groq."""
    class Compteur(classe):
        def consommation(self, modele, duree=JOUR):
            tokens, requetes = super().consommation(modele, duree)
            return tokens, max(requetes, observateur.requetes_utilisees()) if duree == JOUR else requetes
    return Compteur


def ouverture_prudente(fichier, tokens, requetes, maintenant=None):
    """Premier instant où le compteur prudent laisse cette marge : maintenant, ou quand assez d'appels ont plus de 24 heures."""
    maintenant = maintenant or time.time()
    sorties = [l["instant"] + JOUR + 1 for l in JournalQuota(fichier, horloge=lambda: maintenant)._lignes(MODELE, JOUR)]
    for instant in [maintenant, *sorted(sorties)]:
        reste = disponible(JournalQuota(fichier, horloge=lambda: instant), MODELE)
        if reste[0] >= tokens and reste[1] >= requetes:
            return instant
    return None


def heure(instant):
    return datetime.fromtimestamp(instant, ZoneInfo("Europe/Paris")).strftime("%d/%m à %H:%M")


def afficher_etat(fichier=JOURNAL):
    """Les deux estimations, à partir du même journal. Aucun appel."""
    if not Path(fichier).is_file():
        raise SystemExit("ARRÊT : results/quota_groq.jsonl est absent. Ouvrir d'abord l'exécution (section 1.3 du notebook).")
    maintenant = time.time()
    print(f"Estimations locales du {heure(maintenant)} (heure de Paris), avant le seuil de 90 %")
    for nom, classe in COMPTEURS.items():
        tokens, requetes = disponible(classe(fichier), MODELE)
        print(f"  compteur {nom:<8} : {tokens:>8} tokens et {requetes:>4} requêtes disponibles")
        for essai, (t, r) in MARGES.items():
            print(f"    {essai} (marge {t} tokens, {r} requêtes) : {'possible' if tokens >= t and requetes >= r else 'BLOQUÉ'}")
    for essai, marge in MARGES.items():
        instant = ouverture_prudente(fichier, *marge)
        print(f"  {essai}, compteur prudent : ouvert à partir du {heure(instant)}" if instant else f"  {essai} : jamais ouvert en compteur prudent")


# ------------------------------------------------------------------ lancement
def lancer(compteur, script, arguments):
    """Lance un script d'essais avec le compteur choisi. Le script garde ses contrôles, ses réserves et sa reprise."""
    observateur = Observateur(RACINE / "results" / SCRIPTS[Path(script).name] / "quota_entetes.jsonl")
    if attente := attente_restante(observateur.fichier, time.time()):
        raise SystemExit(f"ARRÊT : Groq a refusé le dernier appel et demande d'attendre encore {attente} s. Aucun appel effectué.")
    afficher_etat()
    print(AVANT_APPEL)
    print(f"Compteur choisi : {compteur}\n", flush=True)
    budgets.JournalQuota = compteur_observe(COMPTEURS[compteur], observateur)       # pour ce lancement seulement
    llm.creer_modele = observateur.brancher(llm.creer_modele)
    sys.argv = [script, *arguments]
    code = 0
    try:
        runpy.run_path(str(RACINE / "scripts" / Path(script).name), run_name="__main__")
    except SystemExit as e:
        code = e.code
    if d := observateur.dernier:
        print(f"\nConfirmé par Groq : {d['remaining-requests']} requêtes restantes sur {d['limit-requests']} pour la journée "
              f"(recharge complète annoncée dans {d['reset-requests']}).")
        print("Tokens de la journée : non communiqués par Groq, estimation locale seulement.")
        afficher_etat()
    return code


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Quota Groq commun à P8a et P8b")
    sous = p.add_subparsers(dest="commande", required=True)
    sous.add_parser("etat", help="affiche les deux estimations, sans aucun appel")
    s = sous.add_parser("lancer", help="lance un script d'essais avec le compteur choisi")
    s.add_argument("--compteur", required=True, choices=list(COMPTEURS))
    s.add_argument("--autoriser-appels", action="store_true", help="obligatoire : ce lancement consomme du quota Groq")
    s.add_argument("script", choices=[f"scripts/{n}" for n in SCRIPTS])
    s.add_argument("arguments", nargs=argparse.REMAINDER)
    o = p.parse_args()
    if o.commande == "etat":
        afficher_etat()
        sys.exit(print(AVANT_APPEL))
    if not o.autoriser_appels:
        sys.exit("REFUS : option --autoriser-appels absente. Aucun appel effectué.")
    sys.exit(lancer(o.compteur, o.script, o.arguments))
