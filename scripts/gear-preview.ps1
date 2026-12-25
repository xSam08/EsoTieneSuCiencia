# Run from the repository root. Use -Resume <id> to retry a failed render.
param([string]$Resume, [string]$Reuse, [string]$Retake)
if ($Retake -and (!$Reuse -or $Retake -notmatch '^[1-5](,[1-5])*$')) { throw 'Use -Reuse ID -Retake 1,2,3,4' }
if ($Resume -and $Reuse) { throw 'Choose -Resume or -Reuse.' }
if ($Reuse -and $Reuse -notmatch '^[a-f0-9]{32}$') { throw 'Expected a source job ID.' }
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
function Invoke-PreviewDocker {
    & docker @args
    if ($LASTEXITCODE -ne 0) { throw "Docker failed ($LASTEXITCODE)" }
}
if ($Resume -and $Resume -notmatch '^[a-f0-9]{32}$') { throw 'Expected a job ID.' }
$id = if ($Resume) { $Resume } else { [guid]::NewGuid().ToString('N') }
$folder = "/workspace/outputs/video/gears-$id"
Write-Host "Job: $id"
if (!$Resume -and (!$Reuse -or $Retake)) {
    if (!$env:POCKET_PROFILES_DIR) { $env:POCKET_PROFILES_DIR = 'C:\Dev\VoiceSamples\Profiles' }
    if (!$env:POCKET_CACHE_VOLUME) { $env:POCKET_CACHE_VOLUME = 'voicestudio-data' }
    if (!(Test-Path (Join-Path $env:POCKET_PROFILES_DIR 'samuel-energetico-v1.safetensors'))) {
        throw 'Missing local voice profile. Check POCKET_PROFILES_DIR.'
    }
    # The preview has no database access. Satisfy compose interpolation without a secret.
    $previous = $env:APP_DB_PASSWORD
    try {
        $env:APP_DB_PASSWORD = 'unused-preview'
        $extra = @()
        if ($Retake) { $extra = @('--reuse', "/workspace/outputs/video/gears-$Reuse", '--retake', $Retake) }
        Invoke-PreviewDocker compose -f compose.yaml -f compose.override.yaml -f compose.pockettts.yaml run --rm --no-deps --build --entrypoint python narration-local -m engine.video_job voice $folder @extra
    } finally { $env:APP_DB_PASSWORD = $previous }
}
if ($Reuse -and !$Retake) {
    Invoke-PreviewDocker compose exec -T renderer python3 -m engine.video_job render $folder --reuse "/workspace/outputs/video/gears-$Reuse"
} else {
    Invoke-PreviewDocker compose exec -T renderer python3 -m engine.video_job render $folder
}
Invoke-Item ".\outputs\video\gears-$id\video.mp4"
