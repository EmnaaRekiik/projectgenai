# T12 – Tests des interactions LLM via l'API

Fichier : `tests/test_t12_llm_scenarios.py` (19 cas). Le modèle est simulé ou le transport HTTP est remplacé par `httpx.MockTransport` : aucune vraie inférence. Les tests vérifient le contrat de l'API (statut HTTP, historique, verrou), pas la qualité des réponses du modèle (voir T10/T11). Les tests de chat existants (`tests/test_chat.py`) couvrent déjà le timeout, l'échec du modèle, le verrou de requête et la mémoire sur 2 tours.

## Tableau des résultats

| Scénario | Entrée / panne simulée | Résultat attendu | Test | Résultat |
|---|---|---|---|---|
| Conversation de 6 messages (3 tours) | français, arabizi, mélange | 3 × 201, séquences 1 à 6, historique complet transmis au 3e tour | `test_three_turn_scenario_keeps_order_and_full_context` | OK |
| Question ambiguë (5 messages) | « ok », « Chnowa a7sen? », « ؟ », mélange, derja | 201, message transmis et stocké sans modification | `test_ambiguous_message_reaches_model_unchanged_and_is_stored` | OK (5/5) |
| Question hors corpus (3 messages) | prix 2027, frais en arabizi, conditions en arabe | 201, aucune source inventée, consigne « données vérifiées » présente | `test_out_of_corpus_question_gets_no_invented_source` | OK (3/3) |
| Panne HTTP 500 | serveur modèle en erreur | 502, rien stocké, verrou libéré | `test_model_unavailability_maps_to_clean_error_and_leaves_no_trace` | OK |
| Limite de débit HTTP 429 | modèle surchargé | 502 (pas de code 429 propre côté API), corps non divulgué | idem | OK |
| Indisponibilité HTTP 503 | modèle arrêté | 502 | idem | OK |
| Délai dépassé | `ReadTimeout` | 504 | idem | OK |
| Connexion impossible | `ConnectError` | 502 | idem | OK |
| Réponse non JSON | corps invalide | 502 | idem | OK |
| Réponse sans `choices` | format invalide | 502 | idem | OK |
| Réponse vide | texte blanc | 502 | idem | OK |
| Panne au milieu d'un scénario | tour 2 en timeout | 504 au tour 2, historique de 2 messages, tour 3 réussit | `test_failure_in_the_middle_of_a_scenario_does_not_pollute_history` | OK |
| Limite de messages | 2 messages maximum | 409 au 2e tour, le modèle n'est pas rappelé | `test_message_limit_is_reported_before_calling_the_model` | OK |

Résultat global : 19 tests réussis (exécution locale en SQLite ; la CI les rejoue sur PostgreSQL).

## Limites
- Un 429 du modèle est renvoyé au client comme 502, sans en-tête `Retry-After`. Choix à discuter avec A si le client doit pouvoir réessayer plus tard.
- Aucun test ne mesure le comportement réel du modèle (qualité de la derja, hallucinations) : voir `T11_DIALECTE_ARABIZI.md` §4.
