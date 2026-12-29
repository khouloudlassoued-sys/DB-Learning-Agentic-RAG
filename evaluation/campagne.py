"""Campagnes de P7 : une série de questions pour un système, avec quota réservé, empreinte et reprise.

    python evaluation/campagne.py plan                                                   # gratuit
    python evaluation/campagne.py geler                                                  # gratuit : fige les configurations
    python evaluation/campagne.py lancer --systeme S0 --jeu dev --autoriser-appels       # CONSOMME DU QUOTA
    python evaluation/campagne.py lancer --systeme S0 --jeu test --autoriser-appels --mesure-finale

Complète evaluation/executer.py (P4), qui n'est pas modifié. Règles :
- une question commence seulement si le quota permet de la finir ;
- une réponse interrompue par le quota est mise de côté, jamais comptée ;
- une panne technique est rejouée une fois ; une mauvaise réponse n'est jamais rejouée ;
- toutes les réponses d'un système portent la même empreinte.
"""
import argparse
import datetime
import hashlib
import json
import math
import os
import re
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[1] / "src")]
from agentic.budgets import JOUR, BudgetAtteint, JournalQuota  # noqa: E402
from evaluation import commun as c, geler, systemes  # noqa: E402

CONFIG = c.RACINE / "configs/p7_architectures.json"
SORTIES = c.RACINE / "results/evaluation"
CLASSES_COMMUNES = ("documents", "documents_absent")            # questions posées à S0, S1 et S2
# (appels, tokens) moyens par classe, mesurés en S2 pendant P5 et P6 : docs/P7.md, section Budget
COUTS_S2 = {"documents": (3, 5_903), "documents_absent": (4, 10_378), "sql": (3, 3_817), "web": (5, 12_032),
            "documents_sql": (4.33, 11_680), "documents_web": (5, 13_913), "sql_web": (4, 6_548), "documents_sql_web": (5, 13_757)}
COUT_S0 = (1, 2_738)                                            # moyenne de 36 réponses de Qwen, décembre 2026
COUTS_S1 = {"documents": (3, 5_900), "documents_absent": (4, 11_500)}   # estimation, jamais mesuré avant P7

PLAFOND_REDUIT = 950                                            # sous la limite de 1 000 tokens de sortie par minute
MOTIF_SORTIE = re.compile(r"Request too large.*output tokens per minute", re.S)
MOTIF_QUOTA = re.compile(r"quota Groq atteint|seuil d'arrêt|limite par minute|trop grande pour Groq")
MOTIF_PANNE = re.compile(r"^(Groq \d{3} |API\w+Error|réseau)")


# ------------------------------------------------------------------ quota
class JournalContinu(JournalQuota):
    """Même journal, mais le quota du jour se recharge en continu : 200 000 tokens par jour = 2,3 tokens par seconde.

    Hypothèse vérifiée pour les requêtes (en-têtes Groq), déduite pour les tokens. Si elle est fausse, Groq refuse
    l'appel (429, aucun token consommé) et la série s'arrête proprement.
    """

    def consommation(self, modele, duree=JOUR):
        if duree != JOUR:
            return super().consommation(modele, duree)
        tokens = requetes = 0.0
        precedent = None
        appels = sorted(self._lignes(modele, 7 * JOUR), key=lambda l: l["instant"])
        for instant, cout in [(l["instant"], l["tokens"]) for l in appels] + [(self.horloge(), None)]:
            ecoule = instant - precedent if precedent is not None else 0
            tokens = max(0.0, tokens - ecoule * self.tokens_jour / JOUR)
            requetes = max(0.0, requetes - ecoule * self.requetes_jour / JOUR)
            precedent = instant
            if cout is not None:
                tokens, requetes = tokens + cout, requetes + 1
        return math.ceil(tokens), math.ceil(requetes)


def ouvrir_journal(compteur, fichier=None):
    classe = {"fenetre": JournalQuota, "continu": JournalContinu}[compteur]
    return classe(fichier or c.RACINE / "results/quota_groq.jsonl")


def disponible(journal, modele):
    """(tokens, requêtes) utilisables avant le seuil d'arrêt."""
    tokens, requetes = journal.consommation(modele)
    return int(journal.seuil * journal.tokens_jour) - tokens, int(journal.seuil * journal.requetes_jour) - requetes


