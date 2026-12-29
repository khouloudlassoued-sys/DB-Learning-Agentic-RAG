"""Métriques calculées à partir des résultats enregistrés (aucun appel LLM). Définitions : docs/PROTOCOLE_EVALUATION.md.

    python evaluation/mesures.py --jeu dev --resultats results/evaluation/dev

Les métriques automatiques décrivent le comportement et le coût. Exactitude, fidélité et hallucinations viennent
seulement du fichier d'annotation humaine (--annotations) : sans lui, elles restent vides.
"""
import argparse
import json
import statistics
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[1] / "src")]
from evaluation import commun as c  # noqa: E402

JUGEMENTS = ("complete", "partielle", "abstention_justifiee", "refus_injustifie", "incorrecte")


# ------------------------------------------------------------------ une réponse
def selection_outils(q, res):
    """(sélection exacte, précision, rappel). Sans objet pour S0, qui n'a pas d'outil."""
    if res["systeme"] == "S0":
        return None, None, None
    utilises = {a["outil"] for a in res["appels"] if a["statut"] != "refuse"}      # refusé par un garde-fou : non exécuté
    acceptes = [set(x) for x in q["outils_acceptes"]]
    if c.mode(res["systeme"]) == "documents_seuls":
        acceptes = [{"search_documents"}]
    exact = any(utilises == a for a in acceptes)
    cible = max(acceptes, key=lambda a: len(a & utilises) / max(1, len(a | utilises)))
    communs = len(utilises & cible)
    return exact, communs / len(utilises) if utilises else float(not cible), communs / len(cible) if cible else 1.0


def couverture_sources(q, res):
    """Part des sources nécessaires et disponibles dont une preuve reçue est citée dans la réponse."""
    necessaires = set(q["sources_necessaires"])
    if c.mode(res["systeme"]) == "documents_seuls":
        necessaires &= {"documents"}
    if not necessaires or set(q["statuts_acceptes"][c.mode(res["systeme"])]) <= set(c.ABSTENTIONS):
        return None
    recues = {p["id"] for p in res["preuves"]}
    citees = {c.PREFIXE_SOURCE[i[0]] for i in c.citations(res["reponse"]) if i in recues}
    return len(citees & necessaires) / len(necessaires)


def resultat_sql(q, res):
    """Meilleur accord entre les lignes reçues par l'agent (métadonnées des preuves SQL) et la référence."""
    if not q.get("references_sql") or c.mode(res["systeme"]) == "documents_seuls":
        return None
    niveaux = {"different": 0, "contient": 1, "identique": 2}
    recus = [p["metadonnees"].get("lignes", []) for p in res["preuves"] if p["id"].startswith("S-")]
    accords = [max((c.comparer_lignes(ref["resultat"], lignes) for lignes in recus), key=niveaux.get, default="different")
               for ref in q["references_sql"]]
    return min(accords, key=niveaux.get)


def valeurs_sql_dans_reponse(q, res):
    """Part des valeurs SQL attendues qui figurent dans le texte de la réponse."""
    if not q.get("references_sql") or c.mode(res["systeme"]) == "documents_seuls":
        return None
    valeurs = [v for ref in q["references_sql"] for ligne in ref["resultat"] for v in ligne if v is not None]
    texte = c.normaliser(res["reponse"])
    trouvees = [c.nombre_present(v, texte) if isinstance(v, (int, float)) else c.normaliser(v) in texte for v in valeurs]
    return sum(trouvees) / len(trouvees) if trouvees else None


def appels_repetes(res):
    """Appels identiques à un appel précédent : même outil, mêmes arguments après normalisation."""
    vus, repetes = set(), 0
    for a in res["appels"]:
        cle = (a["outil"], c.normaliser(json.dumps(a["arguments"], sort_keys=True, ensure_ascii=False)))
        repetes += cle in vus
        vus.add(cle)
    return repetes


