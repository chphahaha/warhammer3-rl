param(
    [string]$GamePath,
    [switch]$SkipGame
)
$ErrorActionPreference = 'Stop'
if ($env:OS -ne 'Windows_NT' -or -not [Environment]::Is64BitOperatingSystem) {
    throw 'The game bridge requires 64-bit Windows.'
}
$rlEnvironment = Join-Path $PSScriptRoot '.venv'
$rlPython = Join-Path $rlEnvironment 'Scripts\python.exe'
$rlUv = Join-Path $PSScriptRoot '.tools\uv.exe'
if (-not (Test-Path -LiteralPath $rlUv)) {
    $rlExistingUv = Get-Command uv -ErrorAction SilentlyContinue
    if ($rlExistingUv) { $rlUv = $rlExistingUv.Source }
    else {
        $rlTools = Join-Path $PSScriptRoot '.tools'
        New-Item -ItemType Directory -Path $rlTools -Force | Out-Null
        $rlInstaller = Join-Path $rlTools 'install-uv.ps1'
        Invoke-WebRequest -UseBasicParsing -Uri 'https://astral.sh/uv/0.9.2/install.ps1' -OutFile $rlInstaller
        $rlOldInstall = $env:UV_INSTALL_DIR
        $rlOldNoPath = $env:UV_NO_MODIFY_PATH
        try {
            $env:UV_INSTALL_DIR = $rlTools
            $env:UV_NO_MODIFY_PATH = '1'
            & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $rlInstaller
            if ($LASTEXITCODE -ne 0) { throw 'uv installation failed' }
        } finally {
            $env:UV_INSTALL_DIR = $rlOldInstall
            $env:UV_NO_MODIFY_PATH = $rlOldNoPath
        }
    }
}
if (-not (Test-Path -LiteralPath $rlPython)) {
    & $rlUv venv --python 3.12 $rlEnvironment
    if ($LASTEXITCODE -ne 0) { throw 'Could not create Python 3.12 environment' }
}
& $rlPython -c "import sys; assert sys.version_info[:2] == (3,12), 'Python 3.12 is required'"
if ($LASTEXITCODE -ne 0) { throw 'The existing .venv uses the wrong Python version' }
& $rlUv pip sync --python $rlPython --torch-backend cpu (Join-Path $PSScriptRoot 'requirements.lock.txt')
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed' }
Push-Location -LiteralPath $PSScriptRoot
try {
    if (-not $SkipGame) {
        $rlConfigureArgs = @('configure.py')
        if ($GamePath) { $rlConfigureArgs += @('--game-path', $GamePath) }
        & $rlPython @rlConfigureArgs
        if ($LASTEXITCODE -ne 0) { throw 'Game configuration failed. Retry with -GamePath.' }
        & $rlPython build_mod.py --install-configured
        if ($LASTEXITCODE -ne 0) { throw 'Mod installation failed' }
    }
    & $rlPython -m pytest tests -q
    if ($LASTEXITCODE -ne 0) { throw 'Project checks failed' }
    $rlDoctorArgs = @('doctor.py')
    if ($SkipGame) { $rlDoctorArgs += '--no-game' }
    & $rlPython @rlDoctorArgs
    if ($LASTEXITCODE -ne 0) { throw 'Deployment checks failed' }
    Write-Host 'Setup complete. Installation does not start training or enable game control.'
} finally { Pop-Location }
