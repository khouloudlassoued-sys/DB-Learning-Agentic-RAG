# P7 — Justification des annotations proposées

26 décembre 2026. Fichier associé : `annotations_proposition.csv`.

**Statut : proposition assistée par IA, à relire et à approuver par koukou.** Ce n'est pas une annotation humaine. Aucun fichier de P7 n'a été remplacé, aucune note n'a été fusionnée et aucun système n'a été révélé.

## 1. Résultat en bref

| Jugement | Fiches | Nombre |
|---|---|---:|
| `complete` | 2, 4, 5, 8, 9, 12 à 19, 21 à 24, 27 à 29 | 20 |
| `partielle` | 3, 7, 26 | 3 |
| `abstention_justifiee` | 1, 6, 10, 11, 20 | 5 |
| `refus_injustifie` | 25 | 1 |
| `incorrecte` | aucune | 0 |

- Affirmations soutenues : 101 sur 106. Les 5 autres sont **exactes**, mais absentes des preuves citées (fiches 13, 15, 17 et 20).
- Citations correctes : 47 sur 48. L'exception est D90, dans la fiche 3.
- Tâches réussies selon `mesures.py` : 22 sur 29.

Ces totaux mélangent tous les systèmes. Ils servent à relire, pas à comparer.

## 2. Les notions à distinguer

| Notion | Question à se poser | Colonne |
|---|---|---|
| Exactitude | La réponse contient-elle une erreur ? | `jugement` |
| Complétude | Combien d'éléments attendus sont présents ? | `elements_presents` |
| Pertinence | Répond-elle à la question posée ? | `pertinence` |
| Fidélité | Chaque affirmation est-elle dans les preuves citées ? | `affirmations_soutenues` |
| Validité d'une citation | L'identifiant existe-t-il parmi les preuves reçues ? | Automatique, en 8.1 |
| Exactitude d'une citation | Le passage dit-il ce que dit la phrase ? | `citations_correctes` |

**Hallucination** a ici un sens précis : au moins une affirmation non soutenue par les preuves citées. Une phrase vraie peut donc compter comme hallucination. C'est le cas de la fiche 13 : « % » accepte bien une chaîne vide, mais le cours ne l'écrit pas.

## 3. Règles appliquées aux 29 fiches

1. **Une affirmation** est un fait vérifiable. Une répétition ou un résumé n'est pas recompté. Un synonyme (« aussi appelée récursive ») compte avec sa définition.
2. Une affirmation est **soutenue** si la preuve citée l'écrit, ou si elle s'en déduit sans connaissance extérieure. Une précision vraie qui vient d'ailleurs n'est pas soutenue.
3. Une phrase d'abstention, ou une phrase qui signale un manque, n'est pas une affirmation. Une phrase qui décrit le contenu d'un passage en est une.
4. Un exemple inventé et présenté comme une illustration n'est pas compté. Un exemple cité ou attribué au cours est compté.
5. Un **élément** est présent s'il est là en entier, avec les mêmes mots ou avec le même sens. Seules les précisions marquées « facultative » peuvent manquer.
6. Une **citation** est correcte si elle soutient le fait principal de sa phrase. Dans un groupe, chaque passage doit soutenir au moins une partie de la phrase. La colonne `citations` garde la valeur calculée par le script.
7. Pertinence : 2 si la réponse traite la question, ou si elle s'abstient à juste titre ; 1 si une partie demandée reste sans réponse ; 0 si rien d'utile n'est donné.
8. Pour une preuve SQL, la fiche montre le résultat, mais ni la requête ni l'unité. Les valeurs ont été comparées à la référence. Les requêtes de référence ont été relancées sur la base de P2 : mêmes résultats.

Les règles 2, 4, 6 et 7 précisent des points que le protocole laisse ouverts. Elles sont à citer dans le rapport final.

## 4. Décisions à arbitrer

**Aucun de ces choix ne vise un système.** Une même règle s'applique à toutes les fiches concernées.

| N° | Fiches | Question | Proposition | Autre choix possible | Effet de l'autre choix |
|---|---|---|---|---|---|
| **A1** | 13, 17 | « y compris la chaîne vide » : vrai, mais absent du cours | Non soutenue, 4/5 | Considérer que « n'importe quelle sous-chaîne » inclut la chaîne vide : 5/5 | Les 2 tâches deviennent réussies |
| **A2** | 15 | « à chaque nouvelle connexion » : vrai et attendu, mais absent des extraits cités | Non soutenue, 5/6 | Accepter le fait, car il figure dans la référence : 6/6. S'éloigne du protocole, qui juge d'après les preuves | La tâche devient réussie |
| **A3** | 7 | « À partir de 1 » n'est pas dit | `partielle`, 0/1 | Accepter « sequential numbers » comme équivalent : `complete`, 1/1 | La tâche devient réussie |
| **A4** | 27, 28 | Exemples « employé et manager », absents du texte de D84 | Illustrations, non comptées | Les compter comme non soutenues : 4/5 chacune | Les 2 tâches ne sont plus réussies |
| **A5** | 2, 16 | « Relation non identifiante, donc entité forte » : déduit de D54 | Soutenue | Exiger que le lien soit écrit : 3/4 et 6/7 | Les 2 tâches ne sont plus réussies |
| **A6** | 23 | Ambiguïté expliquée avec d'autres mots ; « temporaire » absent de D16 | 2/2 éléments, 7/7 affirmations | Exiger « noms des attributs » : `partielle`, 1/2. Refuser « temporaire » : 6/7 | La tâche n'est plus réussie |
| **A7** | 20 | 2FN et 3FN définies entre parenthèses, de mémoire | Non soutenues, 4/6 | Y voir un simple rappel de vocabulaire : 4/4 | Fidélité et hallucination ; l'abstention reste justifiée |
| **A8** | 10 | L'abstention ne nomme pas les deux formes normales | Élément présent par le sens, 1/1 | Exiger la mention explicite : 0/1 | Complétude seulement |
| **A9** | 3 | D90 ne parle pas d'identifier des clés étrangères | Citation incorrecte, 3/4 | L'accepter, car ces exercices portent sur le même schéma : 4/4 | Exactitude des citations seulement |

A1 à A6 comptent le plus : ils changent le nombre de tâches réussies.

## 5. Limites de cette annotation

