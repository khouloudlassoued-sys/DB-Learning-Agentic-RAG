# P8a — SQL Tool par le protocole MCP

## 1. État

| Élément | État |
|---|---|
| Serveur MCP, client, interface S3 | Implémentés |
| **P8a** | **Validée par koukou le 28/12/2026**, exécution `run_20261225_231426` |
| Tests de P8a : vrai serveur, vraie base SQL, LLM simulé | Exécutés dans Colab : 71 sur 71 |
| Parité entre accès direct et accès MCP | 31 requêtes sur 31 identiques |
| Tests de P1 à P6 et de l'organisation | Exécutés : 404 réussis, 3 ignorés faute de données ou de modèle |
| Page S3 dans Chrome, en simulation | Vérifiée sous Linux |
| Notebook dans Google Colab | Exécuté |
| Windows | Un essai le 29/12, dans l'interface unique (S3), en simulation : serveur MCP et base SQL réels, LLM simulé (section 6) |
| Question réelle avec Qwen | DEV-03 conforme (section 7) |

Aucun fichier de P1 à P6 n'est modifié. S0, S1 et S2 restent donc identiques.

## 2. Ce que demande le cahier des charges

Bonus MCP, un point : « Exposer au moins un outil via un serveur MCP. » Le serveur suffit à l'exigence. P8a va un peu plus loin : l'agent **utilise** réellement l'outil exposé.

## 3. MCP en bref

**MCP** (Model Context Protocol) est un protocole ouvert qui décrit comment une application découvre et appelle des outils fournis par un autre programme.

| Notion | Dans ce projet |
|---|---|
| Serveur | `mcp_serveur/serveur_sql.py`, un programme séparé qui expose `query_sql` |
| Client | `src/agentic/outils/pont_mcp.py`, dans l'application |
| Découverte (`list_tools`) | Le client demande au serveur le nom, la description et le schéma de ses outils |
| Appel (`call_tool`) | Le client envoie la requête SQL et reçoit le texte et les preuves |
| Transport | `stdio` : les messages passent par l'entrée et la sortie standard du serveur |

Sans MCP, l'agent importe une fonction Python. Avec MCP, il dialogue avec un programme indépendant : tout autre client MCP pourrait utiliser le même outil.

## 4. Architecture

![Architecture S3](p8a_architecture.svg)

| Décision | Raison |
|---|---|
| Exposer le SQL Tool | Outil local et déterministe : la parité se vérifie exactement, sans quota |
| Paquet `fastmcp` 4.2.11 | Implémentation reconnue, fondée sur le SDK officiel `mcp` ; déjà dans `requirements.txt` depuis P1 |
| Transport `stdio` | Client et serveur sont sur le même ordinateur : ni port réseau, ni authentification, ni Docker |
| Une seule fonction SQL | Le serveur appelle `execute_sql_readonly()` de P2. Les deux accès ne peuvent pas diverger |
| Pas de retour automatique à l'accès direct | Il cacherait une panne et fausserait S3 |
| Contrat contrôlé à la connexion | La description d'un outil est lue par le LLM. Si elle diffère de celle validée, l'outil est refusé |

**S3** est S2 dont `query_sql` passe par MCP : `avec_sql_mcp(outils, pont)` remplace un seul élément de la liste. Le graphe, les consignes, les limites, le Document Tool et le Web Tool sont les mêmes objets. La fonction conviendra aussi à un agent SQL spécialisé en P8b.

### Limites de temps et pannes

SQLite s'arrête après 1 s, le client MCP après 5 s, le pont après 8 s : la limite la plus proche des données agit en premier.

| Panne | Comportement | Test |
|---|---|---|
| Serveur absent, ou qui ne démarre pas | `ErreurMCP`, message visible dans l'interface | Oui |
| Serveur arrêté pendant l'utilisation | Une seule relance, sans risque car tout est en lecture seule ; puis erreur | Oui |
| Pas de réponse à temps | Erreur, sans relance ; l'appel suivant fonctionne | Oui |
| Réponse hors format | Erreur « réponse invalide » | Oui |
| Outil inattendu, ou description modifiée | Refus avant le premier appel | Oui |

L'agent reçoit ces erreurs comme des observations : il peut continuer avec ses autres sources.

### Sécurité

- Les protections de P2 agissent **dans le serveur**. Les 27 attaques de P2 lui ont été envoyées sur une base contenant une table interdite : toutes refusées, base inchangée.
- Les clés Groq et Tavily ne sont pas transmises au serveur, qui n'en a pas besoin.
- `readOnlyHint` annonce un outil de lecture, mais ce n'est qu'une indication. La protection vient des droits SQLite.
- MCP n'ajoute pas de sécurité par lui-même : il transporte.

## 5. Résultats sans quota

| Mesure | Accès direct | Accès MCP |
|---|---:|---:|
| Requêtes au statut attendu | 31/31 | 31/31 |
| Texte et preuves identiques | — | 31/31 |
| Durée médiane, 100 appels | 1,58 ms | 6,18 ms |
| 95e centile | 2,1 ms | 7,42 ms |
| Démarrage du serveur | — | 1,7 s, une fois par session |

Durées de l'exécution Colab validée ; elles changent selon la machine. Sous Linux, hors de Colab, les médianes étaient de 0,7 ms et 3,6 ms. Quelques millisecondes sont négligeables devant un appel au LLM.

**Intégration.** Le même scénario simulé, avec une erreur SQL puis sa correction, a été joué en S2 et en S3. Le LLM reçoit exactement les mêmes messages, et l'agent donne la même réponse avec les mêmes preuves.

