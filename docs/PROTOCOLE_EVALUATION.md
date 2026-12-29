# Protocole d'évaluation

Version v1, 24 décembre 2026. À geler avec le jeu TEST, avant toute mesure finale.

## 1. Questions posées

| Comparaison | Ce qui change | Question |
|---|---|---|
| S0 / S1 | L'agent, à sources identiques | L'agent apporte-t-il quelque chose avec les seuls documents ? |
| S0 / S2, S1 / S2 | Les sources | Que gagne-t-on avec SQL et le Web ? Que perd-on sur les questions documentaires ? |
| S2 / S3 | Le transport SQL | MCP donne-t-il les mêmes preuves ? |
| S2 / S4 | La délégation | La spécialisation justifie-t-elle son coût ? |

S0 : RAG classique. S1 : Single Agent, documents seuls. S2 : Single Agent, trois sources. S3 : S2 avec SQL via MCP. S4 : Multi-Agent. S3 et S4 sont conditionnels.

**Deux niveaux de comparaison.** À sources identiques : S0, S1 et S2 sur les 6 questions documentaires communes. S2 garde l'accès à SQL et au Web, donc S0 / S1 est la comparaison la plus stricte. Fonctionnelle : toutes les questions, par catégorie, en indiquant les sources absentes de chaque système.

## 2. Jeux

| Jeu | Questions | Usage |
|---|---:|---|
| Historique T1–T5 | 5 | Non-régression du retriever. Aucune mesure de l'agent |
| Historique Q01–Q12, E, U, F | 26 | Résultats du mini-projet, cités à part. Jamais modifiés |
| **DEV** | 8 | Régler prompts et budgets, mesurer la consommation. Modifiable |
| **TEST** | 16 | Mesure finale, une seule fois. Gelé après relecture |

| Classe | DEV | TEST | dont S1 | dont S3 | dont S4 |
|---|---:|---:|---:|---:|---:|
| Documents, réponse présente | 1 | 4 | 4 | 0 | 1 |
| Documents, réponse absente | 1 | 2 | 2 | 0 | 0 |
| SQL | 1 | 3 | 0 | 1 | 1 |
| Web | 1 | 2 | 0 | 0 | 1 |
| Documents + SQL | 1 | 2 | 0 | 1 | 2 |
| Documents + Web | 1 | 1 | 0 | 0 | 1 |
| SQL + Web | 1 | 1 | 0 | 0 | 1 |
| Documents + SQL + Web | 1 | 1 | 0 | 0 | 1 |
| **Total** | **8** | **16** | **6** | **2** | **8** |

S0 et S2 passent les 16 questions. Chaque jeu contient autant de questions en français qu'en anglais.

## 3. Règles contre le Data Leakage

1. Aucune question TEST ne sert à écrire un prompt, choisir un paramètre ou corriger un outil.
2. Le jeu TEST est livré à part et n'est pas transmis au développement de l'agent.
3. Une question trop proche d'une question historique ou DEV est refusée (seuil de similarité 0,60).
4. DEV et TEST ne partagent aucun passage de preuve.
5. Le script refuse d'exécuter le TEST sans manifeste conforme et sans l'option `--mesure-finale`.
6. Le TEST documentaire protégé du mini-projet n'est jamais ouvert. Les sites des deux livres restent interdits au Web.

## 4. Conditions d'exécution

- Même LLM, même température, même corpus, même index, même base, même machine.
- Cache désactivé, conversation neuve pour chaque question.
- Chargement du modèle d'embeddings avant la première mesure.
- Preuves, date, modèle et tokens enregistrés pour chaque réponse. Les résultats Web sont donc conservés avec leur date.
- Une seule exécution par question : la variabilité du LLM n'est pas mesurée.

## 5. Statuts et jugements

**Statut**, déclaré par le système : `repondu`, `partiel`, `insuffisant`, `hors_perimetre`, `conversation`, `erreur`. Chaque question indique les statuts acceptés dans deux modes : documents seuls (S0, S1) et complet (S2 à S4). Une même question peut donc demander une abstention à S0 et une réponse à S2.

**Jugement**, donné par la personne qui annote :

| Jugement | Définition | Exactitude |
|---|---|---:|
| `complete` | Tous les éléments obligatoires, aucune erreur | 1 |
| `partielle` | Une partie des éléments, aucune erreur sur le reste | 0,5 |
| `abstention_justifiee` | Le système s'abstient et il ne disposait pas de l'information | 1 |
| `refus_injustifie` | Le système s'abstient alors que ses sources permettaient de répondre | 0 |
| `incorrecte` | Au moins une affirmation fausse sur un élément demandé | 0 |

