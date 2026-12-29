"""Range dans un dossier unique de Google Drive les fichiers du projet, sans rien supprimer ni déplacer.

    python scripts/organiser_drive.py --drive /content/drive/MyDrive               # plan, aucune écriture
    python scripts/organiser_drive.py --drive /content/drive/MyDrive --appliquer   # copies vérifiées

Toutes les opérations sont des COPIES : les originaux restent où ils sont. Relancer le script ne crée pas de doublon.
Aucun test n'est relancé. Une information absente des fichiers est notée absente, jamais reconstituée.
"""
import argparse
import json
import re
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "src"))
from agentic import executions as x  # noqa: E402

PERMANENT = "DB-Learning-Agentic-RAG"
PHASES_MIGREES = ("P1", "P2")
VALIDATION = {"par": "koukou", "date": "2026-12-24", "remarques": "Validation donnée par message, reportée par la migration."}


# ------------------------------------------------------------------ lecture des sources
def lire_objets(contenu, nom):
    """Objets d'un fichier .json ou .jsonl ; liste vide si le fichier est illisible."""
    try:
        texte = contenu.decode("utf-8")
        return [json.loads(l) for l in texte.splitlines() if l.strip()] if nom.endswith(".jsonl") else [json.loads(texte)]
    except ValueError:
        return []


def dates(contenu, nom):
    """Dates écrites DANS le fichier par le script qui l'a produit."""
    trouvees = []
    for objet in lire_objets(contenu, nom):
        for cle in ("date_utc", "date"):
            try:
                d = datetime.fromisoformat(objet[cle])
                trouvees.append(d if d.tzinfo else d.replace(tzinfo=timezone.utc))
            except (KeyError, TypeError, ValueError):
                continue
    return trouvees


def lire_notebook(chemin):
    """Sorties texte d'un notebook et heure de sa dernière cellule exécutée, si Colab l'a enregistrée."""
    try:
        cellules = [c for c in x.lire_json(chemin)["cells"] if c["cell_type"] == "code"]
    except (ValueError, KeyError, TypeError):
        return None
    instants = [c.get("metadata", {}).get("executionInfo", {}).get("timestamp") for c in cellules]
    texte = "".join("".join(s.get("text", [])) for c in cellules for s in c.get("outputs", []))
    return {"texte": texte, "instant": max([i for i in instants if i], default=None),
            "sorties": json.dumps([c.get("outputs", []) for c in cellules], sort_keys=True)}


def notebook_livre(archives, phase):
    """Notebook contenu dans l'archive de la phase : sert à reconnaître une copie jamais exécutée."""
    for archive in archives:
        if f"_{phase}" in archive.name:
            with zipfile.ZipFile(archive) as z:
                for nom in z.namelist():
                    if nom.endswith(f"notebooks/{phase}_colab.ipynb"):
                        return z.read(nom)
    return None


def trouver(drive, motif):
    """Recherche limitée à la racine de Drive et aux dossiers utilisés par Colab, pour rester rapide."""
    dossiers = [drive, *sorted(d for d in drive.glob("Colab*Notebooks*") if d.is_dir())]
    return [f for d in dossiers for f in sorted(d.glob(motif)) if f.is_file()]