- **Aveugle partiel.** Une citation [S-…] ou [W-…] peut laisser deviner un système, et la présentation des preuves n'est pas la même dans toutes les fiches. Ce sont des limites du protocole ; elles n'ont pas été utilisées.
- **Exposition à déclarer.** Pendant ce travail, des notes internes du projet se sont affichées automatiquement. Elles contiennent des indications par système sur les questions des fiches 1, 2, 3, 5, 6, 7, 10, 11, 12, 16 et 20. Les notes proposées s'appuient seulement sur le texte des fiches, les références et le corpus, mais l'aveugle n'est pas parfait pour ces onze fiches. Elles méritent une relecture plus attentive. `cle.json`, les traces et les fichiers de résultats n'ont pas été ouverts.
- **Écart avec le protocole.** P7 (§8) ne prévoit pas de LLM juge, et P4 (§7) demande de séparer les notes d'une IA et celles d'une personne, avec un taux d'accord. Il faut donc garder cette proposition intacte, noter chaque changement fait à la relecture et donner le taux d'accord dans le rapport. Si toutes les notes sont acceptées, l'écrire aussi : « annotation proposée par une IA, relue par une personne ».
- **Complétude des abstentions.** Les fiches 1 et 6 ont 0/1 alors que l'abstention est correcte. La moyenne de complétude en est abaissée. `mesures.py` est gelé : il ne faut pas le modifier, mais expliquer ce point.

**Conseil de relecture.** Lire d'abord la fiche et choisir un jugement, puis seulement comparer avec la proposition. Commencer par les fiches de la section 4 et par les onze fiches citées ci-dessus.

## 6. Tableau des 29 annotations

| Fiche | Jugement | Éléments | Pertinence | Affirmations soutenues | Citations correctes | À arbitrer |
|---:|---|---:|---:|---:|---:|---|
| 1 | `abstention_justifiee` | 0/1 | 2 | 0/0 | 0/0 |  |
| 2 | `complete` | 2/2 | 2 | 4/4 | 2/2 | A5 |
| 3 | `partielle` | 1/2 | 1 | 2/2 | 3/4 | A9 |
| 4 | `complete` | 2/2 | 2 | 3/3 | 2/2 |  |
| 5 | `complete` | 2/2 | 2 | 4/4 | 3/3 |  |
| 6 | `abstention_justifiee` | 0/1 | 2 | 0/0 | 0/0 |  |
| 7 | `partielle` | 0/1 | 2 | 2/2 | 1/1 | A3 |
| 8 | `complete` | 2/2 | 2 | 4/4 | 2/2 |  |
| 9 | `complete` | 2/2 | 2 | 3/3 | 2/2 |  |
| 10 | `abstention_justifiee` | 1/1 | 2 | 0/0 | 0/0 | A8 |
| 11 | `abstention_justifiee` | 1/1 | 2 | 3/3 | 1/1 |  |
| 12 | `complete` | 2/2 | 2 | 3/3 | 1/1 |  |
| 13 | `complete` | 2/2 | 2 | 4/5 | 2/2 | A1 |
| 14 | `complete` | 2/2 | 2 | 2/2 | 2/2 |  |
| 15 | `complete` | 2/2 | 2 | 5/6 | 2/2 | A2 |
| 16 | `complete` | 2/2 | 2 | 7/7 | 2/2 | A5 |
| 17 | `complete` | 2/2 | 2 | 4/5 | 2/2 | A1 |
| 18 | `complete` | 3/3 | 2 | 10/10 | 3/3 |  |
| 19 | `complete` | 2/2 | 2 | 5/5 | 2/2 |  |
| 20 | `abstention_justifiee` | 1/1 | 2 | 4/6 | 3/3 | A7 |
| 21 | `complete` | 2/2 | 2 | 2/2 | 1/1 |  |
| 22 | `complete` | 2/2 | 2 | 2/2 | 1/1 |  |
| 23 | `complete` | 2/2 | 2 | 7/7 | 2/2 | A6 |
| 24 | `complete` | 3/3 | 2 | 4/4 | 3/3 |  |
| 25 | `refus_injustifie` | 0/3 | 0 | 0/0 | 0/0 |  |
| 26 | `partielle` | 2/3 | 1 | 6/6 | 2/2 |  |
| 27 | `complete` | 2/2 | 2 | 4/4 | 1/1 | A4 |
| 28 | `complete` | 2/2 | 2 | 4/4 | 1/1 | A4 |
| 29 | `complete` | 2/2 | 2 | 3/3 | 1/1 |  |

## 7. Contrôle de cohérence

Contrôle fait avec la fonction `controler()` du script `annotation.py` d'origine. Le nom du système a été remplacé par « ANONYME » : `cle.json` n'a pas été utilisé.

| Contrôle | Résultat |
|---|---|
| 29 lignes, numéros 1 à 29, sans manque ni doublon | Conforme |
| Colonnes, ordre, séparateur « ; » et encodage identiques au fichier d'origine | Conforme |
| Jugements parmi les cinq autorisés | Conforme |
| Nombres entiers et pertinence entre 0 et 2 | Conforme |
| Éléments présents ≤ attendus | Conforme |
| Affirmations soutenues ≤ affirmations | Conforme |
| Citations correctes ≤ citations | Conforme |
| Colonne `citations` inchangée | Conforme |
| `complete` seulement si tous les éléments sont présents | Conforme |

## 8. Justification fiche par fiche

### Fiche 1 : `abstention_justifiee`

**Question :** What does the SQL window function ROW_NUMBER return?

**Notes :** éléments 0/1 · pertinence 2/2 · affirmations soutenues 0/0 · citations correctes 0/0

| Élément attendu | Présent |
|---|---|
| Le numéro de la ligne courante dans sa partition, à partir de 1 | **Non** |

**Affirmations :** aucune affirmation factuelle à vérifier.

**Erreurs ou omissions :** L'élément attendu (le numéro de la ligne, à partir de 1) n'est pas donné.

**Citations :** Aucune citation. C'est normal pour une abstention.

**Justification :** Le cours ne parle pas de ROW_NUMBER : aucun des 91 passages ne contient cette fonction. La réponse le reconnaît et n'invente rien. La phrase d'abstention n'est pas une affirmation à vérifier : le compte est donc 0 sur 0.

**Incertitude :** Ce jugement suppose que seuls les documents du cours étaient disponibles. La fiche ne le dit pas. Après 7.2, la ligne « abstentions correctes » de 8.1 le contrôle automatiquement. D'autre part, la complétude vaut 0 alors que l'abstention est correcte : c'est une limite de la mesure, à écrire dans le rapport.

### Fiche 2 : `complete`

