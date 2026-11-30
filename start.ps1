param(
    [string]$Godot,
    [switch]$Headless,
    [int]$Steps = 500,
    [string]$Save,
    [int]$SmokeSteps = 0
)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) {
    python -m venv .venv
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
$brainArgs = @('main.py')
if ($Save) { $brainArgs += @('--save', $Save) }
if ($Headless) {
    & $python @brainArgs --headless --steps $Steps
    exit $LASTEXITCODE
}
if (-not $Godot) {
    $command = Get-Command godot4,godot -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $command) { throw 'Geef het pad naar Godot 4 op via -Godot.' }
    $Godot = $command.Source
    $target = (Get-Item -LiteralPath $Godot).Target
    if ($target -and (Test-Path -LiteralPath $target[0])) { $Godot = $target[0] }
}
$config = Get-Content -LiteralPath configs/default.json -Raw | ConvertFrom-Json
$brain = Start-Process -FilePath $python -ArgumentList ($brainArgs | ForEach-Object {
    if ($_ -match '\s') { '"' + $_ + '"' } else { $_ }
}) -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -PassThru
try {
    $ready = $false
    for ($attempt = 0; $attempt -lt 50; $attempt++) {
        if ($brain.HasExited) { throw 'Het brein kon niet starten. Controleer de poort en het geheugenbestand.' }
        $probe = [System.Net.Sockets.TcpClient]::new()
        try {
            $probe.Connect('127.0.0.1', $config.port)
            $ready = $true
            break
        } catch [System.Net.Sockets.SocketException] {
            Start-Sleep -Milliseconds 100
        } finally { $probe.Dispose() }
    }
    if (-not $ready) { throw 'Het brein reageert niet op de lokale poort.' }
    $scenePath = Join-Path $PSScriptRoot 'simulation'
    $godotArgs = @('--path', ('"' + $scenePath + '"'), '--', "--port=$($config.port)")
    if ($SmokeSteps -gt 0) { $godotArgs += "--smoke=$SmokeSteps" }
    $world = Start-Process -FilePath $Godot -ArgumentList $godotArgs -Wait -PassThru
    exit $world.ExitCode
} finally {
    if (-not $brain.HasExited) { Stop-Process -Id $brain.Id }
}

