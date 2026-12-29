# Matrice de conformité au cahier des charges

Référence : *Cahier des charges Mini-projet Agentic IA*, Dr Ing. Rihab Laajili, AU 2026/2027. État au 28 décembre 2026.

**Règle :** une exigence n'est « satisfaite » que si une preuve existe déjà. Un composant prévu reste « en attente ».

| État | Signification |
|---|---|
| Satisfaite | Composant réalisé, testé et essayé en réel, phase validée |
| Partielle | Réalisé, mais il manque une preuve ou une partie |
| En attente | Pas encore mesuré, exécuté ou publié |

## 1. Bilan

| | Satisfaites | Partielles | En attente |
|---|---:|---:|---:|
| Exigences obligatoires (27) | 24 | 3 | 0 |
| Bonus (3) | 2 | 0 | 1 non prévu |

L'agent, les trois outils et leurs garde-fous sont faits. La comparaison mesurée avec le RAG classique (P7) est validée. Le dépôt est public depuis le 29 décembre 2026. **Il reste la relecture finale du rapport.**

## 2. Exigences obligatoires

### Sources (§2 du cahier des charges)

| N° | Exigence | Phase | Réalisation | Preuve | Test | État | Limite |
|---|---|---|---|---|---|---|---|
| O1 | Réutiliser la base documentaire et le retriever, les intégrer à l'agent | P1, P5 | `src/rag/` inchangé, outil `search_documents` | Parité T1 à T5 : 5 sur 5 | `test_p1.py`, `test_p5.py`, `rag_existant.py parite` | Satisfaite | Corpus de 38 pages |
| O2 | Deux à trois tables avec clés étrangères, données cohérentes avec le thème | P2 | `notions`, `exercices`, `tentatives` | `sql/schema.sql`, bilan P2 | C1 : 16 sur 16 | Satisfaite | Données fictives |
| O3 | SQL généré depuis le langage naturel : jointures, filtres, agrégations | P2, P5 | Le LLM écrit la requête, `query_sql` l'exécute | R1, DEV-03, DEV-05, DEV-07, DEV-08 | C3 : 18 sur 18 | Satisfaite | Requêtes récursives refusées |
| O4 | Accès SQL en lecture seule | P2 | `execute_sql_readonly()`, sept niveaux de protection | 27 attaques refusées | C4 : 60 sur 60 | Satisfaite | — |
| O5 | Recherche Web externe et actualisée, sources identifiées | P3 | `search_web`, Tavily, 8 domaines officiels | 4 recherches réelles sur 4 | `test_p3.py` : 108 sur 108 | Satisfaite | Une page ancienne peut être renvoyée |

### Architecture et exigences techniques (§3 et §4)