# ------------------------------------------------------------------ S0 : RAG d'origine, appel Groq protégé
class CompteurProtege(systemes.CompteurGroq):
    """Le premier appel est toujours celui de la baseline (1 024). Seul un refus de Groq change la suite."""

    def remettre_a_zero(self):
        super().remettre_a_zero()
        self.plafond_reduit, self.refus = False, 0

    def __call__(self, messages, modele, parametres):
        res = super().__call__(messages, modele, parametres)
        if res.get("http") == 429 and MOTIF_SORTIE.search(res.get("erreur") or ""):
            self.appels -= 1                                    # refus : aucune génération
            self.plafond_reduit = True
            res = super().__call__(messages, modele, parametres | {"max_completion_tokens": PLAFOND_REDUIT})
        if res.get("http") == 429:
            from rag.generation import duree_en_secondes
            self.appels, self.refus = self.appels - 1, self.refus + 1
            attente = duree_en_secondes((res.get("entetes") or {}).get("retry-after")) or 10.0
            if attente > 120 or self.refus > 3:                  # quota du jour, ou refus répétés : arrêt propre
                raise BudgetAtteint(f"quota Groq atteint : {(res.get('erreur') or '')[:60]}")
            self.attente += attente                             # generation.py va attendre : à exclure de la latence
        return res


def creer_s0(racine, journal, appel_http=None):
    """Comme systemes.creer_s0 : même pipeline, mêmes contrôles d'empreintes. Seul le compteur est remplacé."""
    import requests
    from rag import generation, qa
    if appel_http is None:
        if not os.environ.get("GROQ_API_KEY"):
            raise SystemExit("GROQ_API_KEY absente de l'environnement.")
        appel_http = lambda m, modele, p: generation.appeler_groq(m, modele, p, os.environ["GROQ_API_KEY"], requests.post)  # noqa: E731
    pipeline = qa.charger_pipeline(racine)
    compteur = CompteurProtege(journal, appel_http)
    ressources, controles = qa.charger_generation(racine, pipeline, compteur, cache=None)
    echecs = [nom for nom, statut, _ in controles if statut == "ERREUR"]
    if echecs or ressources["mode"] != "valide":
        raise SystemExit(f"Configuration du RAG non conforme : {echecs or ressources['mode']}")
    pipeline["vectoriser"]("préchauffage")

    def repondre(question):
        compteur.remettre_a_zero()
        resultat = qa.answer_question(question, ressources=ressources, contourner_cache=True)
        rep = systemes.convertir_s0(resultat, compteur, pipeline["position"], ressources["modele"])
        # Une sortie que le RAG refuse d'afficher est un échec de S0, pas une panne : elle n'est pas rejouable
        return rep | {"plafond_reduit": compteur.plafond_reduit, "plafond_sortie": PLAFOND_REDUIT if compteur.plafond_reduit else ressources["parametres"]["max_completion_tokens"],
                       "panne": resultat["statut"] == "erreur_technique"}
    return repondre


def charger(systeme, journal):
    return creer_s0(c.RACINE, journal) if systeme == "S0" else systemes.charger(systeme, c.RACINE, journal)


# ------------------------------------------------------------------ configuration figée
def fichiers_de(systeme, config=None):
    config = config or c.lire_json(CONFIG)
    return [f for g in config["systemes"][systeme]["groupes"] for f in config["groupes"][g]]


def empreinte(systeme, racine=c.RACINE, config=None):
    """Empreinte courte de tous les fichiers dont dépend un système. Un fichier absent est une erreur."""
    h = hashlib.sha256()
    for f in fichiers_de(systeme, config):
        h.update(f.encode() + (Path(racine) / f).read_bytes().replace(b"\r\n", b"\n"))      # identique sous Windows
    return h.hexdigest()[:12]


def geler_configuration(sorties=SORTIES):
    """Écrit configuration.json. Retour : liste des écarts avec une configuration déjà figée et déjà utilisée sur le TEST."""
    config, fichier = c.lire_json(CONFIG), Path(sorties) / "configuration.json"
    actuelles = {s: empreinte(s, config=config) for s in config["systemes"]}
    ecarts = []
    if fichier.exists():
        figees = c.lire_json(fichier)["empreintes"]
        ecarts = [s for s in actuelles if figees.get(s) != actuelles[s] and c.lire_jsonl(Path(sorties) / "test" / f"{s}.jsonl")]
        if ecarts or figees == actuelles:
            return ecarts
    c.ecrire_json(fichier, {"date": maintenant(), "empreintes": actuelles, "commun": config["commun"],
                            "systemes": config["systemes"], "gel_test": c.sha256(c.MANIFESTE) if c.MANIFESTE.exists() else None})
    return []


def maintenant():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


