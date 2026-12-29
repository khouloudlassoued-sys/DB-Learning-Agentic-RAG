"""Tests de la sauvegarde des exécutions et de la migration Drive. Aucun réseau, aucun quota, faux Drive temporaire."""
import json
import shutil
import sys
import zipfile
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RACINE / "src"), str(RACINE / "scripts")]
import organiser_drive  # noqa: E402
from agentic import executions as x  # noqa: E402

MODELE = "qwen/qwen3.8-27b"


@pytest.fixture
def lieux(tmp_path):
    """Un projet minimal dans « /content » et un Drive vide."""
    projet, drive = tmp_path / "content/projet", tmp_path / "MyDrive"
    (projet / "configs").mkdir(parents=True)
    shutil.copy(RACINE / "configs/resultats_attendus.json", projet / "configs")
    (projet / "requirements.txt").write_text("pytest==9.2.0\npaquet-absent==1.0\n")
    drive.mkdir()
    return projet, drive / "DB-Learning-Agentic-RAG"


def ecrire(chemin, texte):
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(texte, encoding="utf-8")


def appel(instant, tokens=100, contexte="essai"):
    return json.dumps({"instant": instant, "modele": MODELE, "tokens": tokens, "contexte": contexte}) + "\n"


def instantane(dossier):
    return {f.relative_to(dossier).as_posix(): f.read_bytes() for f in Path(dossier).rglob("*") if f.is_file()}


# ------------------------------------------------------------------ sauvegarde
def test_sauvegarde_nommee_controlee_et_decrite(lieux):
    projet, permanent = lieux
    e = x.ouvrir_execution("P3", projet, permanent, configuration={"seuil": 0.3})
    ecrire(projet / "results/p3/recherches.json", '{"a": 1}')
    assert e.sauvegarder("8.2") == ["P3_recherches.json"]
    m = x.lire_manifeste(permanent, "P3", e.identifiant)
    f = m["fichiers"][0]
    assert (e.dossier / f["nom"]).read_text() == '{"a": 1}' and f["sha256"] == x.sha256(b'{"a": 1}')
    assert f["role"] and m["configuration"] == {"seuil": 0.3} and m["fichiers_manquants"] == ["results/p3/tests.log"]
    assert "pytest" in m["environnement"]["dependances"] and "paquet-absent" not in m["environnement"]["dependances"]
    assert e.sauvegarder() == []                                # inchangé : pas de nouvelle copie


def test_reprise_apres_perte_de_content(lieux):
    projet, permanent = lieux
    e = x.ouvrir_execution("P5", projet, permanent)
    ecrire(projet / "results/p5/essais_reels.jsonl", '{"essai": "R1"}\n')
    e.sauvegarder()
    shutil.rmtree(projet / "results")                           # la machine Colab a disparu
    reprise = x.ouvrir_execution("P5", projet, permanent)
    assert reprise.identifiant == e.identifiant
    assert (projet / "results/p5/essais_reels.jsonl").read_text() == '{"essai": "R1"}\n'


def test_reouverture_dans_la_meme_session_garde_le_travail_local(lieux):
    projet, permanent = lieux
    e = x.ouvrir_execution("P5", projet, permanent)
    ecrire(projet / "results/p5/essais_reels.jsonl", "1\n")
    e.sauvegarder()
    ecrire(projet / "results/p5/essais_reels.jsonl", "1\n2\n")   # pas encore sauvegardé
    x.ouvrir_execution("P5", projet, permanent)
    assert (e.dossier / "P5_essais_reels.jsonl").read_text() == "1\n2\n"


def test_nouvelle_execution_ne_touche_pas_la_precedente(lieux):
    projet, permanent = lieux
    premiere = x.ouvrir_execution("P3", projet, permanent)
    ecrire(projet / "results/p3/recherches.json", "1")
    premiere.terminer()
    avant = instantane(premiere.dossier)
    seconde = x.ouvrir_execution("P3", projet, permanent, nouvelle=True)
    assert seconde.identifiant != premiere.identifiant
    assert not (projet / "results/p3/recherches.json").exists()
    assert [f.read_text() for f in (projet / "results/_mis_de_cote").rglob("recherches.json")] == ["1"]
    ecrire(projet / "results/p3/recherches.json", "2")
    seconde.sauvegarder()
    assert instantane(premiere.dossier) == avant


