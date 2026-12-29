# P7 : résultats validés

Exécution `run_20261225_144730`, validée le 2026-12-26.

Réponses obtenues : S0 16/16, S1 6/6, S2 16/16. Réponses annotées : 28/28. Empreintes : S0 `377992a2ff8f`, S1 `af560f06e2b2`, S2 `983d826feba7`.

Les notes ont été proposées par une IA, puis relues et validées. Ce n'est pas une annotation humaine indépendante. Une « hallucination » est ici une affirmation non soutenue par les preuves citées.

## Questions documentaires communes

| Mesure | S0 | S1 | S2 |
|---|---:|---:|---:|
| questions | 6 | 6 | 6 |
| réponses annotées | 6 | 6 | 6 |
| exactitude | 1 | 1 | 0,92 |
| complétude | 0,83 | 0,83 | 0,83 |
| pertinence (0 à 2) | 2 | 2 | 2 |
| fidélité | 1 | 0,89 | 0,89 |
| citations correctes | 1 | 0,90 | 0,92 |
| réponses avec hallucination | 0/6 | 3/6 | 3/6 |
| tâches réussies | 6/6 | 3/6 | 3/6 |
| statut conforme | 6/6 | 6/6 | 6/6 |
| sélection exacte des outils | — | 6/6 | 6/6 |
| réussite multi-sources | — | — | — |
| résultat SQL identique | — | — | — |
| reformulations réussies | — | — | — |
| réponses corrigées | — | 1/6 | 1/6 |
| limites respectées | — | 6/6 | 6/6 |
| appels LLM par question | 1 | 3,50 | 3,50 |
| tokens par question | 2 758 | 7 030 | 7 803 |
| tokens d'entrée par question | 2 676 | 6 778 | 7 564 |
| tokens de sortie par question | 81,83 | 252 | 239 |
| tokens au total | 16 547 | 42 181 | 46 819 |
| latence moyenne (s) | 1,16 | 2,62 | 2,83 |
| attente de quota moyenne (s) | 19,60 | 69,12 | 79,40 |
| crédits Tavily | 0 | 0 | 1 |

## Toutes les questions communes à S0 et S2

| Mesure | S0 | S2 |
|---|---:|---:|
| questions | 16 | 16 |
| réponses annotées | 7 | 16 |
| exactitude | 0,93 | 0,88 |
| complétude | 0,79 | 0,85 |
| pertinence (0 à 2) | 1,86 | 1,81 |
| fidélité | 1 | 0,94 |
| citations correctes | 0,95 | 0,97 |
| réponses avec hallucination | 0/7 | 4/16 |
| tâches réussies | 6/7 | 10/16 |
| statut conforme | 15/16 | 14/16 |
| sélection exacte des outils | — | 16/16 |
| réussite multi-sources | — | 4/5 |
| résultat SQL identique | — | 5/7 |
| reformulations réussies | — | — |
| réponses corrigées | — | 3/16 |
| limites respectées | — | 16/16 |
| appels LLM par question | 1 | 3,62 |
| tokens par question | 2 694 | 7 498 |
| tokens d'entrée par question | 2 645 | 7 239 |
| tokens de sortie par question | 49,31 | 259 |
| tokens au total | 43 103 | 119 974 |
| latence moyenne (s) | 1,17 | 2,70 |
| attente de quota moyenne (s) | 25,69 | 74,44 |
| crédits Tavily | 0 | 6 |

## Questions qui demandent SQL ou le Web

| Mesure | S0 | S2 |
|---|---:|---:|
| questions | 10 | 10 |
| réponses annotées | 1 | 10 |
| exactitude | 0,50 | 0,85 |
| complétude | 0,50 | 0,87 |
| pertinence (0 à 2) | 1 | 1,70 |
| fidélité | 1 | 0,98 |
| citations correctes | 0,75 | 1 |
| réponses avec hallucination | 0/1 | 1/10 |
| tâches réussies | 0/1 | 7/10 |
| statut conforme | 9/10 | 8/10 |
| sélection exacte des outils | — | 10/10 |
| réussite multi-sources | — | 4/5 |
| résultat SQL identique | — | 5/7 |
| reformulations réussies | — | — |
| réponses corrigées | — | 2/10 |
| limites respectées | — | 10/10 |
| appels LLM par question | 1 | 3,70 |
| tokens par question | 2 656 | 7 316 |
| tokens d'entrée par question | 2 626 | 7 045 |
| tokens de sortie par question | 29,80 | 271 |
| tokens au total | 26 556 | 73 155 |
| latence moyenne (s) | 1,18 | 2,62 |
| attente de quota moyenne (s) | 29,35 | 71,47 |
| crédits Tavily | 0 | 5 |

## Reflection

| Mesure | Valeur |
|---|---:|
| Questions vérifiées | 22 |
| Réponses corrigées | 4 |
| Corrections demandées par Python | 4 |
| Corrections demandées par le Critic | 0 |
| Part du Critic dans les tokens | 12,10 % |
| Part des corrections dans les tokens | 9,30 % |

![P7_couverture_s2](../figures_p7/P7_couverture_s2.png)

![P7_qualite_documentaire](../figures_p7/P7_qualite_documentaire.png)

![P7_reponses_par_classe](../figures_p7/P7_reponses_par_classe.png)

![P7_temps_documentaire](../figures_p7/P7_temps_documentaire.png)

![P7_tokens_documentaire](../figures_p7/P7_tokens_documentaire.png)
