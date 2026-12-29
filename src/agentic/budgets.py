"""Journal de consommation Groq : contrôle AVANT et enregistrement APRÈS chaque appel LLM.

Groq compte les tokens par modèle, pour toute l'organisation. L'heure de remise à zéro du quota journalier n'est pas
documentée : on compte donc sur 24 heures GLISSANTES, ce qui est prudent.
Limite : ce journal ne voit que les appels faits par ce projet. Il est à copier d'une session Colab à l'autre.
"""
import json
import time
from pathlib import Path

JOUR, MINUTE = 86_400, 60


class BudgetAtteint(RuntimeError):
    """Le prochain appel ferait dépasser le seuil journalier : on s'arrête proprement, avant l'appel."""


class JournalQuota:
    def __init__(self, fichier, tokens_jour=200_000, requetes_jour=100, tokens_minute=8_000, requetes_minute=10,
                 seuil=0.9, horloge=time.time, attendre=time.sleep):
        self.fichier = Path(fichier)
        self.tokens_jour, self.requetes_jour = tokens_jour, requetes_jour
        self.tokens_minute, self.requetes_minute = tokens_minute, requetes_minute
        self.seuil, self.horloge, self.attendre = seuil, horloge, attendre

    def _lignes(self, modele, duree):
        if not self.fichier.exists():
            return []
        debut = self.horloge() - duree
        lignes = [json.loads(l) for l in self.fichier.read_text(encoding="utf-8").splitlines() if l.strip()]
        return [l for l in lignes if l["modele"] == modele and l["instant"] > debut]

    def consommation(self, modele, duree=JOUR):
        """(tokens, requêtes) des dernières 24 heures, ou de la durée demandée en secondes."""
        lignes = self._lignes(modele, duree)
        return sum(l["tokens"] for l in lignes), len(lignes)

    def autoriser(self, modele, estimation):
        """AVANT l'appel : refuse si le seuil du jour serait dépassé, attend si la limite par minute l'exige.

        estimation : tokens d'entrée + plafond de sortie. Retour : secondes d'attente (à exclure des latences).
        """
        if estimation > self.tokens_minute:
            raise BudgetAtteint(f"requête de {estimation} tokens : au-dessus de la limite par minute ({self.tokens_minute})")
        tokens, requetes = self.consommation(modele)
        if tokens + estimation > self.seuil * self.tokens_jour or requetes + 1 > self.seuil * self.requetes_jour:
            raise BudgetAtteint(f"{modele} : {tokens} tokens et {requetes} requêtes sur 24 h, seuil d'arrêt à {self.seuil:.0%}")
        attente = 0.0
        while True:
            recentes = self._lignes(modele, MINUTE)
            if (sum(l["tokens"] for l in recentes) + estimation <= self.tokens_minute
                    and len(recentes) < self.requetes_minute):
                return attente
            pause = max(1.0, recentes[0]["instant"] + MINUTE - self.horloge() + 0.5)
            self.attendre(pause)
            attente += pause

    def enregistrer(self, modele, tokens, contexte=""):
        """APRÈS l'appel : consommation réelle renvoyée par Groq (ou estimation si l'appel a échoué sans usage)."""
        self.fichier.parent.mkdir(parents=True, exist_ok=True)
        with open(self.fichier, "a", encoding="utf-8") as f:
            f.write(json.dumps({"instant": self.horloge(), "modele": modele, "tokens": int(tokens), "contexte": contexte},
                               ensure_ascii=False) + "\n")
