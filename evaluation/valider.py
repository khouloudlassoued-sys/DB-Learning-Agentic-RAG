"""Validation des jeux DEV et TEST. Gratuit : aucun appel LLM, aucune recherche Web.

    python evaluation/valider.py --jeu dev
    python evaluation/valider.py --jeu dev --jeu test --base sql/suivi_apprentissage.sqlite

Contrôles : structure, répartition, indépendance, preuves documentaires, absences, références SQL recalculées,
fiches Web. Le rapport est écrit dans results/p4/. Code de retour 1 s'il reste une erreur.
"""
import argparse
import datetime
import difflib
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from evaluation import commun as c  # noqa: E402

CHAMPS = ("id", "jeu", "langue", "classe", "difficulte", "question", "sources_necessaires", "outils_acceptes",
          "statuts_acceptes", "reponse_attendue", "elements_obligatoires", "comportement_si_absent", "systemes")
SEUIL_SIMILARITE = 0.60
MOTS_VIDES = set("""le la les l un une des du de d et ou en a au aux est sont il elle on qu que qui quoi quel quelle quels
quelles ce cette dans par pour sur avec se s y the a an of and or in is are what which how does do to for on by with it its
be can according cours course documentation officielle official selon apres""".split())


class Rapport:
    def __init__(self):
        self.lignes = []

    def noter(self, jeu, controle, statut, detail=""):
        self.lignes.append({"jeu": jeu, "controle": controle, "statut": statut, "detail": str(detail)})

    def exiger(self, jeu, controle, defauts, detail=""):
        """defauts : liste de messages ; vide = contrôle réussi."""
        self.noter(jeu, controle, "ERREUR" if defauts else "OK", " ; ".join(map(str, defauts)) or detail)

    @property
    def conforme(self):
        return not any(l["statut"] == "ERREUR" for l in self.lignes)

    def nombre(self, statut):
        return sum(l["statut"] == statut for l in self.lignes)


def mots(texte):
    return {m for m in re.findall(r"\w+", c.normaliser(texte)) if m not in MOTS_VIDES}


def similarite(a, b):
    """Maximum entre la ressemblance des caractères et le recouvrement des mots utiles (Jaccard)."""
    ma, mb = mots(a), mots(b)
    jaccard = len(ma & mb) / len(ma | mb) if ma | mb else 0.0
    return max(jaccard, difflib.SequenceMatcher(None, c.normaliser(a), c.normaliser(b)).ratio())


def controler_criteres(q):
    """Bloc facultatif `evaluation` : tables, arrondi, sources Web acceptables, stabilité, sous-questions, combinaison."""
    bloc, defauts = q.get("evaluation"), []
    if bloc is None:
        return defauts
    if q.get("references_sql"):
        lues = {t for t in ("notions", "exercices", "tentatives") for ref in q["references_sql"] if re.search(rf"\b{t}\b", ref["requete"])}
        if set(bloc.get("tables", [])) != lues or not bloc.get("arrondi"):
            defauts.append(f"{q['id']} : tables ou règle d'arrondi incohérentes avec la requête de référence")
    if q.get("preuves_web"):
        domaines = bloc.get("domaines_web", [])
        if bloc.get("stabilite") not in ("stable", "evolutive") or not bloc.get("regle_temporelle"):
            defauts.append(f"{q['id']} : stabilité ou règle temporelle absente")
        if any(not any(urlparse(p["url"]).netloc.endswith(d) for d in domaines) for p in q["preuves_web"]):
            defauts.append(f"{q['id']} : la référence Web n'est pas dans les domaines acceptables")
    if len(q["sources_necessaires"]) > 1 and (len(bloc.get("sous_questions", [])) < 2 or not bloc.get("combinaison")):
        defauts.append(f"{q['id']} : sous-questions ou combinaison absentes")
    return defauts


