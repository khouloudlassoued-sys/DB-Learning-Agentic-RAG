"""Exécute des cellules de notebook avec le Python de l'environnement isolé, en gardant les variables d'une cellule à l'autre.

Colab a ses propres versions de paquets. Ce petit relais évite tout conflit : le notebook envoie le code, un processus lancé
avec le Python du projet l'exécute. Bibliothèque standard seulement.
"""
import ast
import json
import subprocess
import sys
import traceback

FIN = "\x00fin\x00"


class NoyauProjet:
    """Côté notebook : un processus, une cellule à la fois."""

    def __init__(self, python, dossier):
        self.processus = subprocess.Popen([str(python), "-u", __file__], cwd=dossier, text=True, encoding="utf-8",
                                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)

    def executer(self, code):
        self.processus.stdin.write(json.dumps(code) + "\n")
        self.processus.stdin.flush()
        for ligne in self.processus.stdout:
            if FIN in ligne:
                reste, _, etat = ligne.rstrip("\n").partition(FIN)
                print(reste, end="")
                if etat != "ok":
                    raise RuntimeError("La cellule a échoué : lire l'erreur affichée ci-dessus.")
                return
            print(ligne, end="")
        raise RuntimeError("Le processus du projet s'est arrêté : relancer la cellule qui crée le noyau.")


def servir():
    """Côté projet : lit une cellule par ligne, l'exécute et signale la fin."""
    sys.path[:0] = ["src", "scripts", "tests"]
    variables = {"__name__": "__main__"}
    for ligne in sys.stdin:
        etat = "ok"
        try:
            arbre = ast.parse(json.loads(ligne))
            # Comme dans Jupyter, la valeur de la dernière expression est affichée
            derniere = ast.Expression(arbre.body.pop().value) if arbre.body and isinstance(arbre.body[-1], ast.Expr) else None
            exec(compile(arbre, "<cellule>", "exec"), variables)
            valeur = eval(compile(derniere, "<cellule>", "eval"), variables) if derniere else None
            if valeur is not None:
                print(repr(valeur))
        except Exception:
            etat = "erreur"
            traceback.print_exc()
        sys.stderr.flush()
        print(f"{FIN}{etat}", flush=True)


if __name__ == "__main__":
    servir()
