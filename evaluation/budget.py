"""Budget expérimental : estimation par système, puis recalcul avec les mesures DEV. Aucun appel LLM.

    python evaluation/budget.py                                      # hypothèses de la V2
    python evaluation/budget.py --mesures results/evaluation/dev/mesures.json --tokens-jour 200000
"""
import argparse
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from evaluation import commun as c  # noqa: E402

# (appels LLM, tokens) par question. S0 : tokens moyens mesurés sur T1–T5 le 17/12 ; les autres : hypothèses de la V2, §8.7
HYPOTHESES = {"S0": (1, 2_726), "S1": (3, 8_500), "S2": (4, 12_300), "S3": (4, 13_000), "S4": (7, 18_000)}
QUESTIONS_TEST = {"S0": 16, "S1": 6, "S2": 16, "S3": 2, "S4": 8}
SEUIL = 0.9


def couts_mesures(lignes):
    """{systeme: (appels, tokens) moyens} à partir de mesures.json ; les erreurs techniques sont exclues."""
    couts = {}
    for s in c.SYSTEMES:
        x = [l for l in lignes if l["systeme"] == s and not l["erreur_technique"]]
        if x:
            couts[s] = (sum(l["appels_llm"] for l in x) / len(x), sum(l["tokens"] for l in x) / len(x))
    return couts


def planifier(couts, tokens_jour, requetes_jour=100, tokens_minute=8_000, questions=QUESTIONS_TEST):
    """Une ligne par système, et un total. La journée est limitée par la ressource qui s'épuise en premier."""
    lignes, total_appels, total_tokens = [], 0, 0
    for s, n in questions.items():
        appels, tokens = math.ceil(couts[s][0] * n), math.ceil(couts[s][1] * n)
        total_appels, total_tokens = total_appels + appels, total_tokens + tokens
        lignes.append({"systeme": s, "questions": n, "appels": appels, "tokens": tokens,
                       "jours": max(tokens / (SEUIL * tokens_jour), appels / (SEUIL * requetes_jour)),
                       "minutes_minimum": math.ceil(tokens / tokens_minute)})
    lignes.append({"systeme": "Total", "questions": sum(questions.values()), "appels": total_appels, "tokens": total_tokens,
                   "jours": max(total_tokens / (SEUIL * tokens_jour), total_appels / (SEUIL * requetes_jour)),
                   "minutes_minimum": math.ceil(total_tokens / tokens_minute)})
    return lignes


def main():
    p = argparse.ArgumentParser(description="Budget expérimental")
    p.add_argument("--mesures", help="mesures.json produit sur le DEV")
    p.add_argument("--tokens-jour", type=int, default=200_000, help="valeur relevée dans la console Groq")
    p.add_argument("--requetes-jour", type=int, default=100)
    p.add_argument("--tokens-minute", type=int, default=8_000)
    o = p.parse_args()
    mesures = couts_mesures(c.lire_json(o.mesures)) if o.mesures else {}
    couts = HYPOTHESES | mesures
    print("| Système | Origine du coût | Questions | Appels | Tokens | Jours de quota | Durée minimale (min) |")
    print("|---|---|---:|---:|---:|---:|---:|")
    for l in planifier(couts, o.tokens_jour, o.requetes_jour, o.tokens_minute):
        origine = "mesuré sur le DEV" if l["systeme"] in mesures else "somme" if l["systeme"] == "Total" else \
            "mesuré sur T1–T5" if l["systeme"] == "S0" else "hypothèse V2"
        print(f"| {l['systeme']} | {origine} | {l['questions']} | {l['appels']} | {l['tokens']} | {l['jours']:.1f} | {l['minutes_minimum']} |")


if __name__ == "__main__":
    main()
