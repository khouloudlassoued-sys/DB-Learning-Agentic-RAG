# P7 : analyse finale du benchmark TEST

26 décembre 2026. Exécution `run_20261225_144730`. 38 réponses sur 38, 29 notes validées, configurations figées. Aucun appel à Groq ni à Tavily pour cette analyse.

**Sources :** tableaux 8.1, annotations finales, fiches anonymes, réponses de S0 et de S1, toutes les réponses et toutes les traces, bilan et graphiques du Drive. Les notes ont été reliées aux systèmes et les moyennes recalculées : elles correspondent à 8.1. **Version 2 :** la trace complète a été lue, la cause de TEST-08 est confirmée.

## 1. Verdict

1. **Sur le cours seul, S0 suffit.** Les trois systèmes donnent le contenu attendu sur les quatre questions simples. S0 coûte 2,5 à 2,8 fois moins et n'ajoute rien sans preuve.
2. **S2 apporte une couverture nouvelle.** Sur les dix questions SQL, Web ou mixtes, il donne 8 réponses complètes et 1 partielle. S0 n'en donne aucune complète.
3. **S1 ne justifie pas son coût ici.** Un agent qui n'a que les documents de S0 consomme plus, sans gain mesuré.
4. **S2 a un vrai échec, TEST-08.** Il a reçu le bon résultat SQL, puis n'a pas donné la réponse. Cause confirmée par la trace : le contrôle de langue a refusé la réponse deux fois.

> **Conclusion :** l'intérêt de l'agent vient de l'accès à plusieurs sources et de leur choix, pas du raisonnement ajouté à une recherche documentaire. Ce résultat porte sur 16 questions, avec une seule réponse par question.

## 2. À questions égales : six questions documentaires

| Mesure | S0 | S1 | S2 |
|---|---:|---:|---:|
| Statuts conformes | 6/6 | 6/6 | 6/6 |
| Réponses complètes, TEST-01 à 04 | 4/4 | 4/4 | 4/4 |
| Exactitude | 1,00 | 1,00 | 0,917 |
| Fidélité | 1,00 | 0,885 | 0,887 |
| Citations correctes | 1,00 | 0,90 | 0,917 |
| Réponses avec un ajout sans preuve | 0/6 | 3/6 | 3/6 |
| Tâches réussies | 6/6 | 3/6 | 3/6 |
| Tokens par question | 2 758 | 7 030 | 7 803 |
| Appels LLM par question | 1 | 3,5 | 3,5 |
| Latence moyenne, sans attente | 1,16 s | 2,62 s | 2,83 s |

**Pourquoi 3/6 pour S1 et S2 ?** Une tâche est réussie si la réponse est complète **et** si chaque affirmation est prouvée. Les réponses des agents sont plus longues. Elles contiennent parfois un détail en plus, souvent vrai, mais absent des passages cités.

| Question | S1 | S2 | Raison |
|---|---|---|---|
| TEST-01 | Non réussie | Réussie | « Nom temporaire » vrai, mais passage non cité |
| TEST-02 | Non réussie | Non réussie | L'entité liée est dite forte et indépendante : trop général |
| TEST-03 | Non réussie | Non réussie | « Y compris la chaîne vide » : vrai, sans preuve |
| TEST-04 | Réussie | Réussie | |
| TEST-05 | Réussie | Réussie, avec un ajout de mémoire | 2FN et 3FN définies entre parenthèses |
| TEST-06 | Réussie, abstention | Non réussie | Réponse partielle |

**À ne pas mal lire :**

- « Hallucination » veut dire ici « sans preuve citée ». Ce n'est pas toujours une erreur.
- La complétude de 0,833 est la même pour les trois, mais pour des raisons différentes. Pour S0 et S1, elle baisse à cause d'une abstention **correcte** sur TEST-06.
- L'exactitude de S2 baisse sur TEST-06, une question où S0 et S1 n'ont pas pris de risque, faute de Web.

## 3. Nouvelles sources : dix questions

| Mesure | S0 | S2 |
|---|---:|---:|
| Réponses complètes | 0/10 | **8/10** |
| Réponses partielles | 1/10 | 1/10 |
| Abstentions correctes | 9/10 | — |
| Refus injustifiés | — | 1/10 |
| Outils bien choisis | — | 10/10 |
| Tâches réussies | — | 7/10 |
| Tokens par question | 2 656 | 7 316 |

