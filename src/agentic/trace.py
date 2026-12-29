"""Trace des exécutions : une ligne JSON par événement observable (action, décision structurée, résultat).

Aucun raisonnement interne du modèle n'est demandé ni enregistré, et toute chaîne ressemblant à une clé est masquée.
"""
import json
from datetime import datetime, timezone
from pathlib import Path

from agentic.llm import sans_secret


class Trace:
    def __init__(self, fichier=None, systeme="S2"):
        self.fichier, self.systeme = Path(fichier) if fichier else None, systeme
        self.evenements = []                                # événements de la dernière question

    def debuter(self):
        self.evenements = []

    def noter(self, type_, etat, **details):
        """type_ : entree, llm, outil, verification ou final."""
        ligne = {"horodatage": datetime.now(timezone.utc).isoformat(timespec="milliseconds"), "systeme": self.systeme,
                 "conversation": etat.get("conversation", ""), "execution": etat.get("execution", ""),
                 "etape": len(self.evenements) + 1, "type": type_, **details}
        ligne = json.loads(sans_secret(json.dumps(ligne, ensure_ascii=False, default=str)))
        self.evenements.append(ligne)
        if self.fichier:
            self.fichier.parent.mkdir(parents=True, exist_ok=True)
            with open(self.fichier, "a", encoding="utf-8") as f:
                f.write(json.dumps(ligne, ensure_ascii=False) + "\n")
