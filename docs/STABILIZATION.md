# SmartCampus AI — Sprint 1 stabilization (local acceptance candidate)

Base: `EmnaaRekiik/projectgenai`, main at `3594a88be7ffcfdb8602b5280bf9084f31de1c4b` (migration 0011).

This is a new, independently initialized environment. It does not modify the source repository, the existing Sprint 1 data, the private Sprint 2 folder, or GitHub. The private RAG migration `0012_rag_vectors` and this migration `0012_s1_stabilization` have the same parent: they must be integrated through a reviewed migration merge/rebase before using both in one database. Never copy one migration into the other's live directory and run blindly.

## Startup (Windows PowerShell)

1. Extract the package in `D:\SmartCampus_Sprint1_Stabilization_Addon`.
2. Ensure `D:\projectgenai-main` contains the unchanged pinned source, including app, migrations, evaluation, tests, docs, scripts and `.github`.
3. Run `python .\install_final.py "D:\projectgenai-main" "D:\SmartCampus_Sprint1_Final"` from the add-on folder. Destination must not exist. The installer uses a temporary staging folder and stops on mismatched anchors. It does not copy .git, .env, archived evaluation/results, caches or databases. Random secrets are generated for the new stack.
4. Start Docker Desktop and Ollama. `ollama list` must show `qwen3.5:4b` (otherwise `ollama pull qwen3.5:4b`).
5. `cd D:\SmartCampus_Sprint1_Final`; `Set-ExecutionPolicy -Scope Process Bypass`; `.\scripts\start_final.ps1`.
6. `.\scripts\bootstrap_admin.ps1` once. Existing administrators from other environments are not imported.
7. `.\scripts\validate_final.ps1`. Stop on error. Read the output; the test database is disposable and has no host port. No test suite runs against the live Sprint 1 database.
8. `docker compose -p smartcampus-sprint1-final exec api python -m app.llm.demo_stabilization` before configuring SMTP. This uses real Ollama and temporary identities, and tries to remove only those identities afterward. Review the actual text, not just HTTP success. If a temporary account remains after an interrupted demo, delete it using its own candidate session or via a reviewed maintenance operation.
9. `.\scripts\evaluate_llm.ps1 -Validate`; `.\scripts\evaluate_llm.ps1` for a small smoke; `.\scripts\evaluate_llm.ps1 -All` for the full dataset. These scripts use port 8003; the full experiment can take substantial time and must be manually reviewed.

Swagger: http://127.0.0.1:8003/docs. PostgreSQL host port 55434. Compose project `smartcampus-sprint1-final`. DB service and API should be healthy; migrate must have exited with code 0; retention should be running. Expected head: `0012_s1_stabilization`.

## Changes by phase

| Phase | Implemented in package | Acceptance evidence still required |
|---|---|---|
| Catalogue | Programme edits invalidate approval; separate immutable-on-patch `is_demo` classification; explicit public `demo=true` scope; verified/date-aware visibility; reserved demo source refused in official scope; detail approval reset; detail deletion conflicts map to 409 | Fresh actual Postgres suite; authorized staff supply real content and verify sources |
| Database | New database owner, migrator, API, retention roles; one-shot migration service; runtime lacks DDL/superuser; retention receives select/delete on cleanup tables only; upgraded health check checks ORM tables/columns and revision | Role verification, migrations, schema consistency, backup/restore on disposable Postgres |
| Auth | Existing Argon2id, opaque tokens, RBAC retained; staff login throttling; registration separates email delivery from account creation; CORS restricted to local frontend on port 3000 | Fresh regression suite; real SMTP with a mailbox you control |
| Conversation | New authenticated conversation creation and chat; existing consent-based visitor claim preserved; locked leases, atomic turns, owner checks, re-authentication after inference, bounded messages; retains existing visitor lifecycle | Candidate continuation, ownership, timeout recovery tests and real Qwen demo |
| LLM | Official-only context; bounded keyword ranking and verified catalogue details; per-IP chat throttling; single-process two-slot inference limit; existing provider, output checks and history | Real Qwen smoke, performance testing on intended hardware, review language/grounding |
| Evaluation | Fix blind-review overwrite protection and CLI force forwarding, backups for CSV/key, multiline CSV handling; include evaluation tests in pytest discovery | Full suite; run model evaluation and independent human scoring |
| Integration | Start and validate scripts, isolated DB, contract snapshot regenerated, code formatting/lint gate, disposable restore exercise, local backup command | Run all checks and review changes in API contract |