def test_validation_et_derniere_validee(lieux):
    projet, permanent = lieux
    e = x.ouvrir_execution("P3", projet, permanent)
    with pytest.raises(RuntimeError, match="pas terminée"):
        x.valider(permanent, "P3", e.identifiant, "relecteur")
    ecrire(projet / "results/p3/recherches.json", "1")
    e.terminer(validable=True)
    assert x.derniere_validee(permanent, "P3") is None
    x.valider(permanent, "P3", e.identifiant, "relecteur")
    assert x.derniere_validee(permanent, "P3") == e.dossier
    with pytest.raises(RuntimeError, match="déjà validée"):
        x.ouvrir_execution("P3", projet, permanent)
    ecrire(projet / "results/p3/recherches.json", "2")
    with pytest.raises(RuntimeError, match="modifiable"):
        e_relue = x.Execution("P3", projet, permanent, x.lire_manifeste(permanent, "P3", e.identifiant))
        e_relue.sauvegarder()
    assert (e.dossier / "P3_recherches.json").read_text() == "1"


def test_validation_refuse_un_fichier_modifie(lieux):
    projet, permanent = lieux
    e = x.ouvrir_execution("P3", projet, permanent)
    ecrire(projet / "results/p3/recherches.json", "1")
    e.terminer()
    (e.dossier / "P3_recherches.json").write_text("modifié")
    with pytest.raises(OSError, match="modifié"):
        x.valider(permanent, "P3", e.identifiant, "relecteur")


def test_etape_sauvegarde_pendant_et_apres_une_erreur(lieux):
    projet, permanent = lieux
    e = x.ouvrir_execution("P5", projet, permanent)
    cible = e.dossier / "P5_essais_reels.jsonl"
    with pytest.raises(ValueError):
        with e.etape("scénarios", intervalle=0.05):
            ecrire(projet / "results/p5/essais_reels.jsonl", "1\n")
            limite = x.maintenant().timestamp() + 5
            while not cible.is_file() and x.maintenant().timestamp() < limite:
                pass
            assert cible.is_file()                              # copié avant la fin de l'étape
            ecrire(projet / "results/p5/essais_reels.jsonl", "1\n2\n")
            raise ValueError("interruption")
    assert cible.read_text() == "1\n2\n"


@pytest.mark.parametrize("cle", ["gsk_" + "a1B2" * 8, "tvly-dev-" + "a1B2" * 6])
def test_cle_api_jamais_copiee(lieux, cle):
    projet, permanent = lieux
    e = x.ouvrir_execution("P3", projet, permanent, configuration={})
    ecrire(projet / "results/p3/recherches.json", json.dumps({"entete": cle}))
    assert e.sauvegarder() == []
    assert not any(cle.encode() in c for c in instantane(permanent).values())
    assert e.manifeste["fichiers_exclus"][0]["motif"] == "contient une clé API"


def test_fichier_volumineux_non_copie(lieux, monkeypatch):
    projet, permanent = lieux
    monkeypatch.setattr(x, "TAILLE_MAX", 10)
    e = x.ouvrir_execution("P3", projet, permanent)
    ecrire(projet / "results/p3/recherches.json", "x" * 11)
    assert e.sauvegarder() == [] and e.manifeste["fichiers_exclus"][0]["motif"] == "trop volumineux"


def test_gel_du_test_nomme_sans_confusion_puis_repris_en_p7(lieux):
    projet, permanent = lieux
    e = x.ouvrir_execution("P4", projet, permanent)
    ecrire(projet / "evaluation/jeux/manifeste.json", '{"gel": 1}')
    assert e.sauvegarder() == ["P4_gel_test.json"]
    e.terminer()
    x.valider(permanent, "P4", e.identifiant, "relecteur")
    (projet / "evaluation/jeux/manifeste.json").unlink()
    x.restaurer_validee(permanent, "P4", projet, "evaluation/jeux/manifeste.json")
    assert (projet / "evaluation/jeux/manifeste.json").read_text() == '{"gel": 1}'


def test_sous_dossiers_de_p7(lieux):
    projet, permanent = lieux
    e = x.ouvrir_execution("P7", projet, permanent)
    for jeu in ("dev", "test"):
        ecrire(projet / f"results/evaluation/{jeu}/S0.jsonl", jeu)
    assert sorted(e.sauvegarder()) == ["dev/P7_S0.jsonl", "test/P7_S0.jsonl"]


def test_projet_et_permanent_dans_le_meme_dossier(lieux):
    """En local, results/ sert aux deux zones : une exécution ne doit jamais se copier elle-même."""
    projet, _ = lieux
    e = x.ouvrir_execution("P3", projet, projet)
    (projet / "results/p3").mkdir(parents=True, exist_ok=True)
    ecrire(projet / "results/p3/run_20260101_000000/P3_recherches.json", "ancien")
    ecrire(projet / "results/p3/recherches.json", "1")
    assert e.sauvegarder() == ["P3_recherches.json"]


