"""Bilan de P7 à partir des réponses enregistrées. Aucun appel LLM : peut être relancé à volonté.

    python evaluation/bilan_p7.py --jeu test
    python evaluation/bilan_p7.py reflection results/P5/run_.../P5_trace.jsonl       # analyse d'une trace existante

Les métriques de P4 (evaluation/mesures.py, couvert par le gel) sont réutilisées sans modification. Une valeur absente reste
vide : aucune note humaine n'est devinée.
"""
import argparse
import csv
import json
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[1] / "src")]
from evaluation import commun as c, mesures  # noqa: E402

SORTIES = c.RACINE / "results/evaluation"
SYSTEMES = ("S0", "S1", "S2")
# (nom, systèmes, classes retenues, question posée). Une comparaison n'utilise que des questions répondues par tous.
COMPARAISONS = (
    ("documentaire", ("S0", "S1", "S2"), ("documents", "documents_absent"), "À questions égales, que change l'agent ?"),
    ("fonctionnelle", ("S0", "S2"), None, "Que couvre le système complet ? S0 n'a ni SQL ni Web."),
    ("sources ajoutées", ("S0", "S2"), ("sql", "web", "documents_sql", "documents_web", "sql_web", "documents_sql_web"),
     "Questions qui demandent SQL ou le Web"),
)
COLONNES = ("systeme", "question_id", "classe", "statut", "statut_conforme", "abstention_correcte", "refus_injustifie", "selection_exacte",
            "selection_precision", "selection_rappel", "couverture_sources", "multi_sources_reussi", "passages_reference_retrouves", "sql",
            "valeurs_sql", "citations_valides", "appels_llm", "appels_outils", "outils_inutiles", "appels_repetes", "iterations",
            "corrections", "limites_respectees", "tokens_entree", "tokens_sortie", "tokens", "latence_s", "attente_quota_s", "temps_percu_s",
            "credits_web", "erreur_technique", "panne", "plafond_reduit", "nb_essais", "jugement", "exactitude", "completude", "pertinence",
            "fidelite", "hallucination", "citations_correctes", "tache_reussie", "empreinte", "date")


# ------------------------------------------------------------------ Reflection, lue dans la trace
def analyser_trace(evenements):
    """Une ligne par question vérifiée : verdicts, corrections, surcoût. Le texte d'avant correction n'est pas dans la trace."""
    executions = {}
    for e in evenements:
        executions.setdefault(e["execution"], []).append(e)
    lignes = []
    for cle, evs in executions.items():
        verifications = [e for e in evs if e["type"] == "verification"]
        if not verifications:
            continue
        llm = [e for e in evs if e["type"] == "llm" and e["statut"] == "ok"]
        tokens = lambda liste: sum(e["tokens_entree"] + e["tokens_sortie"] for e in liste)       # noqa: E731
        debut = next((e["etape"] for e in verifications if e["action"] == "corriger"), None)
        critic = [e for e in llm if e["role"] == "critic"]
        correction = [e for e in llm if debut and e["etape"] > debut and e["role"] != "critic"]
        final = next((e for e in evs if e["type"] == "final"), {})
        lignes.append({
            "execution": cle, "systeme": evs[0].get("systeme", ""), "question": next((e["question"] for e in evs if e["type"] == "entree"), ""),
            "verdicts": [{k: v.get(k) for k in ("origine", "probleme", "action", "retour")} for v in verifications],
            "corrections": sum(v["action"] == "corriger" for v in verifications), "statut_final": final.get("statut", ""),
            "tokens": tokens(llm), "tokens_critic": tokens(critic), "tokens_correction": tokens(correction),
            "limite_atteinte": verifications[-1]["action"] == "limiter"})
    return lignes


def resumer_reflection(lignes):
    total = sum(l["tokens"] for l in lignes)
    return {"questions_verifiees": len(lignes), "corrigees": sum(l["corrections"] > 0 for l in lignes),
            "corrections_demandees_par_python": sum(v["origine"] == "python" and v["action"] == "corriger" for l in lignes for v in l["verdicts"]),
            "corrections_demandees_par_le_critic": sum(v["origine"] == "critic" and v["action"] == "corriger" for l in lignes for v in l["verdicts"]),
            "limite_de_correction_atteinte": sum(l["limite_atteinte"] for l in lignes),
            "tokens_critic": sum(l["tokens_critic"] for l in lignes), "tokens_correction": sum(l["tokens_correction"] for l in lignes),
            "part_du_critic": round(sum(l["tokens_critic"] for l in lignes) / total, 3) if total else None,
            "part_des_corrections": round(sum(l["tokens_correction"] for l in lignes) / total, 3) if total else None}


def lire_trace(fichier):
    """Trace JSONL, ou historique JSON exporté par l'interface de P6. Une ligne coupée est ignorée."""
    texte = Path(fichier).read_text(encoding="utf-8")
    if texte.lstrip().startswith("["):
        return [e for echange in json.loads(texte) for e in echange.get("trace", [])]
    evenements = []
    for ligne in texte.splitlines():
        try:
            evenements.append(json.loads(ligne))
        except ValueError:
            continue
    return evenements


