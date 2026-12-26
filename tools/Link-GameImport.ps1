# Link-GameImport.ps1
#
# Links this checkout's Unity project to the PC's shared game import, which is gitignored and read only: directory
# junctions for the stock placeholders, the game assemblies and TextMesh Pro, and local copies of the game's two script
# assemblies in unity/Library/ScriptAssemblies (a batch build never copies them there itself, and without them every stock
# prefab loads with missing scripts). It never deletes or replaces anything that is not its own junction.
#
#   pwsh -NoProfile -File tools/Link-GameImport.ps1            # once per checkout
#   pwsh -NoProfile -File tools/Link-GameImport.ps1 -Unlink    # before git worktree remove, which follows junctions

param([string]$Import, [switch]$Unlink)

$ErrorActionPreference = 'Stop'
$repo = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..')).TrimEnd('\')
$links = 'unity/Assets/Blueprinter/_donotship', 'unity/Packages/nuclearoption', 'unity/Assets/TextMesh Pro'

if ($Unlink) {
    foreach ($relative in $links) {
        $link = Join-Path $repo $relative
        $item = Get-Item -LiteralPath $link -Force -ErrorAction SilentlyContinue
        if (-not $item) { Write-Output "absent: $relative"; continue }
        if ($item.LinkType -ne 'Junction') { throw "$link is not a junction; left as it is" }
        # Non-recursive: removes the link and fails on a real folder with content.
        [IO.Directory]::Delete($link, $false)
        Write-Output "unlinked: $relative"
    }
    return
}

$config = Join-Path $PSScriptRoot 'local-paths.json'
if (-not $Import -and (Test-Path -LiteralPath $config)) { $Import = (Get-Content -LiteralPath $config -Raw | ConvertFrom-Json).gameImport }
if (-not $Import) { throw 'no game import: pass -Import, or set gameImport in tools/local-paths.json' }

foreach ($relative in $links) {
    $source = [IO.Path]::GetFullPath((Join-Path $Import $relative)).TrimEnd('\')
    if (-not (Test-Path -LiteralPath $source -PathType Container)) { throw "the import has no $relative ($source)" }
    $link = Join-Path $repo $relative
    $item = Get-Item -LiteralPath $link -Force -ErrorAction SilentlyContinue
    if ($item -and $item.LinkType -eq 'Junction' -and [IO.Path]::GetFullPath([string]$item.Target).TrimEnd('\') -eq $source) { Write-Output "linked: $relative"; continue }
    if ($item) { throw "$link exists and is not a junction to $source" }
    New-Item -ItemType Directory -Force (Split-Path -Parent $link) | Out-Null
    New-Item -ItemType Junction -Path $link -Target $source | Out-Null
    Write-Output "linked: $relative -> $source"
}

$scripts = Join-Path $repo 'unity/Library/ScriptAssemblies'
New-Item -ItemType Directory -Force $scripts | Out-Null
foreach ($name in 'Assembly-CSharp.dll', 'Assembly-CSharp-firstpass.dll') {
    $source = Join-Path $repo "unity/Packages/nuclearoption/$name"
    $target = Join-Path $scripts $name
    if ((Test-Path -LiteralPath $target) -and (Get-FileHash -LiteralPath $source).Hash -eq (Get-FileHash -LiteralPath $target).Hash) { continue }
    if (Test-Path -LiteralPath $target) { Set-ItemProperty -LiteralPath $target -Name IsReadOnly -Value $false }
    Copy-Item -LiteralPath $source -Destination $target -Force
    Set-ItemProperty -LiteralPath $target -Name IsReadOnly -Value $true
    Write-Output "copied: $name"
}