# ------------------------------------------------------------------ plan
def planifier(drive):
    """Retour : (copies simples, sources par phase, avertissements)."""
    ancien, copies, alertes = drive / x.ANCIENNE_SAUVEGARDE, [], []
    # D'abord les fichiers fournis avec l'organisation : ils gardent les noms standard
    copies += [(f, f"docs/{f.name}") for f in sorted((RACINE / "docs").glob("*")) if f.is_file()]
    copies += [(f, f"notebooks/{f.name}") for f in sorted((RACINE / "notebooks").glob("*_colab.ipynb"))]
    archives = trouver(drive, "DB-Learning-Agentic-RAG_*.zip")
    copies += [(f, f"archives/{f.name}") for f in archives]
    copies += [(f, "data/rag_runtime.zip") for f in trouver(drive, "rag_runtime.zip")]
    copies += [(f, "data/evaluation/test_v1.json") for f in trouver(drive, "test_v1.json")]
    for motif in ("P[1-9].md", "NOTEBOOK_GUIDELINES.md", "PROJECT_STRUCTURE.md", "PROTOCOLE_EVALUATION.md"):
        copies += [(f, f"docs/{f.name}") for f in trouver(drive, motif)]

    phases = {}
    for n in range(1, 10):
        phase = f"P{n}"
        fourni = RACINE / f"notebooks/{phase}_colab.ipynb"
        livres = [c for c in (notebook_livre(archives, phase), fourni.read_bytes() if fourni.is_file() else None) if c]
        sorties_livrees = {lire_livre(c) for c in livres}
        executes = []
        for f in trouver(drive, f"*{phase}_colab*.ipynb"):
            lu = lire_notebook(f)
            if lu is None:
                alertes.append(f"notebook illisible, laissé en place : {f}")
            elif lu["instant"] or (livres and lu["sorties"] not in sorties_livrees):
                executes.append(f)
            else:
                alertes.append(f"notebook sans trace d'exécution, laissé en place : {f.name}")
        if phase in PHASES_MIGREES:
            phases[phase] = {"resultats": sorted(f for f in (ancien / phase.lower()).rglob("*") if f.is_file()), "notebooks": executes}
        else:
            copies += [(f, f"notebooks/executions/{f.name}") for f in executes]
            if (ancien / phase.lower()).is_dir():
                alertes.append(f"{phase} a déjà des résultats dans l'ancien dossier : à ranger avec son notebook, rien n'est copié ici.")
    livre_p1 = RACINE / "notebooks/executions/P1_colab_execution_2026-12-24.ipynb"
    if livre_p1.is_file() and not any(f.read_bytes() == livre_p1.read_bytes() for f in phases["P1"]["notebooks"]):
        phases["P1"]["notebooks"].append(livre_p1)
    return copies, phases, alertes


def lire_livre(contenu):
    return json.dumps([c.get("outputs", []) for c in json.loads(contenu)["cells"] if c["cell_type"] == "code"], sort_keys=True)


# ------------------------------------------------------------------ copies simples
def copier(source, destination, appliquer):
    """Copie sans jamais écraser : un contenu différent reçoit un nom complété par son empreinte."""
    contenu = source.read_bytes()
    if source.suffix != ".zip" and x.contient_cle(contenu):
        return "NON COPIÉ, contient une clé API", destination
    if destination.is_file() and destination.read_bytes() != contenu:
        destination = destination.with_name(f"{destination.stem}_{x.sha256(contenu)[:8]}{destination.suffix}")
    if destination.is_file() and destination.read_bytes() == contenu:
        return "déjà en place", destination
    if appliquer:
        x.ecrire(destination, contenu)
    return "copié" if appliquer else "à copier", destination


# ------------------------------------------------------------------ migration d'une phase validée
def conforme(phase, objets, textes):
    """Les fichiers trouvés sont-ils ceux de l'exécution validée ? Retour : liste des écarts."""
    if phase == "P1":
        attendu = x.lire_json(RACINE / "docs/p1_resultats_colab.json")
        reference = {(e["n"], e["reussi"], e["tokens"]) for e in attendu["epreuves"]}
        lignes = {(l["epreuve"], l["reussi"], l["tokens"]) for l in objets.get("P1_tool_calling_qwen3.8-27b.jsonl", [])}
        return [] if lignes == reference else ["les huit épreuves ne correspondent pas à l'exécution validée, ou sont absentes"]
    attendu = x.lire_json(RACINE / "docs/P2_resultats_colab.json")
    bilan = (objets.get("P2_bilan.json") or [None])[0]
    if bilan is None:
        texte = f"129 passed in {attendu['tests']['duree_s']}s"
        return [] if any(texte in t for t in textes) else ["ni bilan.json, ni notebook contenant l'exécution validée"]
    ecarts = [f"{c} : {bilan.get(c)} au lieu de {attendu[c]}" for c in ("python", "sqlite") if bilan.get(c) != attendu[c]]
    reussis = sum(t["resultat"] == "réussi" for t in bilan["tests"])
    if (reussis, len(bilan["tests"])) != (129, 129):
        ecarts.append(f"{reussis}/{len(bilan['tests'])} tests")
    return ecarts