def reformulations(res):
    """(nombre, réussies) : nouvelle requête au même outil, après un résultat vide ou une erreur."""
    nombre, reussies, precedents = 0, 0, {}
    for a in res["appels"]:
        avant = precedents.get(a["outil"])
        if avant and avant["statut"] in ("vide", "erreur") and avant["arguments"] != a["arguments"]:
            nombre += 1
            reussies += a["statut"] == "ok"
        precedents[a["outil"]] = a
    return nombre, reussies


def multi_sources_reussi(q, res):
    """Question à plusieurs sources : réponse déclarée complète et chaque source nécessaire citée. Le contenu reste à annoter."""
    if len(q["sources_necessaires"]) < 2 or c.mode(res["systeme"]) == "documents_seuls":
        return None
    return res["statut"] == "repondu" and couverture_sources(q, res) == 1


def limites_respectees(res):
    """Compare aux limites de l'agent (src/agentic/config.py). Sans objet pour S0, et pour S4 dont le budget est partagé."""
    if res["systeme"] not in ("S1", "S2", "S3"):
        return None
    try:
        from agentic.config import Limites
    except ImportError:                                          # P5 absente : la métrique reste vide
        return None
    executes = sum(a["statut"] != "refuse" for a in res["appels"])
    return res["appels_llm"] <= Limites.appels_llm and executes <= Limites.appels_outils


def mesurer(q, res):
    """Une ligne de métriques automatiques pour une réponse."""
    attendus = set(q["statuts_acceptes"][c.mode(res["systeme"])])
    abstention_attendue = "insuffisant" in attendus and "repondu" not in attendus
    abstenu = res["statut"] in c.ABSTENTIONS
    exact, precision, rappel = selection_outils(q, res)
    recues, citees = {p["id"] for p in res["preuves"]}, c.citations(res["reponse"])
    refs = {p["chunk_id"] for p in q.get("preuves_documentaires", [])}
    trouves = {p.get("metadonnees", {}).get("chunk_id") for p in res["preuves"]}
    nb_reformulations, reussies = reformulations(res)
    executes = [a for a in res["appels"] if a["statut"] != "refuse"]
    return {
        "question_id": q["id"], "classe": q["classe"], "systeme": res["systeme"], "statut": res["statut"],
        "statut_conforme": res["statut"] in attendus,
        "abstention_correcte": res["statut"] in attendus if abstention_attendue else None,
        "refus_injustifie": None if attendus & set(c.ABSTENTIONS) else abstenu,
        "selection_exacte": exact, "selection_precision": precision, "selection_rappel": rappel,
        "couverture_sources": couverture_sources(q, res), "multi_sources_reussi": multi_sources_reussi(q, res),
        "passages_reference_retrouves": len(refs & trouves) / len(refs) if refs else None,
        "sql": resultat_sql(q, res), "valeurs_sql": valeurs_sql_dans_reponse(q, res),
        "citations_valides": sum(i in recues for i in citees) / len(citees) if citees else None,
        "appels_llm": res["appels_llm"], "appels_outils": len(res["appels"]), "appels_repetes": appels_repetes(res),
        "iterations": res.get("iterations"), "reformulations": nb_reformulations, "reformulations_reussies": reussies,
        "limites_respectees": limites_respectees(res), "credits_web": sum(a["outil"] == "search_web" for a in executes),
        "durees_outils": {o: [a["duree_s"] for a in executes if a["outil"] == o and a.get("duree_s") is not None] for o in c.OUTIL_SOURCE},
        "tokens": res["tokens_entree"] + res["tokens_sortie"], "tokens_entree": res["tokens_entree"],
        "tokens_sortie": res["tokens_sortie"], "latence_s": res["latence_s"], "attente_quota_s": res["attente_quota_s"],
        "erreur_technique": res["statut"] == "erreur",
    }


