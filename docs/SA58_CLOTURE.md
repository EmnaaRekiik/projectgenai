# SA-58 : ce qui reste avant de clore

## Résultats finaux de l'évaluation (13 décembre, modèle `qwen3.5:4b`, corpus fictif de 19 passages)

Notes sur 2 par réponse, lues à la main contre le corpus (`evaluation/results/rag/`, colonnes `note_exactitude_0_2`).

| Lot | Questions avec réponse | Réponses notées 2 | Refus corrects |
|---|---|---|---|
| 30 questions de départ (glossaire construit dessus : optimiste) | 24 | 22 à 24 selon le lot | 6 sur 6 |
| 15 questions inédites (derja et arabizi, sans mot du glossaire) | 13 | 10 à 11 | 2 sur 2 |

Le modèle n'est pas déterministe : deux lots identiques diffèrent d'une ou deux réponses. 3 passages (23 sur 26 sur les inédites)
et 5 passages (22 sur 26) ne se distinguent pas statistiquement ; 3 est retenu parce que les passages classés 4 et 5 apportent
surtout du bruit (mélange admission / équivalence, informations hors sujet) et que le bon passage est presque toujours dans les 3 premiers.

Réglages retenus : seuil de recherche 0,30 (à 0,40, l'arabizi valide était refusé), 3 passages envoyés au modèle,
traduction française des questions arabizi pour la recherche (`rag_rewrite_arabizi`), refus détecté dans la première phrase
de la réponse (aucune source affichée), nouvelle génération si un alphabet étranger (cyrillique, chinois) apparaît dans la réponse.

Limites connues, non corrigées :
- H11 (« remboursement du dossier » en arabizi) est refusée alors que l'information existe : refus prudent mais inutile.
- Le mélange admission / équivalence revient par intermittence (H06, H12) : à traiter à l'indexation, en séparant les documents par type de procédure.
- L'arabe du modèle 4B reste maladroit par endroits (accord, choix de verbes, mots latins laissés dans la phrase) : relecture par un natif nécessaire,
  et un modèle plus grand donnerait probablement mieux.
- Un nom d'établissement inventé est apparu une fois (« معهد التميز ») : risque propre au petit modèle.

État au 9 décembre : l'évaluation complète (30 questions, modèle `qwen3.5:4b`) donne 23 réponses sur 24 correctes,
1 partielle (Q23), 6 refus sur 6, aucun timeout. Ces chiffres viennent d'un corpus fictif de 19 passages et d'un
glossaire construit à partir des mêmes questions : ils sont **probablement optimistes** pour la derja et l'arabizi.

## 1. Relecture de l'arabe par un locuteur natif

- Fichiers : `evaluation/rag/relecture_arabe.csv` (8 réponses : Q15 à Q21 et N05) et
  `evaluation/rag/relecture_glossaire.csv` (les mots derja et arabizi du glossaire de recherche).
- Pour chaque ligne, la personne indique : correct / maladroit / faux, et propose la correction.
- Points déjà repérés : verbe incorrect en Q18 (« تُدفّعت »), tournure « يُشكل دورة الهندسة ثلاث سنوات ».
- Fait quand : toutes les lignes sont remplies ; les mots faux du glossaire sont corrigés dans `app/rag/query.py`.

## 2. Questions inédites

- Fichier : `evaluation/rag/questions_holdout.jsonl` (15 questions : 8 derja, 7 arabizi, 3 sans réponse possible).
  Aucune ne contient un mot du glossaire (vérifié par un test). Elles ont été écrites par Claude, pas par un
  locuteur natif : **faire corriger ou réécrire les formulations** avant de s'y fier.
- Lancer :
  ```powershell
  python scripts/rag_eval.py --questions evaluation/rag/questions_holdout.jsonl
  python scripts/rag_answer_eval.py --model qwen3.5:4b --timeout 240 --questions evaluation/rag/questions_holdout.jsonl
  ```
- Lecture : si la recherche retrouve nettement moins de passages que sur les 24 questions de départ, le glossaire était
  sur-ajusté. Il faut alors l'élargir avec des questions réelles d'étudiants, pas avec des questions écrites pour le test.
- Fait quand : les résultats sont notés (colonne `note_exactitude_0_2`) et comparés aux 30 premières questions.

## 3. Contenu réel publié

- Condition : des documents réels en statut PUBLISHED et indexés (ingestion d'Emna : SA-41 à SA-50).
- À faire à ce moment-là : écrire 30 questions sur ces documents avec la personne qui les connaît (admission,
  frais, calendrier), puis adapter `rag_eval.py` pour interroger l'établissement réel au lieu de l'établissement
  de test RAGEVAL. Cette adaptation n'est pas faite.
- Seuils proposés : au moins 90 % de réponses notées 2, 100 % de refus corrects sur les questions sans réponse,
  aucun chiffre, date ou montant faux.

## 4. Contrat avec Emna

- Fichier : `docs/SPRINT2_CONTRAT.md` (mis à jour : signatures réelles, modèle bge-m3, migration 0012).
- À décider à deux : signatures de la section 3 (paramètre `embedder`, pas de `commit` dans `index_version`),
  stockage des fichiers, worker séparé ou non, documents de test communs, date des premiers documents réels.
- Fait quand : les cases de la section 6 sont cochées par les deux.