**Conséquence pour le rapport :** S3 n'est pas censé être meilleur que S2. L'apport de MCP est l'**interopérabilité** ; son coût est un processus à gérer et quelques millisecondes.

## 6. Installation et essai sous Windows

Arrêter l'interface avec Ctrl+C, placer `DB-Learning-Agentic-RAG_P8a.zip` dans Téléchargements, puis dans **PowerShell** :

```powershell
cd $HOME
Expand-Archive $HOME\Downloads\DB-Learning-Agentic-RAG_P8a.zip -DestinationPath . -Force
cd DB-Learning-Agentic-RAG
.\.venv\Scripts\python.exe -m pytest tests\test_p8a.py -q
.\.venv\Scripts\python.exe scripts\essais_p8a.py parite
.\.venv\Scripts\python.exe scripts\lancer_interface_mcp.py --simulation
```

Remplacer `$HOME` dans la première ligne si le projet est installé ailleurs. Aucune bibliothèque n'est à installer. La page s'ouvre à l'adresse `http://localhost:8502` ; la barre latérale affiche « SQL via MCP : serveur connecté ». Cliquer sur un exemple qui interroge la base de suivi. Dans ce mode, le LLM, les Documents et le Web sont simulés ; le serveur MCP et la base SQL sont réels.

**Point à surveiller :** sous Windows, la boucle `asyncio` choisie par Streamlit ne sait pas lancer de processus. Le pont en crée une adaptée. Ce cas est prévu dans le code. L'essai de S3 sous Windows, le 29/12, a fonctionné avec une question en simulation. La page séparée `lancer_interface_mcp.py` n'y a pas été essayée.

**Secours :** si la page S3 échoue, montrer `essais_p8a.py parite` et `essais_p8a.py integration` dans le terminal, et garder l'interface habituelle (`lancer_interface.py`).

## 7. Essai réel avec Qwen

Une seule question a été posée, le 28/12/2026 : DEV-03, « How many exercises are there of each type? ».

| Mesure | S2 (P5) | S3 |
|---|---:|---:|
| Contrôle automatique | conforme | conforme |
| Appels au LLM | 3 | 3 |
| Tokens | 3 817 | 3 817 |
| Lignes SQL reçues | — | identiques à S2 |
| Appels MCP | — | 1 |
| Durée, hors attente et chargement | 1,37 s | 1,52 s |

Réponse de S3 : « There are 12 QCM exercises, 11 SQL query exercises, and 7 modeling exercises [S-207109d3]. » La preuve citée est celle reçue par MCP. Le Critic n'a demandé aucune correction.

Une mesure par système ne permet pas de comparer les durées. DEV-05 n'a pas été lancée en S3 : DEV-03 suffit pour C5. Aucune question TEST n'a été posée en S3.

**Quota.** L'essai a été lancé par `scripts/lancer_avec_quota.py`, avec le compteur prudent (24 heures glissantes) ; voir `docs/QUOTA_GROQ.md`, dans l'archive QUOTA. Groq a ensuite indiqué 97 requêtes restantes sur 100 et une recharge complète dans 43 min 12 s, soit 14 min 24 s par requête. Cette valeur est cohérente avec une recharge continue des **requêtes**. Elle ne dit rien des tokens du jour.

```bash
python scripts/essais_p8a.py reel                                   # plan, aucun appel
python scripts/essais_p8a.py reel --questions DEV-03 --lancer       # consomme du quota Groq
python scripts/essais_p8a.py bilan
```

## 8. Critères de validation

| Critère | Condition | Résultat |
|---|---|---|
| C1 | Tests automatiques réussis | Validé : 71/71 |
| C2 | Parité complète, requêtes interdites refusées | Validé : 31/31 |
| C3 | Même graphe et mêmes messages en S2 et S3 | Validé : 5 contrôles sur 5 |
| C4 | Latence mesurée | Validé : section 5 |
| C5 | Une réponse réelle cite une preuve reçue par MCP | Validé : DEV-03 |

## 9. Limites

- Une seule question réelle en S3 montre que l'intégration fonctionne. Elle ne mesure pas une différence de qualité avec S2.
- Qwen ne répond pas toujours de la même façon : une petite différence de tokens entre S2 et S3 ne viendrait pas de MCP.
- Un seul outil est exposé, et un seul appel est traité à la fois. C'est suffisant pour l'agent, qui travaille en séquence.
- `creer_outils(acces_sql="mcp")`, prévu en P5, n'est pas utilisé : le remplacement se fait hors de la fabrique pour ne modifier aucun fichier validé.

## 10. Fichiers

| Fichier | Rôle |
|---|---|
| `mcp_serveur/serveur_sql.py` | Serveur MCP |
| `src/agentic/outils/pont_mcp.py` | Client MCP et adaptateur LangChain |
| `src/app/app_agentic_mcp.py`, `scripts/lancer_interface_mcp.py` | Interface en S3 |
| `scripts/essais_p8a.py` | Parité, latence, intégration, essais réels, bilan |
| `tests/test_p8a.py` | Tests automatiques |
| `notebooks/P8a_colab.ipynb` | Les mêmes étapes dans Google Colab |
| `docs/P8a.md`, `docs/p8a_architecture.svg` | Synthèse et schéma |

## À retenir

- Une seule fonction SQL, deux chemins pour l'appeler.
- Le LLM ne voit aucune différence ; la parité est donc vérifiable sans quota.
- MCP apporte l'interopérabilité, pas la sécurité ni une meilleure réponse.

Références : [spécification MCP](https://modelcontextprotocol.io), [documentation FastMCP](https://gofastmcp.com).