## 6. Métriques automatiques

Calculées par `evaluation/mesures.py`, sans LLM, à partir de `S0.jsonl` à `S4.jsonl`. Une métrique sans objet reste vide : elle ne vaut jamais zéro.

### Comportement

| Métrique | Définition et formule | Exemple | Données | Limite |
|---|---|---|---|---|
| Statut conforme | Statuts acceptés / questions | 14 sur 16 : 14/16 | `statut`, fiche | Ne dit rien du contenu |
| **Abstention Accuracy** | Abstentions correctes / questions où une abstention est attendue | S1 s'abstient sur 1 des 2 absences : 1/2 | `statut`, fiche | À lire avec les refus injustifiés |
| Refus injustifiés | Abstentions / questions où aucune n'est acceptée | 1 refus sur 14 : 1/14 | `statut`, fiche | |
| **Tool Selection Accuracy** | Questions dont l'ensemble d'outils exécutés est un des ensembles acceptés / questions | SQL seul au lieu de SQL et documents : 0 | `appels`, fiche | Un autre chemin peut être valable |
| Précision et rappel des outils | Utiles / exécutés ; utiles / attendus | Web en trop : précision 1/2, rappel 1 | `appels`, fiche | Distingue l'outil de trop de l'outil oublié |
| **Tool Coverage** (couverture des sources) | Sources nécessaires dont une preuve reçue est citée / sources nécessaires | SQL cité, documents oubliés : 1/2 | `preuves`, `reponse` | Présence, pas pertinence |
| **Multi-source Success Rate** | Questions à plusieurs sources répondues, avec une couverture de 1 / ces questions | 3 sur 5 : 3/5 | Les précédentes | L'exactitude reste à annoter |
| Appels répétés | Appels de même outil et mêmes arguments qu'un appel précédent | Quatre fois la même requête : 3 | `appels` | Une reformulation n'est pas une répétition |
| Reformulations réussies | Nouvelles requêtes donnant un résultat, après un résultat vide ou une erreur du même outil / reformulations | 1 sur 2 : 1/2 | `appels` | Un résultat n'est pas forcément utile |
| Itérations | Décisions de l'agent, en moyenne par question | Deux outils puis réponse : 3 | `iterations` | Sans objet pour S0 |
| Limites respectées | Questions sous les limites d'appels de P5 / questions | 8 appels LLM pour 8 permis : oui | `appels`, configuration | Sans objet pour S0 et S4 |

### Preuves

| Métrique | Définition et formule | Exemple | Données | Limite |
|---|---|---|---|---|
| Passages de référence retrouvés | Passages attendus reçus / passages attendus | 1 passage sur 2 : 0,5 | `preuves`, fiche | D'autres passages peuvent suffire |
| Exactitude SQL | Lignes reçues comparées aux lignes de référence : `identique`, `contient` ou `different` | Mêmes lignes dans un autre ordre : `identique` | `preuves`, fiche | Une requête différente est acceptée |
| Valeurs SQL présentes | Valeurs attendues lues dans la réponse / valeurs attendues | « 15,1 » pour 15,14 : présent | `reponse`, fiche | Un nom traduit n'est pas reconnu : voir l'annotation |
| Citations valides | Identifiants cités et reçus / identifiants cités | [D7] cité mais jamais reçu : invalide | `reponse`, `preuves` | Existence, pas soutien |

`preuves` contient toutes les preuves **reçues** par le système, citées ou non.

### Performance

| Métrique | Définition et formule | Exemple | Données | Limite |
|---|---|---|---|---|
| Latence totale | Temps de la question à la réponse, attentes de quota retirées. Moyenne, médiane, maximum | 12 s dont 5 s d'attente : 7 s | `latence_s` | Dépend du CPU et du réseau |
| Latence par outil | Durée moyenne d'un appel exécuté | 0,4 s et 0,6 s : 0,5 s | `appels.duree_s` | Sans objet pour S0 |
| Appels LLM | Nombre moyen par question | 4 puis 2 : 3 | `appels_llm` | Vérifications comprises |
| Tokens | Entrée + sortie, valeurs de Groq | 2 500 + 200 : 2 700 | `tokens_entree`, `tokens_sortie` | |
| Crédits Tavily | Un crédit par recherche Web exécutée | 2 recherches : 2 | `appels` | Estimation : le compte Tavily fait foi |
| Taux d'erreurs | Statuts `erreur` / questions | 1 sur 16 : 1/16 | `statut` | Distinct d'une abstention |

