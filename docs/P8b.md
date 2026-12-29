# P8b — Architecture Multi-Agent (S4)

Synthèse technique. Détail pédagogique : `notebooks/P8b_colab.ipynb`.

## 1. État au 28/12/2026

| Élément | État |
|---|---|
| Superviseur, trois agents spécialisés, budgets, trace | Implémentés |
| Tests avec un LLM simulé | Exécutés : 35 sur 35, en local et dans Google Colab |
| Intégration : vrais Document Tool et SQL, LLM et serveur Tavily simulés | Exécutée : 7 contrôles sur 7, en local et dans Google Colab |
| Tests de P1 à P6 et organisation, avec P8b installée | Réussis (2 tests ignorés dans P4, 1 dans P6) |
| Notebook | TP guidé : une explication avant chaque cellule de code. Sorties affichées : Google Colab, exécution `run_20261226_013751`, avec les essais réels, le bilan et la validation du 28/12/2026. Les contrôles gratuits ont donné les mêmes résultats en local |
| Essais, reprise après coupure, comparaison S2 / S4 | Circuit vérifié avec un faux serveur Groq local ; ses réponses ne sont pas des résultats |
| Essais réels avec Qwen | **Exécutés le 28/12/2026** : DEV-01, DEV-03, DEV-05 et DEV-08, 4 conformes sur 4 |
| Validation | **P8b validée le 28/12/2026** par koukou, après lecture des réponses : exécution `run_20261226_013751`, 35/35, 53 778 tokens, aucun fichier manquant |
| TEST avec S4 | **Non exécuté**, par décision du 28/12/2026. Le benchmark TEST de P7 est conservé ; il concerne S0, S1 et S2 |

Aucun fichier de P1 à P6 n'est modifié. Les réglages de S2 gardent l'empreinte `bb55612b6578`. Réglages de S4 : `e8b33b5110c3`.

## 2. Architecture

