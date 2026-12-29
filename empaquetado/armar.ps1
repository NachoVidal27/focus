# Arma el instalador de Focus: primero el motor (PyInstaller) y después la app con el motor adentro (Tauri + NSIS).
#
#   powershell -ExecutionPolicy Bypass -File empaquetado\armar.ps1
#
# Con -Prueba arma "Focus Prueba", que se instala aparte: tiene otra base, otros modelos y otro arranque con Windows.
# Ojo: las claves de Claude y de Telegram las comparte con Focus, porque se guardan con el mismo nombre.
# Con -SinMotor usa el motor ya armado, para no esperar cuando solo cambió la app.
param([switch]$Prueba, [switch]$SinMotor)
$ErrorActionPreference = "Stop"
$raiz = Split-Path $PSScriptRoot

function Test-Salida($que) { if ($LASTEXITCODE -ne 0) { throw "Falló: $que" } }

Push-Location $raiz
try {
    if (-not $SinMotor) {
        uv run pyinstaller empaquetado/focus-motor.spec --noconfirm --log-level WARN --distpath empaquetado/dist --workpath empaquetado/build
        Test-Salida "el motor"
    }
    Set-Location app
    $config = @("--config", "src-tauri/tauri.instalador.conf.json")
    if ($Prueba) { $config += @("--config", "src-tauri/tauri.prueba.conf.json") }
    # sin npm: alcanza con node, y así no depende de cómo esté instalado
    node node_modules/@tauri-apps/cli/tauri.js build @config
    Test-Salida "el instalador"
    Get-ChildItem src-tauri/target/release/bundle/nsis/*.exe | Sort-Object LastWriteTime | Select-Object -Last 1 |
        ForEach-Object { "Listo: $($_.FullName) ({0:N0} MB)" -f ($_.Length / 1MB) }
}
finally { Pop-Location }
