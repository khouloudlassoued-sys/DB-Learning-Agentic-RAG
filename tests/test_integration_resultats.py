"""Tests de l'intégration des résultats dans le rapport. Toutes les valeurs sont fictives et restent dans un dossier temporaire."""
import hashlib
import importlib.util
import json
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("integrer_resultats", RACINE / "scripts" / "integrer_resultats.py")
integrer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(integrer)

COMPARAISON = ("groupe;metrique;S0;S1;S2\ndocumentaire;questions;2;2;2\ndocumentaire;exactitude;0.5;1.0;1.0\n"
               "documentaire;tokens par question;1000.4;2000;3000\ndocumentaire;itérations par question;;1;1\nfonctionnelle;questions;2;;2\n")
EVALUATION = ("systeme;question_id;classe;pertinence\nS0;Q1;documents;2\nS1;Q1;documents;1\nS2;Q1;documents;2\n"
              "S0;Q2;documents_absent;1\nS1;Q2;documents_absent;1\nS2;Q2;documents_absent;2\nS0;Q3;sql;\nS2;Q4;sql;0\n")
BILAN_P7 = {"reponses": {"S0": "2/2", "S1": "2/2", "S2": "2/3"}, "annotation": "6/6", "empreintes": {"S0": ["aaa"], "S1": ["bbb"], "S2": ["ccc"]},
            "manquantes": {"S0": [], "S1": [], "S2": ["Q3"]}, "reflection_detail": [{"question": "TEXTE PRIVÉ"}],
            "reflection": {"questions_verifiees": 4, "corrigees": 1, "corrections_demandees_par_python": 1, "corrections_demandees_par_le_critic": 0,
                           "part_du_critic": 0.125, "part_des_corrections": None}}


def executer(permanent, phase, fichiers, validee=True):
    """Écrit une exécution fictive, avec son manifeste."""
    dossier = permanent / "results" / phase / "run_20260101_000000"
    for nom, contenu in fichiers.items():
        (dossier / nom).parent.mkdir(parents=True, exist_ok=True)
        (dossier / nom).write_bytes(contenu.encode("utf-8"))
    fiches = [{"nom": n, "source": n, "sha256": hashlib.sha256(c.encode("utf-8")).hexdigest()} for n, c in fichiers.items()]
    manifeste = {"phase": phase, "execution": dossier.name, "statut": "validee" if validee else "terminee", "fichiers": fiches,
                 "validation": {"par": "test", "date": "2026-01-01T00:00:00+00:00"} if validee else None}
    (dossier / f"{phase}_manifest.json").write_text(json.dumps(manifeste), encoding="utf-8")
    if validee:
        (dossier.parent / f"{phase}_derniere_validee.json").write_text(json.dumps({"execution": dossier.name}), encoding="utf-8")
    return dossier


def p7(permanent, validee=True, **changements):
    return executer(permanent, "P7", {"P7_bilan.json": json.dumps(BILAN_P7 | changements), "P7_comparaison.csv": COMPARAISON,
                                      "P7_evaluation.csv": EVALUATION, "figures/P7_tokens.png": "image",
                                      "P7_resultats.jsonl": "TEXTE PRIVÉ"}, validee)


def test_rien_a_integrer(tmp_path):
    assert [integrer.examiner(tmp_path, p) for p in integrer.PHASES] == [(None, "aucune exécution")] * 3
    assert integrer.ecrire(tmp_path, tmp_path / "depot") == []
    assert not (tmp_path / "depot").exists()


def test_execution_non_validee_ignoree(tmp_path):
    p7(tmp_path, validee=False)
    assert "non validée" in integrer.examiner(tmp_path, "P7")[1]
    assert integrer.ecrire(tmp_path, tmp_path / "depot") == []


def test_annotation_incomplete_refusee(tmp_path):
    p7(tmp_path, annotation="5/6")
    assert "5/6" in integrer.examiner(tmp_path, "P7")[1]
    assert integrer.ecrire(tmp_path, tmp_path / "depot") == []


def test_fichier_modifie_refuse(tmp_path):
    dossier = p7(tmp_path)
    (dossier / "P7_comparaison.csv").write_text("autre", encoding="utf-8")
    assert "modifié" in integrer.examiner(tmp_path, "P7")[1]


def test_synthese_p7(tmp_path):
    p7(tmp_path)
    ecrits = {f.name for f in integrer.ecrire(tmp_path, tmp_path / "depot")}
    assert ecrits == {"P7_comparaison.csv", "P7_evaluation.csv", "P7_tokens.png", "P7_synthese.md"}
    texte = (tmp_path / "depot/docs/resultats/P7_synthese.md").read_text(encoding="utf-8")
    assert "| exactitude | 0,50 | 1 | 1 |" in texte and "| tokens par question | 1\u202f000 | 2\u202f000 | 3\u202f000 |" in texte
    assert "| pertinence (0 à 2) | 1,50 | 1 | 2 |" in texte      # Q3 et Q4 ne sont pas communes
    assert "| Mesure | S0 | S2 |" in texte                      # S1 absent de la comparaison fonctionnelle
    assert "S2 : Q3" in texte and "Mesure incomplète" in texte   # une question manquante est déclarée
    assert "12,50 %" in texte and "| Part des corrections dans les tokens | — |" in texte
    assert "PRIVÉ" not in "".join(f.read_text(encoding="utf-8") for f in (tmp_path / "depot").rglob("*") if f.is_file())


def test_figure_du_depot_preferee(tmp_path):
    p7(tmp_path)
    figures = tmp_path / "depot/docs/figures_p7"
    figures.mkdir(parents=True)
    (figures / "P7_tokens.png").write_text("sous-titre exact", encoding="utf-8")
    assert "P7_tokens.png" not in {f.name for f in integrer.ecrire(tmp_path, tmp_path / "depot")}
    texte = (tmp_path / "depot/docs/resultats/P7_synthese.md").read_text(encoding="utf-8")
    assert "![P7_tokens](../figures_p7/P7_tokens.png)" in texte


def test_synthese_p8(tmp_path, capsys):
    executer(tmp_path, "P8a", {"P8a_bilan.json": json.dumps({"criteres": {"C1 Tests": True, "C5 Réel": None}, "comparaison_S2_S3": [
        {"question": "DEV-03", "tokens_S2": 1000, "tokens_S3": 1100, "appels_S2": 3, "appels_S3": 3, "memes_lignes_sql": True}]})})
    executer(tmp_path, "P8b", {"P8b_bilan.json": json.dumps({"criteres": {"C2": False}, "questions_communes": ["DEV-05"], "totaux": {
        s: {"conformes": 1, "appels_llm": n, "tokens": 100 * n, "duree_s": 1.5} for s, n in (("S2", 3), ("S4", 6))}})})
    assert integrer.main(["ecrire", "--permanent", str(tmp_path), "--sortie", str(tmp_path / "depot")]) == 0
    assert "P7   EN ATTENTE" in capsys.readouterr().out
    a, b = ((tmp_path / f"depot/docs/resultats/{p}_synthese.md").read_text(encoding="utf-8") for p in ("P8a", "P8b"))
    assert "| C5 Réel | Non mesuré |" in a and "| DEV-03 | 1\u202f000 | 1\u202f100 | 3 | 3 | oui |" in a
    assert "| C2 | Non satisfait |" in b and "| Appels LLM | 3 | 6 |" in b