| Type | Questions | Résultat de S2 |
|---|---|---|
| SQL | TEST-07, 08, 09 | 2 complètes, 1 refus injustifié |
| Web | TEST-10, 11 | 2 complètes ; TEST-11 contient un ajout sans preuve |
| Documents + SQL | TEST-12, 13 | 2 complètes |
| Documents + Web | TEST-14 | 1 partielle |
| SQL + Web | TEST-15 | 1 complète |
| Trois sources | TEST-16 | 1 complète, une preuve par source |

C'est une comparaison de **couverture**, pas de qualité à moyens égaux. S0 fait ce qu'il doit faire : il s'abstient au lieu d'inventer.

**Attention :** l'exactitude de S0 (0,929) et celle de S2 (0,875) sur 16 questions ne se comparent pas. Celle de S0 porte sur 7 réponses annotées, celle de S2 sur 16.

## 4. Les sept cas « À lire »

| Cas | Type | Cause | Certitude |
|---|---|---|---|
| **S2 TEST-08** | **Échec** | Réponse refusée deux fois par le contrôle de langue | Motif établi dans la trace |
| **S2 TEST-14** | Réponse partielle | Extrait Web coupé avant la liste des conditions | Établie dans la preuve |
| **S2 TEST-06** | Réponse partielle | Aucun extrait reçu ne dit « à partir de 1 » | Établie dans les preuves |
| S0 TEST-13 | Réponse partielle | S0 n'a pas SQL, et n'a pas de statut « partiel » | Établie |
| S0 TEST-12, 14, 16 | Fausses alertes | Abstentions acceptées par le protocole, donc aucune source citée | Établie |

### TEST-08 : la bonne donnée, puis un refus

*Which concepts have an average score below 10 across all students?* Réponse attendue : Valeur NULL, Entité faible, Transaction. S2 a affiché la phrase fixe d'abstention.

| Étape de la trace | Constat |
|---|---|
| Requête SQL | Une seule, correcte : `HAVING AVG(t.score) < 10` |
| Résultat reçu | Valeur NULL 8,33 ; Entité faible 8,95 ; Transaction 9,18. **Identique à la référence** |
| Première rédaction | Statut « répondu », refusée par Python : « réponds dans la langue de la question » |
| Correction | Statut « répondu », refusée pour le même motif |
| Fin | Une seule correction permise : la phrase fixe d'abstention remplace la réponse |

Le Critic n'a pas été appelé. Aucun autre défaut n'a été signalé : ni citation manquante, ni nombre faux.

**Pourquoi le contrôle se trompe.** Il compte quelques petits mots anglais ou français, et ajoute deux points au français dès qu'il voit un accent. La base contient des noms français, comme « Entité faible ». Essai fait avec le code du projet :

| Phrase testée | Langue détectée |
|---|---|
| « Three concepts have an average score below 10: Valeur NULL (8.33), Entité faible (8.95) and Transaction (9.18). » | **Français**, à tort |
| La même, avec « Weak entity » à la place de « Entité faible » | Anglais |

**Ce qui est établi :** la donnée était juste et le contrôle de langue a causé le refus. **Ce qui reste déduit :** la réponse refusée était très probablement en anglais et correcte. Son texte n'est pas enregistré dans la trace.

**Leçon :** un Guardrail peut bloquer une bonne réponse. **Le moteur reste figé.** Le défaut se déclare dans les limites. Le corriger maintenant, puis refaire TEST-08, fausserait la mesure.

### SQL 5/7 : un seul problème, pas deux

| Question | Ce que S2 a reçu | Mesure | Réponse finale |
|---|---|---|---|
| TEST-12 | Les cinq premières notions, la bonne en tête | « Contient » | Complète et juste |
| TEST-16 | Les cinq premières notions, la bonne en tête | « Contient » | Complète et juste |

La référence n'attend qu'une ligne. S2 a demandé un classement : la mesure ne le compte pas comme « identique », mais la donnée est juste. **Aucun résultat SQL n'est donc faux : 5 identiques et 2 plus larges.** Le fichier `P7_evaluation.csv` le confirme. « Valeurs présentes 0,857 » correspond à 6 sur 7 : seule la réponse finale de TEST-08 ne contient pas les valeurs.

### TEST-14 et TEST-06 : la limite vient des extraits Web