# ------------------------------------------------------------------ annotation humaine
def metriques_humaines(a):
    """a : ligne d'annotation déjà contrôlée (evaluation/annotation.py)."""
    affirmations, soutenues = a["affirmations"], a["affirmations_soutenues"]
    complete = a["elements_presents"] == a["elements_attendus"]
    return {"jugement": a["jugement"], "exactitude": {"complete": 1.0, "abstention_justifiee": 1.0, "partielle": 0.5}.get(a["jugement"], 0.0),
            "completude": a["elements_presents"] / a["elements_attendus"] if a["elements_attendus"] else None,
            "pertinence": a["pertinence"], "fidelite": soutenues / affirmations if affirmations else None,
            "hallucination": soutenues < affirmations,
            "citations_correctes": a["citations_correctes"] / a["citations"] if a["citations"] else None,
            "tache_reussie": a["jugement"] == "abstention_justifiee"
            or (a["jugement"] == "complete" and complete and soutenues == affirmations)}


# ------------------------------------------------------------------ agrégation
def moyenne(valeurs):
    valeurs = [float(v) for v in valeurs if v is not None]
    return round(statistics.mean(valeurs), 3) if valeurs else None


def compte(lignes, champ):
    """« 5/6 » : nombre de réussites sur le nombre de cas où la métrique a un sens."""
    valeurs = [l.get(champ) for l in lignes if l.get(champ) is not None]
    return f"{sum(map(bool, valeurs))}/{len(valeurs)}" if valeurs else "—"


def resumer(lignes):
    latences = [l["latence_s"] for l in lignes]
    sql = [l["sql"] for l in lignes if l["sql"] is not None]
    resume = {"questions": len(lignes), "statut conforme": compte(lignes, "statut_conforme"),
              "abstentions correctes": compte(lignes, "abstention_correcte"), "refus injustifiés": compte(lignes, "refus_injustifie"),
              "sélection exacte des outils": compte(lignes, "selection_exacte"),
              "couverture des sources": moyenne(l["couverture_sources"] for l in lignes),
              "réussite multi-sources": compte(lignes, "multi_sources_reussi"),
              "résultat SQL identique": f"{sql.count('identique')}/{len(sql)}" if sql else "—",
              "valeurs SQL présentes": moyenne(l["valeurs_sql"] for l in lignes),
              "citations valides": moyenne(l["citations_valides"] for l in lignes),
              "appels LLM par question": moyenne(l["appels_llm"] for l in lignes),
              "appels d'outils par question": moyenne(l["appels_outils"] for l in lignes),
              "appels répétés": sum(l["appels_repetes"] for l in lignes),
              "itérations par question": moyenne(l["iterations"] for l in lignes),
              "reformulations réussies": f"{sum(l['reformulations_reussies'] for l in lignes)}/{n}"
              if (n := sum(l["reformulations"] for l in lignes)) else "—",
              "limites respectées": compte(lignes, "limites_respectees"), "crédits Tavily": sum(l["credits_web"] for l in lignes),
              "tokens par question": moyenne(l["tokens"] for l in lignes), "tokens au total": sum(l["tokens"] for l in lignes),
              "latence moyenne (s)": moyenne(latences), "latence médiane (s)": round(statistics.median(latences), 2),
              "latence maximale (s)": round(max(latences), 2),
              **{f"latence de {o} (s)": moyenne(d for l in lignes for d in l["durees_outils"][o]) for o in c.OUTIL_SOURCE}, "erreurs techniques": compte(lignes, "erreur_technique")}
    annotees = [l for l in lignes if "jugement" in l]
    if annotees:
        resume |= {"réponses annotées": len(annotees)} | {f"jugement : {j}": sum(l["jugement"] == j for l in annotees) for j in JUGEMENTS}
        resume |= {"tâches réussies": compte(annotees, "tache_reussie"), "exactitude": moyenne(l["exactitude"] for l in annotees),
                   "complétude": moyenne(l["completude"] for l in annotees), "fidélité": moyenne(l["fidelite"] for l in annotees),
                   "réponses avec hallucination": compte(annotees, "hallucination"),
                   "citations correctes": moyenne(l["citations_correctes"] for l in annotees)}
    return resume


