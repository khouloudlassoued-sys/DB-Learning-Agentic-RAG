"""Vérifie le Web Tool avec le vrai service Tavily : 4 recherches, soit 4 crédits sur 1 000 par mois.

    python scripts/verifier_web.py
    python scripts/verifier_web.py --comparer <ancien recherches.json>      aucun appel, aucun crédit
Écrit results/p3/recherches.json après chaque recherche. Une recherche réussie n'est jamais rejouée.
"""
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests
from dotenv import load_dotenv

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "src"))
from agentic.outils import web  # noqa: E402
from agentic.outils.commun import defauts, texte_pour_llm  # noqa: E402

SORTIE = RACINE / "results" / "p3" / "recherches.json"
# (identifiant, requête, domaine attendu parmi les sources). Ces requêtes ne font partie ni du DEV, ni du TEST.
RECHERCHES = (
    ("R1", "PostgreSQL latest major version release notes", "postgresql.org"),
    ("R2", "SQLite STRICT tables", "sqlite.org"),
    ("R3", "MySQL EXPLAIN ANALYZE statement", "dev.mysql.com"),
    ("R4", "Python sqlite3 placeholders SQL injection", "docs.python.org"),
)


def lire_quota():
    """Consommation du compte (GET /usage), sans coût en crédits. Renvoie None si la clé est refusée."""
    cle = os.environ.get("TAVILY_API_KEY", "").strip()
    if not cle:
        print("ERREUR : TAVILY_API_KEY absente (secret Colab, ou fichier .env en local).")
        return None
    try:
        r = requests.get(f"{web.adresse_api()}/usage", headers={"Authorization": f"Bearer {cle}"}, timeout=web.DELAIS)
    except requests.RequestException as e:
        print(f"Quota non lu ({type(e).__name__}) : les recherches diront si le service répond.")
        return {}
    if r.status_code in (401, 403):
        print("ERREUR : clé Tavily refusée.")
        return None
    try:
        compte = r.json()["account"]
        quota = {n: compte.get(n) for n in ("current_plan", "plan_usage", "plan_limit")}
    except (ValueError, KeyError, TypeError, AttributeError):
        print(f"Quota non lu (code HTTP {r.status_code}) : à consulter sur https://app.tavily.com")
        return {}
    print(f"Offre {quota['current_plan']} : {quota['plan_usage']} crédits utilisés sur {quota['plan_limit']}.")
    return quota


def juger(resultat, domaine):
    """Contrôles automatiques : ils portent sur la forme et la source, pas sur la qualité de l'information."""
    adresses = [e["metadonnees"]["url"] for e in resultat["elements"]]
    return {"format conforme": defauts(resultat) == [],
            "au moins une preuve": resultat["statut"] == "ok",
            "domaines autorisés": all(web.controler_url(u)[1] is None for u in adresses),
            "source attendue présente": any(domaine in e["metadonnees"]["domaine"] for e in resultat["elements"])}


def mesurer(bilan):
    """Qualité de la sélection. Les valeurs sont recalculées depuis l'adresse et le titre, pour les deux exécutions."""
    preuves = {nom: [(e["metadonnees"], web.decrire(e["metadonnees"]["url"], e["metadonnees"]["titre"]))
                     for e in r["resultat"]["elements"]] for nom, r in bilan["recherches"].items()}
    toutes = [p for liste in preuves.values() for p in liste]
    evitables = "inconnu"                          # les résultats écartés n'étaient pas enregistrés avant la correction
    if all("resultats_recus" in r for r in bilan["recherches"].values()):
        evitables = 0
        for nom, r in bilan["recherches"].items():
            lisibles = {x["document"] for x in r["resultats_recus"]
                        if x.get("document") and x["motif_rejet"] in (None, "doublon", "au_dela") and not web.etrangere(x)}
            evitables += sum(web.etrangere(d) and d["document"] in lisibles for _, d in preuves[nom])
    return {"preuves": len(toutes),
            "preuves répétant un document": len(toutes) - sum(len({d["document"] for _, d in l}) for l in preuves.values()),
            "versions différentes de la page": sum(m["version"] not in (None, d["version"]) for m, d in toutes),
            "versions connues, non transmises": sum(m["version"] is None and d["version"] is not None for m, d in toutes),
            "pages de développement non signalées": sum(d["developpement"] and not m.get("developpement") for m, d in toutes),
            "pages étrangères": sum(web.etrangere(d) for _, d in toutes),
            "pages étrangères évitables": evitables,
            "latence moyenne (s)": round(sum(r["duree_s"] for r in bilan["recherches"].values()) / len(bilan["recherches"]), 2)}


