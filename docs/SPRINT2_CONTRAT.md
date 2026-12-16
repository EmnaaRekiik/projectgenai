# Sprint 2 — Contrat entre A (Membre 2, embeddings et RAG) et B/Emna (Membre 1, documents et ingestion)

Statut : **à valider à deux** (mis à jour le 9 décembre : les fonctions de A existent, voir §3 et §6).

## 1. Ce qui existe déjà (migration 0010, `app/models/document.py`)

Tables : `documents` (statut DRAFT/PUBLISHED/ARCHIVED, établissement, formation), `document_versions`
(version, fichier, sha256, version courante), `document_chunks` (passages : index, contenu, hash,
page, section, modèle d'embedding), `ingestion_jobs` (ADD/UPDATE/DELETE ; PENDING/RUNNING/SUCCEEDED/FAILED ;
tentatives ; verrou de worker). Il n'y a **pas encore** d'API, de service d'extraction, de worker ni de colonne vecteur.

## 2. Répartition du travail sur ces tables

| Élément | Qui | Remarque |
|---|---|---|
| API de gestion des documents (SA-41), stockage des fichiers (SA-42) | Emna | Les tables existent ; reste le stockage disque et les endpoints |
| Extraction PDF/DOCX (SA-44) | Emna | Doit produire des blocs `TextBlock(text, page, section)` |
| Création des tâches `ingestion_jobs` à chaque ajout/modif/retrait (SA-48) | Emna | Un événement par changement |
| Worker qui exécute les tâches (SA-49) | Emna | Appelle les fonctions de A |
| Découpage en passages (SA-45) | A | `app/rag/chunking.py` : `chunk_blocks(blocks) -> list[Passage]` (fait, testé) |
| Embeddings (SA-45) | A | `app/rag/embeddings.py` : `Embedder.embed(textes) -> vecteurs` |
| Colonne vecteur + index (SA-46) | A | Migration 0012, après choix du modèle |
| Recherche filtrée (SA-53) | A | Seuls les documents PUBLISHED, non supprimés, de l'établissement autorisé |
| Relances et mises à jour sans doublon (SA-50) | Emna (logique), A (fonctions) | Voir §4 |

## 3. Les deux interfaces à figer

**Emna fournit à A** (sortie de SA-44) :

```python
from app.rag.chunking import TextBlock
blocks: list[TextBlock]   # TextBlock(text, page: int | None, section: str | None)
```

**A fournit à Emna** (déjà écrit et testé dans `app/rag/indexing.py`) :

```python
index_version(db, embedder, document_version_id, blocks, max_chars=900, overlap_chars=120) -> int
    # nombre de passages créés ; 0 si la version est déjà indexée (idempotent) ; ne fait pas de commit
delete_document_passages(db, document_id) -> int               # retire tous les passages d'un document
replace_version_passages(db, embedder, document_id, new_version_id, blocks) -> int
search_passages(db, embedder, question, institution_id=None, program_id=None, limit=5, min_score=0.0)
```

Changement par rapport à la proposition initiale : `embedder` est un paramètre explicite (`OllamaEmbedder` en production,
`FakeEmbedder` dans les tests du worker). Le worker d'Emna fait le `commit` après chaque appel.
La dimension des vecteurs est **1024** (modèle `bge-m3`, migration 0012).

## 4. Règles communes

1. **Idempotence** : relancer `index_version` sur la même version ne crée aucun doublon. La contrainte
   `uq_document_chunk_index` (version, index) et `content_hash` servent à le vérifier.
2. **Une seule version courante** par document (`uq_document_current_version`). Quand une nouvelle version est publiée,
   les passages de l'ancienne version ne sont plus renvoyés par la recherche.
3. **Visibilité** : la recherche filtre dans la même requête SQL (document PUBLISHED, `deleted_at` nul, version courante).
   Un passage non publié ne doit jamais atteindre le LLM.
4. **Échecs** : le worker marque la tâche FAILED avec un `error_message` (contrainte `ck_ingestion_failed_has_error`) ;
   la relance repart de l'état PENDING et respecte `max_attempts`.
5. **Dimension des embeddings** : fixée une seule fois, après `scripts/compare_embeddings.py`, dans la migration 0012.
   Aucun changement ensuite sans nouvelle migration et ré-indexation complète.
6. **Travail en parallèle** : Emna peut coder le worker avec un faux `index_version` ; A peut coder SA-45/46 avec un texte d'essai.

## 5. Documents de test communs (à choisir ensemble)

- un PDF de programme avec titres et plusieurs pages ;
- un DOCX avec une grille de frais ;
- un PDF illisible (scan sans texte) pour tester le signalement d'erreur.
Ne pas y mettre de données personnelles réelles.

## 6. À valider ensemble