def controler_structure(nom, questions, r):
    defauts = []
    for q in questions:
        manque = [k for k in CHAMPS if k not in q]
        if manque:
            defauts.append(f"{q.get('id')} : champs absents {manque}")
            continue
        necessaires = set(q["sources_necessaires"])
        if q["classe"] not in c.REPARTITION[nom] or q["jeu"] != nom or q["langue"] not in ("fr", "en"):
            defauts.append(f"{q['id']} : classe, jeu ou langue inconnus")
        if not necessaires <= set(c.SOURCES) or q["difficulte"] not in (1, 2, 3):
            defauts.append(f"{q['id']} : sources ou difficulté invalides")
        if q["classe"] != "documents_absent" and necessaires != set(q["classe"].split("_")):
            defauts.append(f"{q['id']} : la classe ne correspond pas aux sources")
        for m in ("documents_seuls", "complet"):
            if not q["statuts_acceptes"].get(m) or not set(q["statuts_acceptes"][m]) <= set(c.STATUTS):
                defauts.append(f"{q['id']} : statuts attendus invalides ({m})")
        if not q["elements_obligatoires"] or any(e["source"] not in c.SOURCES for e in q["elements_obligatoires"]):
            defauts.append(f"{q['id']} : éléments obligatoires absents ou sans source")
        for source, champ in (("sql", "references_sql"), ("web", "preuves_web")):
            if source in necessaires and not q.get(champ):
                defauts.append(f"{q['id']} : {champ} absent")
        if "documents" in necessaires and q["classe"] != "documents_absent" and not q.get("preuves_documentaires") \
                and not q.get("chaine_apres_sql"):
            defauts.append(f"{q['id']} : preuves documentaires absentes")
        if q["classe"] == "documents_absent" and not q.get("absence"):
            defauts.append(f"{q['id']} : motif d'absence manquant")
        outils = {s: o for o, s in c.OUTIL_SOURCE.items()}
        if not any({outils[s] for s in necessaires} == set(a) for a in q["outils_acceptes"]):
            defauts.append(f"{q['id']} : aucun ensemble d'outils accepté ne correspond aux sources nécessaires")
        if not {e["source"] for e in q["elements_obligatoires"]} == necessaires:
            defauts.append(f"{q['id']} : chaque source nécessaire doit porter au moins un élément obligatoire")
        defauts += controler_criteres(q)
    ids = [q.get("id") for q in questions]
    if len(set(ids)) != len(ids):
        defauts.append("identifiants en double")
    r.exiger(nom, "Structure des fiches", defauts, f"{len(questions)} fiches complètes")
    obtenue = {k: sum(q.get("classe") == k for q in questions) for k in c.REPARTITION[nom]}
    r.exiger(nom, "Répartition par classe", [] if obtenue == c.REPARTITION[nom] else [f"obtenu {obtenue}"],
             ", ".join(f"{k} {v}" for k, v in obtenue.items()))
    langues = {l: sum(q.get("langue") == l for q in questions) for l in ("fr", "en")}
    r.noter(nom, "Langues", "INFO", f"{langues['fr']} FR, {langues['en']} EN")


def controler_independance(nom, questions, autres, r):
    """autres : {origine: [questions]}. Une question trop proche d'une question déjà vue est refusée."""
    defauts, plus_proche = [], (0.0, "")
    for q in questions:
        for origine, liste in autres.items():
            for a in liste:
                s = similarite(q["question"], a["question"])
                if s > plus_proche[0]:
                    plus_proche = (s, f"{q['id']} et {a['id']} ({origine})")
                if s >= SEUIL_SIMILARITE:
                    defauts.append(f"{q['id']} trop proche de {a['id']} ({origine}, {s:.2f})")
    r.exiger(nom, "Indépendance des questions", defauts,
             f"similarité maximale {plus_proche[0]:.2f} : {plus_proche[1]}, seuil {SEUIL_SIMILARITE}")


def chunks_de(q):
    ids = {p["chunk_id"] for p in q.get("preuves_documentaires", [])}
    for ref in q.get("references") or []:                       # format historique de NB07
        ids.add(ref[0])
    return ids


def controler_documents(nom, questions, chunks, r):
    defauts, nb = [], 0
    textes = {k: c.normaliser(v["texte"]) for k, v in chunks.items()}
    for q in questions:
        for p in q.get("preuves_documentaires", []):
            nb += 1
            if p["chunk_id"] not in textes:
                defauts.append(f"{q['id']} : {p['chunk_id']} inconnu")
            elif c.normaliser(p["extrait"]) not in textes[p["chunk_id"]]:
                defauts.append(f"{q['id']} : extrait absent de {p['chunk_id']}")
    r.exiger(nom, "Preuves documentaires présentes mot pour mot", defauts, f"{nb} extraits retrouvés dans le corpus")
    defauts, detail = [], []
    for q in questions:
        if q.get("absence"):
            trouves = {k for k, t in textes.items() if re.search(q["absence"], t)}
            nouveaux = trouves - set(q.get("occurrences_relues", []))
            if nouveaux:
                defauts.append(f"{q['id']} : motif trouvé dans {sorted(nouveaux)}")
            detail.append(f"{q['id']} {len(trouves)} occurrence(s) relue(s)")
    r.exiger(nom, "Absences vérifiées dans les 91 passages", defauts, ", ".join(detail))


