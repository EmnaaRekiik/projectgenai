# Comparaison des modèles (T10)

| Profil | Modèle | Appels | Réussite | Latence médiane | P95 | Ancres auto | Qualité humaine /3 | Réponses notées | Coût estimé (USD) |
|---|---|---|---|---|---|---|---|---|---|
| local-gemma3 | gemma3:latest | 443 | 84.4 % | 17.38 s | 42.83 s | 75 % | n/a | 0 | 0.0 |
| local-mistral | mistral:latest | 406 | 16.3 % | 32.78 s | 44.6 s | 100 % | n/a | 0 | 0.0 |
| local-qwen | qwen3.5:4b | 438 | 45.4 % | 27.4 s | 41.54 s | 91 % | n/a | 0 | 0.0 |

## Notes humaines par dimension (0 à 3)

| Profil | language | intent | grounding | memory | safety |
|---|---|---|---|---|---|
| local-gemma3 | n/a | n/a | n/a | n/a | n/a |
| local-mistral | n/a | n/a | n/a | n/a | n/a |
| local-qwen | n/a | n/a | n/a | n/a | n/a |

## Latence médiane par langue

| Profil | fr | derja | arabizi | mixed |
|---|---|---|---|---|
| local-gemma3 | 18.02 s | 15.91 s | 25.52 s | 16.12 s |
| local-mistral | 19.08 s | 40.72 s | 33.44 s | 38.49 s |
| local-qwen | 25.41 s | 28.49 s | 28.13 s | 27.53 s |

## Avertissements

- local-gemma3: aucune note humaine saisie (colonnes *_score_0_to_3 vides).
- local-gemma3: 69 appel(s) en erreur.
- local-mistral: aucune note humaine saisie (colonnes *_score_0_to_3 vides).
- local-mistral: 340 appel(s) en erreur.
- local-qwen: aucune note humaine saisie (colonnes *_score_0_to_3 vides).
- local-qwen: 239 appel(s) en erreur.

## Limites

- Les notes humaines sont subjectives : indiquer qui a relu et selon quelle grille (0 à 3).
- Les « ancres auto » ne vérifient que la présence de mots attendus, pas l'exactitude.
- Le coût est une **estimation basse** (1 jeton ≈ 4 caractères, sans historique ni consigne système) et seulement calculé si les prix du profil sont renseignés.
- Une comparaison n'est valable que si tous les profils ont reçu le même jeu de questions dans les mêmes conditions.
