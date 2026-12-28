# Build-Varun.ps1
#
# Builds the HF-30 Varun into build/: the Blueprinter bundle (Unity, VarunEditor.VarunBuild.Build) and the plugin (dotnet).
# The two halves can be built on different PCs: the bundle needs Unity and the linked game import
# (tools/Link-GameImport.ps1), the plugin needs the game with BepInEx. Paths come from tools/local-paths.json (see
# local-paths.example.json). Logs stay in build/logs. The last line is the verdict: "BUILD PASS: ..." or "BUILD FAIL: ...".
#
#   pwsh -NoProfile -File tools/Build-Varun.ps1               # both
#   pwsh -NoProfile -File tools/Build-Varun.ps1 -Only bundle
#   pwsh -NoProfile -File tools/Build-Varun.ps1 -Only plugin

param([ValidateSet('both', 'bundle', 'plugin')][string]$Only = 'both', [int]$TimeoutMinutes = 24)

$ErrorActionPreference = 'Stop'
$repo = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$build = Join-Path $repo 'build'
$logs = Join-Path $build 'logs'
New-Item -ItemType Directory -Force $logs | Out-Null
$version = ([xml](Get-Content -LiteralPath (Join-Path $repo 'src/Varun/Varun.csproj') -Raw)).Project.PropertyGroup.Version
$clock = [Diagnostics.Stopwatch]::StartNew()
$built = @()

function Fail([string]$why) {
    Write-Output "BUILD FAIL: $why ($([int]$clock.Elapsed.TotalSeconds) s)"
    exit 1
}

$config = Join-Path $PSScriptRoot 'local-paths.json'
if (-not (Test-Path -LiteralPath $config)) { Fail 'no tools/local-paths.json: copy tools/local-paths.example.json and set this PC''s paths' }
$paths = Get-Content -LiteralPath $config -Raw | ConvertFrom-Json

if ($Only -ne 'bundle') {
    & dotnet build (Join-Path $repo 'src/Varun/Varun.csproj') -c Release -v quiet -nologo "-p:GameDir=$($paths.game)"
    if ($LASTEXITCODE -ne 0) { Fail 'dotnet build failed' }
    $plugin = Join-Path $build 'plugin'
    New-Item -ItemType Directory -Force $plugin | Out-Null
    Copy-Item -LiteralPath (Join-Path $repo 'src/Varun/bin/Release/netstandard2.1/Varun.dll') -Destination $plugin -Force
    $built += 'plugin/Varun.dll'
}

if ($Only -ne 'plugin') {
    if (-not $paths.unity -or -not (Test-Path -LiteralPath $paths.unity -PathType Leaf)) { Fail 'no Unity.exe: set unity in tools/local-paths.json' }
    $project = Join-Path $repo 'unity'
    $runStart = [DateTime]::UtcNow
    $nobp = Join-Path $build 'varun_0.1.0.nobp'
    $log = Join-Path $logs ('unity-' + $runStart.ToString('yyyyMMddTHHmmssZ') + '.log')
    $arguments = @('-batchmode', '-quit', '-projectPath', "`"$project`"", '-executeMethod', 'VarunEditor.VarunBuild.Build', '-logFile', "`"$log`"",
        '-cloneDonor', 'Fighter1', '-cloneKey', 'baanish_varun', '-cloneName', '"HF-30 Varun"', '-cloneMod', 'varun',
        '-varunVersion', $version, '-varunOut', "`"$nobp`"")
    $unity = Start-Process -FilePath $paths.unity -ArgumentList $arguments -WindowStyle Hidden -PassThru
    $null = $unity.Handle
    try { $unity.PriorityClass = 'BelowNormal' } catch { }
    Write-Output "unity: pid $($unity.Id), log $log"
    if (-not $unity.WaitForExit($TimeoutMinutes * 60000)) {
        $unity.Kill($true)
        Fail "Unity passed the $TimeoutMinutes minute deadline and was stopped; log $log"
    }
    Select-String -LiteralPath $log -Pattern '^\[(clone|varun)\] ' | ForEach-Object { Write-Output "  $($_.Line.Trim())" }
    $problems = @()
    if ($unity.ExitCode -ne 0) { $problems += "Unity exited $($unity.ExitCode)" }
    if (Select-String -LiteralPath $log -Pattern "^Assembly '(.+)' will not be loaded due to errors", 'error CS\d+' -Quiet) { $problems += 'compile or assembly load errors' }
    if (-not (Select-String -LiteralPath $log -SimpleMatch '[varun] Build complete' -Quiet)) { $problems += 'no "[varun] Build complete" line' }
    elseif (-not (Test-Path -LiteralPath $nobp) -or (Get-Item -LiteralPath $nobp).LastWriteTimeUtc -lt $runStart) { $problems += "no fresh $nobp" }
    if ($problems) {
        Select-String -LiteralPath $log -Pattern 'error CS\d+|Exception:|will not be loaded|executeMethod (class|method)' |
            Select-Object -First 10 | ForEach-Object { Write-Output "  log: $($_.Line.Trim())" }
        Fail (($problems -join '; ') + "; log $log")
    }
    $built += [IO.Path]::GetFileName($nobp)
}

$hashes = $built | ForEach-Object { "$_ $((Get-FileHash -LiteralPath (Join-Path $build $_) -Algorithm SHA256).Hash.Substring(0, 12).ToLowerInvariant())" }
Write-Output "BUILD PASS: $($hashes -join ', ') ($([int]$clock.Elapsed.TotalSeconds) s)"
