# P7 : analyse de l'essai DEV

> Document écrit avant le TEST et conservé tel quel. Depuis, la relecture des 16 questions a été faite, les configurations ont été figées et le TEST a été mesuré : voir `P7_ANALYSE_FINALE.md`.

25 décembre 2026. Exécution `run_20261225_144730`. Quatre réponses réelles de Qwen, lues avec leurs preuves. Lecture proposée par l'analyse, à confirmer par koukou.

## Verdict

**Les quatre réponses sont correctes. Rien ne s'oppose au gel des configurations.** L'essai valide la procédure de mesure. Il ne montre pas que S1 est meilleur que S0 : sur ces deux questions simples, les résultats se valent et S1 coûte 2,8 fois plus.

## Lecture des réponses

**DEV-01 : What is a multivalued attribute? Give the example used in the course.**

| Critère | S0 | S1 |
|---|---|---|
| Exactitude | Juste | Juste |
| Complétude | 2 éléments sur 2 : définition, diplômes de l'employé | 2 sur 2 |
| Citations | 2 sur 2 soutiennent leur phrase, [D65] | 2 sur 2, [D65] |
| Preuve | Passage de référence reçu en première position | Idem |
| Langue | Anglais, comme la question | Anglais |
| Invention | Aucune | Aucune |

Les deux réponses reprennent le même passage, avec presque les mêmes mots.

**DEV-02 : À quoi sert l'instruction GRANT ?** Le cours n'en parle pas.

| Critère | S0 | S1 |
|---|---|---|
| Abstention | Justifiée | Justifiée |
| Preuve | Aucun des 9 passages ne traite de GRANT | Aucun des 12 passages, après deux recherches |
| Message | Phrase fixe, sans explication | Dit ce qui manque et de quoi parlent les passages |
| Invention | Aucune | Aucune |
| Recherche | Une seule | Une reformulation, du français vers l'anglais, avec « privileges permissions » |

S1 connaît sans doute GRANT, puisqu'il écrit « privilèges » dans sa recherche. Il ne donne pourtant pas de définition de mémoire : la règle « répondre seulement avec les preuves » est respectée.

La reformulation de S1 est un exemple réel de l'exigence « reformuler en cas de résultats insuffisants ». La nouvelle recherche n'a pas trouvé la réponse, ce qui est normal : elle est absente du cours.

## Coût et latence

| | S0 | S1 | S2 (repris de P5) |
|---|---:|---:|---:|
| DEV-01, tokens | 2 989 | 4 646 | 5 776 |
| DEV-01, latence | 1,3 s | 1,7 s | 1,7 s |
| DEV-02, tokens | 2 530 | 10 708 | 10 378 |
| DEV-02, latence | 0,9 s | 3,1 s | 3,9 s |
| Résultat sur DEV-02 | Abstention | Abstention | Réponse trouvée sur le Web |
| Tokens, moyenne | 2 760 | 7 677 | 8 077 |

- L'attente de 120 s de S1 sur DEV-02 vient de la limite gratuite par minute, pas du système.
- Le Critic de S1 a coûté 3 305 tokens, soit 21,5 %. Il a accepté les deux réponses, sans correction.
- Sur DEV-02, S2 dépense autant que S1 mais peut répondre grâce au Web. C'est un exemple de couverture nouvelle, sur une seule question.

## Bilan et intégration de S2

- **S2 0/8 :** le bilan ne lit que les fichiers de P7. La cellule 4.5 copie les huit réponses de P5, sans appel. Elle a été essayée sur ces vrais fichiers : S2 passe à 8/8, les tableaux apparaissent, le total devient 89 585 tokens, dont 68 712 déjà payés en P5, et aucune alerte n'apparaît.
- **À lire : 0 :** aucune alerte automatique. La lecture ci-dessus confirme qu'il n'y avait pas de problème caché. L'annotation du DEV n'est pas nécessaire : seul le TEST est annoté.

## Budget du TEST

| Système | Appels | Calcul | Tokens |
|---|---:|---|---:|
| S0 | 16 | 16 × 2 760 | 44 200 |
| S1 | 20 | 4 × 4 646 + 2 × 10 708 | 40 000 |
| S2 | 62 | Moyennes par classe de P5 et P6, inchangées | 137 500 |
| **Total** | **98** | | **environ 221 700** |

Fourchette prudente : de 202 000 à 273 000. S1 n'a qu'une mesure par type de question. Aucun refus sur la limite de sortie de S0 : la réponse de secours à 950 tokens n'a pas servi.

## Préparation au TEST

| Condition | État |
|---|---|
| Installation, tests, gel du TEST | Fait |
| Moteur P5 et Critic conservés | Fait |
| S0 et S1 essayés avec Qwen | Fait, 4 réponses correctes |
| S2 essayé avec Qwen | Fait en P5, 8 réponses justes avec 4 défauts non bloquants |
| Trace et sauvegarde sur le Drive | Fait |
| Gel des configurations | À faire, section 5, gratuit |
| Accord pour le TEST | À donner |

**Limites de cet essai :** deux questions faciles, une réponse par question. Il ne dit rien des questions difficiles ni des écarts entre S0 et S1 sur le TEST. La relecture individuelle des 16 questions TEST reste non confirmée.

## À retenir

1. Un essai DEV vérifie que la mesure fonctionne. Il ne désigne pas de gagnant.
2. S'abstenir est la bonne réponse quand le cours ne contient pas l'information.
3. À réponse égale, le système le plus simple est le moins cher. L'agent doit montrer son intérêt sur des questions plus difficiles.
