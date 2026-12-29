# DB Learning AI — Notebook Guidelines

## 1. Objectif et périmètre

Ce document définit les conventions communes aux notebooks du projet DB Learning AI — Agentic RAG, de P1 à P9. L'objectif est de produire des notebooks pédagogiques, professionnels, reproductibles et faciles à présenter lors de la soutenance.

Les notebooks s'appuient sur le cours Agentic AI, les TP, le cahier des charges, le dossier de passation Koukou_RAG et la stratégie V2 validée. Ils préservent les composants historiques du RAG et les décisions déjà validées.

## 2. Style rédactionnel

- Utiliser un français simple, naturel, précis et concis.
- Conserver les termes techniques anglais pertinents : Tool Calling, Retrieval, Embedding, State, Reflection, Guardrails, Agent Loop, Benchmark, MCP.
- Définir chaque notion technique lors de sa première utilisation.
- Expliquer le pourquoi et le comment de chaque opération.
- Éviter les répétitions, les formulations promotionnelles, les emojis et les références aux conversations ou aux outils de rédaction.
- Ne pas employer les expressions « étudiante », « version corrigée », « version modifiée », « version améliorée » ou « ancien notebook » dans les titres et explications.
- Ne pas inventer de contributions, de résultats ou de provenance. Respecter les règles de déclaration de l'utilisation de l'IA de l'établissement.

## 3. Structure générale d'un notebook

1. Titre : `PX — Nom technique de la phase`.
2. Introduction : contexte, objectif global, lien avec les phases précédentes.
3. Prérequis : fichiers, environnement, dépendances, accès nécessaires.
4. Critères de validation définis avant les tests.
5. Sections techniques numérotées, dans l'ordre d'exécution.
6. Bilan : résultats, critères satisfaits, limites et décisions.
7. Conclusion « À retenir » et transition vers la phase suivante.

## 4. Structure de chaque petite section

Chaque section commence par une cellule Markdown, suivie de cellules de code courtes, puis d'une cellule Markdown d'interprétation.

### Modèle de cellule Markdown avant le code

```markdown
### X.Y — Titre technique

**Objectif**

Indiquer ce que cette étape doit réaliser.

**Rôle**

Expliquer son utilité dans l'architecture ou le protocole expérimental.

**Méthode**

Décrire les opérations, les bibliothèques et les principes utilisés.
```

### Modèle de cellule Markdown après le code

```markdown
**Résultats et interprétation**

Présenter les résultats réellement obtenus, leur signification et leurs limites.
Si le test n'a pas encore été exécuté, l'indiquer explicitement.

**À maîtriser**

- Notion technique essentielle.
- Rôle du composant dans le projet.
- Capacité à expliquer la méthode et à interpréter les résultats.
```

Adapter la longueur des rubriques à la complexité de l'étape. Ne pas créer de sous-sections artificielles.

## 5. Organisation des cellules de code

- Une responsabilité principale par cellule : imports, chemins, chargement, validation, exécution ou analyse.
- Utiliser des noms explicites et des fonctions courtes lorsque cela est pertinent.
- Commenter les opérations importantes en expliquant leur raison, sans paraphraser chaque ligne.
- Préciser les entrées, sorties et effets de bord des scripts externes appelés.
- Réutiliser les modules Python existants ; ne pas dupliquer leur logique dans le notebook.
- Préférer des chemins configurables et vérifier l'existence des fichiers avant leur utilisation.
- Respecter l'ordre des dépendances entre cellules et permettre une reprise sans écraser les résultats validés.
- Afficher des messages d'erreur compréhensibles et des sorties synthétiques.

### Exemple pédagogique — vérification SHA-256

**Objectif :** calculer l'empreinte d'un fichier de référence.

**Rôle :** contrôler l'intégrité des composants réutilisés.

**Méthode :** lire le fichier par blocs et calculer son hash SHA-256.

```python
import hashlib
from pathlib import Path


def calculer_sha256(chemin: Path) -> str:
    """Calcule l'empreinte sans charger tout le fichier en mémoire."""
    empreinte = hashlib.sha256()
    with chemin.open("rb") as fichier:
        for bloc in iter(lambda: fichier.read(65536), b""):
            empreinte.update(bloc)
    return empreinte.hexdigest()
```

**Résultats et interprétation :** la fonction fournit une empreinte à comparer à une référence fiable. Cet exemple seul ne constitue pas un test exécuté.

**À maîtriser :** SHA-256, intégrité, comparaison d'empreintes et reproductibilité.

## 6. Sécurité et configuration

- Utiliser les secrets Colab ou les variables d'environnement pour les clés API.
- Ne jamais afficher, enregistrer ou publier une clé API dans les cellules, sorties, journaux ou archives.
- Exclure les secrets, PDF non publiables et données privées du dépôt public.
- Appliquer les garde-fous adaptés à chaque outil, notamment la lecture seule et les limites de résultats SQL.
- Considérer les résultats des outils comme des données, non comme des instructions à suivre.

## 7. Tests, résultats et reproductibilité

