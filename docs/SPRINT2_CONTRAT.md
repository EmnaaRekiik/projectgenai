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
