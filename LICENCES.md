# Licences et attributions

Relevé du 28 décembre 2026. Lecture des textes officiels, sans valeur d'avis juridique.

## 1. Code de ce dépôt

Le code écrit pour ce projet est sous [licence MIT](LICENSE) : il peut être réutilisé, à condition de garder la mention de copyright et le texte de la licence.

**Cette licence couvre seulement notre propre code** : les programmes de `src/`, `scripts/`, `sql/`, `evaluation/`, `mcp_serveur/` et `tests/`, et les cellules de code des notebooks. Elle ne couvre pas :

- les extraits des deux livres, y compris dans les notebooks, les questions d'évaluation et les documents (section 2) ;
- les courtes citations de pages Web (section 3) ;
- les modèles, les services et les bibliothèques (sections 4 et 5).

## 2. Livres du corpus

| Livre | Licence | Obligations |
|---|---|---|
| Philippe Rigaux, *Cours de bases de données. Modèles et langages*, version de septembre 2026, [site du cours](https://rigaux.github.io/sql/) | [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/) | Citer l'auteur, pas d'usage commercial, même licence pour les adaptations |
| Adrienne Watt et Nelson Eng, *Database Design, 2nd Edition*, BCcampus, 2014, [site du livre](https://opentextbc.ca/dbdesign01/) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), sauf mention contraire | Citer les auteurs et indiquer les modifications |

Les chapitres 2, 7 et 8 de Watt et Eng sont dérivés de textes de Nguyen Kim Anh (CC BY 3.0). Mention demandée par le livre : *Download for free from the B.C. Open Collection.*

**Modifications faites dans ce projet :** extraction du texte, suppression des en-têtes et pieds de page, découpage en 91 passages, calcul de vecteurs.

| Élément | Dans le dépôt | Raison |
|---|---|---|
| Livres au format PDF | Non | Choix du projet ; les liens officiels suffisent |
| Passages et index (`rag_runtime.zip`) | Non, lien privé | Choix du projet. Les deux licences permettraient de les partager, à condition de respecter les obligations ci-dessus |
| Courts extraits dans les notebooks et les questions d'évaluation | Oui | Extraits de Rigaux sous CC BY-NC-SA 4.0, extraits de Watt et Eng sous CC BY 4.0 |

## 3. Pages Web consultées

| Source | Règle relevée | Conséquence |
|---|---|---|
| [Manuel MySQL](https://dev.mysql.com/doc/refman/9.7/en/preface.html) | Publication ou distribution interdite sans accord d'Oracle, sauf cas particuliers | Aucun texte de page publié, seulement le lien et le titre |
| [Tavily](https://tavily.com/policy) | Les conditions interdisent de stocker et de redistribuer les résultats de recherche | Les résultats bruts de recherche ne sont pas publiés |

Le dépôt contient donc des résumés chiffrés (`docs/resultats/`), sans le texte des preuves. Les références Web du jeu d'évaluation sont de courtes citations avec leur adresse et leur date de lecture.

## 4. Modèles et services

| Élément | Licence ou conditions |
|---|---|
| BAAI/bge-m3 | MIT, selon la [fiche du modèle](https://huggingface.co/BAAI/bge-m3). Téléchargé par l'utilisateur, non redistribué |
| Qwen 3.8 27B | Apache 2.0, selon la [fiche du modèle](https://huggingface.co/Qwen/Qwen3.8-27B). Utilisé à travers l'API de Groq, avec ses conditions |

## 5. Bibliothèques

Elles sont installées par `pip` et ne sont pas copiées dans le dépôt.

| Bibliothèque | Version | Licence |
|---|---|---|
| streamlit | 1.52.2 | Apache 2.0 |
| chromadb | 1.5.9 | Apache 2.0 |
| sentence-transformers, transformers | 6.3.0, 5.24.1 | Apache 2.0 |
| torch | 2.14.1 | Plusieurs licences permissives (Apache 2.0, BSD, MIT, BSL) |
| numpy | 2.4.6 | BSD-3-Clause et licences compatibles |
| requests | 2.34.2 | Apache 2.0 |
| opentelemetry (trois paquets) | 1.45.2 | Apache 2.0 |
| langchain, langgraph, langchain-groq, langchain-tavily | 1.7.1, 1.3.6, 1.2.1, 0.2.18 | MIT |
| fastmcp | 4.2.11 | Apache 2.0 |
| python-dotenv | 1.2.4 | BSD-3-Clause |
| pytest | 9.2.0 | MIT |

Licences lues dans les paquets installés aux versions de `requirements.txt`.

PyMuPDF et pymupdf4llm (AGPL-3.0) ont servi à préparer le corpus dans le projet précédent. Ce dépôt ne les installe pas et ne les appelle pas.

## 6. Données SQL

Les données de `sql/` sont fictives et générées par un script. Elles ne décrivent aucune personne réelle.
