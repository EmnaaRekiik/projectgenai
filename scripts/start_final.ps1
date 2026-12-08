$ErrorActionPreference = 'Stop'
Set-Location (Resolve-Path (Join-Path $PSScriptRoot '..'))
if (-not (Test-Path '.env')) { throw 'Missing isolated .env: rerun the installer into a fresh folder.' }
docker info --format '{{.ServerVersion}}' | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Start Docker Desktop first.' }
# Ruff is executed in a separate tooling container; no database access is needed for formatting.
$root = (Get-Location).Path
docker compose -p smartcampus-agentic-tests -f compose.test.yaml build tests
if ($LASTEXITCODE -ne 0) { throw 'Tooling image build failed.' }
$formatPaths = 'app/core/catalogue_policy.py app/core/config.py app/models/program.py app/models/candidate_data.py app/schemas/program.py app/schemas/candidate.py app/api/routers/programs.py app/api/routers/catalogue_details.py app/api/routers/chat.py app/api/routers/auth.py app/api/routers/candidates.py app/api/routers/candidate_chat.py app/api/routers/health.py app/main.py app/llm/context.py app/llm/limits.py app/llm/demo_stabilization.py app/db/stabilization_grants.py app/db/verify_final_permissions.py app/db/seed_demo.py migrations/versions/0012_s1_stabilization.py evaluation/blind_review.py tests/test_stabilization.py tests/test_catalogue.py tests/test_seed_demo.py app/agent app/api/routers/agent.py app/db/purge_expired.py app/models/__init__.py migrations/versions/0013_agent_member3.py tests/test_agent_member3.py tests/conftest.py tests/test_payment_and_validity.py'
docker compose -p smartcampus-agentic-tests -f compose.test.yaml run --rm --no-deps --volume "${root}:/workspace" tests sh -ec "cd /workspace; ruff format $formatPaths; ruff check --fix $formatPaths; ruff check ."
if ($LASTEXITCODE -ne 0) { throw 'Lint failed. Send the output; do not continue.' }
docker compose -p smartcampus-agentic-local build migrate
if ($LASTEXITCODE -ne 0) { throw 'Build failed.' }
docker compose -p smartcampus-agentic-local up -d
if ($LASTEXITCODE -ne 0) { docker compose -p smartcampus-agentic-local logs --tail=80 migrate; throw 'Startup failed.' }
$ready = $false
for ($i=0; $i -lt 90; $i++) {
    try { $r=Invoke-RestMethod -Uri 'http://127.0.0.1:8004/api/v1/health/ready' -TimeoutSec 5; if ($r.status -eq 'ready') { $ready=$true; break } } catch {}
    Start-Sleep -Seconds 2
}
if (-not $ready) { docker compose -p smartcampus-agentic-local logs --tail=80 api; throw 'API readiness failed.' }
docker compose -p smartcampus-agentic-local exec -T api python -m app.db.seed
if ($LASTEXITCODE -ne 0) { throw 'Seed failed.' }
# Generate the new OpenAPI contract, retaining original snapshot as historical reference.
# Read JSON bytes directly to avoid Windows PowerShell's legacy text decoding.
python -c "import json, pathlib, urllib.request; data = urllib.request.urlopen('http://127.0.0.1:8004/openapi.json', timeout=30).read(); json.loads(data); pathlib.Path('docs/openapi_snapshot.json').write_bytes(data)"
if ($LASTEXITCODE -ne 0) { throw 'OpenAPI snapshot retrieval failed.' }
docker compose -p smartcampus-agentic-local ps -a
Write-Host 'PASS: Sprint 1 stabilization running at http://127.0.0.1:8004/docs' -ForegroundColor Green
