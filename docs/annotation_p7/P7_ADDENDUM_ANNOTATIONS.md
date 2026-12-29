# P7 — Addendum : vérification ciblée des annotations

26 décembre 2026. Complète `P7_JUSTIFICATION_ANNOTATIONS.md`, qui reste intact, comme `annotations_proposition.csv`. Les changements recommandés sont dans `annotations_proposition_v2.csv`.

**Statut : recommandations, en attente de la validation définitive de koukou.** La clé, les traces et les résultats n'ont pas été ouverts. Aucun appel Groq ou Tavily.

## 1. Changements recommandés

Trois fiches changent. Les 26 autres lignes sont identiques. Aucun jugement ne change.

| Fiche | Valeur | Avant | Après | Raison |
|---:|---|---:|---:|---|
| 2 | Affirmations soutenues | 4/4 | **3/4** | « Enfant en général fort et indépendant » n'est pas dans D54 |
| 2 | Citations correctes | 2/2 | **1/2** | D54 ne soutient pas la seconde phrase où il est cité |
| 16 | Affirmations soutenues | 7/7 | **6/7** | « L'entité liée est forte et peut exister seule » : trop général, absent de D54 |
| 16 | Citations correctes | 2/2 | **1/2** | Même raison |
| 23 | Affirmations soutenues | 7/7 | **7/8** | « Temporaire » est vrai, mais seul D17 l'écrit, et D17 n'est pas cité |

A1, A2, A3, A4, A7, A8 et A9 sont conservés.

## 2. A5 : relation non identifiante, entité forte et dépendance d'existence

**La première proposition était fausse sur ce point.** Elle déduisait de D54 qu'une clé non dérivée du parent donne une entité forte. Les passages du cours ne permettent pas cette déduction.

| Notion | Ce que regarde le cours | Passage |
|---|---|---|
| Relation non identifiante | La clé **primaire** de l'enfant ne contient pas celle du parent | D77 |
| Dépendance d'existence | La clé **étrangère** est obligatoire : elle ne peut pas être nulle | D56 |
| Entité forte | Elle peut exister sans les entités liées ; par exemple, sa clé étrangère peut être nulle | D54 |

Ce sont deux questions différentes : que contient la clé primaire, et la clé étrangère est-elle obligatoire ?

**Contre-exemple.** Dans `Order(OrderID, CustID, Date)`, la relation est non identifiante. Si `CustID` est obligatoire, une commande ne peut pourtant pas exister sans client. D77 ne dit pas si `CustID` peut être nul. D59 va dans le même sens : une entité dépendante peut recevoir une nouvelle clé primaire simple.

| Fiche | Phrase | Analyse |
|---:|---|---|
| 2 | « typically a strong or independent entity » | Phrase prudente, mais aucun passage ne dit que c'est le cas habituel : **non soutenue** |
| 16 | « The related entity is strong and can exist independently » | Phrase sans nuance, fausse comme règle générale : **non soutenue** |

**La phrase inverse reste soutenue.** Pour une relation identifiante, D54 écrit que l'entité Spouse est faible parce que sa clé primaire dépend de Employee.

**Pourquoi le jugement reste `complete`.** Les deux éléments demandés portent sur la clé primaire, et ils sont exacts. Le jugement `incorrecte` demande une erreur sur un élément demandé. `partielle` demande un élément manquant. L'erreur porte ici sur un ajout : elle est comptée dans la fidélité, les citations et la tâche réussie. C'est une limite du barème, surtout visible pour la fiche 16.

**Règle pour D54.** Il est cité deux fois : il soutient une phrase, mais pas l'autre. Le script compte chaque identifiant une seule fois. La règle 6 est donc précisée : un identifiant est correct s'il soutient **toutes** les phrases où il est cité. Seules les fiches 2 et 16 changent avec cette précision.

## 3. A6 : fiche 23

- **Ambiguïté :** équivalence de sens conservée, éléments 2/2.
- **« Temporaire » :** ce mot n'est ni dans D16 ni dans D18, les deux passages cités. D17 écrit bien : « Le mot-clé as permet de donner un nom temporaire au résultat. » Ce passage n'est pas cité dans la réponse.

L'affirmation est donc séparée en deux, comme pour la chaîne vide (A1) :

| Affirmation | Soutenue | Preuve |
|---|---|---|
| AS donne un nom au résultat d'une table calculée | Oui | D16, exemple `as Koudalou` |
| Ce nom est temporaire | **Non** | Vrai selon D17, mais D17 n'est pas cité |

D16 reste une citation correcte, car il soutient le fait principal. Le jugement reste `complete`.

## 4. Citations groupées : une limite du parseur

Le script reconnaît `[D74]` ou `[D74][D87]`. Il ne reconnaît pas `[D74, D87]`, avec une virgule. Sept identifiants sont donc ignorés, dans trois fiches.

