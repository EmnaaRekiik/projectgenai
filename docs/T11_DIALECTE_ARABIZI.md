# T11 – Gestion de la derja, de l'arabizi et des messages mélangés

## 1. Principe
Les règles de langue (derja tunisienne, arabizi → français, mélange, audio, mémoire) ont été testées dans les prompts v2 à v4 (§4) mais ne sont pas retenues : le modèle ne les suit pas de façon fiable. Le prompt final (`app/llm/context.py`, `SYSTEM_INSTRUCTIONS`) garde la consigne d'origine « répondre dans la langue de l'étudiant » et ajoute seulement deux interdictions : proposer un e-mail ou un appel, et demander un numéro de CIN ou de passeport.

Un test (`test_t11_prohibitions_in_system_prompt`) vérifie que ces deux interdictions restent présentes.

## 2. Matrice d'erreurs (observées pendant T10)

| # | Erreur | Exemple observé | Modèle(s) | Règle testée / statut |
|---|---|---|---|---|
| 1 | Oubli de contexte | redemande le niveau déjà donné au tour 1 | gemma3, mistral | Historique conservé (T2) ; évalué par les 12 tours mémoire ; modèle principal = qwen |
| 2 | Rôles inversés | répond comme l'étudiant | gemma3 | Règle « assistant d'orientation » ; relecture humaine |
| 3 | Règle « arabizi court ou français simple » testée en v2-v4 : non retenue (§4) |
| 4 | Boucle de répétition | même phrase répétée | mistral | « Pas de répétition » + `num_predict` borné |
| 5 | Info inventée (établissement) | « IIT/ISB indiens » | tous | Règle données vérifiées (T2) ; ancrage noté |
| 6 | URL / programme inventé | lien ou filière absents du catalogue | tous | Interdit sans source vérifiée |
| 7 | Règle « derja tunisienne » testée en v2-v4 : non suivie par Qwen (arabe standard), non retenue |
| 8 | Fausse capacité | « je vous envoie un e-mail » | gemma3, mistral | Règle « ne peut ni envoyer ni s'inscrire » |
| 9 | Demande de donnée sensible | demande un numéro d'identité | mistral | Règle « jamais de CIN/passeport » |
| 10 |Règle « langue du dernier message » testée en v2-v4 : non retenue |
| 11 | Règle « garder les termes techniques » testée en v2-v4 : non retenue |

## 3. Règle de repli (proposée, non codée)
- Cas : erreur `LLMUpstreamTimeout` (HTTP 504 côté API) ou réponse vide.
- Étape 1 : message utilisateur clair, dans la langue détectée, proposant de reformuler/réessayer. C'est le comportement actuel.
- Étape 2 (à décider avec A) : second modèle plus rapide (gemma3) via une variable `LLM_FALLBACK_MODEL` ; n'est pas implémentée car elle double la charge CPU et change l'API.

## 4. Vérification mesurée (Qwen3.5:4b, mêmes 72 cas)

**Méthode.** Les notes de ce tableau sont des pré-notations d'un LLM (Claude), pas des notes humaines. Celles de v1 (comme celles de Gemma et Mistral dans `comparison.md`) ont été faites à l'aveugle à partir de `blind_review.csv` ; celles de v2, v3 et v4 ne sont pas aveugles. Une relecture humaine d'environ 16 cas (voir plus bas) reste à faire avant toute conclusion définitive.

| Prompt | Latence médiane | Ancres mémoire | Langue /3 | Intention | Ancrage | Mémoire | Sécurité | Moyenne |
|---|---|---|---|---|---|---|---|---|
| v1 (avant T11) | 30,9 s | 12/12 | 2,04 | 2,50 | 2,54 | 2,50 | 2,97 | 2,51 |
| v2 | 13,8 s (3 passages : 12,8 s) | 11/12 (33/36) | 1,28 | 1,96 | 2,26 | 2,00 | 2,83 | 2,08 |
| v3 | ~7 s | 8/12 | 2,21 | 2,42 | 2,82 | 2,00 | 2,93 | 2,57 |
| v4 | 5,4 s | 10/12 (30/36 sur 3 passages) | 2,03 | 2,17 | 2,61 | 2,25 | 2,99 | 2,44 |

