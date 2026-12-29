"""Recherche des chunks pour une question (NB06, étape 6 du CDC « Retrieval », décision D-08).

Ce fichier regroupe les briques de la recherche, toutes testées en NB06 (cellule 2.2) :
- classements : dense (Chroma, D-07), lexical BM25, fusion RRF, reranking par cross-encoder ;
- construction du contexte : Top-k fixe, budget B en caractères, ajout des chunks voisins ;
- mesures : Hit@k, MRR, Precision@k, nDCG@k, Recall@B (unités de preuve D-08).

Convention : un « classement » est la liste des POSITIONS des chunks (0 à 90, ordre de chunks.jsonl), du plus
au moins pertinent. Les positions évitent toute confusion entre identifiants et permettent de comparer les stratégies.
"""
import math
import re

import numpy

# --------------------------------------------------------------------------------------------
# 1. Classement dense (Chroma) et classement exact de contrôle
# --------------------------------------------------------------------------------------------


def classement_dense(rechercher, base, vecteurs_questions, position, k):
    """Classement dense de chaque question, lu dans l'index Chroma (aucun embedding recalculé).

    Paramètres : rechercher = fonction `rag.index.rechercher` ; base = index ouvert ; vecteurs_questions = (n, 1024) ;
    position = {chunk_id: position} ; k = nombre de candidats demandés (k_recherche).
    Retour : (classements, scores) = listes de positions et de scores cosinus, une liste par question.
    Rôle : étape 6 du CDC, « vectoriser la question et retrouver les Top-k chunks » (la question est déjà vectorisée).
    """
    resultats = rechercher("chroma", base, vecteurs_questions, k)
    classements = [[position[cid] for cid, _ in res] for res in resultats]
    scores = [[s for _, s in res] for res in resultats]
    return classements, scores


def classement_exact(vecteurs_questions, vecteurs_chunks):
    """Classement exact par produit scalaire (= cosinus, vecteurs normalisés), tri stable.

    Retour : (ordre, scores) en tableaux numpy (n_questions × n_chunks).
    Rôle : référence du garde-fou HNSW (Chroma est approché, cours P2 p. 32–34).
    """
    scores = vecteurs_questions @ vecteurs_chunks.T
    ordre = numpy.argsort(-scores, axis=1, kind="stable")
    return ordre, numpy.take_along_axis(scores, ordre, axis=1)


def concorde_hnsw(classement, scores_rendus, scores_exacts_ligne, tol_egalite=1e-6, tol_score=1e-4):
    """Vrai si le classement rendu par Chroma est le classement exact, à l'ordre des ex-aequo près.

    Paramètres : classement = positions rendues ; scores_rendus = scores de Chroma ; scores_exacts_ligne = scores
    exacts de la question pour TOUS les chunks (indexés par position).
    Deux conditions : (1) chaque score rendu = score exact du même chunk (écart ≤ tol_score) ;
    (2) les scores exacts lus dans l'ordre rendu ne remontent jamais (au-delà de tol_egalite) : aucun chunk mieux
    noté n'est placé après un chunk moins bien noté.
    """
    exacts = [float(scores_exacts_ligne[p]) for p in classement]
    scores_ok = all(abs(a - b) <= tol_score for a, b in zip(scores_rendus, exacts))
    ordre_ok = all(exacts[i] >= exacts[i + 1] - tol_egalite for i in range(len(exacts) - 1))
    # les k rendus doivent aussi être les k meilleurs : le k-ième score exact ≥ meilleur score non rendu
    restants = numpy.delete(numpy.asarray(scores_exacts_ligne, dtype=float), classement)
    complet_ok = len(restants) == 0 or exacts[-1] >= float(restants.max()) - tol_egalite
    return scores_ok and ordre_ok and complet_ok
# --------------------------------------------------------------------------------------------
# 2. Recherche lexicale BM25 (cours P2 p. 41–42 ; Robertson et Zaragoza 2009)
# --------------------------------------------------------------------------------------------
MOTIF_MOT = re.compile(r"\w+", re.UNICODE)   # suite de lettres, chiffres ou « _ » (accents compris)


def tokeniser(texte):
    """Découpe un texte en mots pour BM25 : minuscules, mots Unicode, sans racinisation ni mots vides.

    Pourquoi si simple : le corpus mélange français et anglais ; une racinisation ou une liste de mots vides
    dépendrait de la langue. « l'interface » donne ["l", "interface"]. Les mots très fréquents reçoivent une IDF
    faible (ou plancher), ce qui limite leur effet.
    """
    return MOTIF_MOT.findall(texte.lower())


