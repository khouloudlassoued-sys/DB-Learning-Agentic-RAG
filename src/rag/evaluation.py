"""Mesures de la recherche (NB04) : Hit@k, MRR, couverture des unités de preuve (D-08) et règle D-06."""
from difflib import SequenceMatcher

import numpy


def classement(vecteurs_questions, vecteurs_chunks):
    """(indices des chunks triés du plus au moins similaire, scores triés) pour chaque question ; tri stable."""
    scores = vecteurs_questions @ vecteurs_chunks.T
    ordre = numpy.argsort(-scores, axis=1, kind="stable")
    return ordre, numpy.take_along_axis(scores, ordre, axis=1)


def rang_premier_pertinent(ordre, pertinents):
    """Rang (1 = premier) du premier chunk pertinent dans le classement complet ; None s'il n'y en a aucun."""
    for rang, i in enumerate(ordre, 1):
        if i in pertinents:
            return rang
    return None


def hit_a_k(rangs, k):
    """Hit@k : part des questions avec au moins un chunk pertinent dans les k premiers."""
    return sum(r is not None and r <= k for r in rangs) / len(rangs)


def mrr(rangs):
    """MRR sur le classement complet ; une question sans chunk pertinent compte 0."""
    return sum(1 / r for r in rangs if r is not None) / len(rangs)


def intervalles_du_chunk(chunk, texte_bloc):
    """{bloc_id: (début, fin)} : portion de chaque bloc source contenue dans le chunk (plus longue portion commune)."""
    res = {}
    for b in chunk["bloc_ids"]:
        t = texte_bloc[b]
        m = SequenceMatcher(None, t, chunk["texte"], autojunk=False).find_longest_match(0, len(t), 0, len(chunk["texte"]))
        if m.size:
            res[b] = (m.a, m.a + m.size)
    return res


def union_couvre(intervalles, debut, fin):
    """Vrai si l'union des intervalles couvre [debut, fin[ (les chevauchements sont fusionnés)."""
    position = debut
    for d, f in sorted(intervalles):
        if d > position:
            break
        position = max(position, f)
    return position >= fin


def unite_couverte(unite, chunks):
    """unite = {"variantes": [[(bloc_id, début, fin), ...], ...]} ; chunks = liste de {bloc_id: (début, fin)}.
    Couverte si, pour une variante, 100 % des caractères de tous ses segments sont dans l'union des chunks."""
    return any(all(union_couvre([c[b] for c in chunks if b in c], d, f) for b, d, f in segments)
               for segments in unite["variantes"])


def couverture_question(unites, chunks):
    """Part des unités couvertes (chaque unité comptée une fois, quelle que soit la variante)."""
    return sum(unite_couverte(u, chunks) for u in unites) / len(unites)


def proposer_d06(mesures, n_questions, tailles):
    """mesures = {modèle: {"tronques_C2": int, "hit5": float, "mrr": float}} ; tailles = {modèle: millions de paramètres}.
    Renvoie (proposition, motif, éliminés). La proposition correspond toujours au motif."""
    admis = {m: v for m, v in mesures.items() if v["tronques_C2"] == 0}
    elimines = sorted(set(mesures) - set(admis))
    if not admis:
        return None, "aucun modèle admis (troncature réelle sur C2)", elimines
    if len(admis) == 1:
        return next(iter(admis)), "seul modèle admis (l'autre tronque un chunk C2)", elimines
    a, b = sorted(admis, key=lambda m: (-admis[m]["hit5"], -admis[m]["mrr"]))[:2]
    ecart = round((admis[a]["hit5"] - admis[b]["hit5"]) * n_questions)
    if ecart > 1:
        return a, f"meilleur Hit@5 sur C2 (écart de {ecart} questions)", elimines
    if abs(admis[a]["mrr"] - admis[b]["mrr"]) >= 0.05:
        meilleur = max((a, b), key=lambda m: admis[m]["mrr"])
        return meilleur, "Hit@5 proche (≤ 1 question) ; meilleur MRR", elimines
    return (min((a, b), key=lambda m: tailles[m]),
            "égalité (Hit@5 ≤ 1 question, écart de MRR < 0,05) : aucun modèle démontré meilleur ; le plus léger", elimines)
