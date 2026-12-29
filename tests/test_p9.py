"""Tests de la préparation du dépôt public. Fausses valeurs, construites à l'exécution pour ne pas déclencher le contrôle."""
import csv
import importlib.util
import json
import zipfile
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("preparer_depot", RACINE / "scripts" / "preparer_depot.py")
depot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(depot)


def archive(dossier, nom, fichiers):
    chemin = dossier / nom
    with zipfile.ZipFile(chemin, "w") as z:
        for f, contenu in fichiers.items():
            z.writestr(f"DB-Learning-Agentic-RAG/{f}", contenu)
    return chemin


def test_assemblage_ordre_et_exclusions(tmp_path):
    a = archive(tmp_path, "a.zip", {"src/x.py": b"ancien\r\n", ".env": b"X=1", ".env.example": b"X=", "data/rag/c.jsonl": b"{}",
                                    "results/quota_groq.jsonl": b"{}", "docs/resultats/P5.csv": b"a", "docs/livre.pdf": b"%PDF",
                                    "evaluation/jeux/test_v1.json": b"{}", "evaluation/jeux/dev_v1.json": b"{}"})
    b = archive(tmp_path, "b.zip", {"src/x.py": b"nouveau\r\n"})
    exclus = depot.assembler([a, b], tmp_path / "depot")
    publies = {f.relative_to(tmp_path / "depot").as_posix() for f in (tmp_path / "depot").rglob("*") if f.is_file()}
    assert publies == {"src/x.py", ".env.example", "docs/resultats/P5.csv", "evaluation/jeux/dev_v1.json"}
    assert (tmp_path / "depot/src/x.py").read_bytes() == b"nouveau\r\n"
    assert set(exclus) == {".env", "data/rag/c.jsonl", "results/quota_groq.jsonl", "docs/livre.pdf", "evaluation/jeux/test_v1.json"}
    with pytest.raises(SystemExit):
        depot.assembler([a], tmp_path / "depot")


def test_preuves_web_exclues():
    for nom in ("scripts/essais_critic_preuves.json", "scripts/essais_critic.py", "tests/test_essais_critic.py"):
        assert depot.exclu(nom)
    assert depot.exclu("scripts/essais_p5.py") is None


def test_chemin_dangereux_refuse(tmp_path):
    with zipfile.ZipFile(tmp_path / "x.zip", "w") as z:
        z.writestr("../dehors.txt", "x")
    with pytest.raises(SystemExit):
        depot.assembler([tmp_path / "x.zip"], tmp_path / "depot")
    assert not (tmp_path / "dehors.txt").exists()


@pytest.mark.parametrize("valeur", ["gsk_" + "a1" * 20, "tvly-" + "a1" * 12, "hf_" + "a1" * 17, "org_" + "a1" * 12,
                                    "https://un-deux." + "trycloudflare.com", "C:\\Users" + "\\HP\\projet", "nom@" + "gmail.com"])
def test_valeur_sensible_signalee_sans_etre_affichee(tmp_path, valeur):
    (tmp_path / "n.ipynb").write_text(json.dumps({"sortie": f"avant {valeur} après"}), encoding="utf-8")
    problemes = depot.controler(tmp_path)
    assert len(problemes) == 1 and valeur not in problemes[0]


def test_dossier_propre_accepte(tmp_path):
    (tmp_path / "README.md").write_text("GROQ_API_KEY= et C:\\Users\\<nom>\\projet", encoding="utf-8")
    assert depot.controler(tmp_path) == []


def test_resume_sans_texte(tmp_path):
    essai = {"essai": "E1", "statut": "repondu", "sources_consultees": ["sql", "web"], "nb_tokens": 12, "reponse": "SECRET",
             "erreurs": ["org_" + "x" * 20], "preuves_recues": [{"texte": "page"}]}
    (tmp_path / "e.jsonl").write_text(json.dumps(essai) + "\n", encoding="utf-8")
    assert depot.resumer(tmp_path / "e.jsonl", tmp_path / "r/e.csv") == 1
    texte = (tmp_path / "r/e.csv").read_text(encoding="utf-8")
    ligne = next(csv.DictReader(texte.splitlines()))
    assert ligne["sources_consultees"] == "sql+web" and ligne["nb_tokens"] == "12"
    assert "SECRET" not in texte and "org_" not in texte and "page" not in texte


def test_depot_courant_publiable():
    """Sur un clone, aucun fichier suivi par Git ne doit poser problème. Les fichiers locaux ignorés ne sont pas concernés."""
    import subprocess
    r = subprocess.run(["git", "ls-files"], cwd=RACINE, capture_output=True, text=True)
    if r.returncode or not r.stdout.strip():
        pytest.skip("Dossier sans dépôt Git")
    inclure = "evaluation/jeux/test_v1.json" in r.stdout
    problemes = [p for p in depot.controler(RACINE, inclure) if p.split(" : ")[0] in r.stdout.splitlines()]
    assert problemes == []