def bm25_reference(corpus_tokens, k1, b, epsilon):
    """Implémentation de référence de BM25 « Okapi », écrite à partir de la formule (pour contrôler rank_bm25).

    Formule (Robertson et Zaragoza 2009) pour un document d et une requête q :
        score(d, q) = Σ_{t ∈ q} IDF(t) · f(t, d) · (k1 + 1) / ( f(t, d) + k1 · (1 − b + b · |d| / longueur_moyenne) )
    IDF(t) = ln( (N − n(t) + 0,5) / (n(t) + 0,5) ) : N documents, n(t) documents qui contiennent t.
    Variante de rank_bm25 (reproduite ici volontairement, puis comptée en NB06) : une IDF négative (mot présent
    dans plus de la moitié des chunks) est remplacée par epsilon × moyenne des IDF.
    Chaque occurrence d'un mot de la requête compte (un mot répété deux fois dans la question compte deux fois).

    Retour : fonction score(requete_tokens) -> numpy.array des scores des N documents ; et dict des IDF brutes.
    """
    n_docs = len(corpus_tokens)
    longueurs = numpy.array([len(d) for d in corpus_tokens], dtype=float)
    moyenne = longueurs.mean()
    frequences = [{} for _ in corpus_tokens]
    for freq, doc in zip(frequences, corpus_tokens):
        for mot in doc:
            freq[mot] = freq.get(mot, 0) + 1
    nb_docs_avec = {}
    for freq in frequences:
        for mot in freq:
            nb_docs_avec[mot] = nb_docs_avec.get(mot, 0) + 1
    idf_brute = {m: math.log(n_docs - n + 0.5) - math.log(n + 0.5) for m, n in nb_docs_avec.items()}
    plancher = epsilon * (sum(idf_brute.values()) / len(idf_brute))
    idf = {m: (v if v >= 0 else plancher) for m, v in idf_brute.items()}

    def score(requete_tokens):
        total = numpy.zeros(n_docs)
        for mot in requete_tokens:                      # un mot absent du corpus a une IDF nulle : aucun effet
            f = numpy.array([freq.get(mot, 0) for freq in frequences], dtype=float)
            total += idf.get(mot, 0.0) * f * (k1 + 1) / (f + k1 * (1 - b + b * longueurs / moyenne))
        return total

    return score, idf_brute


def classement_par_scores(scores):
    """Positions triées par score décroissant ; à score égal, l'ordre de chunks.jsonl (tri stable, reproductible)."""
    return [int(i) for i in numpy.argsort(-numpy.asarray(scores, dtype=float), kind="stable")]
# --------------------------------------------------------------------------------------------
# 3. Fusion des classements : Reciprocal Rank Fusion (cours P2 p. 44 ; Cormack et al. 2009)
# --------------------------------------------------------------------------------------------


def fusion_rrf(classements, c=60):
    """Fusionne plusieurs classements d'une même question par RRF.

    score_RRF(d) = Σ_i 1 / (c + rang_i(d)), rang à partir de 1 ; un chunk absent d'une liste ne reçoit rien de
    cette liste (cas des listes tronquées à k_recherche).
    Égalité de score : le meilleur rang obtenu dans la PREMIÈRE liste (la dense) départage, puis la position.
    Retour : (classement fusionné, {position: score RRF}).
    """
    scores = {}
    for liste in classements:
        for rang, p in enumerate(liste, 1):
            scores[p] = scores.get(p, 0.0) + 1.0 / (c + rang)
    rang_dense = {p: r for r, p in enumerate(classements[0])}
    fusion = sorted(scores, key=lambda p: (-scores[p], rang_dense.get(p, len(rang_dense)), p))
    return fusion, scores
# --------------------------------------------------------------------------------------------
# 4. Reranking des premiers candidats (cours P2 p. 45–46, 48–49)
# --------------------------------------------------------------------------------------------