def test_tests_enregistres(lieux):
    projet, permanent = lieux
    ecrire(projet / "tests/test_exemple.py", "def test_a():\n    assert True\n\n\ndef test_b():\n    assert False\n")
    e = x.ouvrir_execution("P3", projet, permanent)
    assert e.tests("tests/test_exemple.py", tolerer=True) is False
    m = x.lire_manifeste(permanent, "P3", e.identifiant)
    assert (m["tests"][0]["reussis"], m["tests"][0]["echecs"]) == (1, 1)
    assert "1 failed, 1 passed" in (e.dossier / "P3_tests.log").read_text(encoding="utf-8")


def test_journal_de_tests_garde_sans_la_cle(lieux):
    projet, permanent = lieux
    ecrire(projet / "tests/test_exemple.py", "def test_a():\n    assert 'gsk_' + 'a1B2' * 8 == ''\n")
    e = x.ouvrir_execution("P3", projet, permanent)
    e.tests("tests/test_exemple.py", tolerer=True)
    journal = (e.dossier / "P3_tests.log").read_text(encoding="utf-8")
    assert "[clé masquée]" in journal and "gsk_" + "a1B2" * 8 not in journal   # pytest abrège parfois une valeur : ce fragment est inutilisable


def test_piece_jointe_affiche_son_chemin(lieux, capsys):
    projet, permanent = lieux
    e = x.ouvrir_execution("P3", projet, permanent)
    ecrire(projet / "P3_colab.ipynb", "{}")
    assert e.joindre(projet / "P3_colab.ipynb", "P3_colab_execution.ipynb")
    assert str(e.dossier / "P3_colab_execution.ipynb") in capsys.readouterr().out
    ecrire(projet / "secret.txt", "gsk_" + "a1B2" * 8)
    assert e.joindre(projet / "secret.txt") is False


def test_sortie_pytest_absente_non_inventee():
    assert x.lire_pytest("Traceback") == {"reussis": None, "echecs": None, "duree_s": None}
    assert x.lire_pytest("129 passed in 8.65s") == {"reussis": 129, "echecs": 0, "duree_s": 8.65}


# ------------------------------------------------------------------ journal Groq
def test_journal_partage_entre_deux_sessions(lieux, tmp_path):
    projet, permanent = lieux
    ecrire(permanent.parent / x.ANCIENNE_SAUVEGARDE / "quota_groq.jsonl", appel(1, 8641))
    autre = tmp_path / "content/autre"
    shutil.copytree(projet, autre)
    a, b = x.ouvrir_execution("P5", projet, permanent), x.ouvrir_execution("P7", autre, permanent)
    for lieu, instant in ((projet, 2), (autre, 3)):
        with open(lieu / x.JOURNAL, "a", encoding="utf-8") as f:
            f.write(appel(instant))
    a.sauvegarder(), b.sauvegarder(), a.sauvegarder(), a.sauvegarder()
    for journal in (permanent, projet, autre):
        assert sorted(json.loads(l)["instant"] for l in x.lignes_journal(journal / x.JOURNAL)) == [1, 2, 3]
    for e in (a, b):                                            # chacun ne compte que ses propres appels
        assert e.manifeste["sessions"][-1]["consommation"] == {MODELE: {"requetes": 1, "tokens": 100}}


def test_journal_ligne_coupee(tmp_path):
    ecrire(tmp_path / "a.jsonl", appel(1) + '{"instant": 2, "mod')
    assert x.fusionner_journaux(tmp_path / "commun.jsonl", tmp_path / "a.jsonl") == 1


# ------------------------------------------------------------------ migration
def notebook(sorties, instant=None):
    meta = {"executionInfo": {"timestamp": instant}} if instant else {}
    return json.dumps({"cells": [{"cell_type": "code", "metadata": meta, "source": [], "execution_count": 1,
                                  "outputs": [{"output_type": "stream", "name": "stdout", "text": [sorties]}]}],
                       "metadata": {}, "nbformat": 4, "nbformat_minor": 5})


