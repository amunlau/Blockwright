# Export the actual rendering of each tab to a project directory, with resumable receipts.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Source,
    [Parameter(Mandatory)][string]$OutputDirectory
)
$ErrorActionPreference = 'Stop'
$sourceFile = Get-Item -LiteralPath $Source
if ($sourceFile.Extension -ine '.vsdx') { throw 'Supply a .vsdx drawing.' }
$sourceHash = (Get-FileHash -LiteralPath $sourceFile.FullName -Algorithm SHA256).Hash
$targetPath = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputDirectory)
$target = [IO.Directory]::CreateDirectory($targetPath)
$lock = [IO.File]::Open((Join-Path $target.FullName 'reader.lock'), 'OpenOrCreate', 'ReadWrite', 'None')
$app = $null
$drawing = $null
try {
    $manifest = Join-Path $target.FullName 'pages.json'
    $identity = Join-Path $target.FullName 'source.sha256'
    if (Test-Path -LiteralPath $identity) {
        if ((Get-Content -LiteralPath $identity -Raw).Trim() -ine $sourceHash) {
            throw 'The drawing changed. Choose a new output directory for this revision.'
        }
    } else {
        if (@(Get-ChildItem -LiteralPath $target.FullName -Force | Where-Object Name -ne 'reader.lock').Count) {
            throw 'Choose an empty folder or the existing folder for this drawing.'
        }
        [IO.File]::WriteAllText($identity, $sourceHash)
    }
    $app = New-Object -ComObject Visio.InvisibleApp
    # Read-only, hidden, with drawing macros disabled.
    $drawing = $app.Documents.OpenEx($sourceFile.FullName, (2 -bor 8 -bor 64 -bor 128 -bor 1024))
    $pages = @()
    foreach ($page in $drawing.Pages) {
        $id = [int]$page.ID
        $stem = 'p{0:D3}-id{1}' -f $page.Index,$id
        $image = Join-Path $target.FullName ($stem + '.png')
        $receipt = Join-Path $target.FullName ($stem + '.sha256')
        $good = (Test-Path -LiteralPath $image) -and (Test-Path -LiteralPath $receipt) -and
            ((Get-FileHash -LiteralPath $image -Algorithm SHA256).Hash -eq (Get-Content -LiteralPath $receipt -Raw).Trim())
        if (-not $good) {
            if (Test-Path -LiteralPath $image) { throw "Preview changed: $image. Preserve it and choose a new output folder." }
            $staging = Join-Path $target.FullName ($stem + '.' + [Guid]::NewGuid().ToString('N') + '.png')
            $page.Export($staging)
            $hash = (Get-FileHash -LiteralPath $staging -Algorithm SHA256).Hash
            [IO.File]::WriteAllText($receipt, $hash)
            [IO.File]::Move($staging, $image)
        }
        $pages += [pscustomobject]@{order=[int]$page.Index; id=$id; name=[string]$page.Name; image=($stem+'.png')}
    }
    if ((Get-FileHash -LiteralPath $sourceFile.FullName -Algorithm SHA256).Hash -ine $sourceHash) {
        throw 'The source drawing changed during the read. Repeat with a stable version.'
    }
    $json = [pscustomobject]@{source=$sourceFile.Name; sha256=$sourceHash; pages=$pages} | ConvertTo-Json -Depth 4
    $draft = Join-Path $target.FullName ('pages.' + [Guid]::NewGuid().ToString('N') + '.json')
    [IO.File]::WriteAllText($draft, $json, [Text.UTF8Encoding]::new($false))
    if ([IO.File]::Exists($manifest)) { [IO.File]::Replace($draft, $manifest, [System.Management.Automation.Language.NullString]::Value) }
    else { [IO.File]::Move($draft, $manifest) }
    Write-Output ("{0} pages. {1}" -f $pages.Count,$manifest)
} finally {
    try { if ($null -ne $drawing) { $drawing.Close() } }
    finally {
        try { if ($null -ne $app) { $app.Quit() } } finally { $lock.Dispose() }
    }
}