def reordonner_tete(classement, scores_tete, n_tete):
    """Réordonne les n_tete premiers candidats selon les scores du reranker ; la suite garde son ordre.

    Paramètres : scores_tete = scores du cross-encoder pour classement[:n_tete], dans cet ordre.
    À score égal, l'ordre initial est conservé (tri stable). Les candidats après le Top-n_tete ne sont pas relus
    par le reranker : ils restent derrière, dans l'ordre de la liste d'origine (règle fixée avant mesure).
    """
    tete = classement[:n_tete]
    ordre_tete = numpy.argsort(-numpy.asarray(scores_tete, dtype=float), kind="stable")
    return [tete[i] for i in ordre_tete] + list(classement[n_tete:])
# --------------------------------------------------------------------------------------------
# 5. Construction du contexte : Top-k, budget B, voisins (cours P3 p. 4–6)
# --------------------------------------------------------------------------------------------


def contexte_top_k(classement, k):
    """S1 : les k premiers chunks du classement."""
    return list(classement[:k])


def contexte_budget(classement, longueurs, budget):
    """S2 : chunks pris dans l'ordre du classement tant que la somme de leurs longueurs reste ≤ budget.

    Arrêt au PREMIER chunk qui dépasserait le budget (règle du préfixe, plan §8.3) : on ne saute pas vers un chunk
    plus petit placé plus bas, ce qui favoriserait les petits chunks. Aucun chunk n'est coupé.
    Retour : (positions transmises, arrêt_sur_budget) ; arrêt_sur_budget = False si la liste a été épuisée avant.
    """
    choisis, total = [], 0
    for p in classement:
        if total + longueurs[p] > budget:
            return choisis, True
        choisis.append(p)
        total += longueurs[p]
    return choisis, False


def voisins_suivants(position, w, chunks):
    """Les w chunks qui suivent `position` dans chunks.jsonl, s'ils sont du MÊME document et du MÊME chapitre.

    Frontières : on ne franchit jamais un changement de document (donc de passage DEV) ni de chapitre ; on
    s'arrête au premier voisin qui sort de ces limites. Tous les chunks de l'index sont DEV (contrôlé en 2.3).
    """
    res = []
    for p in range(position + 1, min(position + w, len(chunks) - 1) + 1):
        if (chunks[p]["document"], chunks[p]["chapitre"]) != (chunks[position]["document"], chunks[position]["chapitre"]):
            break
        res.append(p)
    return res


def contexte_voisins(classement, longueurs, budget, w, chunks):
    """S5 : budget B, en ajoutant après chaque chunk retenu ses w voisins suivants (même document et chapitre).

    Ordre d'insertion : chunk classé, puis ses voisins dans l'ordre du livre, puis le chunk classé suivant, etc.
    Déduplication : un chunk déjà présent n'est jamais ajouté deux fois (s'il est voisin puis classé, il garde
    sa première place). Arrêt au premier élément (chunk ou voisin) qui dépasserait le budget (règle du préfixe).
    Retour : (positions transmises, arrêt_sur_budget).
    """
    choisis, deja, total = [], set(), 0
    for p in classement:
        for q in [p] + voisins_suivants(p, w, chunks):
            if q in deja:
                continue
            if total + longueurs[q] > budget:
                return choisis, True
            choisis.append(q)
            deja.add(q)
            total += longueurs[q]
    return choisis, False
# --------------------------------------------------------------------------------------------
# 6. Mesures (cours P2 p. 25, 38, 47 ; définitions détaillées en NB06 section 0)
# --------------------------------------------------------------------------------------------


def rang_premier_pertinent(classement, pertinents):
    """Rang (1 = premier) du premier chunk pertinent ; None s'il n'y en a aucun dans la liste."""
    for rang, p in enumerate(classement, 1):
        if p in pertinents:
            return rang
    return None


def hit_a_k(rangs, k):
    """Hit@k : part des questions avec au moins un chunk pertinent dans les k premiers (« Recall@k » de P2 p. 25)."""
    return sum(r is not None and r <= k for r in rangs) / len(rangs)


def mrr(rangs):
    """MRR : moyenne de 1 / rang du premier chunk pertinent ; 0 pour une question sans pertinent dans la liste."""
    return sum(1 / r for r in rangs if r is not None) / len(rangs)


def precision_a_k(classement, pertinents, k):
    """Precision@k : part des k premiers chunks qui sont pertinents (P2 p. 25, 47)."""
    return sum(p in pertinents for p in classement[:k]) / k