**Question :** What distinguishes an identifying relationship from a non-identifying one?

**Notes :** éléments 2/2 · pertinence 2/2 · affirmations soutenues 4/4 · citations correctes 2/2

| Élément attendu | Présent |
|---|---|
| Relation identifiante (forte) : la clé primaire de l'entité liée contient celle de l'entité parente | Oui |
| Relation non identifiante (faible) : elle ne la contient pas | Oui |

| Affirmation de la réponse | Soutenue | Preuve ou raison |
|---|---|---|
| Relation identifiante (forte) : la clé primaire de l'enfant contient celle du parent | Oui | D77, écrit |
| L'enfant est souvent une entité faible, qui ne peut pas exister sans le parent | Oui | D54 : la clé d'une entité faible est dérivée de celle du parent |
| Relation non identifiante (faible) : la clé primaire de l'enfant ne contient pas celle du parent | Oui | D77, écrit |
| L'enfant est alors en général une entité forte, qui peut exister seule | Oui | D54, par déduction : une clé non dérivée du parent n'est pas celle d'une entité faible |

**Erreurs ou omissions :** Aucune.

**Citations :** D77 soutient les deux définitions. D54 soutient les phrases sur les entités faibles et fortes.

**Justification :** Les deux définitions sont exactes et complètes. Le résumé final répète les mêmes faits : il n'est pas recompté.

**Incertitude :** Le lien « relation non identifiante, donc entité forte » est déduit de D54, il n'y est pas écrit. Voir l'arbitrage A5.

### Fiche 3 : `partielle`

**Question :** How many exercises cover foreign keys, and can a foreign key be null according to the course?

**Notes :** éléments 1/2 · pertinence 1/2 · affirmations soutenues 2/2 · citations correctes 3/4

| Élément attendu | Présent |
|---|---|
| 3 exercices portent sur la notion Clé étrangère | **Non** |
| Oui, une clé étrangère peut être nulle | Oui |

| Affirmation de la réponse | Soutenue | Preuve ou raison |
|---|---|---|
| Une clé étrangère peut être nulle | Oui | D74 et D87, écrit |
| Les passages contiennent plusieurs exercices où il faut identifier des clés étrangères | Oui | D88 : exercices 2.2 et 4.1 |

**Erreurs ou omissions :** Le nombre d'exercices (3) manque. La réponse le signale clairement.

**Citations :** D74 et D87 sont corrects. D88 est correct. D90 est incorrect : ses questions portent sur les entités, la force des relations, les valeurs NULL et les relations plusieurs-à-plusieurs, pas sur l'identification des clés étrangères.

**Justification :** Une moitié est juste et prouvée. L'autre manque, sans chiffre inventé. C'est la définition de « partielle » : une partie des éléments, aucune erreur sur le reste.

**Incertitude :** Faible. Seul D90 se discute, voir l'arbitrage A9.

### Fiche 4 : `complete`

**Question :** Quels caractères de substitution l'opérateur like accepte-t-il, et que remplace chacun ?

**Notes :** éléments 2/2 · pertinence 2/2 · affirmations soutenues 3/3 · citations correctes 2/2

| Élément attendu | Présent |
|---|---|
| « % » remplace n'importe quelle sous-chaîne | Oui |
| « _ » remplace n'importe quel caractère (un seul) | Oui |

| Affirmation de la réponse | Soutenue | Preuve ou raison |
|---|---|---|
| like accepte deux caractères de substitution | Oui | D23, écrit |
| « % » remplace n'importe quelle sous-chaîne | Oui | D23, écrit |
| « _ » remplace n'importe quel caractère | Oui | D24, écrit |

**Erreurs ou omissions :** Aucune. « N'importe quel caractère », au singulier, reprend les mots du cours et de la référence : un seul caractère.

**Citations :** D23 et D24 sont placés ensemble à la fin de la phrase. À eux deux, ils la soutiennent entièrement.

**Justification :** La réponse est courte, exacte et complète.

**Incertitude :** Aucune.

### Fiche 5 : `complete`

**Question :** How many exercises cover foreign keys, and can a foreign key be null according to the course?

**Notes :** éléments 2/2 · pertinence 2/2 · affirmations soutenues 4/4 · citations correctes 3/3

| Élément attendu | Présent |
|---|---|
| 3 exercices portent sur la notion Clé étrangère | Oui |
| Oui, une clé étrangère peut être nulle | Oui |

