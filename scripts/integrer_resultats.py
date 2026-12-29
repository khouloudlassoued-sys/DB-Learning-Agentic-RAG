"""Prépare les tableaux du rapport à partir des exécutions VALIDÉES de P7, P8a et P8b. Aucun appel LLM.

    python scripts/integrer_resultats.py etat   --permanent DOSSIER_PERMANENT
    python scripts/integrer_resultats.py ecrire --permanent DOSSIER_PERMANENT --sortie DEPOT

etat   : dit, pour chaque phase, si ses résultats peuvent entrer dans le rapport, et sinon ce qui manque.
ecrire : écrit docs/resultats/PX_synthese.md, avec les tableaux et les figures. Une phase non prête est ignorée.

Une phase est prête si son exécution est validée, si ses fichiers n'ont pas changé depuis et, pour P7, si toutes les réponses
obtenues sont annotées. Les questions, les réponses et les pages Web ne sont jamais copiées.
"""
import argparse
import csv
import hashlib
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from agentic.executions import derniere_validee, lire_json, lister  # noqa: E402

PHASES = ("P7", "P8a", "P8b")
TITRES = {"documentaire": "Questions documentaires communes", "fonctionnelle": "Toutes les questions communes à S0 et S2",
          "sources ajoutées": "Questions qui demandent SQL ou le Web"}
# Métriques gardées pour le rapport, dans l'ordre de lecture : jugement annoté, contrôles automatiques, coût
METRIQUES = ("questions", "réponses annotées", "exactitude", "complétude", "pertinence (0 à 2)", "fidélité", "citations correctes", "réponses avec hallucination",
             "tâches réussies", "statut conforme", "sélection exacte des outils", "réussite multi-sources", "résultat SQL identique",
             "reformulations réussies", "réponses corrigées", "limites respectées", "appels LLM par question", "tokens par question",
             "tokens d'entrée par question", "tokens de sortie par question", "tokens au total", "latence moyenne (s)", "attente de quota moyenne (s)", "crédits Tavily")


def fichier(dossier, phase, nom):
    """Fichier d'une exécution, contrôlé avec l'empreinte écrite dans son manifeste."""
    fiches = {f["nom"]: f["sha256"] for f in lire_json(dossier / f"{phase}_manifest.json")["fichiers"]}
    if nom not in fiches or not (dossier / nom).is_file():
        raise ValueError(f"{nom} absent de l'exécution")
    if hashlib.sha256((dossier / nom).read_bytes()).hexdigest() != fiches[nom]:
        raise ValueError(f"{nom} modifié depuis sa sauvegarde")
    return dossier / nom


def examiner(permanent, phase):
    """(dossier validé ou None, raison de ne pas intégrer ou chaîne vide)."""
    dossier = derniere_validee(permanent, phase)
    if dossier is None:
        executions = lister(permanent, phase)
        return None, f"{executions[-1]['execution']} non validée" if executions else "aucune exécution"
    try:
        bilan = lire_json(fichier(dossier, phase, f"{phase}_bilan.json"))
        if phase == "P7":
            fichier(dossier, phase, "P7_comparaison.csv")
            faites, attendues = bilan["annotation"].split("/")
            if faites != attendues or attendues == "0":
                return dossier, f"annotation incomplète : {bilan['annotation']}"
    except (ValueError, KeyError) as e:
        return dossier, str(e)
    return dossier, ""


# ------------------------------------------------------------------ écriture
def lisible(valeur):
    """7030.167 -> 7 030 ; 2.615 -> 2,62 ; « 5/6 » reste « 5/6 » ; une valeur absente reste un tiret."""
    try:
        x = float(valeur)
    except (TypeError, ValueError):
        return valeur or "—"
    texte = f"{x:,.0f}" if x == int(x) or abs(x) >= 100 else f"{x:,.2f}"
    return texte.replace(",", "\u202f").replace(".", ",")


def tableau(entetes, lignes):
    return "\n".join(["| " + " | ".join(entetes) + " |", "|---" + "|---:" * (len(entetes) - 1) + "|",
                      *("| " + " | ".join(str(v) for v in l) + " |" for l in lignes)])


def pertinence(evaluation, groupe, systemes):
    """Moyenne de la note de pertinence sur les questions du groupe : le bilan de P7 ne la résume pas."""
    documentaires = ("documents", "documents_absent")
    communes = set.intersection(*({l["question_id"] for l in evaluation if l["systeme"] == s} for s in systemes))
    retenues = [l for l in evaluation if l["question_id"] in communes and l["pertinence"] != ""
                and (groupe == "fonctionnelle" or (l["classe"] in documentaires) == (groupe == "documentaire"))]
    notes = {s: [float(l["pertinence"]) for l in retenues if l["systeme"] == s] for s in systemes}
    return {s: sum(n) / len(n) if n else "" for s, n in notes.items()}


def lire_csv(chemin):
    with chemin.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, delimiter=";"))


