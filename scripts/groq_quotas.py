"""Vérifie l'accès à Groq et lit les limites réelles du compte. La clé n'est jamais affichée ni enregistrée.

    python scripts/groq_quotas.py            # liste des modèles : aucun token de génération
    python scripts/groq_quotas.py --sonde    # + 1 très petite requête par modèle, pour lire les en-têtes de limite

En-têtes Groq : « requests » = limite par JOUR, « tokens » = limite par MINUTE. Le quota de tokens par jour n'y figure
pas : le lire sur https://console.groq.com/settings/limits
"""
import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import requests
from dotenv import load_dotenv

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "src"))
from agentic.budgets import JournalQuota  # noqa: E402

MODELES = ("qwen/qwen3.8-27b", "openai/gpt-oss-120b")        # modèle retenu, puis remplaçant prévu
URL = os.environ.get("GROQ_API_BASE", "https://api.groq.com").rstrip("/") + "/openai/v1"
EN_TETES = [f"x-ratelimit-{quoi}-{sur}" for sur in ("requests", "tokens") for quoi in ("limit", "remaining", "reset")]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--sonde", action="store_true", help="une requête minimale par modèle")
    sonde = p.parse_args().sonde
    load_dotenv(RACINE / ".env")
    cle = os.environ.get("GROQ_API_KEY", "").strip()
    if not cle:
        print("ERREUR : GROQ_API_KEY absente (secret Colab, ou fichier .env en local). Ne pas l'écrire dans le code.")
        return 1
    session = requests.Session()
    session.headers["Authorization"] = f"Bearer {cle}"
    try:
        r = session.get(f"{URL}/models", timeout=30)
    except requests.RequestException as e:
        print(f"ERREUR réseau : {type(e).__name__}")
        return 1
    if r.status_code != 200:
        print(f"ERREUR : Groq répond HTTP {r.status_code}" + (" (clé refusée)" if r.status_code == 401 else ""))
        return 1
    disponibles = {m["id"] for m in r.json()["data"]}
    resultat = {"date_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "sonde": sonde, "modeles": {}}
    journal = JournalQuota(RACINE / "results" / "quota_groq.jsonl")
    print("Clé acceptée par Groq.")
    for modele in MODELES:
        infos = {"disponible": modele in disponibles}
        print(f"\n{modele} : {'disponible' if infos['disponible'] else 'ABSENT de la liste Groq'}")
        if sonde and infos["disponible"]:
            corps = {"model": modele, "messages": [{"role": "user", "content": "Réponds : ok"}], "max_completion_tokens": 16,
                     "reasoning_effort": "none" if modele.startswith("qwen") else "low"}
            try:
                r = session.post(f"{URL}/chat/completions", json=corps, timeout=60)
            except requests.RequestException as e:
                print(f"  ERREUR réseau : {type(e).__name__}")
                infos["http"] = None
            else:
                infos["http"] = r.status_code
                infos["limites"] = {k: r.headers[k] for k in EN_TETES if k in r.headers}
                if r.status_code == 200:
                    infos["tokens_sonde"] = r.json()["usage"]["total_tokens"]
                    journal.enregistrer(modele, infos["tokens_sonde"], "sonde quotas")
                else:                                                  # le message d'un 429 donne parfois le quota du jour
                    infos["message"] = str(r.json().get("error", {}).get("message", ""))[:300] if "json" in r.headers.get(
                        "content-type", "") else ""
                    print(f"  HTTP {r.status_code} : {infos['message']}")
                for k, v in infos["limites"].items():
                    print(f"  {k:<34} {v}")
        tokens, requetes = journal.consommation(modele)
        infos["journal_24h"] = {"tokens": tokens, "requetes": requetes}
        print(f"  journal du projet, 24 dernières heures : {tokens} tokens, {requetes} requête(s)")
        resultat["modeles"][modele] = infos
    dossier = RACINE / "results" / "p1"
    dossier.mkdir(parents=True, exist_ok=True)
    (dossier / "quotas.json").write_text(json.dumps(resultat, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\nÀ relever à la main : tokens par jour (TPD), sur https://console.groq.com/settings/limits")
    return 0 if resultat["modeles"][MODELES[0]]["disponible"] else 1


if __name__ == "__main__":
    sys.exit(main())