- [ ] Signatures de la section 3 (le paramètre `embedder` et l'absence de `commit` dans `index_version` conviennent-ils au worker ?).
- [ ] Où stocker les fichiers (disque d'abord, comme dans `DECISION_PGVECTOR.md` §6).
- [ ] Conteneur worker séparé ou processus dans l'API (la décision recommande un worker séparé).
- [x] Modèle d'embeddings retenu : `bge-m3`, dimension 1024 (mesuré avec `scripts/compare_embeddings.py`, migration 0012 appliquée).
- [x] Image PostgreSQL pgvector dans `compose.yaml` et la CI, changée dans le même commit que la migration 0012.
- [ ] Documents de test communs (§5) : Emna dépose les 3 fichiers dans `evaluation/rag/` ; A les ajoute au corpus d'évaluation.
- [ ] Date à laquelle des documents réels `PUBLISHED` seront disponibles (condition pour l'évaluation SA-58 sur contenu réel).

## 7. Ajout du 16 décembre : API documents (SA-41/42/48) et règle de changement de version

Routes sous `/api/v1/admin/documents` (voir `app/api/routers/documents.py`) : ajout, liste, lecture, modification,
nouvelle version, publication (`/publish`), retrait (`/unpublish`), suppression logique (`DELETE`), téléchargement.
Chaque changement enregistre une tâche `ingestion_jobs` (`app/documents/jobs.py`) : publication = `ADD`,
nouvelle version d'un document publié = `UPDATE`, retrait ou suppression = `DELETE`. Une même tâche active n'est jamais doublée.

**Règle à valider avec A** : la nouvelle version d'un document **publié** est enregistrée avec `is_current = false`.
Le visiteur continue donc à voir l'ancienne version. Le worker (SA-49), dans **une seule transaction**, appelle
`replace_version_passages(...)` puis met `is_current = true` sur la nouvelle version et `false` sur l'ancienne.
Ainsi aucune période sans réponse et aucun doublon. Pour un document encore brouillon, la nouvelle version est courante tout de suite.

## 8. Worker d'ingestion (SA-49), ajouté le 16 décembre

`python -m app.documents.worker`, conteneur séparé `ingestion-worker` dans `compose.yaml` (comme recommandé en §6).
L'API et le worker partagent le volume `document_files` (fichiers téléversés).

- **Une transaction par tâche** : passages, bascule de version et état de la tâche sont validés ensemble. Un échec ne laisse rien à moitié.
- **L'état réel du document décide** : un `ADD` pour un document dépublié entre-temps est `CANCELLED` ; un `DELETE` pour un document republié aussi.
- **Verrou** : `FOR UPDATE SKIP LOCKED` ; une tâche réservée porte un bail (`WORKER_LEASE_SECONDS`, 600 s). Si le worker meurt, la tâche est reprise ; après `max_attempts` reprises elle passe `FAILED`.
- **Échecs** : fichier illisible (scan, protégé, abîmé) = `FAILED` tout de suite avec la raison. Panne temporaire (Ollama) = `PENDING` avec attente croissante (`WORKER_RETRY_DELAY_SECONDS` x tentative), puis `FAILED` avec la raison à la dernière tentative.
- **Suivi** : `GET /admin/documents/{id}/ingestion` (en attente, en cours, terminé, échoué, tentatives, erreur).
- Reste pour SA-50 : relance manuelle d'une tâche échouée et vérification de cohérence de l'index.

## 9. Relances et vérification de cohérence (SA-50), ajouté le 16 décembre

Routes sous `/api/v1/admin/ingestion` :

| Route | Rôle | Effet |
|---|---|---|
| `GET /jobs?status=FAILED` | lecture | Liste des tâches par état (échouées par défaut), limitée à l'établissement du responsable |
| `POST /jobs/{id}/retry` | édition | Remet **la même tâche** en `PENDING` (tentatives à 0, erreur effacée) : aucune seconde ligne, donc aucun doublon. 409 si la tâche n'est pas `FAILED` ou si une tâche identique est déjà active |
| `GET /consistency` | lecture | Compare documents publiés et index |
| `POST /repair` | édition | Enregistre une tâche `ADD`/`UPDATE`/`DELETE` par problème trouvé. Le worker les exécute avec ses garanties habituelles. Répéter l'appel n'ajoute rien |

Problèmes détectés (`app/documents/consistency.py`) :

- `MISSING_PASSAGES` : document publié dont la version courante n'a aucun passage (et aucune tâche en attente). Le détail donne la dernière erreur connue.
- `INCOMPLETE_EMBEDDINGS` : des passages sans vecteur.
- `STALE_VERSION_PASSAGES` : passages d'une ancienne version.
- `ORPHAN_PASSAGES` : passages d'un document brouillon, retiré ou supprimé.

Un écart **attendu** (tâche en attente ou en cours) n'est pas signalé comme une erreur. La vérification ne modifie jamais l'index elle-même.