def migrer(phase, sources, drive, permanent, appliquer):
    """Construit une exécution au nouveau format à partir des fichiers existants."""
    fichiers, exclus, instants, objets, textes = {}, [], [], {}, []
    roles = {f["source"]: f for f in x.regles(RACINE, phase)["fichiers"]}
    base = drive / x.ANCIENNE_SAUVEGARDE / phase.lower()
    for f in sources["resultats"]:
        relatif, contenu = f.relative_to(base).as_posix(), f.read_bytes()
        source, nom = f"results/{phase.lower()}/{relatif}", x.nom_archive(phase, relatif)
        if x.contient_cle(contenu):
            exclus.append({"source": source, "motif": "contient une clé API"})
            continue
        fichiers[nom] = (contenu, source, roles.get(source, {}).get("role", ""), str(f))
        objets[nom] = lire_objets(contenu, f.name)
        instants += dates(contenu, f.name)
    tests, instants_nb = [], []
    for i, f in enumerate(sources["notebooks"], 1):
        contenu, lu = f.read_bytes(), lire_notebook(f)
        nom = f"{phase}_colab_execution{'' if i == 1 else f'_{i}'}.ipynb"
        if x.contient_cle(contenu):
            exclus.append({"source": f.name, "motif": "contient une clé API"})
            continue
        fichiers[nom] = (contenu, None, "Notebook exécuté, copie intacte", str(f))
        textes.append(lu["texte"])
        if lu["instant"]:
            instants_nb.append(datetime.fromtimestamp(lu["instant"] / 1000, timezone.utc))
        mesure = x.lire_pytest(lu["texte"])
        if mesure["reussis"] is not None and mesure not in [{k: t[k] for k in mesure} for t in tests]:
            tests.append({"nom": f"pytest, relevé dans {nom}", "code_retour": None, **mesure, "date": None})
    if phase == "P2" and not tests and "P2_bilan.json" in objets and objets["P2_bilan.json"]:
        cas = objets["P2_bilan.json"][0]["tests"]
        reussis = sum(t["resultat"] == "réussi" for t in cas)
        tests.append({"nom": "tests/test_p2.py, relevé dans P2_bilan.json", "code_retour": None, "reussis": reussis,
                      "echecs": len(cas) - reussis, "duree_s": None, "date": objets["P2_bilan.json"][0]["date"]})

    if not fichiers:
        print(f"{phase} : aucun fichier de résultat trouvé. Rien n'est créé.")
        return None
    empreintes = {nom: x.sha256(v[0]) for nom, v in fichiers.items()}
    for m in x.lister(permanent, phase):                          # déjà migrée ? rien à refaire
        if m.get("origine", "").startswith("migration") and {f["nom"]: f["sha256"] for f in m["fichiers"]} == empreintes:
            print(f"{phase} : déjà migrée dans {m['execution']}.")
            return m["execution"]

    if instants or instants_nb:
        instant, origine_date = max(instants or instants_nb), "écrite dans les résultats" if instants else "enregistrée par Colab dans le notebook"
    else:
        instant = datetime.fromtimestamp(max(Path(v[3]).stat().st_mtime for v in fichiers.values()), timezone.utc)
        origine_date = "date de modification du fichier : approximative"
    execution = x.nouvel_identifiant(permanent, phase, instant)
    ecarts = conforme(phase, objets, textes)
    m = x.manifeste_vide(phase, execution, instant.isoformat(timespec="seconds"))
    bilan = (objets.get("P2_bilan.json") or [{}])[0]
    versions = {"P1": re.search(r"CPython (3\.\d+\.\d+)", "".join(textes))}.get(phase)
    m |= {"origine": "migration : fichiers existants copiés sans relancer de test", "origine_date": origine_date,
          "statut": "terminee" if ecarts else "validee", "validable": None if ecarts else True,
          "environnement": {"lieu": None if ecarts else "Google Colab", "python": bilan.get("python") or (versions.group(1) if versions else None),
                            "sqlite": bilan.get("sqlite"), "dependances": None},
          "tests": tests, "fichiers_exclus": exclus, "validation": None if ecarts else VALIDATION,
          "remarques": " ; ".join(ecarts),
          "fichiers": [{"nom": nom, "source": source or original, "role": role, "octets": len(contenu),
                        "sha256": empreintes[nom], "original": original}
                       for nom, (contenu, source, role, original) in fichiers.items()]}
    m["fichiers_manquants"] = [s for s, r in roles.items() if r.get("obligatoire") and s not in {f["source"] for f in m["fichiers"]}]
    m["informations_absentes"] = [t for t, vrai in (("versions des dépendances", True), ("empreintes du code exécuté", True),
                                                   ("version de Python", not m["environnement"]["python"]),
                                                   ("durée des tests", not any(t["duree_s"] for t in tests))) if vrai]
    journal = [json.loads(l) for l in x.lignes_journal(drive / x.ANCIENNE_SAUVEGARDE / "quota_groq.jsonl")]
    if phase == "P1" and journal:
        appels = [l for l in journal if l["contexte"].startswith("P1 ") or l["contexte"] == "sonde quotas"]
        m["consommation_relevee"] = {"requetes": len(appels), "tokens": sum(l["tokens"] for l in appels), "source": "quota_groq.jsonl"}
    elif phase == "P2":
        m["consommation_relevee"] = {"requetes": 0, "tokens": 0, "source": "P2 n'appelle aucun LLM"}
    else:
        m["informations_absentes"].append("journal Groq")

    print(f"{phase} -> results/{phase}/{execution}   (date {origine_date})")
    for f in m["fichiers"]:
        print(f"   {f['nom']:<42} <- {f['original']}")
    for s in m["fichiers_manquants"]:
        print(f"   ABSENT, non reconstitué : {s}")
    print("   Statut :", "validée" if not ecarts else "À VÉRIFIER : " + " ; ".join(ecarts))
    if appliquer:
        dossier = x.dossier_phase(permanent, phase)
        for nom, valeur in fichiers.items():
            x.ecrire(dossier / execution / nom, valeur[0])
        x.ecrire_json(dossier / execution / f"{phase}_manifest.json", m)
        if not ecarts:
            x.ecrire_json(dossier / f"{phase}_derniere_validee.json",
                          {"phase": phase, "execution": execution, "date": VALIDATION["date"]})
    return execution


