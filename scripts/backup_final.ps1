$ErrorActionPreference = 'Stop'
Set-Location (Resolve-Path (Join-Path $PSScriptRoot '..'))
$folder = Join-Path (Get-Location) 'private_backups'
New-Item -ItemType Directory -Force -Path $folder | Out-Null
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss-fff'
$remote = "/tmp/smartcampus-$stamp.dump"
$local = Join-Path $folder "smartcampus-$stamp.dump"
try {
    docker compose -p smartcampus-sprint1-final exec -T db pg_dump -U sc_owner -Fc smartcampus -f $remote
    if ($LASTEXITCODE -ne 0) { throw 'Backup failed.' }
    docker compose -p smartcampus-sprint1-final cp "db:$remote" $local
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $local)) { throw 'Backup copy failed.' }
    Write-Host "Backup saved privately: $local"
} finally {
    docker compose -p smartcampus-sprint1-final exec -T db rm -f $remote | Out-Null
}