| N° | Exigence | Phase | Réalisation | Preuve | Test | État | Limite |
|---|---|---|---|---|---|---|---|
| O6 | Une architecture au choix : Single Agent avec trois outils | P5 | `src/agentic/graphe.py` | 16 essais réels conformes | `test_p5.py` : 57 sur 57 | Satisfaite | — |
| O7 | LangChain et LangGraph | P5 | `@tool`, `ChatGroq`, `StateGraph`, `ToolNode`, `InMemorySaver` | `docs/graphe_p5.svg` | `test_p5.py` | Satisfaite | — |
| O8 | Sélection dynamique, enchaînement et combinaison par le LLM | P5 | Boucle `agent` et `outils` | DEV-01 à DEV-08 | `test_documents_et_sql` | Satisfaite | — |
| O9 | Reformulation si résultats insuffisants | P5 | Nouvelle requête après une observation | DEV-06 : deux recherches dans le cours ; S5 : nouvelle requête après une erreur ; TEST-02 en S1 : la reformulation trouve le bon passage | `test_erreur_sql_corrigee` | **Partielle** | Aucun essai réel avec un résultat **vide**. Sur TEST-02, S0 trouvait le passage du premier coup |
| O10 | Vérifier et corriger les réponses (Reflection) | P5, P7 | Contrôles Python, puis Critic, une correction au plus | Avant le test, deux corrections réelles, **aucune utile** : R1 (nombre refusé à tort) et PostgreSQL (réponse juste refusée). Pendant le test, quatre corrections : **une utile** (TEST-06 en S1, réponse sans citation non publiée), **une nuisible** (TEST-08 en S2), deux indéterminées | `test_critic_demande_la_source_manquante`, `test_citation_inventee_corrigee_sans_critic` | Satisfaite | La correction utile vient d'un contrôle Python : le Critic n'a demandé aucune correction pendant le test. **Le bénéfice moyen n'est pas démontré.** Règle sur les dates essayée sur 5 cas : 5 sur 5 avec et sans elle, non adoptée. Coût pendant le test : Critic 12,1 % des tokens des agents, corrections 9,3 % |
| O11 | État, mémoire, erreurs, limites d'itération | P5, P6 | `EtatAgent`, mémoire de trois échanges, budgets | S3, S4, S5, S7 | `test_suivi_et_isolation`, `test_modele_obstine_s_arrete` | Satisfaite | Mémoire perdue à la fermeture |
| O12 | Garde-fous | P2, P3, P5 | Entrée, action et sortie | S2, S6, attaques SQL | `test_injection_indirecte`, C4 | Satisfaite | Détection d'injection partielle |
| O13 | Traçabilité des actions, observations et sources | P5, P6 | Trace JSONL, panneau « Déroulement » | Trace de 65 appels au modèle | `test_trace` | Satisfaite | — |
| O14 | Interface fonctionnelle | P6 | `src/app/app_agentic.py` | Windows et deux questions réelles ; Colab `run_20261225_025940` | `test_p6.py` : 29 sur 29 | Satisfaite | Phase validée le 25/12. Choix de l'architecture S0 à S4 ajouté le 28/12, testé en simulation seulement (S3 et S4 aussi sous Windows, une question chacune) ; la page de P6 reste disponible avec `--p6`. Conversations perdues à la fermeture |

### Tests fonctionnels (§5)

| N° | Exigence | Preuve réelle | Preuve simulée | État | Limite |
|---|---|---|---|---|---|
| O15 | Chaque source seule | Documents DEV-01, SQL DEV-03, Web DEV-04 | `test_une_source` | Satisfaite | — |
| O16 | Deux, puis trois sources | DEV-02, 05, 06, 07, puis DEV-08 | `test_documents_et_sql` | Satisfaite | Une seule question réelle à trois sources |
| O17 | Recherches infructueuses, erreurs, hors périmètre | Hors périmètre S2 ; panne Web simulée avec le vrai modèle S5 | `test_panne_web_donne_une_reponse_partielle` | **Partielle** | Information absente du cours : trois systèmes au comportement attendu (TEST-05, TEST-06). Pas de résultat vide avec le vrai modèle |
| O18 | Mémoire conversationnelle | S3 (suivi), S4 et S7 (isolation) | `test_suivi_et_isolation` | Satisfaite | — |

### Analyse comparative (§6)

| N° | Exigence | Phase | Prévu | État |
|---|---|---|---|---|
| O19 | RAG classique et Agentic RAG sur un ensemble commun, conditions comparables | P7 | Jeu TEST gelé de 16 questions, S0, S1, S2. Questions relues une par une avec l'assistance d'une IA le 25/12, avant la mesure : aucun problème bloquant, quatre nuances. Exécution `run_20261225_144730`, 38 réponses sur 38, réglages gelés | Satisfaite |
| O20 | Comparaison à sources identiques (documents seuls) | P7 | S0 et S1, 6 questions : tâches réussies 6 sur 6 et 3 sur 6, 2 758 et 7 030 tokens par question. Aucun gain mesuré pour l'agent | Satisfaite |
| O21 | Valeur ajoutée de SQL et du Web | P7 | S0 et S2 par catégorie. Apport déduit : S1 n'est mesuré que sur les 6 questions documentaires. Sur 10 questions SQL, Web ou mixtes, réponses complètes : 0 pour S0, 8 pour S2 | Satisfaite |
| O22 | Exactitude, pertinence, fiabilité, questions complexes | P7 | 29 réponses annotées avec l'assistance d'une IA, relues et validées le 26/12. Aveugle partiel, pas d'annotation humaine indépendante. Notes par système calculées | Satisfaite, avec ces limites |
| O23 | Temps moyen, tokens d'entrée et de sortie, nombre d'appels au LLM | P7 | Mesures automatiques pour les 38 réponses, attente de quota comptée à part | Satisfaite |
| O24 | Tableaux, graphiques et analyse critique | P7, P9 | Rapport : comparaison en section 6 (tableaux 10 à 12, figures 17 à 19), S2 et S4 en section 7.2 (tableau 14, figure 26), analyse critique en section 8, limites en section 9 | Satisfaite |

