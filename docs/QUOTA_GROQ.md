# Quota Groq commun à P8a et P8b

## 1. Diagnostic

Le journal `results/quota_groq.jsonl` est commun à toutes les phases. Deux compteurs le lisent différemment.

| | P7 | P8a et P8b |
|---|---|---|
| Code | `JournalContinu`, `evaluation/campagne.py` | `JournalQuota`, `src/agentic/budgets.py` |
| Calcul | dette qui diminue de 200 000 tokens et 100 requêtes par jour | somme des appels des 24 dernières heures |
| Marge avant une question | 19 000 tokens, 8 requêtes | P8a : 19 000 et 8 ; P8b, DEV-05 : 20 994 et 16 |
| Identiques | seuil de 90 %, 8 000 tokens et 10 requêtes par minute, enregistrement de chaque appel | |

P7 a consommé 226 131 tokens entre le 25/12 à 16 h et le 26/12 à 12 h (heure de Paris). Le compteur de P7 l'acceptait. Le compteur de P8a voit cette somme au-dessus de son seuil de 180 000 et bloque avant tout appel. Il n'y a pas d'erreur dans les données.

## 2. Ce qui est officiel, mesuré ou supposé

| Information | Nature |
|---|---|
| `qwen/qwen3.8-27b`, offre gratuite : 10 requêtes et 8 000 tokens par minute, 100 requêtes et 200 000 tokens par jour, pour toute l'organisation | officiel |
| `x-ratelimit-*-requests` concerne la journée ; `x-ratelimit-*-tokens` concerne la minute ; `retry-after` n'est envoyé qu'avec un refus 429 | officiel |
| Tokens restants pour la journée | non communiqués dans les en-têtes |
| Moment ou mode de recharge du quota du jour | non documenté dans la page des limites |
| Une requête rendue en 14 min 24 s environ, soit 100 par jour | mesuré dans les en-têtes, décembre 2026 |
| 329 256 tokens acceptés en 24 heures sans refus | mesuré en P7 ; incompatible avec une fenêtre de 24 heures glissantes de 200 000 tokens |
| Recharge continue des tokens | hypothèse, compatible avec ces mesures, non confirmée |

Source officielle : https://console.groq.com/docs/rate-limits (consultée le 26/12/2026).

## 3. Solution

`scripts/lancer_avec_quota.py` lance les scripts d'essais existants avec le compteur choisi. Il importe les deux compteurs et n'en écrit pas un troisième.

- Le compteur prudent reste disponible : `--compteur prudent`. Le compteur doit toujours être choisi explicitement.
- Les deux estimations sont affichées avant et après chaque lancement.
- Les requêtes du jour annoncées par Groq sont lues dans chaque réponse. Le nombre retenu est le plus sévère entre Groq et le compteur local.
- Après un refus 429 avec un délai, un nouveau lancement est refusé tant que le délai n'est pas passé.
- Les appels réels demandent l'option `--autoriser-appels`.
- La marge avant chaque question, le seuil, les limites par minute, l'arrêt sur 429 et la reprise restent ceux des fichiers existants.

## 4. Limites

- Si la recharge continue est fausse, Groq refuse l'appel par un 429 et l'essai s'arrête. Il est alors « non jugé » et sera relancé plus tard.
- Le journal ne voit pas les appels faits hors de ce projet avec le même compte. Les requêtes sont corrigées par les en-têtes dès la première réponse ; les tokens ne le sont pas.
- Pendant un essai, le Drive est mis à jour toutes les 60 secondes et à la fin. Une coupure brutale de Colab peut donc faire perdre au journal les appels de la dernière minute.
- Le message d'arrêt de P8a contient « sur 24 h » même avec le compteur continu : ce texte vient du script d'essais, qui n'est pas modifié.
- Le compteur continu ne crée pas de quota et ne contourne aucune limite de Groq.

## 5. Commandes

```bash
python scripts/lancer_avec_quota.py etat
python scripts/lancer_avec_quota.py lancer --compteur continu --autoriser-appels scripts/essais_p8a.py reel --questions DEV-03 --lancer
python scripts/lancer_avec_quota.py lancer --compteur continu --autoriser-appels scripts/essais_p8b.py reel --groupe etape1
python -m pytest tests/test_quota.py -q
```