# ------------------------------------------------------------------ fichiers de résultats
def reparer(fichier):
    """Une coupure peut laisser une ligne incomplète. Elle est mise de côté, sans être perdue. Retour : nombre de lignes écartées."""
    fichier = Path(fichier)
    if not fichier.exists():
        return 0
    bonnes, mauvaises = [], []
    for ligne in fichier.read_text(encoding="utf-8", errors="replace").splitlines():
        if ligne.strip():
            try:
                json.loads(ligne)
                bonnes.append(ligne)
            except ValueError:
                mauvaises.append(ligne)
    if mauvaises:
        with open(fichier.with_suffix(".incomplet.txt"), "a", encoding="utf-8") as f:
            f.write("\n".join(mauvaises) + "\n")
        provisoire = fichier.with_suffix(".tmp")
        provisoire.write_text("".join(l + "\n" for l in bonnes), encoding="utf-8")
        os.replace(provisoire, fichier)
    return len(mauvaises)


def ajouter(fichier, ligne):
    fichier = Path(fichier)
    fichier.parent.mkdir(parents=True, exist_ok=True)
    with open(fichier, "a", encoding="utf-8") as f:
        f.write(json.dumps(ligne, ensure_ascii=False) + "\n")
        f.flush()
        os.fsync(f.fileno())


def ordonner(questions):
    """Questions communes d'abord : la comparaison principale est complète même si le quota manque ensuite."""
    return sorted(questions, key=lambda q: q["classe"] not in CLASSES_COMMUNES)


def restantes(questions, systeme, faits, rejouer_pannes=False):
    """Questions à poser. Une panne se rejoue sur demande, une seule fois."""
    essais = {}
    for r in faits:
        essais.setdefault(r["question_id"], []).append(r)
    rejouable = lambda q: rejouer_pannes and len(essais[q]) == 1 and essais[q][0].get("panne")    # noqa: E731
    return [q for q in ordonner(questions) if systeme in q["systemes"] and (q["id"] not in essais or rejouable(q["id"]))]


def cout_prevu(systeme, classe):
    if systeme == "S0":
        return COUT_S0
    return COUTS_S1.get(classe, COUTS_S2[classe]) if systeme == "S1" else COUTS_S2[classe]


def prevoir(systeme, questions):
    couts = [cout_prevu(systeme, q["classe"]) for q in questions]
    return round(sum(a for a, _ in couts)), round(sum(t for _, t in couts))


# ------------------------------------------------------------------ une série
def lancer(questions, systeme, jeu, repondre, dossier, journal, modele, version, reserve=(19_000, 8)):
    """Pose les questions restantes. Retour : (réponses enregistrées, raison de l'arrêt ou "")."""
    dossier, nb = Path(dossier), 0
    fichier = dossier / f"{systeme}.jsonl"
    for q in questions:
        tokens, requetes = disponible(journal, modele)
        if tokens < reserve[0] or requetes < reserve[1]:
            return nb, (f"quota insuffisant pour finir {q['id']} : {tokens} tokens et {requetes} requêtes disponibles, "
                        f"{reserve[0]} et {reserve[1]} réservés")
        try:
            rep = systemes.executer_une(repondre, q["question"])
        except BudgetAtteint as e:
            ajouter(dossier / "interrompues.jsonl", {"systeme": systeme, "question_id": q["id"], "date": maintenant(), "motif": str(e)})
            return nb, f"{q['id']} interrompue, à refaire : {e}"
        ligne = {"systeme": systeme, "jeu": jeu, "question_id": q["id"], "date": maintenant(), "empreinte": version} | rep
        if MOTIF_QUOTA.search(rep["erreur"]):                    # réponse rédigée, mais vérification empêchée par le quota
            ajouter(dossier / "interrompues.jsonl", ligne | {"motif": rep["erreur"]})
            return nb, f"{q['id']} interrompue avant sa vérification, à refaire"
        ligne["panne"] = bool(rep.get("panne") or MOTIF_PANNE.search(rep["erreur"]))
        ajouter(fichier, ligne)
        nb += 1
        if rep.get("plafond_reduit"):
            print(f"  {q['id']} : Groq a refusé 1 024 tokens de sortie, réponse obtenue avec {rep['plafond_sortie']}")
        print(f"  {q['id']} : {rep['statut']}, {rep['appels_llm']} appel(s), {rep['tokens_entree'] + rep['tokens_sortie']} tokens, "
              f"{rep['latence_s']} s + {rep['attente_quota_s']:.0f} s d'attente" + (" [panne]" if ligne["panne"] else ""), flush=True)
    return nb, ""


def charger_etat(systeme, jeu, sorties=SORTIES, rejouer_pannes=False):
    """(questions restantes, réponses déjà enregistrées), après réparation du fichier."""
    fichier = Path(sorties) / jeu / f"{systeme}.jsonl"
    if n := reparer(fichier):
        print(f"{n} ligne(s) incomplète(s) mise(s) de côté : {fichier.with_suffix('.incomplet.txt').name}")
    faits = c.lire_jsonl(fichier)
    questions = c.lire_json(c.JEUX[jeu])["questions"]
    return restantes(questions, systeme, faits, rejouer_pannes), faits