### Livrables (§8)

| N° | Exigence | Phase | Réalisation | État | Ce qui manque |
|---|---|---|---|---|---|
| O25 | Dépôt GitHub public : code, installation, exécution, dépendances | P9 | [Dépôt public](https://github.com/khouloudlassoued-sys/DB-Learning-Agentic-RAG), licence MIT. Premier commit `5c449c9`, relu depuis un clone neuf : 173 fichiers, aucun secret trouvé | Satisfaite | |
| O26 | Base SQL, scripts de création et d'alimentation | P2 | `sql/` : `schema.sql`, `creer_base.py`, `suivi_apprentissage.sqlite`, publiés | Satisfaite | |
| O27 | Rapport : problématique, schéma et justification, agents et outils, tests fonctionnels, comparaison, bonus, conclusion | P9 | Word et PDF prêts, 25 pages de contenu ; la section 1.3 relie chaque exigence à sa réponse | **Partielle** | Relecture finale, format à confirmer |

Le cahier des charges ne mentionne ni soutenance, ni format ou longueur du rapport, ni date limite : ces points sont à demander à l'enseignante.

## 3. Bonus (§7)

| N° | Bonus | Points | Phase | Condition pour le déclarer | État |
|---|---|---:|---|---|---|
| B1 | MCP : exposer au moins un outil | +1 | P8a | L'agent appelle `query_sql` par le serveur MCP dans un essai réel | **Satisfaite**, validée le 28/12, exécution `run_20261225_231426`. 71 tests sur 71, 31 requêtes sur 31 identiques. DEV-03 en S3 : conforme, preuve reçue par MCP citée, 3 appels et 3 817 tokens comme en S2. Limites : une seule question réelle, aucune question TEST ; sous Windows, un essai en simulation, une question, serveur MCP et base SQL réels, LLM simulé |
| B2 | Architecture alternative, implémentée **et comparée** | +2 | P8b | S4 fonctionne et est comparé à S2 sur des questions communes | **Satisfaite**, exécution `run_20261226_013751`. 35 tests simulés réussis ; quatre questions communes conformes, 11 éléments attendus sur 11 pour S2 et S4. S2 et S4 : 15 et 33 appels, 32 263 et 53 778 tokens. Aucun gain de qualité démontré. Limites : quatre questions de développement, aucune question TEST |
| B3 | Agent supplémentaire, justifié | +2 | — | Non planifié, faute de temps | Non prévu |

Le superviseur et ses trois agents spécialisés correspondent à B2. **Ils ne donnent pas droit à B3**, qui demande un agent de plus.

## 4. Fonctionnalités supplémentaires

Elles ne sont pas demandées et ne compensent aucune exigence manquante : mode simulation sans clé, interface en français et en anglais, compte à rebours de quota, signalement d'un écart entre la version d'une page et son adresse, sauvegarde et reprise des exécutions.

## 5. À faire pour compléter les exigences partielles

| Exigence | Action | Coût |
|---|---|---|
| O9, O17 | Un essai ciblé sur une notion absente de la base SQL. Il est facultatif | Environ 5 000 tokens, avec accord |
| O27 | Relire le rapport et confirmer le format demandé | 0 |

> **À retenir** — Le dépôt est publié. Il reste la relecture du rapport ; O9 et O17 gardent une limite connue : aucun essai réel avec un résultat vide.
