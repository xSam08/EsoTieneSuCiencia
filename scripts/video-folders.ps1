function Get-VideoAssets([string]$Folder) {
    $assets = Join-Path $Folder 'Assets'
    if (Test-Path -LiteralPath (Join-Path $assets 'job.json') -PathType Leaf) { return $assets }
    return $Folder
}

# Keep the old ID inside a renamed job so saved commands still find its WAVs.
function Resolve-VideoJob([string]$Root, [string]$Key) {
    if ($Key -match '^(?:gears-)?([a-f0-9]{32})$') {
        $legacy = "gears-$($Matches[1])"
        if (Test-Path -LiteralPath (Join-Path $Root $legacy) -PathType Container) { return $legacy }
        foreach ($entry in Get-ChildItem -LiteralPath $Root -Directory) {
            if ($entry.Name -notmatch '^[0-9]{3,}$') { continue }
            $marker = Join-Path (Get-VideoAssets $entry.FullName) '.legacy-job'
            if ((Test-Path -LiteralPath $marker -PathType Leaf) -and
                ([IO.File]::ReadAllText($marker) -eq $legacy)) { return $entry.Name }
        }
    } elseif ($Key -match '^[0-9]{1,18}$') {
        $number = ([long]$Key).ToString('D3')
        if (Test-Path -LiteralPath (Join-Path $Root $number) -PathType Container) { return $number }
    }
    throw "Unknown video job: $Key"
}

function New-VideoNumber([string]$Root, [string]$Legacy = '') {
    # Reserve a number even before Docker creates the job directory.
    $counter = Join-Path $Root '.video-sequence'
    $file = [IO.File]::Open($counter, 'OpenOrCreate', 'ReadWrite', 'None')
    try {
        $bytes = New-Object byte[] $file.Length
        $null = $file.Read($bytes,0,$bytes.Length)
        $last = [long][Text.Encoding]::ASCII.GetString($bytes)
        foreach ($item in Get-ChildItem -LiteralPath $Root -Force) {
            if ($item.Name -match '^[0-9]{3,18}$') {
                $last = [Math]::Max($last,[long]$item.Name)
            }
        }
        $number = ($last+1).ToString('D3')
        if ($Legacy) {
            if ($Legacy -notmatch '^gears-[a-f0-9]{32}$') { throw 'Invalid job name.' }
            $source = Join-Path $Root $Legacy
            $marker = Join-Path (Get-VideoAssets $source) '.legacy-job'
            if (Test-Path -LiteralPath $marker) {
                if ([IO.File]::ReadAllText($marker) -ne $Legacy) { throw "Unexpected marker in $source" }
            } else {
                [IO.File]::WriteAllText($marker,$Legacy)
            }
            [IO.Directory]::Move($source,(Join-Path $Root $number))
        }
        $bytes = [Text.Encoding]::ASCII.GetBytes($number)
        $file.Position = 0
        $file.Write($bytes,0,$bytes.Length)
        $file.SetLength($bytes.Length)
        $file.Flush()
        return $number
    } finally { $file.Dispose() }
}

function Convert-VideoFolders([string]$Root, [string]$Order) {
    $jobs = @($Order.Split(','))
    foreach ($job in $jobs) {
        if ($job -notmatch '^(gears-)?[a-f0-9]{32}$') { throw 'Supply old IDs in chronological order.' }
        $name = Resolve-VideoJob $Root $job
        $path = Join-Path $Root $name
        if (!(Test-Path -LiteralPath (Join-Path $path 'video.mp4') -PathType Leaf) -or
            (Test-Path -LiteralPath (Join-Path (Get-VideoAssets $path) 'render.lock')) -or
            (Get-Content -LiteralPath (Join-Path (Get-VideoAssets $path) 'job.json') -Raw | ConvertFrom-Json).state -ne 'complete') {
            throw "Job is not complete: $name"
        }
    }
    foreach ($job in $jobs) {
        $name = Resolve-VideoJob $Root $job
        if ($name -like 'gears-*') { $name = New-VideoNumber $Root $name }
        Write-Host "$job -> $name"
    }
}