# ------------------------------------------------------------------ une ligne par réponse
def lignes_evaluation(jeu, sorties=SORTIES):
    """(réponses retenues, lignes de métriques, analyses de Reflection)."""
    from rag.generation import normaliser_question
    dossier = Path(sorties) / jeu
    fiches = {q["id"]: q for q in c.lire_json(c.JEUX[jeu])["questions"]}
    annotations = dossier / "annotation" / "annotations.json"
    notes = {(a["systeme"], a["question_id"]): a for a in c.lire_json(annotations)} if annotations.exists() else {}
    trace = Path(sorties) / "trace.jsonl"
    reflections = {(r["systeme"], r["question"]): r for r in analyser_trace(lire_trace(trace))} if trace.exists() else {}
    reponses, lignes, analyses = [], [], []
    for s in SYSTEMES:
        toutes = c.lire_jsonl(dossier / f"{s}.jsonl")
        for r in c.lire_resultats(dossier, s):
            q = fiches[r["question_id"]]
            ligne = mesures.mesurer(q, r)
            reflection = reflections.get((s, normaliser_question(q["question"])[:1_000]))
            if reflection:
                analyses.append({"question_id": q["id"], "classe": q["classe"]} | reflection)
            utiles = set().union(*map(set, q["outils_acceptes"])) if s != "S1" else {"search_documents"}
            ligne |= {"temps_percu_s": round(r["latence_s"] + r["attente_quota_s"], 2),
                      "outils_inutiles": None if s == "S0" else sum(a["statut"] != "refuse" and a["outil"] not in utiles for a in r["appels"]),
                      "corrections": reflection["corrections"] if reflection else None, "panne": r.get("panne", False),
                      "plafond_reduit": r.get("plafond_reduit", False), "nb_essais": sum(x["question_id"] == q["id"] for x in toutes),
                      "empreinte": r.get("empreinte", ""), "date": r["date"]}
            if (s, q["id"]) in notes:
                ligne |= mesures.metriques_humaines(notes[s, q["id"]])
            reponses.append({"classe": q["classe"], "question": q["question"], "reponse_attendue": q["reponse_attendue"]} | r)
            lignes.append(ligne)
    return reponses, lignes, analyses


# ------------------------------------------------------------------ comparaisons
def questions_retenues(lignes, systemes, classes):
    communes = mesures.questions_communes(lignes, systemes)
    return {l["question_id"] for l in lignes if l["question_id"] in communes and (classes is None or l["classe"] in classes)}


def resumer(lignes):
    """Résumé de P4, complété par le temps perçu, les outils inutiles et les corrections."""
    r = mesures.resumer(lignes)
    r |= {"attente de quota moyenne (s)": mesures.moyenne(l["attente_quota_s"] for l in lignes),
          "temps perçu moyen (s)": mesures.moyenne(l["temps_percu_s"] for l in lignes),
          "tokens d'entrée par question": mesures.moyenne(l["tokens_entree"] for l in lignes),
          "tokens de sortie par question": mesures.moyenne(l["tokens_sortie"] for l in lignes),
          "appels d'outils inutiles": sum(l["outils_inutiles"] or 0 for l in lignes),
          "réponses corrigées": mesures.compte([l | {"c": None if l["corrections"] is None else l["corrections"] > 0} for l in lignes], "c")}
    return r


def comparer(lignes):
    """{comparaison: {systeme: résumé}} sur les questions communes réellement exécutées."""
    sortie = {}
    for nom, systemes, classes, _ in COMPARAISONS:
        ids = questions_retenues(lignes, systemes, classes)
        if ids:
            sortie[nom] = {s: resumer([l for l in lignes if l["systeme"] == s and l["question_id"] in ids]) for s in systemes}
    return sortie


def par_classe(lignes):
    return {classe: {s: resumer(x) for s in SYSTEMES if (x := [l for l in lignes if l["systeme"] == s and l["classe"] == classe])}
            for classe in c.REPARTITION["test"] if any(l["classe"] == classe for l in lignes)}


def echecs(lignes):
    """Tout ce qui mérite une lecture : statut inattendu, panne, sources oubliées ou jugement négatif."""
    trouves = []
    for l in lignes:
        motifs = [m for m, vrai in (("statut inattendu", not l["statut_conforme"]), ("panne", l["panne"]), ("refus injustifié", l["refus_injustifie"]),
                                    ("source non citée", l["couverture_sources"] is not None and l["couverture_sources"] < 1),
                                    ("résultat SQL différent", l["sql"] == "different"), ("limite dépassée", l["limites_respectees"] is False),
                                    ("citation inexistante", l["citations_valides"] is not None and l["citations_valides"] < 1),
                                    (f"jugée {l.get('jugement')}", l.get("jugement") in ("incorrecte", "partielle", "refus_injustifie"))) if vrai]
        if motifs:
            trouves.append({"systeme": l["systeme"], "question_id": l["question_id"], "classe": l["classe"], "motifs": motifs})
    return trouves