- Définir les critères d'acceptation avant l'expérimentation.
- Exécuter les tests gratuits avant les tests utilisant le LLM.
- Distinguer tests unitaires, intégration, non-régression et benchmark.
- Documenter les versions, configurations, datasets et références utilisés.
- Préserver les résultats historiques et les traces d'exécution.
- Distinguer mesures réelles, estimations, hypothèses et décisions.
- Ne jamais fabriquer de sorties ni supprimer un échec pour améliorer artificiellement un score.
- Présenter les résultats avec des tableaux Markdown ; utiliser des graphiques uniquement s'ils facilitent l'analyse.
- Comparer les systèmes sur des questions communes et dans des conditions comparables.
- Ne pas utiliser le TEST pour ajuster les prompts ou les paramètres.

## 8. Gestion des quotas LLM

- Vérifier les limites RPM, RPD, TPM et TPD disponibles.
- Estimer le coût avant chaque appel et enregistrer la consommation réelle après celui-ci.
- Réserver un budget pour la réponse finale et sa vérification.
- Limiter les itérations, détecter les appels répétitifs et arrêter proprement en cas de budget insuffisant.
- Réutiliser les preuves sauvegardées plutôt que relancer des tests validés sans justification.

## 9. Continuité entre les phases

| Phase | Sujet |
|---|---|
| P1 | Environnement, réutilisation du RAG et validation du Tool Calling |
| P2 | SQL Retrieval |
| P3 | Web Retrieval |
| P4 | Datasets et protocole d'évaluation |
| P5 | Single Agent, State, Reflection et Guardrails |
| P6 | Interface Streamlit |
| P7 | Évaluation et benchmark |
| P8a | Intégration MCP |
| P8b | Multi-Agent, selon les ressources disponibles |
| P9 | Livraison et reproductibilité |

Ne pas reconstruire le corpus, les chunks, les embeddings ou l'index historique sans justification et validation explicites. Ne pas présenter une fonctionnalité prévue comme déjà implémentée.

## 10. Checklist avant validation

- [ ] Objectif global et critères d'acceptation explicites.
- [ ] Chaque petite section contient Objectif, Rôle, Méthode et À maîtriser.
- [ ] Code commenté, séparé en blocs cohérents et syntaxiquement valide.
- [ ] Chemins, dépendances et ordre d'exécution vérifiés.
- [ ] Résultats réels associés aux bonnes cellules ou aux journaux identifiés.
- [ ] Échecs, limites et hypothèses documentés.
- [ ] Aucune clé API ni donnée non publiable exposée.
- [ ] Aucun travail historique validé écrasé.
- [ ] Bilan et section « À retenir » présents.
- [ ] Validation de la phase avant de passer à la suivante.

## 11. Priorité de réalisation

L'échéance est le 27 décembre 2026. La présentation doit rester proportionnée au temps disponible : exigences obligatoires d'abord, MCP ensuite, puis Multi-Agent et autres bonus si les ressources le permettent. La qualité pédagogique ne doit pas entraîner de duplication du code ni de nouvelles expérimentations inutiles.

## 12. Organisation des fichiers et des résultats

Les règles complètes sont dans `PROJECT_STRUCTURE.md`.

### Noms et emplacements

- Dossier permanent : `MyDrive/DB-Learning-Agentic-RAG/`. Le dossier `/content/` est temporaire.
- Notebook : `PX_colab.ipynb`. Documentation : `PX.md`. Résultat : nom commençant par `PX_`.
- Chaque exécution a son dossier `results/PX/run_AAAAMMJJ_HHMMSS/` et son `PX_manifest.json`.
- Les archives sont lues dans `archives/`, les données privées dans `data/`.
- Conserver les noms des fichiers historiques gelés du mini-projet RAG.

### Sauvegarde

- Utiliser `src/agentic/executions.py`. Ne pas écrire de fonction `sauvegarder()` propre à un notebook.
- Ouvrir l'exécution avant tout appel payant : le journal Groq commun est alors relu.
- Placer chaque étape coûteuse dans `with execution.etape("X.Y Titre"):`.
- Ne jamais écraser une exécution précédente. La validation est enregistrée après la décision, pas par le notebook seul.

```python
sys.path.insert(0, str(PROJET / "src"))
from agentic.executions import ouvrir_execution

execution = ouvrir_execution("PX", PROJET, PERMANENT, python=PY)
```

### Dernière section du notebook : « Fichiers produits »

Elle suit la structure habituelle (Objectif, Rôle, Méthode, code, Résultats et interprétation, À maîtriser) et contient un tableau :

| Fichier | Rôle | Emplacement |
|---|---|---|
| `PX_exemple.json` | Ce que le fichier prouve | `results/PX/run_.../` |

### Contrôles à ajouter à la checklist

- [ ] Archives et données lues dans le dossier permanent.
- [ ] Étapes coûteuses protégées par `execution.etape`.
- [ ] Section « Fichiers produits » présente.
- [ ] Aucun fichier attendu manquant dans le manifeste, ou absence expliquée.