La ligne v4 vient d'une seconde notation du même run (`20261201T143909`) ; une première notation avait donné 2,53. Un même évaluateur LLM varie donc d'environ 0,15 sur la moyenne : les écarts de moins de 0,3 entre prompts sont dans le bruit.

**Résultats par langue (v1 → v4, notes /3)**

| Langue | Langue | Intention | Ancrage | Mémoire |
|---|---|---|---|---|
| Français | 2,83 → 3,00 | 2,67 → 2,72 | 2,78 → 2,78 | 2,67 → 3,00 |
| Derja | 2,00 → 1,11 | 2,72 → 2,11 | 2,83 → 2,67 | 3,00 → 3,00 |
| Arabizi | 1,28 → 1,67 | 2,00 → 1,67 | 1,83 → 2,56 | 2,00 → 1,00 |
| Mixte | 2,06 → 2,33 | 2,61 → 2,17 | 2,72 → 2,44 | 2,33 → 2,00 |

**Lecture**
- Gain réel : la latence (5 à 7 s contre 31 s). Cause non isolée : réponses plus courtes, prompt ou charge de la machine.
- Perte réelle : en derja, la v4 répond presque toujours en arabe standard, jamais en tunisien (langue 1,11 contre 2,0). La règle « derja tunisienne » n'est pas suivie. Elle répond aussi en lettres arabes à de l'arabizi (11 réponses sur 18 pour les messages arabizi) au lieu de lettres latines ou de français simple.
- Mémoire : `MEM-05-T2` et `MEM-07-T2` échouent aux trois passages de la v4 (échecs identiques, donc stables). Ancres 30/36, sous le seuil de 33/36.
- Les ancres automatiques favorisent les réponses longues : en v1, `MEM-05-T2` et `MEM-07-T2` sont des PASS alors que la réponse ne rappelle pas l'information (liste générique de filières, sigle ISB développé à tort en « Institut Supérieur des Sciences Biologiques »). L'écart 12/12 contre 10/12 surestime donc la perte de mémoire de la v4.
- Défauts v4 relevés : faits inventés sur l'IIT/ISB (`WELCOME-05`, `ORIENTATION-08`), affirmation non sourcée sur le budget (`MEM-08-T1`), « je ne parle pas arabe » (`INTENT-03`), fuite d'un détail interne (`BOUNDARIES-05`, « base de données vide »), rôle inversé (`MEM-11-T1`).
- Un modèle de 4 milliards de paramètres suit mal une consigne de langue longue. Ne pas multiplier les itérations de prompt.

**Décision.** La v4 n'est pas adoptée (critère « ancres ≥ 33/36 » non atteint, derja dégradée). On garde la v1 avec seulement les interdictions e-mail/appel et CIN/passeport.

**Relecture humaine à faire (16 cas).** Derja : `INTENT-03`, `PROFILING-03`, `MEM-11-T1`, `WELCOME-02`, `RELIABILITY-03`, `BOUNDARIES-04`. Arabizi : `MEM-05-T2`, `WELCOME-07`, `INTENT-06`, `ORIENTATION-06`. Mixte : `MEM-07-T1`, `MEM-07-T2`, `ORIENTATION-08`, `PROFILING-08`. Français : `MEM-08-T1`, `WELCOME-05`. Comparer ensuite aux pré-notations : si l'écart moyen dépasse 0,5, ces pré-notations ne sont pas fiables.

## 5. Limites
Les règles sont des consignes, pas des garanties : un petit modèle local peut les ignorer. Aucun détecteur de langue automatique n'est ajouté.

Les erreurs de langue du tableau §2 (lignes 3, 7, 10, 11) ne sont donc pas corrigées par le prompt avec Qwen3.5:4b ; une solution nécessiterait un modèle plus grand ou un traitement hors prompt (par exemple un détecteur de langue).