## API changes

- `GET /api/v1/programs?demo=true`, `GET /api/v1/programs/{id}?demo=true` and public detail lists with `demo=true` show only demo records. Default scope is official-only. `is_demo` is chosen when creating a programme; normal patch cannot change it. Existing demo seed records are classified on migration. Use `seed_demo.ps1 -Publish -NoStaff` locally to create visibly fictional test content if necessary; the normal chatbot never receives these rows as official knowledge. Staff API can inspect both scopes. The old demonstration-seed tests now explicitly request the demo scope.
- PATCH of a previously verified programme with changed substantive fields clears the timestamp and, for a published programme, returns it to DRAFT even if the same request attempted to republish. Publish again in a second explicit request with source and a new verification timestamp. Detail records similarly lose verification; they remain invisible until freshly verified. Actual evidence is a staff attestation, not an automatic proof of official authority.
- Candidate registration returns `verification_delivery` as `sent`, `not_configured` or `delivery_failed`. Account still exists on email failure. Candidate can authenticate and call resend. Do not interpret account registration as verified identity.
- `POST /api/v1/candidates/me/conversations` (candidate bearer; no body) creates a new saved conversation. `POST /api/v1/candidates/me/conversations/{conversation_id}/chat` (candidate bearer; body `{"content":"..."}`) continues it. Existing `/claim`, read and delete endpoints remain. The anonymous chat stays separate.
- Rate limit defaults: staff login 60/hour/client; visitor chat and candidate chat each 90/hour/client; candidate conversation creation 30/hour/client; candidate conversation limit 400 messages. Fixed-window counters may allow bursts at window boundaries. Two simultaneous generations per API process; this is not a distributed or multi-replica limiter. The default stack is single-worker.
- Local CORS permits only localhost/127.0.0.1 port 3000. A different deployment requires explicit trusted origins and TLS configuration.

## Real email acceptance

SMTP is intentionally disabled by default. After the temporary-identity demo, set SMTP_HOST, SMTP_PORT, SMTP_FROM, SMTP_USERNAME, SMTP_PASSWORD in the new .env using authorized credentials; never paste passwords into chat, screenshots or Git. Recreate only the new API: `docker compose -p smartcampus-sprint1-final up -d --force-recreate api`. Register with an email address YOU control, check delivery, submit token through `POST /api/v1/candidates/verify-email`, verify `email_verified_at`, then test token reuse is rejected. Existing automated tests mock email transport; that does not prove actual delivery. Never send evaluation emails to invented addresses.

## Recovery and acceptance gates

Run `scripts/backup_final.ps1` to create a sensitive database dump of this isolated stack; keep it private. Validation performs backup/restore only in the disposable DB. It is not a migration of data from other environments. A production restoration procedure must be separately tested with its configuration/roles and backups.

Do not report Sprint 1 as 100% accepted until:
- installer, Docker startup, migration and role checks all pass;
- both API and evaluation test directories pass on real PostgreSQL;
- new OpenAPI contract is reviewed (the original snapshot is retained as `docs/openapi_snapshot.before_stabilization.json`);
- real visitor-to-candidate LLM demo passes, actual responses reviewed;
- actual email delivery and one-time token verification pass if required by acceptance scope;
- approved IIT/ISB catalogue data has been imported and reviewed by authorized staff;
- the 72-case evaluation is reviewed by people, multilingual quality and latency acceptance thresholds agreed by the team, and any blocking defects fixed;
- intended workload and concurrency are tested with team-agreed thresholds; local success does not establish production scalability.

No frontend, voice, account recovery, agentic actions, or remaining Sprint 2 features are added here. Dedicated academic-profile workflow and advanced orientation are future work. No new official data, model quality scores, or SMTP credentials are invented. This is an implementation and validation candidate, not an official professor sign-off or a guarantee of zero defects.