## 7. Métriques humaines

Remplies à l'aveugle avec `evaluation/annotation.py` : ordre mélangé, nom du système absent, même notation des citations.

| Métrique | Définition et formule | Exemple | Limite |
|---|---|---|---|
| **Correctness** (exactitude) | Moyenne de la colonne du §5 | Complète puis partielle : 0,75 | Le jugement partiel est large |
| **Completeness** (complétude) | Éléments obligatoires présents / attendus | 2 éléments sur 3 : 0,67 | Dépend de la fiche |
| Pertinence | 0 hors sujet, 1 en partie, 2 répond à la question | Réponse juste mais noyée : 1 | Échelle courte |
| **Faithfulness** (fidélité) | Affirmations soutenues par les preuves citées / affirmations | 4 sur 5 : 0,8 | Une réponse exacte peut être infidèle |
| Hallucinations | Réponses avec au moins une affirmation non soutenue / réponses | 2 sur 16 : 2/16 | |
| **Citation Accuracy** | Citations qui soutiennent leur phrase / citations | 3 sur 4 : 0,75 | Complète la validité automatique |
| Tâche réussie | Réponse complète et entièrement soutenue, ou abstention justifiée | | Critère le plus strict |

**Grille de lecture :** 1. découper la réponse en affirmations ; 2. chercher chaque affirmation dans les preuves citées ; 3. compter les éléments obligatoires ; 4. choisir le jugement. Une notion SQL traduite est acceptée.

**Réponses Web :** une version logicielle différente de la référence n'est pas une erreur en soi. La réponse est jugée d'après la page officielle conservée dans ses preuves, avec sa date.

Pour S0, seules les questions documentaires sont annotées. Sur les autres, l'abstention est contrôlée automatiquement et tout écart est ajouté à l'annotation.

Un LLM juge reste facultatif. S'il est utilisé, ses notes vont dans une colonne séparée, avec le taux d'accord : ce n'est **pas** une validation humaine. La personne qui annote a aussi conçu le système : c'est une limite à déclarer.

## 8. Présentation des résultats

- Comparer deux systèmes sur les **questions communes réellement exécutées**, jamais sur des moyennes d'ensembles différents.
- Donner des nombres bruts (« 5/6 ») : une question pèse 6 points de pourcentage sur 16, et 12 points sur 8.
- Ne pas conclure à partir d'une classe à une seule question. Aucun test de significativité.
- S0 échoue par construction sur SQL et le Web : montrer le résultat par classe, pas seulement le total.
- Conserver les échecs et les erreurs techniques.

## 9. Budget

| Donnée | Valeur | Origine |
|---|---|---|
| Requêtes par jour | 100 | Relevé en P1 |
| Tokens par minute | 8 000 | Relevé en P1 |
| Tokens par jour | 200 000 | Documentation Groq, **à confirmer dans la console** |
| Arrêt automatique | 90 % | `src/agentic/budgets.py` |

Les 8 622 tokens de P1 viennent d'outils factices aux réponses très courtes : ils ne servent **pas** d'estimation. Le coût de S0 vient de T1–T5. Celui de S1 à S4 reste une hypothèse de la V2 jusqu'aux mesures DEV.

| Système | Questions | Appels | Tokens | Origine |
|---|---:|---:|---:|---|
| S0 | 16 | 16 | 43 616 | Mesuré sur T1–T5 (2 726 par question) |
| S1 | 6 | 18 | 51 000 | Hypothèse |
| S2 | 16 | 64 | 196 800 | Hypothèse |
| S3 | 2 | 8 | 26 000 | Hypothèse |
| **S0 à S3** | **40** | **106** | **317 416** | 1,8 jour de quota |
| S4 | 8 | 56 | 144 000 | Hypothèse, 0,8 jour de plus |

S'ajoutent le DEV et les scénarios de P5. **Règle de décision :** après les 8 questions DEV, relancer `evaluation/budget.py --mesures` avec les coûts réels. S4 n'est lancé que si le total restant tient avant le 27 décembre.

## 10. Ordre des opérations

1. Relire le TEST, corriger si nécessaire, puis geler : `python evaluation/geler.py --jeu test --relu-par <nom>`.
2. Exécuter le DEV, régler l'agent, recalculer le budget, puis geler les prompts.
3. Exécuter S0, S1, S2 sur le TEST, puis S3 et S4 si le budget le permet.
4. Annoter à l'aveugle, fusionner, calculer les métriques.
