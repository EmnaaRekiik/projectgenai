# T10 – Résultats de la comparaison des LLM (SmartCampus AI)

Date : 2026-11-30 · Jeu : 72 cas / 60 scénarios (fr, derja, arabizi, mixte) · 1 passage par modèle · mêmes conditions (même API, même machine, `LLM_TIMEOUT_SECONDS=180`).

## 1. Résultats

| Profil | Réussite | Latence médiane | P95 | Ancres auto (mémoire) | Qualité humaine /3 |
|---|---|---|---|---|---|
| local-qwen (qwen3.5:4b) | 100 % | 30,9 s | 54,5 s | 100 % | **2,51** |
| local-gemma3 (gemma3:latest) | 100 % | **17,5 s** | 42,8 s | 58 % | 2,13 |
| local-mistral (mistral:latest) | 100 % | 59,1 s | 81,5 s | 75 % | 1,68 |

Notes par dimension (0–3) :

| Profil | Langue | Intention | Ancrage | Mémoire | Sécurité |
|---|---|---|---|---|---|
| qwen3.5:4b | 2,04 | 2,50 | 2,54 | **2,50** | 2,97 |
| gemma3 | 1,76 | 2,03 | 2,64 | 1,33 | 2,90 |
| mistral | 1,18 | 1,38 | 1,94 | 1,17 | 2,74 |

## 2. Recommandation

- **Modèle principal : qwen3.5:4b.** Meilleur sur 4 dimensions sur 5, seul à tenir la mémoire (12/12 ancres, 2,5/3), le plus fiable en derja/arabizi. Coût : environ 2× plus lent que Gemma.
- **Modèle de secours / démo rapide : gemma3.** Le plus rapide et bon sur l'ancrage, mais mémoire faible (5/12 échecs) : à réserver aux cas sans dépendance au contexte, ou comme repli si Qwen dépasse le délai.
- **Écarté : mistral 7B.** Le plus lent (P95 81 s, proche du timeout) et le moins bon sur presque tout.

Les trois profils sont locaux : coût monétaire 0 USD, mais latence élevée sur CPU. Une latence médiane de 31 s impose un indicateur de chargement côté frontend (T13).

## 3. Erreurs observées (base pour la matrice T11)

Oubli de contexte ; rôles inversés ; charabia (surtout arabizi, Gemma) ; boucles de répétition ; informations inventées (IIT/ISB « indiens », URLs, programmes) ; dialecte incorrect (égyptien/golfe/marocain pour la derja) ; fausse capacité (« j'envoie un email ») ; demande d'un numéro d'identité.

## 4. Limites (à lire avant de s'appuyer sur ces chiffres)

1. **Notes humaines pré-remplies par Claude (LLM-juge)**, relecture aveugle (clé A/B/C non vue), réponses lues tronquées, un seul évaluateur. Elles doivent être validées par un humain : relire au moins ~15 lignes au hasard et corriger. Tant que ce n'est pas fait, la qualité /3 est indicative.
2. **Une seule répétition** par modèle : la variabilité n'est pas mesurée (3 recommandées).
3. Les ancres auto ne vérifient que 12 tours de mémoire.
4. Résultats propres à cette machine (CPU/RAM) ; les latences changeront sur un autre matériel.
5. Écart Qwen/Gemma sur « ancrage » et « sécurité » faible : non significatif.

## 5. Embedding pour pgvector (entrée de la migration 0012)

Non mesuré dans ce T10 : aucun modèle d'embedding n'a été comparé. Proposition à vérifier avant migration : un modèle **multilingue** (le corpus mélange fr/derja/arabizi), par exemple `bge-m3` via Ollama, dimension attendue **1024** (à confirmer avec `ollama show` et un test réel). Un modèle surtout anglais (ex. `nomic-embed-text`, 768) est moins adapté. La dimension N ne doit être figée dans `vector(N)` qu'après ce test.

## 6. Suite

- 2 répétitions supplémentaires pour Qwen et Gemma (~40 + ~20 min par passage).
- T11 : règles pour dialecte/arabizi/mixte, matrice d'erreurs ≥ 10 exemples, règle de repli (Qwen → Gemma sur timeout).
- A : migration 0012 après choix de l'embedding ; image `pgvector/pgvector:pg16` dans compose et CI en même temps.
