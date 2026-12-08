$ErrorActionPreference = 'Stop'
Set-Location (Resolve-Path (Join-Path $PSScriptRoot '..'))
$r=Invoke-RestMethod -Uri 'http://127.0.0.1:8003/api/v1/health/ready'
if ($r.status -ne 'ready') { throw 'Start the isolated final API first.' }
# This command only reads role grants; never runs tests against your real database.
docker compose -p smartcampus-sprint1-final exec -T api python -m app.db.verify_final_permissions
if ($LASTEXITCODE -ne 0) { throw 'Runtime privilege verification failed.' }
docker compose -p smartcampus-s1-disposable-tests -f compose.test.yaml up -d --wait db
if ($LASTEXITCODE -ne 0) { throw 'Disposable test database failed.' }
try {
    docker compose -p smartcampus-s1-disposable-tests -f compose.test.yaml build tests
    if ($LASTEXITCODE -ne 0) { throw 'Test image build failed.' }
    docker compose -p smartcampus-s1-disposable-tests -f compose.test.yaml run --rm tests
    if ($LASTEXITCODE -ne 0) { throw 'Regression suite failed. Do not mark Sprint 1 accepted.' }
    # PostgreSQL backup/restore test on disposable data only.
    docker compose -p smartcampus-s1-disposable-tests -f compose.test.yaml exec -T db sh -ec 'pg_dump -U test_owner -Fc smartcampus_test -f /tmp/check.dump; createdb -U test_owner smartcampus_restore_check; pg_restore -U test_owner --exit-on-error -d smartcampus_restore_check /tmp/check.dump; psql -U test_owner -d smartcampus_restore_check -v ON_ERROR_STOP=1 -c "SELECT version_num FROM alembic_version"; dropdb -U test_owner smartcampus_restore_check; rm /tmp/check.dump'
    if ($LASTEXITCODE -ne 0) { throw 'Disposable backup/restore failed.' }
} finally {
    docker compose -p smartcampus-s1-disposable-tests -f compose.test.yaml down
}
Write-Host 'PASS: PostgreSQL regression and disposable backup/restore checks.' -ForegroundColor Green
Write-Host 'Remaining gates: actual live LLM demo, SMTP delivery, official catalogue and human evaluation.'