def ecrire_csv(fichier, colonnes, lignes):
    with open(fichier, "w", newline="", encoding="utf-8-sig") as f:             # utf-8-sig et ; : ouverture directe dans Excel
        w = csv.DictWriter(f, colonnes, delimiter=";", extrasaction="ignore")
        w.writeheader()
        w.writerows(lignes)


def produire(jeu, sorties=SORTIES):
    """Écrit les fichiers du bilan. Retour : le bilan, ou None s'il n'y a aucune réponse."""
    sorties = Path(sorties)
    reponses, lignes, analyses = lignes_evaluation(jeu, sorties)
    if not lignes:
        return None
    fiches, comparaisons, classes = c.lire_json(c.JEUX[jeu])["questions"], comparer(lignes), par_classe(lignes)
    prevues = {s: [q["id"] for q in fiches if s in q["systemes"]] for s in SYSTEMES}
    faites = {s: {l["question_id"] for l in lignes if l["systeme"] == s} for s in SYSTEMES}
    a_annoter = [(r["systeme"], r["question_id"]) for r in reponses if r["systeme"] != "S0" or r["classe"] in ("documents", "documents_absent")]
    notees = {(l["systeme"], l["question_id"]) for l in lignes if "jugement" in l}
    bilan = {"jeu": jeu, "reponses": {s: f"{len(faites[s])}/{len(prevues[s])}" for s in SYSTEMES},
             "manquantes": {s: [i for i in prevues[s] if i not in faites[s]] for s in SYSTEMES},
             "complet": all(set(prevues[s]) == faites[s] for s in SYSTEMES),
             "empreintes": {s: sorted({l["empreinte"] for l in lignes if l["systeme"] == s}) for s in SYSTEMES},
             "annotation": f"{len(notees & set(a_annoter))}/{len(a_annoter)}",
             "tokens": sum(l["tokens"] for l in lignes), "appels_llm": sum(l["appels_llm"] for l in lignes),
             "comparaisons": comparaisons, "par_classe": classes, "a_lire": echecs(lignes),
             "abstentions": [{"systeme": l["systeme"], "question_id": l["question_id"], "classe": l["classe"], "conforme": l["statut_conforme"]}
                             for l in lignes if l["statut"] in c.ABSTENTIONS],
             "reflection": resumer_reflection(analyses) if analyses else None, "reflection_detail": analyses}
    prefixe = "" if jeu == "test" else f"{jeu}_"                                 # le DEV ne remplace jamais un résultat TEST
    (sorties / f"{prefixe}resultats.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in reponses), encoding="utf-8")
    ecrire_csv(sorties / f"{prefixe}evaluation.csv", COLONNES, lignes)
    ecrire_csv(sorties / f"{prefixe}comparaison.csv", ("groupe", "metrique", *SYSTEMES),
               [{"groupe": g, "metrique": m} | {s: "" if resumes[s].get(m) is None else resumes[s].get(m) for s in resumes}
                for g, resumes in [*comparaisons.items(), *((f"classe {k}", v) for k, v in classes.items())]
                for m in dict.fromkeys(k for r in resumes.values() for k in r)])
    c.ecrire_json(sorties / f"{prefixe}bilan.json", bilan)
    return bilan


def main():
    p = argparse.ArgumentParser(description="Bilan de P7")
    p.add_argument("action", nargs="?", choices=["bilan", "reflection"], default="bilan")
    p.add_argument("traces", nargs="*")
    p.add_argument("--jeu", choices=list(c.JEUX), default="test")
    o = p.parse_args()
    if o.action == "reflection":
        lignes = [l for t in o.traces for l in analyser_trace(lire_trace(t))]
        for l in lignes:
            if l["corrections"] or l["limite_atteinte"]:
                print(f"- {l['question'][:70]} | {l['corrections']} correction(s), {l['tokens_correction']} tokens, statut {l['statut_final']}")
                for v in l["verdicts"]:
                    print(f"    {v['origine']} : {v['probleme']} -> {v['action']}. {(v['retour'] or '')[:160]}")
        return print(json.dumps(resumer_reflection(lignes), ensure_ascii=False, indent=1))
    bilan = produire(o.jeu)
    if bilan is None:
        return print(f"Aucune réponse {o.jeu} enregistrée : le bilan reste vide.")
    print("Réponses :", bilan["reponses"], "| annotées :", bilan["annotation"], "| tokens :", bilan["tokens"], "| empreintes :", bilan["empreintes"])
    for nom, _, _, question in COMPARAISONS:
        if nom in bilan["comparaisons"]:
            print(f"\n### Comparaison {nom} : {question}\n\n{mesures.tableau(bilan['comparaisons'][nom])}")
    print("\nÀ lire :", len(bilan["a_lire"]))
    for e in bilan["a_lire"]:
        print(f"  {e['systeme']} {e['question_id']} ({e['classe']}) : {', '.join(e['motifs'])}")


if __name__ == "__main__":
    main()