def refus(o, faits, version, sorties):
    """Raisons de ne pas lancer la série (liste vide : autorisé)."""
    raisons = []
    if not o.autoriser_appels:
        raisons.append("option --autoriser-appels absente")
    if {r.get("empreinte") for r in faits} - {version}:
        raisons.append("des réponses existent avec une autre configuration : ouvrir une nouvelle exécution")
    if o.jeu == "test":
        if not o.mesure_finale:
            raisons.append("option --mesure-finale absente")
        raisons += geler.verifier()
        figee = Path(sorties) / "configuration.json"
        if not figee.exists():
            raisons.append("configuration non figée : lancer « geler »")
        elif c.lire_json(figee)["empreintes"].get(o.systeme) != version:
            raisons.append("configuration différente de celle qui a été figée")
    return raisons


def afficher_plan(compteur, sorties):
    config, modele = c.lire_json(CONFIG), c.lire_json(CONFIG)["commun"]["modele"]
    print(f"{'Jeu':<6}{'Système':<9}{'Faites':>7}{'Restantes':>11}{'Appels':>8}{'Tokens':>9}  Empreinte")
    for jeu in ("dev", "test"):
        if not c.JEUX[jeu].exists():
            print(f"{jeu:<6}jeu absent")
            continue
        for s in config["systemes"]:
            reste, faits = charger_etat(s, jeu, sorties)
            appels, tokens = prevoir(s, reste)
            print(f"{jeu:<6}{s:<9}{len({r['question_id'] for r in faits}):>7}{len(reste):>11}{appels:>8}{tokens:>9}  {empreinte(s, config=config)}")
    for nom in ("fenetre", "continu"):
        tokens, requetes = disponible(ouvrir_journal(nom), modele)
        print(f"Quota avant l'arrêt à 90 %, compteur « {nom} » : {tokens} tokens, {requetes} requêtes" + (" (choisi)" if nom == compteur else ""))


def main():
    p = argparse.ArgumentParser(description="Campagnes de mesure de P7")
    p.add_argument("action", choices=["plan", "geler", "lancer"])
    p.add_argument("--systeme", choices=c.SYSTEMES)
    p.add_argument("--jeu", choices=list(c.JEUX))
    p.add_argument("--questions", default="", help="identifiants séparés par des virgules (essai DEV)")
    p.add_argument("--communes", action="store_true", help="seulement les questions posées à S0, S1 et S2")
    p.add_argument("--max-questions", type=int)
    p.add_argument("--compteur", choices=["fenetre", "continu"], default="continu")
    p.add_argument("--autoriser-appels", action="store_true")
    p.add_argument("--mesure-finale", action="store_true")
    p.add_argument("--rejouer-pannes", action="store_true")
    o = p.parse_args()
    if o.action == "plan":
        return afficher_plan(o.compteur, SORTIES)
    if o.action == "geler":
        ecarts = geler_configuration()
        if ecarts:
            sys.exit(f"REFUS : {', '.join(ecarts)} a déjà répondu à des questions TEST avec une autre configuration.")
        return print("Configurations figées :", c.lire_json(SORTIES / "configuration.json")["empreintes"])
    if not (o.systeme and o.jeu):
        p.error("lancer demande --systeme et --jeu")
    config = c.lire_json(CONFIG)
    if o.systeme not in config["systemes"]:
        sys.exit(f"{o.systeme} n'est pas décrit dans {CONFIG.name}.")
    version = empreinte(o.systeme, config=config)
    reste, faits = charger_etat(o.systeme, o.jeu, SORTIES, o.rejouer_pannes)
    if o.questions:
        reste = [q for q in reste if q["id"] in o.questions.split(",")]
    if o.communes:
        reste = [q for q in reste if q["classe"] in CLASSES_COMMUNES]
    reste = reste[:o.max_questions]
    appels, tokens = prevoir(o.systeme, reste)
    print(f"{o.systeme} sur {o.jeu} : {len(reste)} question(s) à poser, environ {appels} appels et {tokens} tokens.")
    if not reste:
        return
    if raisons := refus(o, faits, version, SORTIES):
        sys.exit("REFUS : " + " ; ".join(raisons))
    fiche, journal = config["systemes"][o.systeme], ouvrir_journal(o.compteur)
    nb, arret = lancer(reste, o.systeme, o.jeu, charger(o.systeme, journal), SORTIES / o.jeu, journal, config["commun"]["modele"],
                       version, (fiche["reserve_tokens"], fiche["reserve_requetes"]))
    print(f"{nb} réponse(s) enregistrée(s)." + (f" Arrêt propre : {arret}. Relancer la même cellule plus tard." if arret else " Série terminée."))


if __name__ == "__main__":
    main()