def comparer(ancien, nouveau):
    """Affiche les deux exécutions côte à côte, puis la première preuve de chaque recherche, à juger par lecture."""
    avant, apres = mesurer(ancien), mesurer(nouveau)
    print(f"{'Mesure':<40}{'Avant':>9}{'Après':>9}")
    for nom in avant:
        print(f"{nom:<40}{avant[nom]:>9}{apres[nom]:>9}")
    for nom, requete, _ in RECHERCHES:
        print(f"\n{nom} | {requete}")
        for moment, bilan in (("avant", ancien), ("après", nouveau)):
            elements = bilan["recherches"].get(nom, {}).get("resultat", {}).get("elements", [])
            print(f"   1re preuve {moment} : {elements[0]['texte'].splitlines()[0] if elements else 'aucune'}")
    return 0


def main():
    load_dotenv(RACINE / ".env")
    bilan = json.loads(SORTIE.read_text(encoding="utf-8")) if SORTIE.exists() else {"recherches": {}}
    a_faire = [r for r in RECHERCHES if bilan["recherches"].get(r[0], {}).get("resultat", {}).get("statut") not in ("ok", "vide")]
    if a_faire:
        quota = lire_quota()
        if quota is None:
            return 1
        bilan.setdefault("quota_avant", quota)      # à la reprise, le premier relevé est conservé
    else:
        print("Recherches déjà enregistrées : aucun nouvel appel.")
    for nom, requete, domaine in a_faire:
        debut = time.perf_counter()
        recus = []
        resultat = web.rechercher_web(requete, journal=recus)
        bilan["recherches"][nom] = {
            "date": datetime.now(timezone.utc).isoformat(timespec="seconds"), "duree_s": round(time.perf_counter() - debut, 2),
            "caracteres_llm": len(texte_pour_llm(resultat)), "controles": juger(resultat, domaine), "resultat": resultat,
            "resultats_recus": recus}               # avec le motif de rejet : permet de juger aussi ce qui est écarté
        SORTIE.parent.mkdir(parents=True, exist_ok=True)
        SORTIE.write_text(json.dumps(bilan, ensure_ascii=False, indent=2), encoding="utf-8")

    if a_faire:                                     # Tavily peut mettre un peu de temps à compter les dernières recherches
        bilan["quota_apres"] = lire_quota()
        SORTIE.write_text(json.dumps(bilan, ensure_ascii=False, indent=2), encoding="utf-8")

    reussies = 0
    for nom, requete, _ in RECHERCHES:
        r = bilan["recherches"][nom]
        rates = [c for c, ok in r["controles"].items() if not ok]
        reussies += not rates
        print(f"\n{nom} {'RÉUSSIE' if not rates else 'ÉCHOUÉE : ' + ', '.join(rates)} | {requete}")
        print(f"   {r['duree_s']} s, {r['caracteres_llm']} caractères pour le LLM. {r['resultat']['message']}")
        for e in r["resultat"]["elements"]:
            m = e["metadonnees"]
            print(f"   [{e['id']}] score {m['score']} | version {m['version']} | publié {m['date_publication']} | {m['titre']}")
            print(f"      {m['url']}")
    print(f"\nRecherches réelles réussies : {reussies}/{len(RECHERCHES)}")
    return 0 if reussies == len(RECHERCHES) else 1


if __name__ == "__main__":
    if sys.argv[1:2] == ["--comparer"]:
        sys.exit(comparer(json.loads(Path(sys.argv[2]).read_text(encoding="utf-8")), json.loads(SORTIE.read_text(encoding="utf-8"))))
    sys.exit(main())