- **TEST-14 :** la preuve s'arrête à « A view is automatically updatable if it satisfies all of the following conditions: The … ». S2 a répondu ce qu'il pouvait prouver et a signalé le manque. **C'est un comportement honnête.** Une ouverture de la page complète aurait été nécessaire.
- **TEST-06 :** la page citée parle de numéros successifs, sans dire d'où ils partent. L'autre page avait la définition coupée.
- **Pour TEST-14 aussi, la seconde page reçue est coupée** avant les conditions.

### Pages Web anciennes

S2 cite PostgreSQL 8.4 (TEST-15), 9.3 (TEST-16) et la version en développement (TEST-06), alors que la version 19 est stable. Les réponses restent justes, car ces points n'ont pas changé. Sur un sujet qui évolue, ce serait un risque.

## 5. Coût et qualité

| | S0 | S1 | S2 | Total |
|---|---:|---:|---:|---:|
| Questions | 16 | 6 | 16 | 38 |
| Tokens | 43 103 | 42 181 | 119 974 | **205 258** |
| Appels LLM | 16 | 21 | 58 | **95** |
| Crédits Tavily | 0 | 0 | 6 | 6 |

- Prévision : 227 869 tokens et 98 appels. Réel : 10 % de tokens en moins.
- S2 consomme 2,8 fois plus de tokens que S0 et 3,6 fois plus d'appels.
- La latence sans attente passe de 1,2 à 2,7 secondes. L'attente moyenne de 74 secondes vient du quota gratuit.

| Besoin | Choix raisonnable d'après ces mesures |
|---|---|
| Question simple sur le cours | S0 : moins cher et plus fidèle |
| Données de suivi, documentation officielle, question mixte | S2 : S0 ne peut pas répondre |
| Agent limité aux documents | Pas d'intérêt démontré |

**Cost–Quality Trade-off :** payer 2,8 fois plus se justifie quand la question a besoin d'une autre source. Une perspective serait d'envoyer les questions simples vers S0 et les autres vers S2. Cette solution n'a pas été testée.

## 6. Reflection et reformulation

22 questions vérifiées : 6 pour S1, 16 pour S2.

| | S1 | S2 | Total |
|---|---:|---:|---:|
| Verdicts du Critic | 5 | 15 | 20 |
| Corrections demandées par le Critic | 0 | 0 | **0** |
| Corrections demandées par Python | 1 | 3 | **4** |
| Tokens du Critic | 5 396 | 14 158 | 19 554 (12,1 %) |
| Tokens des corrections | 6 460 | 8 556 | 15 016 (9,3 %) |

| Correction | Motif | Effet |
|---|---|---|
| S1 TEST-06 | Aucune citation, et langue | **Utile :** une réponse sans preuve n'a pas été publiée |
| S2 TEST-08 | Langue | **Nuisible :** la bonne donnée n'a pas été donnée |
| S2 TEST-06 | Langue | Indéterminé : le premier texte n'est pas enregistré |
| S2 TEST-16 | Langue | Indéterminé. La réponse contient aussi un nom français, « Clé primaire » : une fausse alerte est possible |

- **Critic :** 20 verdicts, aucune correction. Il a pourtant accepté les réponses de S1 et de S2 où l'annotation a trouvé un ajout sans preuve.
- **Reformulation utile :** S1, TEST-02. La seconde recherche a trouvé le passage manqué par la première. S0 l'avait trouvé directement.

**Bilan honnête :** la Reflection fonctionne et coûte 21 % des tokens des agents. Son bénéfice n'est pas démontré : un cas utile, un cas nuisible, deux indéterminés.

## 7. Lire les graphiques et la cellule 8.3

| Graphique | Ce qu'il montre | Piège |
|---|---|---|
| Qualité documentaire | S0 au même niveau ou au-dessus partout | Complétude identique (0,83) pour des raisons différentes. Le sous-titre d'origine dit « notes humaines » : **inexact**, les notes ont été proposées par une IA puis validées |
| Tokens par question | 2 758, 7 030, 7 803 | Six questions documentaires seulement |
| Temps par question | 1,2 s, 2,6 s, 2,8 s de calcul | Les 72 et 82 secondes perçues viennent surtout du quota gratuit |
| Réponses par classe | Couverture de S2 en SQL, Web et mixte | Compte les réponses données, pas les réponses justes. « 0/1 » en Documents + Web : TEST-14 est partielle, pas absente |
| Sources citées par S2 | 1,00 partout, sauf SQL à 0,67 | Le 0,67 est TEST-08, non une mauvaise requête |