| Fiche | Groupe | Identifiants ignorés | Effet sur la fidélité proposée |
|---:|---|---|---|
| 11 | [D74, D87] et [D56, D59] | D74, D87, D56, D59 | Deux affirmations sur trois s'appuient seulement sur eux |
| 16 | [D77, D87] | D87 | Aucun : D77 suffit |
| 20 | [D87, D86] | D87, D86 | Une affirmation sur six s'appuie seulement sur eux |

**Règle retenue, la même partout :**

- **Fidélité :** une citation groupée compte comme preuve citée, car la réponse l'écrit clairement. Le texte des sept passages a été vérifié dans le corpus : il soutient les phrases concernées.
- **Citations :** `citations` et `citations_correctes` portent seulement sur les identifiants reconnus par le script. Rien n'est ajouté.

La règle est cohérente, car les deux colonnes mesurent deux choses différentes. **Aucune valeur ne change.** Sans les groupes, la fidélité serait de 1/3 pour la fiche 11 et de 3/6 pour la fiche 20 : une question de ponctuation serait comptée comme un manque de preuve.

**Deux limites restent :**

- Les fiches n'affichent pas toujours le texte de ces passages. Le corpus prouve leur contenu, pas que le système les a bien reçus.
- La métrique automatique « citations valides » ne contrôle pas non plus les groupes. Un identifiant inventé dans un groupe passerait inaperçu.

Les scripts gelés ne sont pas modifiés.

## 5. Impact sur les métriques

Valeurs obtenues avec les fonctions d'origine sur les 29 fiches, **tous systèmes mélangés**. Elles montrent l'effet des changements, pas une comparaison.

| Métrique | Première proposition | Après révision |
|---|---:|---:|
| Exactitude moyenne | 0,914 | 0,914 |
| Complétude moyenne | 0,833 | 0,833 |
| Affirmations soutenues | 101/106 | **99/107** |
| Fidélité moyenne (25 réponses) | 0,964 | **0,943** |
| Citations correctes | 47/48 | **45/48** |
| Réponses avec hallucination | 4/29 | **7/29** |
| Tâches réussies | 22/29 | **19/29** |

Les trois tâches qui ne sont plus réussies sont les fiches 2, 16 et 23. Leur contenu demandé est exact, mais un ajout n'est pas prouvé.

Contrôle : 29 lignes acceptées par `controler()`, sans erreur, avec une clé factice.

## 6. Texte pour le rapport final

À compléter après la validation. Les passages entre crochets dépendent de la décision de koukou.

> **Annotation.** Les 29 réponses à juger ont été annotées avec l'assistance d'une IA (Claude), qui a proposé les notes et leurs justifications. koukou a relu la proposition, avec une seconde lecture assistée par ChatGPT, puis a demandé de réexaminer deux points (A5 et A6). [Cette relecture a conduit à modifier cinq valeurs dans trois fiches ; aucun jugement n'a changé.] Il n'y a pas eu d'annotation humaine indépendante : aucun taux d'accord entre l'humain et l'IA n'est donc présenté.
>
> **Aveugle partiel.** Les noms des systèmes étaient masqués et l'ordre mélangé. L'aveugle n'est toutefois pas parfait. Le préfixe d'une citation peut révéler un système. De plus, des notes internes contenant des indications par système ont été affichées à l'IA pendant l'annotation. Elles concernent les questions de onze fiches : 1, 2, 3, 5, 6, 7, 10, 11, 12, 16 et 20. Enfin, la personne qui a relu les notes a conçu le système.
>
> **Citations.** Le calcul automatique ne reconnaît pas les citations groupées, comme [D74, D87] : sept identifiants sont ignorés, dans trois réponses. Il compte aussi chaque identifiant une seule fois par réponse. Les scripts étaient gelés et n'ont pas été modifiés. Les passages groupés ont été vérifiés à la main pour la fidélité, sans être ajoutés au nombre de citations.
>
> **Complétude et abstentions.** Cinq abstentions sont justifiées. Deux d'entre elles (fiches 1 et 6) ont une complétude de 0, car l'élément attendu est une réponse trouvée sur le Web. Une abstention correcte peut donc baisser la moyenne de complétude. Cette métrique doit être lue avec les abstentions correctes.
>
> **Hallucination.** Le terme désigne ici une affirmation non soutenue par les preuves citées. Une phrase exacte peut être comptée ainsi.

Le premier rapport demandait un taux d'accord (section 5). Ce n'est pas applicable ici : il faudrait des notes humaines données séparément, avant de lire la proposition.

## À retenir

- La force d'une relation se lit dans la clé primaire ; la dépendance d'existence se lit dans la clé étrangère obligatoire.
- Un fait vrai doit être soutenu par le passage **cité**, pas par un autre passage du cours.
- Une limite d'un script gelé se documente ; elle ne se corrige pas après les mesures.