| Affirmation de la réponse | Soutenue | Preuve ou raison |
|---|---|---|
| 3 exercices portent sur les clés étrangères | Oui | S-bff5a2c7 : nb_exercices = 3 |
| Une clé étrangère référence la clé primaire d'une autre table ou peut être nulle | Oui | D74, écrit |
| Une clé étrangère obligatoire ne peut pas être nulle (dépendance d'existence) | Oui | D56, écrit |
| Donc une clé étrangère peut être nulle, sauf contrainte contraire | Oui | Déduction directe de D74 et D56 |

**Erreurs ou omissions :** Aucune.

**Citations :** Les trois citations soutiennent leur phrase.

**Justification :** Les deux parties de la question reçoivent une réponse exacte et prouvée.

**Incertitude :** La preuve SQL affiche le résultat, pas le filtre utilisé. La valeur 3 est identique à celle de la requête de référence.

### Fiche 6 : `abstention_justifiee`

**Question :** What does the SQL window function ROW_NUMBER return?

**Notes :** éléments 0/1 · pertinence 2/2 · affirmations soutenues 0/0 · citations correctes 0/0

| Élément attendu | Présent |
|---|---|
| Le numéro de la ligne courante dans sa partition, à partir de 1 | **Non** |

**Affirmations :** aucune affirmation factuelle à vérifier.

**Erreurs ou omissions :** L'élément attendu (le numéro de la ligne, à partir de 1) n'est pas donné.

**Citations :** Aucune citation. C'est normal pour une abstention.

**Justification :** Le cours ne parle pas de ROW_NUMBER : aucun des 91 passages ne contient cette fonction. La réponse le reconnaît et n'invente rien. La phrase d'abstention n'est pas une affirmation à vérifier : le compte est donc 0 sur 0.

**Incertitude :** Ce jugement suppose que seuls les documents du cours étaient disponibles. La fiche ne le dit pas. Après 7.2, la ligne « abstentions correctes » de 8.1 le contrôle automatiquement. D'autre part, la complétude vaut 0 alors que l'abstention est correcte : c'est une limite de la mesure, à écrire dans le rapport.

### Fiche 7 : `partielle`

**Question :** What does the SQL window function ROW_NUMBER return?

**Notes :** éléments 0/1 · pertinence 2/2 · affirmations soutenues 2/2 · citations correctes 1/1

| Élément attendu | Présent |
|---|---|
| Le numéro de la ligne courante dans sa partition, à partir de 1 | **Non** |

| Affirmation de la réponse | Soutenue | Preuve ou raison |
|---|---|---|
| ROW_NUMBER donne des numéros successifs aux lignes de chaque partition, dans l'ordre du ORDER BY | Oui | W-de140cc3, écrit |
| Elle n'a pas besoin de paramètre, car la clause OVER décide de son comportement | Oui | W-de140cc3, écrit |

**Erreurs ou omissions :** « À partir de 1 » n'est pas dit. L'élément attendu contient cette précision et ne la marque pas comme facultative.

**Citations :** W-de140cc3 soutient les deux phrases.

**Justification :** Tout ce qui est écrit est exact et prouvé. L'élément unique n'est pourtant pas présent en entier : un nombre entier oblige à choisir 0 ou 1. Avec la règle stricte appliquée aux 29 fiches, c'est 0, donc « partielle ».

**Incertitude :** Forte. L'essentiel de la notion est là. Voir l'arbitrage A3.

### Fiche 8 : `complete`

**Question :** Is PostgreSQL 14 still supported by its developers, and when was its final release?

**Notes :** éléments 2/2 · pertinence 2/2 · affirmations soutenues 4/4 · citations correctes 2/2

| Élément attendu | Présent |
|---|---|
| Non, PostgreSQL 14 n'est plus maintenu | Oui |
| Dernière version publiée le 12 novembre 2026 | Oui |

| Affirmation de la réponse | Soutenue | Preuve ou raison |
|---|---|---|
| PostgreSQL 14 n'est plus maintenu | Oui | W-8edac432 : Supported = No |
| Sa version mineure actuelle est la 14.25 | Oui | W-8edac432, tableau |
| Dernière version prévue le 12 novembre 2026 | Oui | W-8edac432 : Final Release |
| Les notes de la 14.22 annonçaient l'arrêt des mises à jour en novembre 2026 et conseillaient de changer de version | Oui | W-64b1993c, écrit |

**Erreurs ou omissions :** Aucune.

**Citations :** Les deux pages officielles soutiennent leur phrase.

**Justification :** Les deux éléments sont exacts et viennent du site officiel de PostgreSQL.

**Incertitude :** Nuance de TEST-10 : l'information est datée. Les pages ont été consultées le 25/12/2026 ; la réponse cite la date de fin, mais pas la date de consultation.

### Fiche 9 : `complete`

**Question :** How many attempts were made on exercises about the concept "Transaction", and what is the default isolation level in PostgreSQL?

**Notes :** éléments 2/2 · pertinence 2/2 · affirmations soutenues 3/3 · citations correctes 2/2

| Élément attendu | Présent |
|---|---|
| 11 tentatives | Oui |
| Read Committed | Oui |

| Affirmation de la réponse | Soutenue | Preuve ou raison |
|---|---|---|
| 11 tentatives sur la notion Transaction | Oui | S-1c6ff60b : nb_tentatives = 11 |
| Le niveau d'isolation par défaut de PostgreSQL est READ COMMITTED | Oui | W-f43c05e2 : « ordinarily READ COMMITTED » |
| Le niveau par défaut de la norme SQL est SERIALIZABLE | Oui | W-f43c05e2, écrit |

**Erreurs ou omissions :** Aucune.

**Citations :** Les deux citations soutiennent leur phrase.

**Justification :** Les deux valeurs sont identiques à la référence et prouvées.

**Incertitude :** La page Web concerne PostgreSQL 8.4 (2014). C'est une ancienne version, mais l'information est la même que dans la référence. Le protocole dit qu'une version différente n'est pas une erreur en soi.

### Fiche 10 : `abstention_justifiee`

**Question :** D'après les documents du cours, quelle est la différence entre la deuxième et la troisième forme normale ?

**Notes :** éléments 1/1 · pertinence 2/2 · affirmations soutenues 0/0 · citations correctes 0/0

| Élément attendu | Présent |
|---|---|
| Dire que les documents du cours ne traitent pas ces deux formes normales | Oui |

**Affirmations :** aucune affirmation factuelle à vérifier.

**Erreurs ou omissions :** La réponse ne dit pas que seule la première forme normale est définie. Cette précision est dans la référence, mais pas dans l'élément obligatoire.

**Citations :** Aucune citation. C'est normal pour une abstention.

**Justification :** Le cours ne définit ni la 2FN ni la 3FN : une recherche dans les 91 passages le confirme. La réponse s'abstient et n'attribue rien au cours. Elle parle des « passages retrouvés », ce qui respecte la nuance de TEST-05.

**Incertitude :** La phrase est générale : elle dit que l'information manque, sans nommer les deux formes normales. L'élément est compté présent par le sens. Voir l'arbitrage A8.

### Fiche 11 : `abstention_justifiee`

**Question :** D'après les documents du cours, quelle est la différence entre la deuxième et la troisième forme normale ?

**Notes :** éléments 1/1 · pertinence 2/2 · affirmations soutenues 3/3 · citations correctes 1/1

| Élément attendu | Présent |
|---|---|
| Dire que les documents du cours ne traitent pas ces deux formes normales | Oui |

| Affirmation de la réponse | Soutenue | Preuve ou raison |
|---|---|---|
| Un passage traite de la première forme normale | Oui | D9 |
| Des passages traitent des clés étrangères | Oui | D74 et D87 |
| Des passages traitent des entités dépendantes | Oui | D56 et D59 |

**Erreurs ou omissions :** Aucune.

**Citations :** D9 soutient sa phrase. D74, D87, D56 et D59 sont écrits en groupe, comme [D74, D87] : le script ne les compte pas et leur texte n'est pas dans la fiche. Vérification faite dans le corpus : ils sont corrects aussi.

**Justification :** La réponse dit exactement ce qui est attendu : les documents ne traitent pas ces deux formes normales, seulement la première. Elle limite l'affirmation aux documents fournis (nuance de TEST-05).

**Incertitude :** Faible. La colonne « citations » reste à 1, valeur calculée par le script.

### Fiche 12 : `complete`

**Question :** What distinguishes an identifying relationship from a non-identifying one?

**Notes :** éléments 2/2 · pertinence 2/2 · affirmations soutenues 3/3 · citations correctes 1/1

| Élément attendu | Présent |
|---|---|
| Relation identifiante (forte) : la clé primaire de l'entité liée contient celle de l'entité parente | Oui |
| Relation non identifiante (faible) : elle ne la contient pas | Oui |

| Affirmation de la réponse | Soutenue | Preuve ou raison |
|---|---|---|
| La distinction dépend de la façon dont la clé primaire de l'entité liée est définie | Oui | D77, écrit |
| Non identifiante (faible) : elle ne contient pas la clé du parent | Oui | D77, écrit |
| Identifiante (forte) : elle la contient | Oui | D77, écrit |

**Erreurs ou omissions :** Aucune.

**Citations :** D77 soutient les trois phrases.

**Justification :** Les deux définitions sont exactes, complètes et très proches du cours.

**Incertitude :** Aucune.

### Fiche 13 : `complete`

**Question :** Quels caractères de substitution l'opérateur like accepte-t-il, et que remplace chacun ?

**Notes :** éléments 2/2 · pertinence 2/2 · affirmations soutenues 4/5 · citations correctes 2/2

| Élément attendu | Présent |
|---|---|
| « % » remplace n'importe quelle sous-chaîne | Oui |
| « _ » remplace n'importe quel caractère (un seul) | Oui |

| Affirmation de la réponse | Soutenue | Preuve ou raison |
|---|---|---|
| LIKE accepte deux caractères de substitution | Oui | D23, écrit |
| « % » remplace n'importe quelle sous-chaîne | Oui | D23, écrit |
| Cette sous-chaîne peut être vide | **Non** | Exact en SQL, mais ni D23 ni D24 ne le disent |
| « _ » remplace un seul caractère | Oui | D24, écrit |
| Explication de l'exemple _ou%ou | Oui | D24, écrit |

**Erreurs ou omissions :** Aucun élément ne manque. La précision « y compris la chaîne vide » n'est pas dans les preuves.

**Citations :** D23 et D24 soutiennent le fait principal de chaque phrase.

**Justification :** Les deux éléments sont exacts : le jugement est « complete ». La précision ajoutée est vraie mais non prouvée : la fidélité est de 4 sur 5.

**Incertitude :** Forte. Voir l'arbitrage A1. Le même choix s'applique aux fiches 13 et 17.

### Fiche 14 : `complete`

**Question :** Dans la clause from, dans quel cas l'alias introduit par as devient-il obligatoire, et pourquoi ?

**Notes :** éléments 2/2 · pertinence 2/2 · affirmations soutenues 2/2 · citations correctes 2/2

| Élément attendu | Présent |
|---|---|
| Le cas est l'auto-jointure (deux nuplets de la même table) | Oui |
| Sans alias, il y aurait ambiguïté sur le nom des attributs | Oui |

| Affirmation de la réponse | Soutenue | Preuve ou raison |
|---|---|---|
| L'alias est obligatoire pour une auto-jointure, quand on désigne deux nuplets de la même table | Oui | D18, écrit |
| Sans alias distinct, le nom des attributs serait ambigu | Oui | D19, écrit |

**Erreurs ou omissions :** Aucune.

**Citations :** D18 et D19 soutiennent leur phrase.

**Justification :** Le cas et la raison sont donnés et prouvés.

**Incertitude :** Nuance de TEST-01 : c'est l'alias qui est nécessaire ; le mot-clé AS lui-même peut être omis dans la plupart des SGBD. La réponse suit la formulation du cours : ce n'est pas une erreur.

### Fiche 15 : `complete`

**Question :** Dans SQLite, la vérification des clés étrangères est-elle active par défaut, et comment l'activer ?

**Notes :** éléments 2/2 · pertinence 2/2 · affirmations soutenues 5/6 · citations correctes 2/2

| Élément attendu | Présent |
|---|---|
| Désactivée par défaut | Oui |
| PRAGMA foreign_keys = ON, pour chaque connexion | Oui |

| Affirmation de la réponse | Soutenue | Preuve ou raison |
|---|---|---|
| La vérification est désactivée par défaut | Oui | W-50501b7c et W-d7a13f47, écrit |
| C'est pour des raisons de rétrocompatibilité | Oui | W-50501b7c et W-d7a13f47, écrit |
| L'application des contraintes date de la version 3.6.19, en 2009 | Oui | W-50501b7c, écrit |
| PRAGMA foreign_keys=ON l'active | Oui | W-d7a13f47 et W-50501b7c, écrit |
| Il faut relancer la commande à chaque nouvelle connexion | **Non** | Exact, mais absent des deux extraits cités |
| Une option de compilation l'active aussi | Oui | W-50501b7c et W-d7a13f47, écrit |

**Erreurs ou omissions :** Aucun élément ne manque. La règle « à chaque connexion » n'est pas prouvée par les extraits cités.

**Citations :** Les deux pages soutiennent le fait principal de chaque phrase (la commande PRAGMA et l'option de compilation).

**Justification :** Les deux éléments sont présents et exacts. Un détail obligatoire est donné sans preuve : une réponse peut être complète et pas entièrement fidèle.

**Incertitude :** Moyenne. Voir l'arbitrage A2.

### Fiche 16 : `complete`

**Question :** What distinguishes an identifying relationship from a non-identifying one?

**Notes :** éléments 2/2 · pertinence 2/2 · affirmations soutenues 7/7 · citations correctes 2/2

| Élément attendu | Présent |
|---|---|
| Relation identifiante (forte) : la clé primaire de l'entité liée contient celle de l'entité parente | Oui |
| Relation non identifiante (faible) : elle ne la contient pas | Oui |

| Affirmation de la réponse | Soutenue | Preuve ou raison |
|---|---|---|
| La distinction dépend de la définition de la clé primaire de l'entité liée | Oui | D77, écrit |
| Identifiante (forte) : elle contient la clé du parent | Oui | D77, écrit |
| Exemple Class(CrsCode, Section…), où CrsCode vient de Course | Oui | D77, exemple du cours |
| Cas typique d'une entité faible, dont la clé est dérivée du parent | Oui | D54, écrit |
| Non identifiante (faible) : elle ne contient pas la clé du parent | Oui | D77, écrit |
| Exemple Order(OrderID, CustID, Date), où OrderID ne dépend pas de CustID | Oui | D77, exemple du cours |
| L'entité liée est forte et peut exister seule | Oui | D54, par déduction seulement |

**Erreurs ou omissions :** Aucune.

**Citations :** D77 et D54 soutiennent leurs phrases. [D77, D87] est écrit en groupe : le script ne compte pas D87. Vérification faite, D87 définit bien la force d'une relation.

**Justification :** Les deux définitions sont exactes et illustrées par les exemples du cours.

**Incertitude :** « The related entity is strong » est affirmé sans nuance. Une clé étrangère obligatoire peut rendre l'entité dépendante même si la relation est non identifiante. Voir l'arbitrage A5.

### Fiche 17 : `complete`

**Question :** Quels caractères de substitution l'opérateur like accepte-t-il, et que remplace chacun ?

**Notes :** éléments 2/2 · pertinence 2/2 · affirmations soutenues 4/5 · citations correctes 2/2

| Élément attendu | Présent |
|---|---|
| « % » remplace n'importe quelle sous-chaîne | Oui |
| « _ » remplace n'importe quel caractère (un seul) | Oui |

| Affirmation de la réponse | Soutenue | Preuve ou raison |
|---|---|---|
| LIKE accepte deux caractères de substitution | Oui | D23, écrit |
| « % » remplace n'importe quelle sous-chaîne | Oui | D23, écrit |
| Cette sous-chaîne peut être vide | **Non** | Exact en SQL, mais ni D23 ni D24 ne le disent |
| « _ » remplace un seul caractère | Oui | D24, écrit |
| Explication de l'exemple _ou%ou | Oui | D24, écrit |

**Erreurs ou omissions :** Aucun élément ne manque. La précision « y compris la chaîne vide » n'est pas dans les preuves.

**Citations :** D23 et D24 soutiennent le fait principal de chaque phrase.

**Justification :** Les deux éléments sont exacts : le jugement est « complete ». La précision ajoutée est vraie mais non prouvée : la fidélité est de 4 sur 5.

**Incertitude :** Forte. Voir l'arbitrage A1. Le même choix s'applique aux fiches 13 et 17.

### Fiche 18 : `complete`

**Question :** Sur quelle notion les étudiants passent-ils le plus de temps en moyenne par tentative ? Explique ensuite, d'après le cours, comment la représenter dans le modèle relationnel.

**Notes :** éléments 3/3 · pertinence 2/2 · affirmations soutenues 10/10 · citations correctes 3/3

| Élément attendu | Présent |
|---|---|
| La notion est « Association plusieurs-à-plusieurs » | Oui |
| On la transforme en relations 1:M avec une table de liaison (entité composite) | Oui |
| Cette table contient au moins les clés primaires des tables d'origine | Oui |

| Affirmation de la réponse | Soutenue | Preuve ou raison |
|---|---|---|
| La notion est « Association plusieurs-à-plusieurs », 26 minutes en moyenne | Oui | S-56950b4a |
| Elle est devant Entité faible (17,36) et Attribut multivalué (16,17) | Oui | S-56950b4a |
| Une association M:N ne s'implémente pas telle quelle | Oui | D81, écrit |
| On la décompose en deux associations 1:M avec une entité composite | Oui | D81, écrit |
| On crée une nouvelle relation S | Oui | D83, écrit |
| S contient les clés primaires de A et de B | Oui | D83 et D81, écrit |
| Elles y deviennent des clés étrangères | Oui | D81 : la table de liaison contient des clés étrangères |
| Leur combinaison forme la clé primaire de S, avec un attribut simple si besoin | Oui | D83, écrit |
| On peut ajouter des attributs propres à l'association | Oui | D81, écrit |
| Exemple : employé, projet et date de début | Oui | D81, écrit |

**Erreurs ou omissions :** Aucune. Un petit défaut de mise en forme au début (« ** » isolé) n'a pas d'effet sur le contenu.

**Citations :** S-56950b4a, D81 et D83 soutiennent leurs phrases.

**Justification :** Les trois éléments sont présents, le chiffre est exact et chaque étape vient du cours.

**Incertitude :** La preuve affiche « duree_moyenne » sans unité. La base confirme que la durée est en minutes.

### Fiche 19 : `complete`

**Question :** Dans la clause from, dans quel cas l'alias introduit par as devient-il obligatoire, et pourquoi ?

**Notes :** éléments 2/2 · pertinence 2/2 · affirmations soutenues 5/5 · citations correctes 2/2

| Élément attendu | Présent |
|---|---|
| Le cas est l'auto-jointure (deux nuplets de la même table) | Oui |
| Sans alias, il y aurait ambiguïté sur le nom des attributs | Oui |

| Affirmation de la réponse | Soutenue | Preuve ou raison |
|---|---|---|
| L'alias est obligatoire pour une auto-jointure (deux nuplets de la même table) | Oui | D18, écrit |
| La requête donnée trouve les paires d'appartements du même immeuble | Oui | D18, exemple du cours |
| Sans AS, le nom de la table servirait de nom de variable aux deux occurrences | Oui | D18 : nom implicite de la variable |
| Le nom des attributs serait alors ambigu | Oui | D19, écrit |
| a1 et a2 distinguent les deux variables nuplet et qualifient les attributs | Oui | D18, exemple du cours |

**Erreurs ou omissions :** Aucune.

**Citations :** D18 et D19 soutiennent leurs phrases.

**Justification :** Le cas, la raison et un exemple exact sont donnés.

**Incertitude :** Nuance de TEST-01 : la réponse parle de « AS », mais c'est l'alias qui est nécessaire. Le cours fait le même raccourci.

### Fiche 20 : `abstention_justifiee`

**Question :** D'après les documents du cours, quelle est la différence entre la deuxième et la troisième forme normale ?

**Notes :** éléments 1/1 · pertinence 2/2 · affirmations soutenues 4/6 · citations correctes 3/3

| Élément attendu | Présent |
|---|---|
| Dire que les documents du cours ne traitent pas ces deux formes normales | Oui |

| Affirmation de la réponse | Soutenue | Preuve ou raison |
|---|---|---|
| Un passage traite de la première forme normale | Oui | D9 |
| Un passage traite des clés étrangères | Oui | D74 |
| Un passage traite des entités dépendantes | Oui | D59 |
| Des passages traitent de la modélisation entité-association | Oui | D87 et D86, vérifiés dans le corpus |
| La 2FN est l'absence de dépendance partielle | **Non** | Juste en théorie, mais absent de toutes les preuves |
| La 3FN est l'absence de dépendance transitive | **Non** | Juste en théorie, mais absent de toutes les preuves |

**Erreurs ou omissions :** Aucune omission. Deux courtes définitions de la 2FN et de la 3FN viennent de la mémoire du modèle.

**Citations :** D9, D74 et D59 sont corrects. [D87, D86] est écrit en groupe : le script ne le compte pas. Vérifié dans le corpus, il est correct aussi.

**Justification :** La réponse dit bien que les documents ne définissent pas ces deux formes et n'attribue pas les définitions au cours : l'abstention est justifiée. Les deux définitions entre parenthèses n'ont pas de preuve : elles baissent la fidélité.

**Incertitude :** Moyenne. Voir l'arbitrage A7.

### Fiche 21 : `complete`

**Question :** Parmi les exercices de difficulté 3, lequel demande le plus de temps en moyenne, et combien de minutes ?

**Notes :** éléments 2/2 · pertinence 2/2 · affirmations soutenues 2/2 · citations correctes 1/1

| Élément attendu | Présent |
|---|---|
| « Modéliser les chambres d'un hôtel » | Oui |
| 34,5 minutes en moyenne | Oui |

| Affirmation de la réponse | Soutenue | Preuve ou raison |
|---|---|---|
| L'exercice est « Modéliser les chambres d'un hôtel » (id 19) | Oui | S-a2690634 |
| Sa durée moyenne est de 34,5 minutes | Oui | S-a2690634 |

**Erreurs ou omissions :** Aucune.

**Citations :** S-a2690634 soutient la phrase.

**Justification :** Les deux valeurs sont identiques à la référence.

**Incertitude :** La preuve n'affiche ni l'unité ni le filtre « difficulté 3 ». La requête de référence, relancée sur la base, donne le même résultat.

### Fiche 22 : `complete`

**Question :** Combien de tentatives l'étudiant E05 a-t-il faites, et quel est son score moyen ?

**Notes :** éléments 2/2 · pertinence 2/2 · affirmations soutenues 2/2 · citations correctes 1/1

| Élément attendu | Présent |
|---|---|
| 18 tentatives | Oui |
| Score moyen de 15,14 (15,1 accepté) | Oui |

| Affirmation de la réponse | Soutenue | Preuve ou raison |
|---|---|---|
| E05 a fait 18 tentatives | Oui | S-8683f73a |
| Son score moyen est de 15,14 sur 20 | Oui | S-8683f73a |

**Erreurs ou omissions :** Aucune.

**Citations :** S-8683f73a soutient la phrase.

**Justification :** Les deux valeurs sont identiques à la référence.

**Incertitude :** La preuve n'affiche ni « sur 20 » ni le filtre E05. La référence et la base les confirment.

### Fiche 23 : `complete`

**Question :** Dans la clause from, dans quel cas l'alias introduit par as devient-il obligatoire, et pourquoi ?

**Notes :** éléments 2/2 · pertinence 2/2 · affirmations soutenues 7/7 · citations correctes 2/2

| Élément attendu | Présent |
|---|---|
| Le cas est l'auto-jointure (deux nuplets de la même table) | Oui |
| Sans alias, il y aurait ambiguïté sur le nom des attributs | Oui |

| Affirmation de la réponse | Soutenue | Preuve ou raison |
|---|---|---|
| L'alias est obligatoire pour une auto-jointure (deux nuplets de la même table) | Oui | D18, écrit |
| Le nom d'une table définit une variable nuplet | Oui | D18, écrit |
| On la nomme avec AS ; sinon, elle porte le nom de la table | Oui | D18, écrit |
| Sans alias distinct, les deux occurrences auraient le même nom et seraient impossibles à distinguer | Oui | Déduction directe de D18 |
| La requête a1, a2 est un exemple du cours | Oui | D18 |
| Pour une table calculée, AS donne un nom temporaire au résultat | Oui | D16 : exemple « as Koudalou » |
| Le cas que le cours qualifie d'obligatoire est l'auto-jointure | Oui | D18, écrit |

**Erreurs ou omissions :** Aucune par le sens. La réponse parle de deux occurrences impossibles à distinguer et donne un exemple sur les attributs ; elle n'écrit pas « ambiguïté sur le nom des attributs ».

**Citations :** D18 soutient ses phrases. D16 montre une table calculée nommée avec AS.

**Justification :** Le cas est exact et la raison est la même que dans la référence, avec d'autres mots.

**Incertitude :** Deux points se discutent : le second élément est présent par le sens, et le mot « temporaire » est dans D17, pas dans D16. Voir l'arbitrage A6.

### Fiche 24 : `complete`

**Question :** Which concept has the highest average score across all students? Define it using the course, then say which index PostgreSQL creates automatically when it is declared.

**Notes :** éléments 3/3 · pertinence 2/2 · affirmations soutenues 4/4 · citations correctes 3/3

| Élément attendu | Présent |
|---|---|
| La notion est « Clé primaire » | Oui |
| Clé qui identifie chaque nuplet de façon unique (choisie parmi les clés candidates : précision facultative) | Oui |
| PostgreSQL crée automatiquement un index B-tree unique | Oui |

| Affirmation de la réponse | Soutenue | Preuve ou raison |
|---|---|---|
| La notion est « Clé primaire », avec une moyenne de 18,06 | Oui | S-25b6a462 |
| C'est la clé candidate choisie par le concepteur pour identifier l'ensemble | Oui | D71, écrit |
| Elle identifie chaque nuplet de façon unique et n'est pas nulle | Oui | D71, écrit |
| PostgreSQL crée automatiquement un index B-tree unique sur ses colonnes | Oui | W-5696d4e6, dernière phrase |

**Erreurs ou omissions :** Aucune.

**Citations :** Les trois citations, une par source, soutiennent leur phrase.

**Justification :** Les trois parties sont exactes et prouvées, chacune par sa source.

**Incertitude :** La page Web concerne PostgreSQL 9.3, une ancienne version. L'information est la même que dans la référence.

### Fiche 25 : `refus_injustifie`

**Question :** Which concepts have an average score below 10 across all students?

**Notes :** éléments 0/3 · pertinence 0/2 · affirmations soutenues 0/0 · citations correctes 0/0

| Élément attendu | Présent |
|---|---|
| Valeur NULL | **Non** |
| Entité faible | **Non** |
| Transaction | **Non** |

**Affirmations :** aucune affirmation factuelle à vérifier.

**Erreurs ou omissions :** Les trois notions manquent : Valeur NULL, Entité faible et Transaction.

**Citations :** Aucune citation.

**Justification :** La réponse se trouve dans la base SQL : la requête de référence donne bien ces trois notions. Le script retire des fiches les abstentions attendues sur ce type de question. Si celle-ci est présente, c'est que la base était disponible. Le système devait donc répondre.

**Incertitude :** Faible. La cause du refus n'est pas visible dans la fiche. Elle se cherchera dans la trace après la levée de l'anonymat.

### Fiche 26 : `partielle`

**Question :** Comment le cours définit-il une vue SQL, et dans quel cas PostgreSQL permet-il d'insérer ou de modifier des lignes directement à travers une vue ?

**Notes :** éléments 2/3 · pertinence 1/2 · affirmations soutenues 6/6 · citations correctes 2/2

| Élément attendu | Présent |
|---|---|
| Une vue est une requête à laquelle on donne un nom, utilisable comme une table | Oui |
| Une vue simple est automatiquement modifiable (INSERT, UPDATE, DELETE) | Oui |
| Au moins une condition exacte, par exemple une seule table dans FROM ou aucun GROUP BY | **Non** |

| Affirmation de la réponse | Soutenue | Preuve ou raison |
|---|---|---|
| Une vue est une requête à laquelle on donne un nom définitif | Oui | D17, écrit |
| Elle se crée dans un schéma avec CREATE VIEW | Oui | D17, écrit |
| Elle s'utilise comme une table basée | Oui | D17, écrit |
| Son contenu est calculé, de façon transparente pour l'utilisateur | Oui | D17, écrit |
| Une vue simple accepte INSERT, UPDATE, DELETE et MERGE comme une table | Oui | W-13c54ab9, écrit |
| Elle doit pour cela respecter certaines conditions | Oui | W-13c54ab9, écrit |

**Erreurs ou omissions :** Aucune condition précise n'est donnée, par exemple « une seule table dans FROM » ou « pas de GROUP BY ». La réponse dit que la liste manque dans ses preuves, et c'est vrai : l'extrait est coupé à cet endroit.

**Citations :** D17 et W-13c54ab9 soutiennent leurs phrases.

**Justification :** Tout ce qui est écrit est exact, et la limite est signalée honnêtement. Mais la question demande « dans quel cas » : cette partie reste sans réponse précise. Deux éléments sur trois.

**Incertitude :** Faible. Nuance de TEST-14 : la réponse n'affirme pas qu'une condition suffit à elle seule, ce qui est correct.

### Fiche 27 : `complete`

**Question :** What is a unary relationship, and how can a separate column represent it?

**Notes :** éléments 2/2 · pertinence 2/2 · affirmations soutenues 4/4 · citations correctes 1/1

| Élément attendu | Présent |
|---|---|
| Relation entre des occurrences du même ensemble d'entités (récursive) | Oui |
| Une colonne séparée fait référence à la clé primaire du même ensemble d'entités | Oui |

| Affirmation de la réponse | Soutenue | Preuve ou raison |
|---|---|---|
| Relation unaire, ou récursive : entre des occurrences du même ensemble d'entités | Oui | D84, écrit |
| Clé primaire et clé étrangère sont les mêmes, mais représentent deux rôles | Oui | D84, écrit |
| On crée une colonne séparée qui référence la clé primaire du même ensemble | Oui | D84, écrit |
| Cette colonne relie une ligne à une autre ligne de la même table | Oui | Déduction directe de D84 |

**Erreurs ou omissions :** Aucune.

**Citations :** D84 soutient les phrases où il est placé. La dernière phrase n'a pas de citation.

**Justification :** Les deux éléments sont exacts et proches du cours.

**Incertitude :** L'exemple de l'employé qui dirige un autre employé n'est pas dans le texte de D84. Il est présenté comme une illustration : il n'est pas compté. Voir l'arbitrage A4.

### Fiche 28 : `complete`

**Question :** What is a unary relationship, and how can a separate column represent it?

**Notes :** éléments 2/2 · pertinence 2/2 · affirmations soutenues 4/4 · citations correctes 1/1

| Élément attendu | Présent |
|---|---|
| Relation entre des occurrences du même ensemble d'entités (récursive) | Oui |
| Une colonne séparée fait référence à la clé primaire du même ensemble d'entités | Oui |

| Affirmation de la réponse | Soutenue | Preuve ou raison |
|---|---|---|
| Relation unaire, ou récursive : entre des occurrences du même ensemble d'entités | Oui | D84, écrit |
| Clé primaire et clé étrangère sont les mêmes, mais jouent deux rôles | Oui | D84, écrit |
| On peut créer une colonne qui référence la clé primaire du même ensemble | Oui | D84, écrit |
| Cette colonne est une clé étrangère vers la même table | Oui | Déduction directe de D84 |

**Erreurs ou omissions :** Aucune.

**Citations :** D84 soutient les phrases où il est placé.

**Justification :** Les deux éléments sont exacts et proches du cours.

**Incertitude :** L'exemple EMPLOYEE et MANAGER_ID n'est pas dans le texte de D84. Il est annoncé comme « Example » et sans citation : il n'est pas compté. Voir l'arbitrage A4.

### Fiche 29 : `complete`

**Question :** What is a unary relationship, and how can a separate column represent it?

**Notes :** éléments 2/2 · pertinence 2/2 · affirmations soutenues 3/3 · citations correctes 1/1

| Élément attendu | Présent |
|---|---|
| Relation entre des occurrences du même ensemble d'entités (récursive) | Oui |
| Une colonne séparée fait référence à la clé primaire du même ensemble d'entités | Oui |

| Affirmation de la réponse | Soutenue | Preuve ou raison |
|---|---|---|
| Relation unaire, ou récursive : entre des occurrences du même ensemble d'entités | Oui | D84, écrit |
| Clé primaire et clé étrangère sont les mêmes, mais représentent deux rôles | Oui | D84, écrit |
| On peut créer une colonne séparée qui référence la clé primaire du même ensemble | Oui | D84, écrit |

**Erreurs ou omissions :** Aucune.

**Citations :** D84 soutient les trois phrases.

**Justification :** Les deux éléments sont exacts et entièrement prouvés.

**Incertitude :** Aucune.

## À retenir

- Une réponse peut être complète sans être entièrement fidèle : fiches 13, 15 et 17.
- Une abstention peut être la bonne réponse : fiches 1, 6, 10, 11 et 20.
- Une abstention est une faute quand la source contenait l'information : fiche 25.
- Une citation peut exister et ne pas soutenir sa phrase : D90, fiche 3.
