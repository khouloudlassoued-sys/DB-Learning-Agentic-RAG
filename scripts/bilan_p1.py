"""Bilan de P1 : relit les preuves de results/p1/ et affiche les critères de validation. Aucun appel réseau.

    python scripts/bilan_p1.py
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_tool_calling import QWEN, decision  # noqa: E402

P1 = Path(__file__).resolve().parents[1] / "results" / "p1"


def lire(nom):
    return json.loads((P1 / nom).read_text(encoding="utf-8")) if (P1 / nom).is_file() else None


def etat(valeur):
    return {True: "VALIDÉ", False: "ÉCHEC", None: "À FAIRE"}[valeur]


def main():
    empreintes, parite, quotas = lire("empreintes.json"), lire("parite.json"), lire("quotas.json")
    epreuves = P1 / f"tool_calling_{QWEN.split('/')[-1]}.jsonl"
    lignes = [json.loads(l) for l in epreuves.read_text(encoding="utf-8").splitlines()] if epreuves.exists() else []
    qwen = (quotas or {}).get("modeles", {}).get(QWEN, {})
    limites = qwen.get("limites", {})
    criteres = [
        ("C1 Empreintes et index conformes", empreintes and empreintes["conforme"], ""),
        ("C2 Parité T1–T5 : 5/5", parite and parite["conforme"], f"{parite['reussis']}/5" if parite else ""),
        ("C3 Clé Groq acceptée, Qwen disponible", qwen.get("disponible"), ""),
        ("C4 Limites réelles lues", True if limites else None,
         f"{limites.get('x-ratelimit-limit-requests')} requêtes/jour, {limites.get('x-ratelimit-limit-tokens')} tokens/minute"
         if limites else ""),
        ("C5 Tool Calling : au moins 7/8, dont 1, 2 et 7", decision(lignes),
         f"{len({l['epreuve'] for l in lignes if l['reussi']})}/8, {sum(l['tokens'] for l in lignes)} tokens" if lignes else ""),
    ]
    for nom, valeur, detail in criteres:
        print(f"  {etat(valeur):<8} {nom}" + (f" : {detail}" if detail else ""))
    print("  À relever à la main : tokens par jour, sur https://console.groq.com/settings/limits")
    complet = all(v is True for _, v, _ in criteres)
    print("P1 VALIDABLE" if complet else "P1 INCOMPLÈTE")
    return 0 if complet else 1


if __name__ == "__main__":
    sys.exit(main())
