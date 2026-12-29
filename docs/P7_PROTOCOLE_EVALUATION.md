# P7 : protocole d'évaluation

> Les sections 1 à 9 sont celles fixées avant les mesures. Elles n'ont pas été réécrites. Ce qui s'est passé autrement est déclaré en section 10.

25 décembre 2026. Applique `docs/PROTOCOLE_EVALUATION.md` (P4, gelé) à S0, S1 et S2. En cas d'écart, P4 fait foi.

## 1. Questions par système

| Classe | TEST | S0 | S1 | S2 | Pourquoi |
|---|---:|---:|---:|---:|---|
| Documents, réponse présente | 4 | 4 | 4 | 4 | Même source pour les trois : comparaison équitable |
| Documents, réponse absente | 2 | 2 | 2 | 2 | S0 et S1 doivent s'abstenir ; S2 peut chercher sur le Web |
| SQL | 3 | 3 | — | 3 | S1 n'a pas SQL |
| Web | 2 | 2 | — | 2 | S1 n'a pas le Web |
| Deux ou trois sources | 5 | 5 | — | 5 | S1 ne peut pas y répondre entièrement |
| **Total** | **16** | **16** | **6** | **16** | 38 réponses |

S0 passe les 16 questions pour vérifier qu'il s'abstient hors du cours au lieu d'inventer. S1 ne passe pas les 10 autres : il aurait les mêmes documents que S0, pour environ trois fois plus de tokens.

| Comparaison | Questions | Interprétation permise |
|---|---:|---|
| S0 / S1 | 6 | Effet de l'agent, à sources identiques |
| S1 / S2 | 6 | Effet de l'accès à d'autres sources sur des questions documentaires |
| S0 / S2, sources ajoutées | 10 | Couverture fonctionnelle, **pas** une comparaison de qualité à moyens égaux |
| S0 / S2, ensemble | 16 | Évolution globale, toujours présentée par classe |

## 2. Conditions communes

| Paramètre | S0 | S1 | S2 |
|---|---|---|---|
| Modèle, température | Qwen 3.8 27B, 0,2 | Identique | Identique |
| Raisonnement | Désactivé | Identique | Identique |
| Plafond de sortie | 1 024 | 1 024 (Critic : 300) | 1 024 (Critic : 300) |
| Retriever, corpus, index | D-08, 91 passages, index du 19/12 | Identiques | Identiques |
| Mémoire | Aucune | Conversation neuve par question | Conversation neuve par question |
| Limites par question | Un appel, une correction de format | 8 appels LLM, 5 outils, 1 correction, 25 000 tokens | Identiques à S1 |
| Date des preuves Web | — | — | Enregistrée dans chaque preuve |
| Exécutions par question | 1 | 1 | 1 |

**Exception déclarée.** Si Groq refuse 1 024 tokens de sortie, et seulement dans ce cas, la même requête repart avec 950. Pour S0, les champs `plafond_reduit` et `plafond_sortie` l'indiquent dans chaque réponse. Pour S1 et S2, `plafond_sortie` figure dans `P7_trace.jsonl`.

## 3. Qualité, jugée à l'aveugle

| Métrique | Formule | Échelle | Effectif |
|---|---|---|---|
| Correctness (exactitude) | Moyenne des jugements | Complète ou abstention justifiée : 1 ; partielle : 0,5 ; incorrecte ou refus injustifié : 0 | Réponses annotées |
| Completeness (complétude) | Éléments obligatoires présents / attendus | 0 à 1 | Réponses avec éléments attendus |
| Faithfulness (fidélité) | Affirmations soutenues / affirmations | 0 à 1 | Réponses avec au moins une affirmation |
| Citation Support | Citations qui soutiennent leur phrase / citations | 0 à 1 | Réponses avec au moins une citation |
| Pertinence | 0 hors sujet, 1 en partie, 2 oui | 0 à 2 | Réponses annotées |
| Tâche réussie | Complète et entièrement soutenue, ou abstention justifiée | oui / non | Réponses annotées |

Volume : 6 réponses de S0, 6 de S1, 16 de S2, soit **28**, plus les réponses de S0 qui ne s'abstiendraient pas hors du cours.

## 4. Contrôles automatiques