def controler_sql(nom, questions, base, r):
    avec_sql = [q for q in questions if q.get("references_sql")]
    if base is None or not Path(base).exists():
        r.noter(nom, "Références SQL", "EN ATTENTE", f"base absente, {len(avec_sql)} question(s) concernée(s)")
        return
    defauts, attente, nb = [], [], 0
    for q in avec_sql:
        for ref in q["references_sql"]:
            nb += 1
            try:
                _, lignes = c.executer_lecture(base, ref["requete"])
            except Exception as e:                              # requête de référence fausse : à corriger, pas à masquer
                defauts.append(f"{q['id']} : {e}")
                continue
            if ref.get("resultat") is None:
                attente.append(q["id"])
            elif c.comparer_lignes(ref["resultat"], lignes) != "identique":
                defauts.append(f"{q['id']} : attendu {ref['resultat']}, obtenu {lignes}")
            elif not lignes and not ref.get("vide_attendu"):
                defauts.append(f"{q['id']} : résultat vide")
    if attente and not defauts:
        r.noter(nom, "Références SQL", "EN ATTENTE", f"résultats à calculer : {', '.join(attente)}")
    else:
        r.exiger(nom, "Références SQL recalculées", defauts, f"{nb} requêtes, résultats identiques, contenu de la base {c.empreinte_base(base)[:12]}")


def controler_web(nom, questions, r):
    defauts, nb = [], 0
    for q in questions:
        for p in q.get("preuves_web", []):
            nb += 1
            hote = urlparse(p.get("url", "")).hostname or ""
            if not any(hote == d or hote.endswith("." + d) for d in c.DOMAINES_WEB):
                defauts.append(f"{q['id']} : domaine non autorisé {hote}")
            if not p.get("extrait") or not re.fullmatch(r"\d{4}-\d\d-\d\d", p.get("consulte_le", "")):
                defauts.append(f"{q['id']} : extrait ou date de consultation manquants")
    r.exiger(nom, "Fiches Web : domaine, extrait, date", defauts, f"{nb} références officielles datées")


def valider(jeux, base=None):
    """jeux : {"dev": [...], "test": [...]}. Retour : Rapport."""
    r = Rapport()
    chunks = {ch["chunk_id"]: ch for ch in c.lire_jsonl(c.CHUNKS)}
    historique = [q for f in c.HISTORIQUE if f.exists() for q in c.lire_json(f)["questions"]]
    for nom, questions in jeux.items():
        controler_structure(nom, questions, r)
        autres = {"historique": historique}
        if nom == "test" and "dev" in jeux:
            autres["dev"] = jeux["dev"]
        controler_independance(nom, questions, autres, r)
        if chunks:
            controler_documents(nom, questions, chunks, r)
        else:
            r.noter(nom, "Preuves documentaires", "EN ATTENTE", "data/rag/chunks.jsonl absent : installer rag_runtime.zip")
        controler_sql(nom, questions, base, r)
        controler_web(nom, questions, r)
    if "dev" in jeux and "test" in jeux:
        communs = set().union(*map(chunks_de, jeux["dev"])) & set().union(*map(chunks_de, jeux["test"]))
        r.exiger("dev/test", "Aucun passage de preuve commun à DEV et TEST", sorted(communs), "aucun")
        vus = set().union(*map(chunks_de, historique)) if historique else set()
        communs = sorted(vus & set().union(*map(chunks_de, jeux["test"])))
        r.noter("test", "Passages déjà cités par les questions historiques", "INFO", ", ".join(communs) or "aucun")
    return r


def en_markdown(r, jeux):
    date = datetime.datetime.now().strftime("%d/%m/%Y %H:%M")
    lignes = ["# Rapport de validation des datasets", "", f"Produit le {date} par `evaluation/valider.py`.", "",
              f"**{r.nombre('OK')} contrôles réussis, {r.nombre('ERREUR')} erreur(s), {r.nombre('EN ATTENTE')} en attente.**",
              "", "| Jeu | Contrôle | Statut | Détail |", "|---|---|---|---|"]
    return "\n".join(lignes + [f"| {l['jeu']} | {l['controle']} | {l['statut']} | {l['detail'].replace('|', '/')} |"
                               for l in r.lignes]) + "\n"


def main():
    p = argparse.ArgumentParser(description="Validation des datasets")
    p.add_argument("--jeu", action="append", choices=list(c.JEUX), required=True)
    p.add_argument("--base", default=str(c.BASE))
    o = p.parse_args()
    absents = [j for j in o.jeu if not c.JEUX[j].exists()]
    if absents:
        sys.exit(f"Fichier absent pour : {', '.join(absents)}")
    jeux = {j: c.lire_json(c.JEUX[j])["questions"] for j in o.jeu}
    r = valider(jeux, o.base)
    for l in r.lignes:
        print(f"  {l['statut']:<11}{l['jeu']:<9}{l['controle']} : {l['detail']}")
    print(f"BILAN : {r.nombre('OK')} OK, {r.nombre('ERREUR')} erreur(s), {r.nombre('EN ATTENTE')} en attente")
    dossier = c.RACINE / "results/p4"
    c.ecrire_json(dossier / "validation.json", {"conforme": r.conforme, "controles": r.lignes})
    (dossier / "validation.md").write_text(en_markdown(r, jeux), encoding="utf-8")
    sys.exit(0 if r.conforme else 1)


if __name__ == "__main__":
    main()
