param(
    [ValidateSet('train','evaluate','play','collect-replay','replay-catalog','prepare-experts','clone-experts','record-scenario','train-units','evaluate-units','status','reset','release','off','observe','enable-train','enable-play','stop','clear-stop','test','doctor','configure','install-mod','bundle')]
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
        'replay-catalog' { & $rlPython -X utf8 capture_catalog.py @Arguments }
        'prepare-experts' { & $rlPython -X utf8 prepare_experts.py @Arguments }
        'clone-experts' { & $rlPython -X utf8 behavior_clone.py @Arguments }
        'record-scenario' { & $rlPython -X utf8 record_scenario.py @Arguments }
        'train-units' { & $rlPython -X utf8 train_units.py --train @Arguments }
        'evaluate-units' { & $rlPython -X utf8 train_units.py @Arguments }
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
