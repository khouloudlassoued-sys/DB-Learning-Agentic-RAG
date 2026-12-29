"""Sauvegarde des exécutions : un dossier par exécution, un manifeste, aucune exécution précédente écrasée.

Bibliothèque standard seulement : ce module est importé par le noyau de Colab, sans l'environnement isolé du projet.

    from agentic.executions import ouvrir_execution
    execution = ouvrir_execution("P3", PROJET, PERMANENT, python=PY)      # crée une exécution, ou reprend la dernière
    with execution.etape("8.2 Recherches réelles"):                      # sauvegarde pendant, puis après l'étape
        lancer(PY, "scripts/verifier_web.py", tolerer=True)
    execution.terminer(validable=True)

Deux emplacements :
- zone de travail  <projet>/results/p3/   : les scripts y écrivent, sous leurs noms habituels ;
- zone permanente  <permanent>/results/P3/run_AAAAMMJJ_HHMMSS/ : copies vérifiées, nommées P3_..., avec P3_manifest.json.

Les dates et les identifiants sont en temps universel (UTC), l'heure des machines Colab.
"""
import hashlib
import json
import os
import platform
import re
import subprocess
import sys
import threading
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

JOURNAL = "results/quota_groq.jsonl"
ANCIENNE_SAUVEGARDE = "DB-Learning-Agentic-RAG_resultats"      # dossier Drive utilisé avant cette organisation
TAILLE_MAX = 20_000_000                                       # octets : un index ou un modèle n'est jamais copié
CLES_API = re.compile(r"\b(?:gsk_[A-Za-z0-9]{20,}|tvly-[A-Za-z0-9-]{16,}|hf_[A-Za-z0-9]{30,}|sk-[A-Za-z0-9_-]{30,})")
MOTIF_RUN = re.compile(r"run_\d{8}_\d{6}(?:_\d+)?")
MARQUEUR = ".execution"                                       # dit à quelle exécution appartient la zone de travail


# ------------------------------------------------------------------ petites fonctions
def maintenant():
    return datetime.now(timezone.utc)


def sha256(contenu):
    return hashlib.sha256(contenu).hexdigest()


def lire_json(chemin):
    return json.loads(Path(chemin).read_text(encoding="utf-8"))


def ecrire(chemin, contenu):
    """Écrit dans un fichier provisoire, puis le renomme : une coupure ne laisse jamais un fichier à moitié écrit."""
    chemin = Path(chemin)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    provisoire = chemin.with_name(chemin.name + ".tmp")
    provisoire.write_bytes(contenu)
    os.replace(provisoire, chemin)
    if sha256(chemin.read_bytes()) != sha256(contenu):
        raise OSError(f"Copie non conforme : {chemin}")