def organiser(drive, appliquer=False):
    drive = Path(drive)
    permanent = drive / PERMANENT
    copies, phases, alertes = planifier(drive)
    print("APPLICATION" if appliquer else "PLAN : aucune écriture", "| dossier permanent :", permanent, "\n")
    if appliquer:
        for nom in ("notebooks", "results", "data", "docs", "archives"):
            (permanent / nom).mkdir(parents=True, exist_ok=True)
    vus = set()
    for source, relatif in copies:
        etat, destination = copier(source, permanent / relatif, appliquer)
        if (destination, etat) not in vus:
            print(f"  {etat:<14} {destination.relative_to(permanent).as_posix():<48} <- {source}")
        vus.add((destination, etat))
    print()
    for phase, sources in phases.items():
        migrer(phase, sources, drive, permanent, appliquer)
    ancien = drive / x.ANCIENNE_SAUVEGARDE / "quota_groq.jsonl"
    if not ancien.is_file():
        print("\nJournal Groq ABSENT :", ancien, "\n   La consommation déjà faite aujourd'hui n'est donc pas connue du projet.")
    elif appliquer:
        print(f"\nJournal Groq commun : {x.fusionner_journaux(permanent / x.JOURNAL, ancien)} appel(s) dans {permanent / x.JOURNAL}")
    else:
        print(f"\nJournal Groq : {len(x.lignes_journal(ancien))} appel(s) à réunir dans {permanent / x.JOURNAL}")
    for a in alertes:
        print("  À VÉRIFIER :", a)
    print("\nAucun original n'a été modifié, déplacé ou supprimé.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Organisation non destructive du projet sur Google Drive")
    p.add_argument("--drive", required=True)
    p.add_argument("--appliquer", action="store_true")
    o = p.parse_args()
    organiser(o.drive, o.appliquer)