def synthese_p7(dossier):
    bilan = lire_json(dossier / "P7_bilan.json")
    mesures, evaluation = lire_csv(dossier / "P7_comparaison.csv"), lire_csv(fichier(dossier, "P7", "P7_evaluation.csv"))
    parties = ["Réponses obtenues : " + ", ".join(f"{s} {n}" for s, n in bilan["reponses"].items())
               + f". Réponses annotées : {bilan['annotation']}. Empreintes : "
               + ", ".join(f"{s} `{'`, `'.join(e)}`" for s, e in bilan["empreintes"].items()) + "."]
    parties.append("Les notes ont été proposées par une IA, puis relues et validées. Ce n'est pas une annotation humaine indépendante. "
                   "Une « hallucination » est ici une affirmation non soutenue par les preuves citées.")
    manquantes = {s: ids for s, ids in bilan["manquantes"].items() if ids}
    if manquantes:
        parties.append("**Mesure incomplète.** Questions non exécutées : " + " ; ".join(f"{s} : {', '.join(ids)}" for s, ids in manquantes.items()) + ".")
    for groupe, titre in TITRES.items():
        valeurs = {l["metrique"]: l for l in mesures if l["groupe"] == groupe}
        if not valeurs:
            parties.append(f"## {titre}\n\nAucune question commune exécutée.")
            continue
        systemes = [s for s in ("S0", "S1", "S2") if any(l[s] not in ("", None) for l in valeurs.values())]
        valeurs["pertinence (0 à 2)"] = pertinence(evaluation, groupe, systemes)
        parties.append(f"## {titre}\n\n" + tableau(["Mesure", *systemes], [[m, *(lisible(valeurs[m][s]) for s in systemes)] for m in METRIQUES if m in valeurs]))
    r = bilan.get("reflection")
    if r:
        parties.append("## Reflection\n\n" + tableau(["Mesure", "Valeur"], [
            ["Questions vérifiées", r["questions_verifiees"]], ["Réponses corrigées", r["corrigees"]],
            ["Corrections demandées par Python", r["corrections_demandees_par_python"]],
            ["Corrections demandées par le Critic", r["corrections_demandees_par_le_critic"]],
            *([nom, "—" if r[cle] is None else f"{lisible(100 * r[cle])} %"] for nom, cle in
              (("Part du Critic dans les tokens", "part_du_critic"), ("Part des corrections dans les tokens", "part_des_corrections")))]))
    return parties


def synthese_p8(dossier, phase):
    bilan = lire_json(dossier / f"{phase}_bilan.json")
    etats = {True: "Satisfait", False: "Non satisfait", None: "Non mesuré"}
    parties = ["## Critères\n\n" + tableau(["Critère", "État"], [[c, etats[v]] for c, v in bilan["criteres"].items()])]
    if bilan.get("comparaison_S2_S3"):
        parties.append("## S2 et S3, mêmes questions\n\n" + tableau(["Question", "Tokens S2", "Tokens S3", "Appels S2", "Appels S3", "Mêmes lignes SQL"], [
            [c["question"], lisible(c["tokens_S2"]), lisible(c["tokens_S3"]), c["appels_S2"], c["appels_S3"], "oui" if c["memes_lignes_sql"] else "non"]
            for c in bilan["comparaison_S2_S3"]]))
    if bilan.get("totaux"):
        t = bilan["totaux"]
        parties.append(f"## S2 et S4, {len(bilan['questions_communes'])} questions communes\n\n" + tableau(["Mesure", *t], [
            [nom, *(lisible(t[s][cle]) for s in t)] for nom, cle in (("Réponses conformes", "conformes"), ("Appels LLM", "appels_llm"),
                                                                    ("Tokens", "tokens"), ("Durée sans attente (s)", "duree_s"))]))
        parties.append("La durée ne mesure pas l'architecture seule : le premier encodage d'une recherche documentaire peut être très lent, "
                       "et les deux systèmes n'ont pas été mesurés le même jour.")
    return parties


def ecrire(permanent, sortie):
    """Retour : fichiers écrits. Chaque synthèse commence par l'exécution dont elle vient."""
    cible, ecrits = Path(sortie) / "docs" / "resultats", []
    for phase in PHASES:
        dossier, manque = examiner(permanent, phase)
        if manque:
            continue
        cible.mkdir(parents=True, exist_ok=True)
        manifeste = lire_json(dossier / f"{phase}_manifest.json")
        parties = synthese_p7(dossier) if phase == "P7" else synthese_p8(dossier, phase)
        if phase == "P7":
            for f in ["P7_comparaison.csv", "P7_evaluation.csv", *sorted(x["nom"] for x in manifeste["fichiers"] if x["nom"].startswith("figures/"))]:
                source = fichier(dossier, phase, f)
                # Le dépôt peut contenir la même figure avec un sous-titre exact : elle remplace alors l'originale
                if source.suffix == ".png" and (Path(sortie) / "docs" / "figures_p7" / source.name).is_file():
                    parties.append(f"![{source.stem}](../figures_p7/{source.name})")
                    continue
                shutil.copy(source, cible / source.name)
                ecrits.append(cible / source.name)
                if source.suffix == ".png":
                    parties.append(f"![{source.stem}]({source.name})")
        titre = f"# {phase} : résultats validés\n\nExécution `{dossier.name}`, validée le {manifeste['validation']['date'][:10]}."
        (cible / f"{phase}_synthese.md").write_text("\n\n".join([titre, *parties]) + "\n", encoding="utf-8", newline="\n")
        ecrits.append(cible / f"{phase}_synthese.md")
    return ecrits


def main(arguments=None):
    p = argparse.ArgumentParser(description="Tableaux du rapport à partir des exécutions validées")
    p.add_argument("action", choices=["etat", "ecrire"])
    p.add_argument("--permanent", required=True)
    p.add_argument("--sortie")
    o = p.parse_args(arguments)
    if o.action == "ecrire" and not o.sortie:
        p.error("ecrire demande --sortie")
    for phase in PHASES:
        dossier, manque = examiner(o.permanent, phase)
        print(f"{phase:<4} {'EN ATTENTE : ' + manque if manque else 'PRÊTE : ' + dossier.name}")
    if o.action == "ecrire":
        for f in ecrire(o.permanent, o.sortie):
            print("écrit :", f)
    return 0


if __name__ == "__main__":
    sys.exit(main())