**Cellule 8.3.** « Réussite » y veut dire « conforme aux contrôles automatiques ». S1 TEST-01 apparaît ainsi comme réussite, alors que l'annotation compte un détail sans preuve et donc une tâche non réussie. La cellule ne montre que le premier cas de chaque liste : TEST-08 et TEST-14 n'y figurent pas.

**Pour le rapport,** utiliser les copies de `docs/figures_p7/`. Les données sont identiques ; deux sous-titres ont été corrigés. Les images d'origine restent dans l'exécution.

## 8. Liens avec le cours

| Notion | Résultat de P7 |
|---|---|
| Tool Calling et choix des outils | 22/22 sélections conformes, aucun appel inutile ou répété |
| Autonomie | De 3 à 6 appels selon la question, limites toujours respectées |
| Multi-source | 4 questions mixtes sur 5 avec toutes les sources citées ; TEST-14 reste partielle |
| Reflection | Un cas utile, un cas nuisible, deux indéterminés |
| Guardrails | Ils évitent des réponses sans preuve, mais peuvent aussi bloquer une bonne réponse |
| Benchmark | Questions gelées, configurations figées, aucune mauvaise réponse rejouée |
| Checkpointing | Plusieurs reprises de Colab, sans refaire une question |

« Multi-source 4/5 » demande que la question soit répondue et que toutes les sources soient citées.

## 9. Limites à déclarer

1. 16 questions, une réponse par question : aucun test statistique, variabilité non mesurée.
2. S1 n'est pas mesuré hors des documents : l'effet propre de l'agent sur SQL et le Web n'est pas isolé.
3. Notes proposées par une IA (Claude), relues et validées par koukou avec l'assistance de ChatGPT. Aucune annotation humaine indépendante, donc aucun taux d'accord.
4. Aveugle partiel. Des indications sur les systèmes ont été visibles pendant l'annotation, dont celles de l'analyse intermédiaire.
5. Le protocole prévoyait une annotation humaine sans LLM juge : c'est un écart à déclarer.
6. Citations groupées, comme [D74, D87], ignorées par le script gelé : sept identifiants.
7. Le barème compte « non réussie » une réponse exacte qui contient un seul détail sans preuve.
8. Extraits Web courts, versions parfois anciennes, contenu qui change avec le temps.
9. Contrôle de langue fragile quand une réponse anglaise contient des noms français.

Texte prêt pour les points 3 à 6 : `docs/annotation_p7/P7_LIMITES_POUR_RAPPORT.md`.

## 10. Perspectives, sans modifier P7

| Observation | Piste pour une version future |
|---|---|
| TEST-08 | Ignorer les noms venant des preuves dans le contrôle de langue, ou signaler le doute sans bloquer |
| TEST-06 et 14 | Lire la page officielle entière quand l'extrait est coupé |
| Ajouts sans preuve | Demander au Critic de vérifier chaque affirmation, puis mesurer l'effet sur un nouveau jeu |
| Coût | Orienter les questions simples vers S0 |

Toute correction devra être évaluée sur de **nouvelles** questions : ce TEST a maintenant été lu. S3 et S4 utilisent le même contrôle de langue et peuvent rencontrer le même défaut.

## 11. Texte pour le rapport

> Sur six questions documentaires communes, les trois systèmes adoptent le comportement attendu et fournissent le même contenu essentiel. Le RAG classique est le plus fidèle et consomme 2,5 à 2,8 fois moins de tokens. Sur dix questions nécessitant SQL, le Web ou plusieurs sources, le RAG classique ne donne aucune réponse complète, alors que l'agent à trois sources en donne huit, plus une réponse partielle et un refus injustifié. Le bénéfice observé vient donc de l'accès à des sources complémentaires et de leur sélection, et non de l'ajout d'un agent à une recherche documentaire. Ces résultats portent sur 16 questions, avec une réponse par question et des notes proposées par une IA puis validées par relecture.

## À retenir

1. S0 est le meilleur choix pour une question simple sur le cours ; S2 est utile quand il faut une autre source.
2. Un agent plus complexe n'est pas automatiquement meilleur.
3. Une bonne donnée ne suffit pas : TEST-08 l'avait, mais la vérification a bloqué la réponse.
4. Une réponse vraie sans preuve reste un défaut pour un système fondé sur des sources.
5. Un échec se montre et s'explique ; il ne se corrige pas après le TEST.
