$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'video-folders.ps1')
$root = Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString('N'))
$null = [IO.Directory]::CreateDirectory($root)
try {
    $ids = @(('b'*32), ('f'*32), ('4'*32))
    foreach ($key in $ids) {
        $job = Join-Path $root "gears-$key"
        $null = [IO.Directory]::CreateDirectory($job)
        [IO.File]::WriteAllText((Join-Path $job 'job.json'),'{"state":"complete"}')
        [IO.File]::WriteAllText((Join-Path $job 'video.mp4'),$key)
    }
    $order = $ids -join ','
    Convert-VideoFolders $root $order
    Convert-VideoFolders $root $order
    for ($i=0; $i -lt 3; $i++) {
        $expected = ($i+1).ToString('D3')
        foreach ($ref in @($ids[$i],"gears-$($ids[$i])",$expected,($i+1))) {
            if ((Resolve-VideoJob $root $ref) -ne $expected) { throw "Bad mapping: $ref" }
        }
        if ([IO.File]::ReadAllText((Join-Path $root "$expected/video.mp4")) -ne $ids[$i]) { throw 'Wrong video' }
    }
    if ((New-VideoNumber $root) -ne '004') { throw 'Wrong next ID' }
    if ((New-VideoNumber $root) -ne '005') { throw 'Duplicate reservation' }
    $null = [IO.Directory]::CreateDirectory((Join-Path $root '999'))
    if ((New-VideoNumber $root) -ne '1000') { throw 'Bad rollover' }
    $sandbox = Join-Path $root 'sandbox'
    $scripts = Join-Path $sandbox 'scripts'
    $videos = Join-Path $sandbox 'outputs/video'
    $null = [IO.Directory]::CreateDirectory($scripts)
    $null = [IO.Directory]::CreateDirectory($videos)
    $organize = Join-Path $scripts 'organize-video.ps1'
    Copy-Item (Join-Path $PSScriptRoot 'organize-video.ps1') $organize
    foreach ($id in @('001','002')) {
        Copy-Item (Join-Path $root $id) $videos -Recurse -Force
    }
    $duplicate = Join-Path $videos '002/Assets/job.json'
    $null = [IO.Directory]::CreateDirectory((Split-Path $duplicate))
    [IO.File]::WriteAllText($duplicate,'keep')
    $blocked = $false
    try { & $organize -Jobs '001,002' } catch { $blocked = $true }
    if (!$blocked -or !(Test-Path (Join-Path $videos '001/job.json')) -or
        [IO.File]::ReadAllText($duplicate) -ne 'keep') { throw 'Unsafe migration' }
    Remove-Item -LiteralPath $duplicate
    & $organize -Jobs '001,002'
    & $organize -Jobs '001,002'
    foreach ($id in @('001','002')) {
        $dir = Join-Path $videos $id
        if (@(Get-ChildItem $dir -Force).Count -ne 2 -or
            !(Test-Path (Join-Path $dir 'Assets/job.json')) -or
            [IO.File]::ReadAllText((Join-Path $dir 'video.mp4')) -ne $ids[([int]$id-1)] -or
            (Resolve-VideoJob $videos $ids[([int]$id-1)]) -ne $id) { throw 'Incorrect layout' }
    }
    Write-Host 'Video folder tests passed'
} finally { Remove-Item -LiteralPath $root -Recurse -Force }