Schéma global : `docs/graphe_p8b.svg`. Schémas détaillés : `docs/schemas_p8b/` (S2, S3 et S4 ; superviseur ; spécialiste ; flux d'information ; DEV-05 ; budgets).

| Agent | Responsabilité décisionnelle | Outil | Réutilisé de |
|---|---|---|---|
| Superviseur | Choisir l'agent, écrire la mission, ordonner, répondre | Les trois agents | Graphe de P5 : State, mémoire, Reflection, garde-fous |
| Documents | Chercher, reformuler, garder les passages utiles | `search_documents` | P1, P5 |
| SQL | Écrire la requête, la corriger, contrôler le résultat | `query_sql` | P2 |
| Web | Chercher, juger la version, garder les pages utiles | `search_web` | P3 |

**Nombre d'agents.** Le cahier des charges définit l'architecture 2 par « un orchestrateur et trois agents spécialisés (Documents, SQL et Web) ». Une version à deux agents coûterait moins, mais n'y répondrait pas. Un agent de synthèse ou de vérification séparé n'est pas ajouté : le superviseur rédige et la Reflection de P5 vérifie.

**Fonctionnement**

1. Le superviseur confie une mission autonome à un agent, une à la fois. Une mission peut dépendre du résultat précédent.
2. Le spécialiste cherche, juge le résultat et reformule une fois au besoin.
3. Il termine par `rendre_compte` : identifiants des preuves utiles et note sur ce qui manque.
4. Python transmet les **preuves brutes** choisies au superviseur. Les citations `[D…]`, `[S-…]`, `[W-…]` restent vérifiables par le Critic.
5. Le superviseur délègue encore, ou rédige. La réponse suit la même Reflection que S2.

Le spécialiste ne voit ni la question d'origine, ni la conversation. Le superviseur ne voit ni le schéma SQL, ni les preuves écartées.

## 3. Budgets et garde-fous

| Niveau | Appels LLM | Tokens | Autres limites |
|---|---:|---:|---|
| Superviseur | 8 | 25 000 | 4 délégations, 1 correction |
| Une mission | 3 | 9 000 | 2 recherches, sortie de 400 tokens |
| Réserve commune aux trois spécialistes | 8 | 15 000 | |
| **Global, par question** | **16** | **40 000** | |

- Chaque appel est contrôlé avant, avec son coût maximal estimé, puis compté après.
- Le superviseur garde son enveloppe : il peut toujours rédiger et vérifier.
- Une recherche identique est refusée. Deux recherches sans preuve terminent la mission sans troisième appel.
- Un agent en panne rend une erreur : la réponse signale la source indisponible.
- La lecture seule SQL et les domaines Web autorisés restent contrôlés par les outils eux-mêmes.
- Si le quota Groq s'arrête pendant une mission, la question n'est pas comptée comme une mesure.

## 4. Coût attendu avant les essais

**Simulation, pas une mesure.** Même parcours pour S2 et S4, une recherche par source, aucune correction, pages Web fictives. Tokens estimés à 3,4 caractères par token, valeur relevée sur sept appels réels de P6.

| Question | Sources | S2 mesuré (P5) | S2 simulé | S4 simulé | Appels S2 simulés | Appels S4 simulés |
|---|---|---:|---:|---:|---:|---:|
| DEV-01 | Documents | 5 776 | 5 947 | 6 893 | 3 | 5 |
| DEV-02 | Documents, Web | 10 378 | 10 097 | 10 993 | 4 | 8 |
| DEV-03 | SQL | 3 817 | 3 646 | 4 935 | 3 | 5 |
| DEV-04 | Web | 5 610 | 4 885 | 5 833 | 3 | 5 |
| DEV-05 | SQL, Documents | 8 913 | 7 986 | 10 497 | 4 | 8 |
| DEV-06 | Documents, Web | 13 913 | 9 843 | 12 350 | 4 | 8 |
| DEV-07 | SQL, Web | 6 548 | 6 724 | 9 051 | 4 | 8 |
| DEV-08 | Les trois | 13 757 | 12 153 | 15 699 | 5 | 11 |
| **Total** | | **68 712** | **61 281** | **76 251** | **30** | **58** |

À parcours égal, S4 demande environ 25 % de tokens en plus et 1,9 fois plus d'appels. Avec 100 requêtes par jour, les **appels** comptent autant que les tokens.

## 5. Résultats réels

Quatre questions DEV, un essai par question, réglages S4 `e8b33b5110c3` et S2 `bb55612b6578`, compteur prudent.

| Question | Sources | S2 : appels | S4 : appels | S2 : tokens | S4 : tokens | Tokens S4 / S2 | Corrections S4 |
|---|---|---:|---:|---:|---:|---:|---:|
| DEV-01 | Documents | 3 | 5 | 5 776 | 7 117 | 1,23 | 0 |
| DEV-03 | SQL | 3 | 6 | 3 817 | 7 063 | 1,85 | 1 |
| DEV-05 | SQL, Documents | 4 | 10 | 8 913 | 16 472 | 1,85 | 1 |
| DEV-08 | SQL, Documents, Web | 5 | 12 | 13 757 | 23 126 | 1,68 | 0 |
| **Total** | | **15** | **33** | **32 263** | **53 778** | **1,67** | **2** |

S4 demande 2,2 fois plus d'appels et 1,67 fois plus de tokens que S2. La simulation prévoyait 29 appels et 38 024 tokens pour ces quatre questions.

| Question | Contrôle automatique, S2 et S4 | Éléments obligatoires, S2 | Éléments obligatoires, S4 | Défaut relevé dans S4 |
|---|---|---|---|---|
| DEV-01 | conforme, conforme | 2 sur 2 | 2 sur 2 | Réponse affichée deux fois, avec `</think>` et `STATUT` |
| DEV-03 | conforme, conforme | 3 sur 3 | 3 sur 3 | Une correction pour une question simple |
| DEV-05 | conforme, conforme | 3 sur 3 | 3 sur 3 | Minimum utilisé à la place de la moyenne |
| DEV-08 | conforme, conforme | 3 sur 3 | 3 sur 3 | `**` orphelin ; une page de wiki de 2012 présentée comme la documentation v17 |

**Causes des défauts**

| Défaut | Cause | Certitude | Lié au Multi-Agent ? |
|---|---|---|---|
| DEV-05 : `MIN` au lieu de `AVG` | Le superviseur a demandé « le score le plus faible » | Lue dans la mission et la requête | Oui : la mission a déformé la question |
| DEV-08 : PostgreSQL 17 au lieu de 19 | L'agent Web a ajouté « 17 » dans sa seconde requête. La mission ne donnait aucune version | Lue dans la mission et la requête | Lu dans le choix du spécialiste ; un seul essai ne prouve pas un effet de l'architecture. S2 a cité la version 19 |
| DEV-08 : source mal présentée | `W-57741d56` est une page en chinois du wiki PostgreSQL, version 9.1, datée de 2012. La réponse l'annonce sous « documentation officielle de PostgreSQL (v17) » | Lue dans les preuves | Non démontré |
| DEV-08 : passage utile écarté | L'agent Web a écarté `W-805b5718`, la page 8.2 citée par S2, qui traite directement de `expression = NULL`. Sa note dit pourtant que la documentation ne le formule pas explicitement | Lue dans le compte rendu et dans les preuves de S2 | Oui : le tri par un spécialiste n'existe pas dans S2 |
| DEV-01 : texte en double, `</think>` | Qwen a répété sa réponse après une balise de raisonnement. `lire_reponse` ne retire que la première ligne `STATUT` | Affichage reproduit sans LLM ; l'origine de la répétition reste une hypothèse | Non démontré : même modèle et même lecture dans S2 |
| DEV-08 : `**` orphelin | `lire_reponse` retire les astérisques qui suivent la ligne `STATUT`, donc aussi l'ouverture d'un titre en gras | Reproduit sans LLM | Non : fonction de P5, commune à S2 |
| DEV-03 : une correction | Contrôle Python : « nombres absents du résultat SQL cité : 30, 30 ». Le total 30 est juste (12 + 11 + 7), mais il n'est pas écrit dans le résultat SQL | Lue dans la trace | Non : contrôle de P5, commun à S2 |
| DEV-05 : une correction | Refus du Critic, `non_soutenu` : la première réponse reliait D77, qui décrit la force des relations, à l'entité faible | Lue dans la trace | Non démontré : le Critic est celui de P5 |
| DEV-05 et DEV-01 : durée | `search_documents` prend 60,5 s sur 67,8 s en DEV-05, et 10,6 s sur 14,1 s en DEV-01. C'est à chaque fois la première recherche documentaire du lancement | Étape lue dans la trace ; démarrage à froid du modèle d'embeddings : explication probable | Non : S2 utilise le même outil |

Les défauts sont conservés, sans correction ni nouvel essai. Les étapes facultatives (DEV-02, 04, 06, 07 et TEST) ne sont pas exécutées.

**Portée de la comparaison.** La comparaison S2 / S4 repose uniquement sur quatre questions DEV, avec un seul essai par question. Ses conclusions ne sont pas généralisables. Elles ne se mélangent pas avec les résultats TEST de P7.

## 6. Critères, fixés avant les mesures

| Critère | Condition | Résultat |
|---|---|---|
| C1 | Tests simulés réussis | 35/35, en local et dans Colab |
| C2 | Intégration réussie | 7/7, en local et dans Colab |
| C3 | DEV-05 : SQL et Documents délégués et cités | Atteint |
| C4 | Étapes 1 et 2 : au moins 3 questions conformes sur 4 | Atteint : 4 sur 4 |
| C5 | Budgets jamais dépassés | Atteint sur les quatre questions |
| C6 | S2 et S4 comparés sur les quatre mêmes questions | Validé par le bilan 8.1 du 28/12/2026 |

Correctness, Completeness, Faithfulness et qualité de la synthèse se jugent à la lecture, avec la grille de P4.

## 7. Exécution dans Google Colab

1. Déposer `DB-Learning-Agentic-RAG_P8b.zip` dans `archives/` et `P8b_colab.ipynb` dans `notebooks/`.
2. L'exécution est validée : le notebook relancé s'arrête à l'ouverture de l'exécution avec « P8b est déjà validée ». Les résultats enregistrés ne peuvent pas être modifiés.
3. Les essais réels ont utilisé les cellules du lanceur commun de quota (`docs/QUOTA_GROQ.md`), avec le compteur prudent.
4. Les cellules 7.2.3 et 7.3.2 sont à `False` ; leurs sorties affichées sont celles des essais du 28/12/2026. La cellule 9.2 garde `True`, avec la sortie de la validation.

Fonctionnement pendant les essais :

Une relance saute les questions déjà jugées. Une question peut attendre une à trois minutes sans affichage, à cause des limites par minute. Avant chaque question, le script demande une marge de deux fois son coût estimé et de 16 requêtes ; sinon il s'arrête sans rien dépenser.

Le script `scripts/executer_s4.py` peut mesurer S4 sur le TEST avec les contrôles de P4. Cette mesure n'a pas été lancée.

## 8. Fichiers ajoutés

| Fichier | Rôle |
|---|---|
| `src/agentic/multi_agent.py` | Spécialistes, délégation, budgets, `MultiAgentDBLearning.repondre()`, adaptateur S4 |
| `src/agentic/prompts_multi.py` | Consignes du superviseur et des spécialistes |
| `scripts/essais_p8b.py` | Intégration, coût simulé, essais DEV, bilan et comparaison |
| `scripts/executer_s4.py` | S4 dans le script de mesure commun |
| `tests/test_p8b.py` | 35 tests sans quota |
| `docs/graphe_p8b.svg`, `docs/schemas_p8b/` | Schéma global et six schémas détaillés |
| `docs/P8b.md`, `notebooks/P8b_colab.ipynb` | Synthèse, notebook |

Aucune dépendance ajoutée.

## 9. Risques et secours

| Risque | Secours |
|---|---|
| P7 utilise tout le quota | Le quota a suffi : les quatre essais prévus sont faits |
| Qwen rédige une mission incomplète | Étape 1 seule d'abord ; la trace montre chaque mission |
| Un spécialiste écarte une preuve utile | Nouvelle délégation possible ; preuves écartées enregistrées |
| S4 moins bon ou plus coûteux | Résultat conservé et expliqué |
| Moteur P5 modifié | Nouvelle empreinte S4 ; tests gratuits à relancer |

## 10. Écarts avec la stratégie V2 et limites

- V2 prévoyait `create_agent` pour les spécialistes. Un petit `StateGraph` le remplace : budget contrôlé avant chaque appel, et graphe présentable.
- V2 laissait les spécialistes puiser dans le reste global. Ici, l'enveloppe du superviseur leur est interdite. Les totaux, 16 appels et 40 000 tokens, sont conservés.
- `multi_agent.py` ajoute trois noms d'agents au dictionnaire `SOURCE_DE` en mémoire. Le fichier `config.py` ne change pas, et un test contrôle que les réglages de S2 restent identiques.
- L'interface de P6 ne propose pas S4. Il a été ajouté ensuite dans l'interface unique, sans changer le moteur : voir `INTERFACE_ARCHITECTURES.md`.
- Les missions sont exécutées l'une après l'autre : aucun gain de temps par parallélisme.
- Tous les agents utilisent le même modèle : ils peuvent partager ses erreurs.
- Une mission peut déformer la question : en DEV-05, « maîtrise le moins » est devenu « score le plus faible », donc un minimum au lieu d'une moyenne. Le résultat est juste pour E08, il ne le serait pas pour E02.
- Le contrôle automatique et le Critic n'ont signalé ni ce glissement, ni la réponse affichée deux fois en DEV-01.
- En DEV-08, une page de wiki de 2012 (version 9.1) est présentée comme la documentation v17, et une page plus directe a été écartée. Le Critic ne l'a pas signalé.
- Les durées de DEV-05 et DEV-01 contiennent la première recherche documentaire du lancement (60,5 s et 10,6 s), sans doute un démarrage à froid. Elles ne mesurent pas l'architecture.
- Quatre questions et un seul essai montrent un fonctionnement, pas une supériorité ni une stabilité.

## À retenir

S4 change une seule chose par rapport à S2 : la délégation. Sur quatre questions réelles, elle fonctionne et donne les mêmes résultats au contrôle automatique, pour 2,2 fois plus d'appels et 1,67 fois plus de tokens. Avec trois outils bien distincts, S2 suffit pour ces questions.
