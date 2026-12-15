$ErrorActionPreference = 'Stop'
Set-Location (Resolve-Path (Join-Path $PSScriptRoot '..'))
& (Join-Path $PSScriptRoot 'start_final.ps1')
& (Join-Path $PSScriptRoot 'validate_final.ps1')
# Bootstrap only if there is no staff user yet. The original password prompt is secure.
$count = docker compose -p smartcampus-agentic-local exec -T api python -c "from sqlalchemy import select,func; from app.db.session import get_session_factory; from app.models.staff import StaffUser; db=get_session_factory()(); print(db.scalar(select(func.count()).select_from(StaffUser))); db.close()"
if ($LASTEXITCODE -ne 0) { throw 'Administrator status could not be checked.' }
if (($count | Out-String).Trim() -eq '0') { & (Join-Path $PSScriptRoot 'bootstrap_admin.ps1') }
# Seed only labeled fictional catalogue data (official endpoint remains empty).
docker compose -p smartcampus-agentic-local exec -T api python -m app.db.seed_demo --publish --no-staff
if ($LASTEXITCODE -ne 0) { throw 'Demo seed failed.' }
docker compose -p smartcampus-agentic-local exec -T api python -m app.agent.demo
if ($LASTEXITCODE -ne 0) { throw 'Agent live demo failed; keep existing environment and send terminal error.' }
Write-Host 'PASS: Member 3 local implementation and validation workflow completed.' -ForegroundColor Green
Write-Host 'Swagger: http://127.0.0.1:8004/docs'
Write-Host 'SA-76 real submission/booking remains dependent on Member 4 services. No official data or external service validation is implied.'
