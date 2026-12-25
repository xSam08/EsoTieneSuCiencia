# One-time local storage migration. Without -Apply, only inspect and validate.
[CmdletBinding()]
param([switch]$Apply)
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)

function Invoke-Engine {
    $result = & docker @args
    if ($LASTEXITCODE -ne 0) { throw "Docker failed ($LASTEXITCODE): $($args[0]) $($args[1])" }
    $result
}
function Get-Store([string]$service, [string]$target) {
    $mounts = (Invoke-Engine inspect --format '{{json .Mounts}}' "eso-tiene-su-ciencia-$service") | ConvertFrom-Json
    $m = @($mounts | Where-Object { $_.Destination -eq $target -and $_.Type -eq 'volume' })
    if ($m.Count -ne 1) { throw "Expected a named volume at $target" }
    $m[0].Name
}
function Get-Counts {
    $scripts = Invoke-Engine compose exec -T postgres psql -X -U postgres -d cp_app -Atqc 'SELECT count(*), count(*) FILTER (WHERE id=7) FROM production.scripts'
    $flows = Invoke-Engine compose exec -T postgres psql -X -U postgres -d cp_n8n -Atqc 'SELECT count(*) FROM public.workflow_entity'
    if ($scripts -notmatch '^[0-9]+\|1$' -or $flows -notmatch '^[0-9]+$') { throw 'Missing script 7 or invalid database response.' }
    "Scripts|script 7: $scripts, workflows: $flows"
}
function Start-StackService([string]$service) {
    Invoke-Engine compose up -d --no-deps --no-build --force-recreate --wait --wait-timeout 240 $service
}
function Copy-Store([string]$source, [string]$dest) {
    if (Invoke-Engine ps -q --filter "volume=$source") { throw "Still mounted: $source" }
    $null = Invoke-Engine volume inspect $source
    if ($dest -in @(Invoke-Engine volume ls --format '{{.Name}}')) { throw "Already exists: $dest" }
    Invoke-Engine volume create $dest
    $copy = 'set -eu; test -z "$(ls -A /dst)"; test -n "$(ls -A /src)"; cp -a /src/. /dst/; diff -qr --no-dereference /src /dst; test "$(stat -c %u:%g:%a /src)" = "$(stat -c %u:%g:%a /dst)"'
    $copy | & docker run --rm -i --network none --user 0 --entrypoint sh --mount "type=volume,src=$source,dst=/src,readonly" --mount "type=volume,src=$dest,dst=/dst,volume-nocopy" $image -c "tr -d '\r' | sh -e"
    if ($LASTEXITCODE -ne 0) { throw "Copy or comparison failed: $source" }
}
$override = Join-Path (Get-Location) 'compose.override.yaml'
if ($env:COMPOSE_FILE -or !(Test-Path $override -PathType Leaf)) { throw 'Expected local compose.override.yaml and no COMPOSE_FILE.' }
$pg = Get-Store postgres '/var/lib/postgresql/data'
$n8n = Get-Store n8n '/home/node/.n8n'
$nextPg = 'eso-tiene-su-ciencia_pg_store'
$nextN8n = 'eso-tiene-su-ciencia_automation_store'
$before = Get-Counts
Write-Host $before
if ($pg -eq $nextPg -and $n8n -eq $nextN8n) {
    Write-Host 'Already migrated.'
    return
}
if ($pg -ne 'construyelo-parce_postgres_data' -or $n8n -notin @('construyelo-parce_n8n_data','eso-tiene-su-ciencia_n8n_data')) {
    throw "Unexpected source volumes: $pg, $n8n"
}
$names = @(Invoke-Engine volume ls --format '{{.Name}}')
if ($nextPg -in $names -or $nextN8n -in $names) { throw 'Target already exists. No data overwritten.' }
$cfg = (Invoke-Engine compose config --format json | Out-String) | ConvertFrom-Json
if ($cfg.name -ne 'eso-tiene-su-ciencia' -or $cfg.volumes.postgres_data.name -ne $pg -or $cfg.volumes.n8n_data.name -ne $n8n) {
    throw 'Compose configuration differs from active mounts.'
}
$original = [IO.File]::ReadAllBytes($override)
$yaml = @'
services:
  postgres:
    volumes:
      - pg_store:/var/lib/postgresql/data
  n8n:
    volumes:
      - automation_store:/home/node/.n8n
volumes: !override
  pg_store:
    external: true
    name: eso-tiene-su-ciencia_pg_store
  automation_store:
    external: true
    name: eso-tiene-su-ciencia_automation_store
'@
$probe = Join-Path ([IO.Path]::GetTempPath()) ("storage-" + [guid]::NewGuid() + ".yaml")
try {
    [IO.File]::WriteAllText($probe, $yaml)
    $next = (Invoke-Engine compose -f compose.yaml -f $probe config --format json | Out-String) | ConvertFrom-Json
    foreach ($service in @('postgres','n8n')) {
        $oldKey = $service + '_data'
        $newKey = if ($service -eq 'postgres') { 'pg_store' } else { 'automation_store' }
        $mount = @($cfg.services.$service.volumes | Where-Object { $_.source -eq $oldKey })
        if ($mount.Count -ne 1) { throw "Unexpected mount for $service" }
        $mount[0].source = $newKey
    }
    if (@($cfg.volumes.PSObject.Properties.Name).Count -ne 2) { throw 'Additional volumes found.' }
    $cfg.volumes = $next.volumes
    if ((ConvertTo-Json $cfg -Depth 60 -Compress) -cne (ConvertTo-Json $next -Depth 60 -Compress)) {
        throw 'Other local settings detected. Keep your override and review it first.'
    }
} finally { Remove-Item -LiteralPath $probe -ErrorAction SilentlyContinue }
$image = Invoke-Engine inspect --format '{{.Image}}' eso-tiene-su-ciencia-renderer
Write-Host "$pg -> $nextPg"
Write-Host "$n8n -> $nextN8n"
if (!$Apply) { Write-Host 'Preflight OK. No changes.'; return }
$backup = Join-Path (Get-Location) ('.env.storage-backup-' + [guid]::NewGuid())
[IO.File]::WriteAllBytes($backup, $original)
Write-Host "Original override saved in $backup"
$switched = $false
try {
    Invoke-Engine compose stop -t 90 n8n renderer postgres
    if ((Invoke-Engine inspect --format '{{.State.ExitCode}}' eso-tiene-su-ciencia-postgres) -ne '0') { throw 'PostgreSQL did not shut down cleanly.' }
    Copy-Store $pg $nextPg
    Copy-Store $n8n $nextN8n
    $switched = $true
    [IO.File]::WriteAllText($override, $yaml)
    Start-StackService postgres
    if ((Get-Store postgres '/var/lib/postgresql/data') -ne $nextPg -or (Get-Counts) -ne $before) { throw 'Database verification failed.' }
    Start-StackService renderer
    Start-StackService n8n
    if ((Get-Store n8n '/home/node/.n8n') -ne $nextN8n) { throw 'Unexpected n8n mount.' }
    Write-Host "Migration OK. $before"
} catch {
    $reason = $_
    if ($switched) {
        [IO.File]::WriteAllBytes($override, $original)
        Invoke-Engine compose stop -t 90 n8n renderer postgres
        Start-StackService postgres
        Start-StackService renderer
        Start-StackService n8n
    } else {
        Invoke-Engine compose start postgres renderer n8n
    }
    throw $reason
}
