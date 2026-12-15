# Sprint 2 integration handoff

This branch combines the reviewed `main`, `feature/agentic-orchestration` and
`feature/jerbi-sprint-2` commits. Their existing remote branches are unchanged.

## Integration decisions
- Preserve existing migration IDs; the three migration histories meet at `0017_sprint2_merge`.
- Readiness checks the real merged schema. Migration tests verify the complete connected graph.
- Agent tool `ask_official_documents` reuses Morched's scoped retrieval and citations; no writes.
- Candidate pre-registration and appointments reuse Jerbi's transaction logic and the existing
  explicit confirmation/idempotence mechanism. Existing public API contracts remain available.
- The public React assistant calls the visitor agent endpoint; cited document names persist
  as plain-text references in the existing conversation history. Port 8004 and timeout 270 s.
- PostgreSQL/pgvector, restricted migration/runtime roles and candidate upload storage are retained.

## Validation from this run
- Backend (lint, fresh PostgreSQL migration, schema check, API suite): PASS
- Frontend (npm tests and production build): PASS

## Still outstanding / separate work
- Real official IIT/ISB documents and automatic ingestion worker / staff document management.
- Live Ollama BGE-M3/Qwen evaluation with real published documents (mocked planner in automated tests).
- Candidate chat UI with action-confirmation controls, staff administration placeholders,
  and full dedicated pre-registration/equivalence/appointment/interview screens.
- Complete browser-to-live-model acceptance run, deployment checks with restricted runtime roles,
  and official Jira acceptance criteria. Passing tests do not certify these.
- Review before merging into main; do not force-push or overwrite individual member branches.
- Repository still tracks 4296 node_modules paths from earlier work; clean them in a dedicated review if desired.
