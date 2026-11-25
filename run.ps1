param(
    [ValidateSet('train','evaluate','play','collect-replay','status','reset','release','off','observe','enable-train','enable-play','stop','clear-stop','test','doctor','configure','install-mod','bundle')]
    [string]$Task='status',
    [Parameter(ValueFromRemainingArguments=$true)][string[]]$Arguments
)
$ErrorActionPreference='Stop'
$rlPython=Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $rlPython)) { throw 'Python environment is missing. Run setup.ps1 first.' }
Push-Location -LiteralPath $PSScriptRoot
try {
    switch ($Task) {
        'train' { & $rlPython train.py @Arguments }
        'evaluate' { & $rlPython evaluate.py @Arguments }
        'play' { & $rlPython play.py @Arguments }
        'collect-replay' { & $rlPython collect_replay.py @Arguments }
        'doctor' { & $rlPython doctor.py @Arguments }
        'configure' { & $rlPython configure.py @Arguments }
        'install-mod' { & $rlPython build_mod.py --install-configured @Arguments }
        'bundle' { & $rlPython bundle.py @Arguments }
        'test' { & $rlPython -m pytest tests -q }
        'enable-train' { & $rlPython control.py train }
        'enable-play' { & $rlPython control.py play }
        { $_ -in 'off','observe','stop','clear-stop' } { & $rlPython control.py $Task }
        default { & $rlPython bridge.py $Task }
    }
    if ($LASTEXITCODE -ne 0) { throw "Command failed with exit code $LASTEXITCODE" }
} finally { Pop-Location }