def ecrire_json(chemin, valeur):
    ecrire(chemin, (json.dumps(valeur, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def contient_cle(contenu):
    """Vrai si une clé API apparaît dans le contenu : par sa forme, ou parce qu'elle est dans l'environnement."""
    texte = contenu.decode("utf-8", errors="ignore")
    connues = [v for n, v in os.environ.items() if n.endswith("_API_KEY") and len(v) >= 12]
    return bool(CLES_API.search(texte)) or any(c in texte for c in connues)


def masquer_cles(texte):
    """Remplace toute clé API par une mention neutre, pour pouvoir garder un journal de tests."""
    for nom, valeur in os.environ.items():
        if nom.endswith("_API_KEY") and len(valeur) >= 12:
            texte = texte.replace(valeur, "[clé masquée]")
    return CLES_API.sub("[clé masquée]", texte)


def nom_archive(phase, relatif):
    """Nom dans le dossier d'exécution : bilan.json devient P2_bilan.json."""
    chemin = Path(relatif)
    prefixe = f"{phase}_"
    nom = chemin.name[len(prefixe):] if chemin.name.lower().startswith(prefixe.lower()) else chemin.name
    return (chemin.parent / (prefixe + nom)).as_posix()


def dossier_phase(permanent, phase):
    return Path(permanent) / "results" / phase


def lire_manifeste(permanent, phase, execution):
    return lire_json(dossier_phase(permanent, phase) / execution / f"{phase}_manifest.json")


def lister(permanent, phase):
    """Manifestes d'une phase, du plus ancien au plus récent."""
    dossiers = sorted(d for d in dossier_phase(permanent, phase).glob("run_*") if MOTIF_RUN.fullmatch(d.name))
    return [lire_json(d / f"{phase}_manifest.json") for d in dossiers if (d / f"{phase}_manifest.json").is_file()]


def nouvel_identifiant(permanent, phase, instant=None):
    base = f"run_{instant or maintenant():%Y%m%d_%H%M%S}"
    nom, n = base, 2
    while (dossier_phase(permanent, phase) / nom).exists():
        nom, n = f"{base}_{n}", n + 1
    return nom


# ------------------------------------------------------------------ journal Groq partagé
def lignes_journal(fichier):
    """Lignes complètes du journal. Une ligne coupée par une interruption est ignorée."""
    lignes = []
    if Path(fichier).is_file():
        for ligne in Path(fichier).read_text(encoding="utf-8").splitlines():
            try:
                if "instant" in json.loads(ligne):
                    lignes.append(ligne.strip())
            except (ValueError, TypeError):
                continue
    return lignes


def fusionner_journaux(destination, *sources):
    """Réunit les journaux sans perdre ni compter deux fois un appel. Retour : nombre de lignes réunies."""
    total = Counter()
    for source in (destination, *sources):
        total |= Counter(lignes_journal(source))               # maximum de chaque ligne, pas la somme
    lignes = sorted(total.elements(), key=lambda l: json.loads(l)["instant"])
    contenu = "".join(l + "\n" for l in lignes).encode("utf-8")
    if lignes and (not Path(destination).is_file() or Path(destination).read_bytes() != contenu):
        ecrire(destination, contenu)
    return len(lignes)


# ------------------------------------------------------------------ description de l'environnement
VERSIONS = """
import importlib.metadata as m, json, platform, sqlite3, sys
v = {}
for nom in sys.argv[1:]:
    try: v[nom] = m.version(nom)
    except m.PackageNotFoundError: pass
print(json.dumps({"python": platform.python_version(), "sqlite": sqlite3.sqlite_version, "dependances": v}))
"""


def decrire_environnement(projet, python):
    """Versions réellement installées dans le Python du projet, pour les paquets nommés dans requirements.txt."""
    fichier = Path(projet) / "requirements.txt"
    paquets = re.findall(r"^([A-Za-z0-9_.-]+)==", fichier.read_text(encoding="utf-8"), re.M) if fichier.is_file() else []
    sortie = subprocess.run([str(python), "-c", VERSIONS, *paquets], capture_output=True, text=True)
    mesure = json.loads(sortie.stdout) if sortie.returncode == 0 else {"python": None, "sqlite": None, "dependances": {}}
    return {"lieu": "Google Colab" if "google.colab" in sys.modules else "local", "systeme": platform.platform(), **mesure}


def regles(projet, phase):
    """Dossiers de travail et fichiers attendus de la phase, lus dans configs/resultats_attendus.json."""
    fichier = Path(projet) / "configs" / "resultats_attendus.json"
    phases = lire_json(fichier)["phases"] if fichier.is_file() else {}
    return {"travail": [f"results/{phase.lower()}"], "fichiers": [], "references": []} | phases.get(phase, {})


# ------------------------------------------------------------------ une exécution
class Execution:
    def __init__(self, phase, projet, permanent, manifeste):
        self.phase, self.projet, self.permanent, self.manifeste = phase, Path(projet), Path(permanent), manifeste
        self.dossier = dossier_phase(permanent, phase) / manifeste["execution"]
        self.regles = regles(projet, phase)
        self.verrou = threading.RLock()
        self.vus = Counter(lignes_journal(self.projet / JOURNAL))
        manifeste["sessions"].append({"debut": maintenant().isoformat(timespec="seconds"), "consommation": {}})

    @property
    def identifiant(self):
        return self.manifeste["execution"]

    # ---------------------------------------------------------- sauvegarde
    def _a_copier(self):
        """(chemin relatif au projet, chemin dans l'exécution) pour chaque fichier de la zone de travail."""
        paires, vus = [], {f"{self.phase}_manifest.json".lower()}
        noms = {f["source"]: f["nom"] for f in self.regles["fichiers"] if "nom" in f}
        for travail in self.regles["travail"]:
            racine = self.projet / travail
            for f in sorted(racine.rglob("*")) if racine.is_dir() else []:
                relatif = f.relative_to(racine)
                # Sous Windows, results/p3 et results/P3 sont le même dossier : ne pas recopier les exécutions
                if f.is_file() and not (relatif.parts[0].startswith("run_") or f.name == MARQUEUR or f.suffix == ".tmp"
                                        or f.name == f"{self.phase}_derniere_validee.json"):
                    paires.append((f.relative_to(self.projet).as_posix(), nom_archive(self.phase, relatif)))
        for fiche in self.regles["fichiers"]:
            if (self.projet / fiche["source"]).is_file() and fiche["source"] not in {p[0] for p in paires}:
                paires.append((fiche["source"], noms.get(fiche["source"]) or nom_archive(self.phase, Path(fiche["source"]).name)))
        for source, cible in paires:
            if cible.lower() in vus:
                raise ValueError(f"Deux fichiers auraient le même nom dans l'exécution : {cible}")
            vus.add(cible.lower())
        return paires

    def _copier(self, chemin, source, cible):
        """Copie un fichier s'il a changé. Retour : vrai si une copie a été écrite."""
        taille = chemin.stat().st_size
        contenu = chemin.read_bytes() if taille <= TAILLE_MAX else b""
        motif = "trop volumineux" if taille > TAILLE_MAX else "contient une clé API" if contient_cle(contenu) else None
        self.manifeste["fichiers_exclus"] = [e for e in self.manifeste["fichiers_exclus"] if e["source"] != source]
        if motif:
            print(f"  NON COPIÉ ({motif}) : {source}")
            self.manifeste["fichiers_exclus"].append({"source": source, "motif": motif})
            return False
        empreinte, destination = sha256(contenu), self.dossier / cible
        anciens = {f["nom"]: f for f in self.manifeste["fichiers"]}
        inchange = destination.is_file() and anciens.get(cible, {}).get("sha256") == empreinte
        if not inchange:
            ecrire(destination, contenu)
        role = next((f["role"] for f in self.regles["fichiers"] if f["source"] == source), anciens.get(cible, {}).get("role", ""))
        anciens[cible] = {"nom": cible, "source": source, "role": role, "octets": len(contenu), "sha256": empreinte}
        self.manifeste["fichiers"] = list(anciens.values())
        return not inchange

    def _journal(self):
        """Compte les appels de cette session, puis réunit le journal local et le journal permanent."""
        local, commun = self.projet / JOURNAL, self.permanent / JOURNAL
        presents = Counter(lignes_journal(local))
        consommation = self.manifeste["sessions"][-1]["consommation"]
        for ligne in (presents - self.vus).elements():
            appel = json.loads(ligne)
            compte = consommation.setdefault(appel["modele"], {"requetes": 0, "tokens": 0})
            compte["requetes"] += 1
            compte["tokens"] += appel["tokens"]
        fusionner_journaux(commun, local)
        manquantes = Counter(lignes_journal(commun)) - presents   # appels d'une autre session : ajoutés, jamais réécrits
        if manquantes:
            local.parent.mkdir(parents=True, exist_ok=True)
            with open(local, "a", encoding="utf-8") as f:
                f.write("".join(l + "\n" for l in manquantes.elements()))
        self.vus = presents + manquantes

    def sauvegarder(self, etape="", afficher=True):
        """Copie les fichiers nouveaux ou modifiés, contrôle chaque copie et met à jour le manifeste."""
        with self.verrou:
            if self.manifeste["statut"] == "validee":
                raise RuntimeError(f"{self.identifiant} est validée : elle n'est plus modifiable. Ouvrir une nouvelle exécution.")
            copies = [cible for source, cible in self._a_copier() if self._copier(self.projet / source, source, cible)]
            self._journal()
            instant = maintenant().isoformat(timespec="seconds")
            self.manifeste["derniere_sauvegarde"] = instant
            if etape:
                self.manifeste["etapes"].append({"etape": etape, "date": instant})
            self.manifeste["empreintes_references"] = {
                r: sha256((self.projet / r).read_bytes()) for r in self.regles["references"] if (self.projet / r).is_file()}
            self.manifeste["fichiers_manquants"] = self.manquants()
            ecrire_json(self.dossier / f"{self.phase}_manifest.json", self.manifeste)
        if afficher:
            print(f"Sauvegarde {self.phase} : {len(copies)} fichier(s) copié(s) et contrôlé(s) dans {self.dossier}")
            for cible in copies:
                print("  ", self.dossier / cible)
        return copies

    @contextmanager
    def etape(self, nom, intervalle=60):
        """Étape coûteuse : sauvegarde toutes les `intervalle` secondes, puis à la fin, même en cas d'erreur."""
        fin = threading.Event()

        def surveiller():
            while not fin.wait(intervalle):
                try:
                    self.sauvegarder(afficher=False)
                except Exception as e:                            # une coupure de Drive ne doit pas arrêter l'expérience
                    print(f"  Sauvegarde intermédiaire impossible : {e}")

        surveillance = threading.Thread(target=surveiller, daemon=True)
        surveillance.start()
        try:
            yield self
        finally:
            fin.set()
            surveillance.join()
            self.sauvegarder(nom)

    # ---------------------------------------------------------- tests, pièces jointes, clôture
    def tests(self, chemin, python=sys.executable, tolerer=False):
        """Lance pytest, affiche sa sortie, l'enregistre dans PX_tests.log et note le résultat réel."""
        commande = [str(python), "-m", "pytest", chemin, "-q", "--color=no"]
        env = {**os.environ, "PYTHONPATH": os.pathsep.join(["src", "tests"]), "PYTHONUTF8": "1"}
        sortie = subprocess.run(commande, cwd=self.projet, env=env, text=True, encoding="utf-8",
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        texte = masquer_cles(sortie.stdout)
        print(texte)
        journal = self.projet / self.regles["travail"][0] / "tests.log"
        ecrire(journal, texte.encode("utf-8"))
        self.noter_tests(chemin, sortie.stdout, sortie.returncode)
        self.sauvegarder(f"tests {chemin}")
        if sortie.returncode and not tolerer:
            raise RuntimeError("Des tests ont échoué : lire la sortie ci-dessus.")
        return sortie.returncode == 0

    def noter_tests(self, nom, texte, code=None):
        resultat = {"nom": nom, "code_retour": code, **lire_pytest(texte), "date": maintenant().isoformat(timespec="seconds")}
        self.manifeste["tests"] = [t for t in self.manifeste["tests"] if t["nom"] != nom] + [resultat]

    def joindre(self, chemin, nom=None):
        """Ajoute un fichier extérieur à la zone de travail, par exemple le notebook exécuté."""
        chemin = Path(chemin)
        if not chemin.is_file():
            print("Fichier absent, rien n'est joint :", chemin)
            return False
        with self.verrou:
            if self.manifeste["statut"] == "validee":
                raise RuntimeError(f"{self.identifiant} est validée : elle n'est plus modifiable.")
            cible = nom_archive(self.phase, nom or chemin.name)
            self._copier(chemin, chemin.as_posix(), cible)
            exclu = any(e["source"] == chemin.as_posix() for e in self.manifeste["fichiers_exclus"])
            self.sauvegarder(f"pièce jointe {chemin.name}", afficher=False)
        if not exclu:
            print("Pièce jointe copiée et contrôlée :", self.dossier / cible)
        return not exclu

    def manquants(self):
        presents = {f["source"] for f in self.manifeste["fichiers"]}
        return [f["source"] for f in self.regles["fichiers"] if f.get("obligatoire") and f["source"] not in presents]

    def terminer(self, validable=None, remarques=""):
        """Clôt l'exécution. La validation elle-même reste une décision humaine : voir valider()."""
        self.manifeste |= {"statut": "terminee", "validable": validable, "remarques": remarques}
        self.sauvegarder("fin")
        for source in self.manquants():
            print("  MANQUANT :", source)
        print(f"{self.phase} {self.identifiant} : terminée, en attente de validation.")


def lire_pytest(texte):
    """Compte rendu final de pytest. Une valeur absente de la sortie reste absente (None)."""
    lignes = [l for l in texte.splitlines() if re.search(r"\b(passed|failed|error|errors)\b.* in [\d.]+s", l)]
    if not lignes:
        return {"reussis": None, "echecs": None, "duree_s": None}
    nombres = {m: int(n) for n, m in re.findall(r"(\d+) (passed|failed|errors?|skipped)", lignes[-1])}
    return {"reussis": nombres.get("passed", 0), "echecs": sum(nombres.get(m, 0) for m in ("failed", "error", "errors")),
            "duree_s": float(re.search(r" in ([\d.]+)s", lignes[-1]).group(1))}


def manifeste_vide(phase, execution, date):
    return {"phase": phase, "execution": execution, "date": date, "statut": "en_cours", "validable": None,
            "environnement": {}, "configuration": {}, "sessions": [], "etapes": [], "tests": [], "fichiers": [],
            "fichiers_manquants": [], "fichiers_exclus": [], "empreintes_references": {}, "remarques": "", "validation": None}


def ouvrir_execution(phase, projet, permanent, python=sys.executable, nouvelle=False, configuration=None):
    """Crée une exécution, ou reprend la dernière si elle n'est pas validée.

    Reprise : les fichiers sauvegardés reviennent dans la zone de travail sous leur nom d'origine. Les scripts retrouvent
    donc ce qui est déjà fait et ne refont pas les appels payés.
    nouvelle=True : repart d'une zone de travail vide. Les appels à Groq et à Tavily seront refaits.
    """
    projet, permanent = Path(projet), Path(permanent)
    fusionner_journaux(projet / JOURNAL, permanent / JOURNAL, permanent.parent / ANCIENNE_SAUVEGARDE / "quota_groq.jsonl")
    existantes = lister(permanent, phase)
    derniere = existantes[-1] if existantes else None
    if derniere and derniere["statut"] == "validee" and not nouvelle:
        raise RuntimeError(f"{phase} est déjà validée ({derniere['execution']}). Rien n'est à relancer. "
                           "Pour une autre exécution, volontairement : nouvelle=True.")
    reprise = bool(derniere) and not nouvelle
    if reprise:
        manifeste = derniere | {"statut": "en_cours", "validable": None}
    else:
        instant = maintenant()
        manifeste = manifeste_vide(phase, nouvel_identifiant(permanent, phase, instant), instant.isoformat(timespec="seconds"))
    _preparer_travail(phase, projet, permanent, manifeste)
    manifeste["environnement"] = decrire_environnement(projet, python)
    manifeste["configuration"] |= configuration or {}
    execution = Execution(phase, projet, permanent, manifeste)
    print(f"{phase} : {'reprise de' if reprise else 'nouvelle exécution'} {execution.identifiant}")
    if reprise:
        print(f"  {len(manifeste['fichiers'])} fichier(s) déjà sauvegardé(s), dernière sauvegarde {manifeste.get('derniere_sauvegarde')}")
    execution.sauvegarder("ouverture", afficher=False)
    return execution


def _preparer_travail(phase, projet, permanent, manifeste):
    """Zone de travail prête pour cette exécution. Un fichier d'une autre exécution est mis de côté, jamais supprimé."""
    r = regles(projet, phase)
    marqueur = projet / r["travail"][0] / MARQUEUR
    meme = marqueur.is_file() and marqueur.read_text(encoding="utf-8").strip() == manifeste["execution"]
    if not meme:
        cote = projet / "results" / "_mis_de_cote" / f"{phase}_{maintenant():%Y%m%d_%H%M%S_%f}"
        for travail in r["travail"]:
            racine = projet / travail
            for element in sorted(racine.iterdir()) if racine.is_dir() else []:
                if not element.name.startswith("run_") and element.name not in (MARQUEUR, f"{phase}_derniere_validee.json"):
                    (cote / travail).mkdir(parents=True, exist_ok=True)
                    os.replace(element, cote / travail / element.name)
        if cote.exists():
            print("  Fichiers d'une autre exécution mis de côté dans", cote)
    ecrire(marqueur, manifeste["execution"].encode("utf-8"))
    source_execution = dossier_phase(permanent, phase) / manifeste["execution"]
    for f in manifeste["fichiers"]:
        cible = projet / f["source"]
        if Path(f["source"]).is_absolute() or (meme and cible.exists()):
            continue                                           # pièce jointe, ou session encore active
        contenu = (source_execution / f["nom"]).read_bytes()
        if sha256(contenu) != f["sha256"]:
            raise OSError(f"Fichier sauvegardé modifié depuis : {source_execution / f['nom']}")
        ecrire(cible, contenu)


# ------------------------------------------------------------------ validation et consultation
def valider(permanent, phase, execution, par, remarques=""):
    """Enregistre la validation humaine et met à jour PX_derniere_validee.json."""
    manifeste = lire_manifeste(permanent, phase, execution)
    if manifeste["statut"] == "validee":
        print(f"{phase} {execution} : déjà validée.")
        return
    if manifeste["statut"] == "en_cours":
        raise RuntimeError(f"{execution} n'est pas terminée : appeler terminer() d'abord.")
    dossier = dossier_phase(permanent, phase) / execution
    for f in manifeste["fichiers"]:
        if not (dossier / f["nom"]).is_file() or sha256((dossier / f["nom"]).read_bytes()) != f["sha256"]:
            raise OSError(f"Fichier absent ou modifié depuis sa sauvegarde : {f['nom']}")
    date = maintenant().isoformat(timespec="seconds")
    manifeste |= {"statut": "validee", "validation": {"par": par, "date": date, "remarques": remarques}}
    ecrire_json(dossier / f"{phase}_manifest.json", manifeste)
    ecrire_json(dossier_phase(permanent, phase) / f"{phase}_derniere_validee.json", {"phase": phase, "execution": execution, "date": date})
    print(f"{phase} {execution} : validée par {par}.")


def derniere_validee(permanent, phase):
    """Dossier de la dernière exécution validée, ou None."""
    pointeur = dossier_phase(permanent, phase) / f"{phase}_derniere_validee.json"
    return dossier_phase(permanent, phase) / lire_json(pointeur)["execution"] if pointeur.is_file() else None


def restaurer_validee(permanent, phase, projet, *sources):
    """Remet dans le projet des fichiers de la dernière exécution validée d'une autre phase.

    Exemple : P7 a besoin du gel du TEST produit en P4 : restaurer_validee(PERMANENT, "P4", PROJET, "evaluation/jeux/manifeste.json").
    """
    dossier = derniere_validee(permanent, phase)
    if dossier is None:
        raise FileNotFoundError(f"Aucune exécution validée pour {phase}.")
    fichiers = {f["source"]: f for f in lire_manifeste(permanent, phase, dossier.name)["fichiers"]}
    for source in sources:
        contenu = (dossier / fichiers[source]["nom"]).read_bytes()
        if sha256(contenu) != fichiers[source]["sha256"]:
            raise OSError(f"Fichier modifié depuis sa sauvegarde : {fichiers[source]['nom']}")
        ecrire(Path(projet) / source, contenu)
        print(f"Repris de {phase} {dossier.name} : {source}")


def etat(permanent):
    """Tableau de toutes les exécutions."""
    phases = sorted(d.name for d in (Path(permanent) / "results").glob("P*") if d.is_dir())
    print(f"{'Phase':<7}{'Exécution':<24}{'Statut':<11}{'Fichiers':>9}{'Tests':>10}{'Tokens':>9}  Manquants")
    for phase in phases:
        for m in lister(permanent, phase):
            tests = "+".join(f"{t['reussis']}/{t['reussis'] + t['echecs']}" for t in m["tests"] if t["reussis"] is not None) or "-"
            tokens = sum(c["tokens"] for s in m["sessions"] for c in s["consommation"].values())
            if m.get("origine"):                                  # migration : valeur relevée, ou inconnue
                tokens = m.get("consommation_relevee", {}).get("tokens", "?")
            print(f"{phase:<7}{m['execution']:<24}{m['statut']:<11}{len(m['fichiers']):>9}{tests:>10}{tokens:>9}  "
                  f"{', '.join(m['fichiers_manquants']) or '-'}")


def main():
    import argparse
    p = argparse.ArgumentParser(description="Consulter ou valider les exécutions")
    p.add_argument("action", choices=["etat", "valider"])
    p.add_argument("--permanent", default=str(Path(__file__).resolve().parents[2]))
    p.add_argument("--phase")
    p.add_argument("--execution")
    p.add_argument("--par")
    p.add_argument("--remarques", default="")
    o = p.parse_args()
    if o.action == "etat":
        etat(o.permanent)
    elif not (o.phase and o.execution and o.par):
        p.error("valider demande --phase, --execution et --par")
    else:
        valider(o.permanent, o.phase, o.execution, o.par, o.remarques)


if __name__ == "__main__":
    main()