| Métrique | Formule | Sans objet pour |
|---|---|---|
| Abstention Quality | Abstentions correctes / abstentions attendues, et refus injustifiés / questions sans abstention acceptée | — |
| Citation Validity | Identifiants cités et reçus / identifiants cités | Réponse sans citation |
| Tool Selection Accuracy | Questions dont les outils exécutés forment un ensemble accepté / questions | S0 |
| Source Coverage | Sources nécessaires citées / sources nécessaires | Abstention attendue |
| Multi-source Integration | Questions à plusieurs sources répondues avec une couverture de 1 / ces questions | S0, S1 |
| Exactitude SQL | Lignes reçues comparées aux lignes de référence, sans LLM | S0, S1 |
| Appels inutiles | Outils exécutés qui ne figurent dans aucun ensemble accepté | S0 |
| Appels redondants | Même outil, mêmes arguments | S0 |
| Corrections | Verdicts « corriger » dans la trace | S0 |
| Limites respectées | Questions sous les limites d'appels / questions | S0 |
| Erreurs | Statuts `erreur` / questions, pannes signalées à part | — |

Conformité automatique et exactitude sont deux choses différentes : une réponse conforme peut être fausse.

## 5. Coût et temps

| Mesure | Définition |
|---|---|
| Tokens d'entrée, de sortie, total | Valeurs renvoyées par Groq, Critic compris |
| Appels LLM, appels d'outils | Appels réussis ; outils refusés par un garde-fou exclus des appels inutiles |
| Latence | Temps de réponse, attentes de quota retirées |
| Attente de quota | Temps imposé par la limite par minute |
| Temps perçu | Latence + attente de quota |

## 6. Reflection

Une ligne par question vérifiée : origine du verdict (Python ou Critic), problème, action, corrections, tokens du Critic et de la correction. Amélioration, dégradation ou faux positif se jugent **à la lecture**, car la trace ne contient pas le texte refusé.

## 7. Règles

1. TEST jamais utilisé pour régler un prompt, un outil ou le Critic.
2. Configurations figées avant la première question TEST. Une autre empreinte est refusée.
3. Une panne technique est rejouée une fois, les deux essais sont conservés. Une mauvaise réponse n'est jamais rejouée.
4. Une réponse que le quota a empêché de vérifier est mise de côté dans `interrompues.jsonl`, puis refaite. Elle est la seule réponse complète d'une question à pouvoir être refaite sans panne ; son nombre est à déclarer.
5. Nombres bruts (« 5 sur 6 »), aucune conclusion à partir d'une classe à une seule question, aucun test de significativité.
6. Questions non exécutées déclarées. Aucun résultat défavorable supprimé.

## 8. Pourquoi aucun LLM juge

Vingt-huit réponses se lisent. Un juge ajouterait des appels à un quota déjà insuffisant. Qwen jugerait ses propres réponses, avec le même angle mort que le Critic. Les résultats SQL et les citations se contrôlent sans LLM.

## 9. Limites

- Une seule personne annote, et elle a conçu le système. L'aveugle est partiel : une citation [S-…] ou [W-…] révèle S2.
- Une seule réponse par question : la variabilité du LLM n'est pas mesurée.
- S2 garde toutes ses sources sur les questions documentaires.
- La relecture individuelle des 16 questions TEST n'est pas confirmée à ce jour.

## 10. Écarts et compléments, ajoutés après les mesures

26 décembre 2026. Exécution `run_20261225_144730`.

| Sujet | Prévu | Réalisé |
|---|---|---|
| Annotation (§8) | Lecture par une personne, sans LLM juge | Notes **proposées par une IA (Claude)**, relues avec une seconde lecture assistée par ChatGPT, puis validées. Cinq valeurs modifiées dans trois fiches, aucun jugement changé |
| Accord entre annotateurs | Non prévu ici | Non calculé : il n'existe aucune annotation humaine indépendante |
| Aveugle (§9) | Partiel, à cause des citations | Encore plus partiel : des indications sur les systèmes ont été visibles pendant l'annotation de onze fiches |
| Volume (§3) | 28 réponses, plus celles de S0 hors du cours | 29 fiches : TEST-13 de S0 s'ajoute |
| Relecture des 16 questions (§9) | Non confirmée | Faite avant la mesure, question par question, avec l'assistance de ChatGPT. Aucun problème bloquant, quatre nuances notées |
| Envoi de secours à 950 tokens (§2) | Seulement après un refus | Jamais utilisé |
| Pannes et réponses interrompues (§7) | À rejouer ou à déclarer | Aucune : une réponse par question, 38 sur 38 |

**Limite trouvée dans le script gelé.** Il ne reconnaît pas les citations groupées, comme [D74, D87] : sept identifiants sont ignorés, dans trois réponses. Le script n'a pas été modifié.

Les métriques, les échelles, les questions et les configurations n'ont pas changé. Détail de l'annotation : `annotation_p7/`.
