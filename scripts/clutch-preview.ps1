param([string]$Resume, [string]$Reuse, [string]$Retake)
& (Join-Path $PSScriptRoot 'gear-preview.ps1') -Story clutch @PSBoundParameters
