"""Exécution d'un système sur un jeu. CONSOMME DU QUOTA GROQ (sauf --plan).

    python evaluation/executer.py --systeme S0 --jeu dev --plan      # gratuit : liste ce qui serait lancé
    python evaluation/executer.py --systeme S0 --jeu dev
    python evaluation/executer.py --systeme S2 --jeu test --mesure-finale

Chaque réponse est écrite aussitôt : une relance saute ce qui est fait. Une erreur technique est conservée, et n'est
rejouée qu'avec --reprendre-erreurs. Le TEST exige un manifeste conforme et l'option --mesure-finale.
"""
import argparse
import datetime
import json
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[1] / "src")]
from evaluation import commun as c, geler, systemes  # noqa: E402
from evaluation.budget import HYPOTHESES  # noqa: E402


def a_faire(questions, systeme, faits, reprendre_erreurs=False):
    termines = {}
    for r in faits:
        termines[r["question_id"]] = r["statut"]                 # la dernière ligne fait foi
    return [q for q in questions if systeme in q["systemes"]
            and (q["id"] not in termines or (reprendre_erreurs and termines[q["id"]] == "erreur"))]


def lancer(questions, systeme, jeu, repondre, fichier, arret=()):
    """Retour : nombre de réponses enregistrées. arret : exceptions de quota, qui terminent la série proprement."""
    fichier.parent.mkdir(parents=True, exist_ok=True)
    nb = 0
    for q in questions:
        try:
            rep = systemes.executer_une(repondre, q["question"])
        except arret as e:
            print(f"Arrêt propre avant {q['id']} : {e}. Relancer la même commande plus tard.")
            break
        ligne = {"systeme": systeme, "jeu": jeu, "question_id": q["id"], "date": datetime.datetime.now().isoformat(timespec="seconds")} | rep
        with open(fichier, "a", encoding="utf-8") as f:
            f.write(json.dumps(ligne, ensure_ascii=False) + "\n")
        nb += 1
        print(f"  {q['id']} : {rep['statut']}, {rep['appels_llm']} appel(s) LLM, {rep['tokens_entree'] + rep['tokens_sortie']} tokens, "
              f"{rep['latence_s']} s")
    return nb


def main():
    p = argparse.ArgumentParser(description="Exécution d'un système sur un jeu")
    p.add_argument("--systeme", choices=c.SYSTEMES, required=True)
    p.add_argument("--jeu", choices=list(c.JEUX), required=True)
    p.add_argument("--plan", action="store_true")
    p.add_argument("--mesure-finale", action="store_true")
    p.add_argument("--reprendre-erreurs", action="store_true")
    p.add_argument("--tokens-jour", type=int, default=200_000)
    p.add_argument("--requetes-jour", type=int, default=100)
    p.add_argument("--sorties", default=str(c.RACINE / "results/evaluation"))
    o = p.parse_args()
    fichier = Path(o.sorties) / o.jeu / f"{o.systeme}.jsonl"
    questions = a_faire(c.lire_json(c.JEUX[o.jeu])["questions"], o.systeme, c.lire_jsonl(fichier), o.reprendre_erreurs)
    appels, tokens = (round(x * len(questions)) for x in HYPOTHESES[o.systeme])
    print(f"{o.systeme} sur {o.jeu} : {len(questions)} question(s) restante(s), environ {appels} appels et {tokens} tokens (estimation).")
    if o.plan or not questions:
        return
    if o.jeu == "test":
        ecarts = geler.verifier() if o.mesure_finale else ["option --mesure-finale absente"]
        if ecarts:
            sys.exit("TEST refusé : " + " ; ".join(ecarts))
    from agentic.budgets import BudgetAtteint, JournalQuota
    journal = JournalQuota(c.RACINE / "results/quota_groq.jsonl", tokens_jour=o.tokens_jour, requetes_jour=o.requetes_jour)
    repondre = systemes.charger(o.systeme, c.RACINE, journal)
    nb = lancer(questions, o.systeme, o.jeu, repondre, fichier, (BudgetAtteint,))
    print(f"{nb} réponse(s) ajoutée(s) dans {fichier}")


if __name__ == "__main__":
    main()
