# Interface : choisir l'architecture

Une seule page Streamlit donne accès aux cinq architectures du projet. S2 est sélectionnée au départ.

| Code | Architecture | Sources | Moteur réutilisé |
|---|---|---|---|
| S0 | RAG classique | Documents | `rag.qa.answer_question`, avec l'appel Groq protégé de P7 |
| S1 | Single Agent, Documents | Documents | Agent de P5, un seul outil |
| S2 | Single Agent, trois sources | Documents, SQL, Web | Agent de P5, comme dans P6 |
| S3 | Single Agent, SQL via MCP | Documents, SQL, Web | Agent de P5 et pont MCP de P8a |
| S4 | Multi-Agent | Documents, SQL, Web | Superviseur et trois spécialistes de P8b |

## 1. Lancer

| Commande | Effet |
|---|---|
| `python scripts/lancer_interface.py` | Systèmes réels, avec le sélecteur. **Consomme du quota à chaque question** |
| `python scripts/lancer_interface.py --simulation` | Même page, sans clé ni quota |
| `python scripts/lancer_interface.py --p6` | Page de P6, sans sélecteur (se combine avec `--simulation`) |
| `python scripts/lancer_interface.py --classique` | Interface du premier projet, inchangée |
| `python scripts/lancer_interface_mcp.py` | Page MCP de P8a, inchangée |

Pour retrouver aussi les fichiers d'origine, extraire de nouveau `DB-Learning-Agentic-RAG_P6.zip` par-dessus le projet.

## 2. Ce qui change à l'écran

- La barre latérale montre les sources, la mémoire et le coût propres à l'architecture choisie.
- Une ligne sous chaque réponse donne l'architecture, les appels au modèle, les tokens, la durée, la vérification et les corrections.
- En S4, le déroulement montre chaque mission confiée, les recherches et les comptes rendus. Un tableau donne les preuves et le coût de chaque agent.
- Chaque architecture garde sa propre conversation et son propre agent. Revenir à une architecture retrouve seulement ses échanges. S0 n'a pas de mémoire.

## 3. Fichiers

| Fichier | Changement |
|---|---|
| `src/app/architectures.py` | Nouveau : catalogue, assemblage des moteurs, adaptateur de S0, réponses simulées de S0, S1 et S4 |
| `tests/test_interface_architectures.py` | Nouveau |
| `docs/INTERFACE_ARCHITECTURES.md`, `docs/captures_interface/` | Nouveaux |
| `src/app/app_agentic.py` | Sélecteur, sources selon l'architecture, bilan, délégations |
| `src/app/affichage_agentic.py` | Phrases et tableaux du Multi-Agent, ligne de bilan |
| `src/app/ressources_agentic.py` | Assemblage de S2 séparé en deux fonctions, pour être réutilisé |
| `scripts/lancer_interface.py` | Option `--p6` |

Aucun moteur, prompt, outil, budget, garde-fou, notebook, jeu de questions ou résultat n'est modifié.

## 4. Vérifications

| Ce qui est vérifié | Réel | Simulé |
|---|---|---|
| Tests de la page | Graphes, contrôles Python, budgets, base SQL, serveur MCP | Modèle, passages du cours, page Web |
| Test d'intégration (S0 et S1) | Le retriever, bge-m3, l'index et le prompt du RAG | Réponses du modèle |
| Navigateur Chrome, sous Linux | Page complète, interruption comprise | Modèle, passages, page Web |
| Essai manuel sous Windows, S3 et S4, une question chacune, nuit du 28 au 29 décembre 2026 | Affichage de la réponse, des sources, de la requête SQL, du déroulement et des mesures ; base SQL ; serveur MCP pour S3 ; délégations pour S4 | Modèle, passages, page Web |

**Aucune question n'a été posée à Groq ou à Tavily depuis cette page avec le sélecteur.** Les essais réels de P5 à P8b portent sur les mêmes moteurs, mais pas sur cette page.

## 5. Limites

- La page avec sélecteur n'a pas été essayée avec les services réels. Sous Windows, S3 et S4 ont été essayées en simulation, avec une question chacune ; S0, S1 et S2 ne l'ont pas été sur cette page.
- En S4, « Interrompre » prend effet quand la mission en cours se termine : jusqu'à trois appels peuvent encore partir.
- En S0, l'attente demandée par Groq après un refus n'affiche pas de compte à rebours.
- L'export JSON contient la conversation de l'architecture affichée, pas les autres.
- Pour comparer deux architectures, il faut poser la question deux fois : chaque question consomme son propre quota.
- La comparaison à l'écran illustre le fonctionnement. Elle ne remplace pas les mesures de P7 et de P8b.
