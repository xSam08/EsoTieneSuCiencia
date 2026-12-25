# Move support files in completed numbered jobs without re-encoding the video.
param([Parameter(Mandatory=$true)][string]$Jobs)
$ErrorActionPreference = 'Stop'
$root = Join-Path (Split-Path $PSScriptRoot -Parent) 'outputs/video'
$plans = foreach ($id in ($Jobs.Split(',') | Select-Object -Unique)) {
    if ($id -notmatch '^[0-9]{3,18}$') { throw "Invalid job: $id" }
    $dir = Join-Path $root $id
    $assets = Join-Path $dir 'Assets'
    foreach ($path in @($dir,$assets)) {
        if (Test-Path -LiteralPath $path) {
            $item = Get-Item -LiteralPath $path -Force
            if (!$item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
                throw "Expected a regular directory: $path"
            }
        }
        if (Test-Path -LiteralPath (Join-Path $path 'render.lock')) { throw "Locked job: $id" }
    }
    $state = Join-Path $dir 'job.json'
    if (!(Test-Path -LiteralPath $state)) { $state = Join-Path $assets 'job.json' }
    if (!(Test-Path -LiteralPath (Join-Path $dir 'video.mp4') -PathType Leaf) -or
        (Get-Content -LiteralPath $state -Raw | ConvertFrom-Json).state -ne 'complete') {
        throw "Job is not complete: $id"
    }
    $files = @(Get-ChildItem -LiteralPath $dir -Force | Where-Object { $_.Name -notin @('Assets','video.mp4') })
    foreach ($file in $files) {
        if ($file.PSIsContainer -or ($file.Attributes -band [IO.FileAttributes]::ReparsePoint) -or
            (Test-Path -LiteralPath (Join-Path $assets $file.Name))) {
            throw "Unexpected directory, link or duplicate: $($file.FullName)"
        }
    }
    [PSCustomObject]@{ Assets=$assets; Files=$files }
}
# Validate the entire batch first. File.Move also refuses to overwrite a destination.
foreach ($plan in $plans) {
    $null = [IO.Directory]::CreateDirectory($plan.Assets)
    foreach ($file in $plan.Files) {
        [IO.File]::Move($file.FullName,(Join-Path $plan.Assets $file.Name))
    }
    Write-Host "$($plan.Assets) - moved $($plan.Files.Count) files"
}
