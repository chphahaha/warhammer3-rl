param([switch]$SkipGame)
$ErrorActionPreference = 'Stop'
if (Get-Process Warhammer3 -ErrorAction SilentlyContinue) {
    throw 'Close Warhammer III before updating the installed bridge.'
}
Push-Location -LiteralPath $PSScriptRoot
try {
    $rlStatus = & git status --porcelain
    if ($LASTEXITCODE -ne 0) { throw 'This folder is not a Git checkout. Download the new release instead.' }
    if ($rlStatus) { throw 'Commit or set aside source changes before updating.' }
    & git pull --ff-only
    if ($LASTEXITCODE -ne 0) { throw 'Git update failed' }
    $rlSetupArgs = @{}
    if ($SkipGame) { $rlSetupArgs['SkipGame'] = $true }
    & (Join-Path $PSScriptRoot 'setup.ps1') @rlSetupArgs
} finally { Pop-Location }