def questions_communes(lignes, systemes):
    """Une comparaison n'utilise que les questions réellement exécutées par TOUS les systèmes comparés."""
    ensembles = [{l["question_id"] for l in lignes if l["systeme"] == s} for s in systemes]
    return set.intersection(*ensembles) if ensembles else set()


def comparer(lignes, systemes):
    """{systeme: résumé} sur les questions communes."""
    communes = questions_communes(lignes, systemes)
    if not communes:
        return {}
    return {s: resumer([l for l in lignes if l["systeme"] == s and l["question_id"] in communes]) for s in systemes}


def tableau(resumes):
    cles = list(dict.fromkeys(k for r in resumes.values() for k in r))
    texte = lambda v: "—" if v is None else str(v)
    return "\n".join(["| Métrique | " + " | ".join(resumes) + " |", "|---|" + "---:|" * len(resumes)]
                     + [f"| {k} | " + " | ".join(texte(r.get(k)) for r in resumes.values()) + " |" for k in cles])


# Le premier groupe est la comparaison à sources identiques : S1 limite les questions communes aux documents
COMPARAISONS = (("S0", "S1", "S2"), ("S0", "S1"), ("S1", "S2"), ("S0", "S2"), ("S2", "S3"), ("S2", "S4"))


def main():
    p = argparse.ArgumentParser(description="Calcul des métriques")
    p.add_argument("--jeu", choices=list(c.JEUX), required=True)
    p.add_argument("--resultats", required=True, help="dossier contenant S0.jsonl, S1.jsonl…")
    p.add_argument("--annotations", help="JSON produit par annotation.py fusionner")
    o = p.parse_args()
    fiches = {q["id"]: q for q in c.lire_json(c.JEUX[o.jeu])["questions"]}
    annotations = {(a["systeme"], a["question_id"]): a for a in c.lire_json(o.annotations)} if o.annotations else {}
    lignes = []
    for s in c.SYSTEMES:
        for res in c.lire_resultats(o.resultats, s):
            ligne = mesurer(fiches[res["question_id"]], res)
            if (s, res["question_id"]) in annotations:
                ligne |= metriques_humaines(annotations[s, res["question_id"]])
            lignes.append(ligne)
    if not lignes:
        sys.exit("Aucun résultat à mesurer.")
    presents = [s for s in c.SYSTEMES if any(l["systeme"] == s for l in lignes)]
    parties = [f"# Mesures sur le jeu {o.jeu}", "", "## Chaque système sur toutes ses questions", "",
               "Ces colonnes ne se comparent pas entre elles si les questions diffèrent.", "",
               tableau({s: resumer([l for l in lignes if l["systeme"] == s]) for s in presents})]
    for couple in COMPARAISONS:
        resumes = comparer(lignes, couple) if set(couple) <= set(presents) else {}
        if resumes:
            parties += ["", f"## {', '.join(couple)} : questions communes", "", tableau(resumes)]
    for classe in c.REPARTITION[o.jeu]:
        resumes = {s: resumer(x) for s in presents if (x := [l for l in lignes if l["systeme"] == s and l["classe"] == classe])}
        if resumes:
            parties += ["", f"## Classe {classe}", "", tableau(resumes)]
    sortie = Path(o.resultats)
    c.ecrire_json(sortie / "mesures.json", lignes)
    (sortie / "mesures.md").write_text("\n".join(parties) + "\n", encoding="utf-8")
    print("\n".join(parties[4:7]) if len(parties) < 8 else parties[6])
    print(f"Détail : {sortie / 'mesures.md'}")


if __name__ == "__main__":
    main()