@pytest.fixture
def drive(tmp_path):
    """Un Drive tel que P1 et P2 l'ont laissé. Les valeurs P1 et P2 sont celles des fichiers de référence."""
    d = tmp_path / "MyDrive"
    ancien = d / x.ANCIENNE_SAUVEGARDE
    p1 = json.loads((RACINE / "docs/p1_resultats_colab.json").read_text(encoding="utf-8"))
    ecrire(ancien / "p1/tool_calling_qwen3.8-27b.jsonl", "".join(json.dumps(
        {"epreuve": e["n"], "reussi": e["reussi"], "tokens": e["tokens"], "date_utc": f"2026-12-24T01:30:0{e['n']}+00:00"}) + "\n" for e in p1["epreuves"]))
    for nom in ("empreintes", "parite", "quotas"):
        ecrire(ancien / f"p1/{nom}.json", '{"date_utc": "2026-12-24T01:20:00+00:00"}')
    ecrire(ancien / "p2/bilan.json", json.dumps({"date": "2026-12-24T12:10:00+00:00", "python": "3.13.18", "sqlite": "3.45.1",
                                               "tests": [{"resultat": "réussi"}] * 129}))
    ecrire(ancien / "quota_groq.jsonl", appel(1, 19, "sonde quotas") + appel(2, 8622, "P1 épreuve 1"))
    livre = notebook("129 passed in 7.00s")
    with zipfile.ZipFile(d / "DB-Learning-Agentic-RAG_P2.zip", "w") as z:
        z.writestr("DB-Learning-Agentic-RAG/notebooks/P2_colab.ipynb", livre)
    ecrire(d / "P2_colab.ipynb", livre)
    ecrire(d / "Colab Notebooks/P2_colab.ipynb", notebook("129 passed in 8.65s", 1798114200000))
    ecrire(d / "rag_runtime.zip", "données")
    ecrire(d / "projet-qcm-rag/data/index.bin", "index")
    return d


def test_plan_sans_ecriture(drive):
    avant = instantane(drive)
    organiser_drive.organiser(drive)
    assert instantane(drive) == avant


def test_migration_complete_non_destructive_et_repetable(drive):
    avant = instantane(drive)
    organiser_drive.organiser(drive, appliquer=True)
    apres = instantane(drive)
    assert avant.items() <= apres.items()                       # aucun original modifié ou supprimé
    permanent = drive / organiser_drive.PERMANENT
    p1, p2 = x.derniere_validee(permanent, "P1"), x.derniere_validee(permanent, "P2")
    assert (p1.name, p2.name) == ("run_20261224_013008", "run_20261224_121000")
    m1, m2 = x.lire_manifeste(permanent, "P1", p1.name), x.lire_manifeste(permanent, "P2", p2.name)
    assert m1["consommation_relevee"]["tokens"] == 8641 and m1["tests"][0]["reussis"] == 19
    assert m2["tests"][0]["duree_s"] == 8.65 and m2["fichiers_manquants"] == []
    assert (p2 / "P2_colab_execution.ipynb").read_bytes() == (drive / "Colab Notebooks/P2_colab.ipynb").read_bytes()
    assert len(x.lignes_journal(permanent / x.JOURNAL)) == 2
    assert not list(permanent.rglob("index.bin"))               # ancien RAG non dupliqué
    organiser_drive.organiser(drive, appliquer=True)
    assert instantane(drive) == apres


def test_migration_signale_les_absences(drive):
    (drive / x.ANCIENNE_SAUVEGARDE / "p2/bilan.json").unlink()
    (drive / x.ANCIENNE_SAUVEGARDE / "p1/quotas.json").unlink()
    organiser_drive.organiser(drive, appliquer=True)
    permanent = drive / organiser_drive.PERMANENT
    m1, m2 = (x.lister(permanent, p)[0] for p in ("P1", "P2"))
    assert m1["fichiers_manquants"] == ["results/p1/quotas.json"]
    assert m2["fichiers_manquants"] == ["results/p2/bilan.json"] and m2["statut"] == "validee"
    assert "version de Python" in m2["informations_absentes"]


def test_consommation_inconnue_non_affichee_comme_zero(drive, capsys):
    (drive / x.ANCIENNE_SAUVEGARDE / "quota_groq.jsonl").unlink()
    organiser_drive.organiser(drive, appliquer=True)
    capsys.readouterr()
    x.etat(drive / organiser_drive.PERMANENT)
    ligne = next(l for l in capsys.readouterr().out.splitlines() if l.startswith("P1"))
    assert ligne.split()[5] == "?"


def test_migration_ne_valide_pas_une_autre_execution(drive):
    fichier = drive / x.ANCIENNE_SAUVEGARDE / "p2/bilan.json"
    fichier.write_text(fichier.read_text(encoding="utf-8").replace("3.13.18", "3.12.3"), encoding="utf-8")
    organiser_drive.organiser(drive, appliquer=True)
    permanent = drive / organiser_drive.PERMANENT
    assert x.lister(permanent, "P2")[0]["statut"] == "terminee" and x.derniere_validee(permanent, "P2") is None
