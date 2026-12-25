# Run from the repository root. Use -Resume <id> to retry a failed render.
param([string]$Resume, [string]$Reuse, [string]$Retake, [string]$NumberExisting,
      [ValidateSet('gears','moto','clutch')][string]$Story = 'gears')
$pattern = if ($Story -eq 'clutch') { '^([1-9]|[12][0-9]|30)(,([1-9]|[12][0-9]|30))*$' } else { '^[1-5](,[1-5])*$' }
if ($Retake -and (!$Reuse -or $Retake -notmatch $pattern)) { throw 'Use -Reuse ID -Retake 1,2,3,4' }
if ($Resume -and $Reuse) { throw 'Choose -Resume or -Reuse.' }
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
function Invoke-PreviewDocker {
    & docker @args
    if ($LASTEXITCODE -ne 0) { throw "Docker failed ($LASTEXITCODE)" }
}
. (Join-Path $PSScriptRoot 'video-folders.ps1')
$root = Join-Path (Get-Location) 'outputs/video'
$null = [IO.Directory]::CreateDirectory($root)
if ($NumberExisting) {
    if ($Resume -or $Reuse -or $Retake) { throw 'Run -NumberExisting separately.' }
    Convert-VideoFolders $root $NumberExisting
    return
}
if ($Reuse) { $sourceJob = Resolve-VideoJob $root $Reuse }
$id = if ($Resume) { Resolve-VideoJob $root $Resume } else { New-VideoNumber $root }
$folder = "/workspace/outputs/video/$id"
Write-Host "Job: $id"
if (!$Resume -and (!$Reuse -or $Retake)) {
    if (!$env:POCKET_PROFILES_DIR) { $env:POCKET_PROFILES_DIR = 'C:\Dev\VoiceSamples\Profiles' }
    if (!$env:POCKET_CACHE_VOLUME) { $env:POCKET_CACHE_VOLUME = 'eso-tiene-su-ciencia_pocket_cache' }
    if (!(Test-Path (Join-Path $env:POCKET_PROFILES_DIR 'samuel-energetico-v1.safetensors'))) {
        throw 'Missing local voice profile. Check POCKET_PROFILES_DIR.'
    }
    # The preview has no database access. Satisfy compose interpolation without a secret.
    $previous = $env:APP_DB_PASSWORD
    try {
        $env:APP_DB_PASSWORD = 'unused-preview'
        $extra = @()
        if ($Retake) { $extra = @('--reuse', "/workspace/outputs/video/$sourceJob", '--retake', $Retake) }
        Invoke-PreviewDocker compose -f compose.yaml -f compose.override.yaml -f compose.pockettts.yaml run --rm --no-deps --build --entrypoint python narration-local -m engine.video_job voice $folder --story $Story @extra
    } finally { $env:APP_DB_PASSWORD = $previous }
}
if ($Reuse -and !$Retake) {
    Invoke-PreviewDocker compose exec -T renderer python3 -m engine.video_job render $folder --story $Story --reuse "/workspace/outputs/video/$sourceJob"
} else {
    Invoke-PreviewDocker compose exec -T renderer python3 -m engine.video_job render $folder --story $Story
}
Invoke-Item ".\outputs\video\$id\video.mp4"
