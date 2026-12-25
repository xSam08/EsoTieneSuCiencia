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
    Write-Host 'Video folder tests passed'
} finally { Remove-Item -LiteralPath $root -Recurse -Force }