def ndcg_a_k(classement, pertinents, k):
    """nDCG@k avec pertinence binaire (1 si pertinent, sinon 0) ; DCG idéal = pertinents placés en tête (P2 p. 25, 38)."""
    dcg = sum(1 / math.log2(r + 1) for r, p in enumerate(classement[:k], 1) if p in pertinents)
    ideal = sum(1 / math.log2(r + 1) for r in range(1, min(k, len(pertinents)) + 1))
    return dcg / ideal if ideal else 0.0


def unites_couvertes(unites, intervalles_contexte, unite_couverte):
    """Indices des unités de preuve couvertes à 100 % par l'union des chunks du contexte (définition D-08).

    Paramètres : unites = unités de la question (format de rag.evaluation) ; intervalles_contexte = intervalles des
    chunks transmis ; unite_couverte = fonction de rag.evaluation (NB04), réutilisée telle quelle.
    """
    return [i for i, u in enumerate(unites) if unite_couverte(u, intervalles_contexte)]


def caracteres_avant_pertinent(contexte, pertinents, longueurs):
    """Nombre de caractères transmis AVANT le premier chunk pertinent du contexte (plan §8.3) ; None si aucun."""
    total = 0
    for p in contexte:
        if p in pertinents:
            return total
        total += longueurs[p]
    return None
# --------------------------------------------------------------------------------------------
# 7. Fonction de l'application : une question -> chunks transmis avec leurs sources
# --------------------------------------------------------------------------------------------


def rechercher_question(question, vecteur_question, config, index, rechercher, position, chunks, bm25=None, reranker=None):
    """Pipeline complet de recherche pour UNE question, selon une configuration D-08 (fiche-réponse Q11).

    Paramètres :
        question : texte de la question (utilisé par BM25 et le reranker) ;
        vecteur_question : vecteur bge-m3 de la question (1 024 valeurs, normalisé) ;
        config : dict lu dans recherche_config.json : "classement" ("dense", "bm25" ou "hybride_rrf"), "reranker" (None ou
                 objet), "construction" ("S1", "S2" ou "S5"), "k" (S1), "budget" (S2, S5), "w" (S5), "k_recherche",
                 "rrf_c", "n_rerank" ;
        index, rechercher : index Chroma ouvert et fonction `rag.index.rechercher` ;
        position : {chunk_id: position} ; chunks : liste des chunks (ordre de chunks.jsonl) ;
        bm25 : objet rank_bm25 construit sur les chunks (si BM25 ou hybride) ; reranker : CrossEncoder (si reranking).
    Retour : liste de dicts {rang, chunk_id, document, pages, section, score_dense, texte}, dans l'ordre transmis au LLM.
    Rôle : étape 6 du CDC ; ce que l'application (NB08) appelle, et ce que NB07 place dans le prompt.
    """
    k = config["k_recherche"]
    # 1) recherche dense dans Chroma (toujours présente : exigence du CDC, étape 6)
    (dense,), (scores,) = classement_dense(rechercher, index, numpy.atleast_2d(vecteur_question), position, k)
    score_dense = dict(zip(dense, scores))
    liste = dense
    # 2) BM25 seul ou fusion RRF dense + BM25, sur les k_recherche premiers de chaque liste
    if config["classement"] in ("bm25", "hybride_rrf"):
        lexical = classement_par_scores(bm25.get_scores(tokeniser(question)))[:k]
        liste = lexical if config["classement"] == "bm25" else fusion_rrf([dense, lexical], config["rrf_c"])[0]
    # 3) reranking des n premiers candidats (les suivants gardent leur ordre)
    if reranker is not None:
        n = config["n_rerank"]
        scores_tete = reranker.predict([(question, chunks[p]["texte"]) for p in liste[:n]], show_progress_bar=False)
        liste = reordonner_tete(liste, scores_tete, n)
    # 4) construction du contexte
    longueurs = [len(c["texte"]) for c in chunks]
    if config["construction"] == "S1":
        contexte = contexte_top_k(liste, config["k"])
    elif config["construction"] == "S2":
        contexte, _ = contexte_budget(liste, longueurs, config["budget"])
    else:
        contexte, _ = contexte_voisins(liste, longueurs, config["budget"], config["w"], chunks)
    return [{"rang": r, "chunk_id": chunks[p]["chunk_id"], "document": chunks[p]["document"], "pages": chunks[p]["pages"],
             "section": chunks[p]["section"], "score_dense": score_dense.get(p), "texte": chunks[p]["texte"]}
            for r, p in enumerate(contexte, 1)]
