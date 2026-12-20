$ErrorActionPreference = "Stop"
Push-Location $PSScriptRoot
try {
    $modelo = (Get-FileHash -LiteralPath face_landmarker.task -Algorithm SHA256).Hash
    if ($modelo -ne "64184E229B263107BC2B804C6625DB1341FF2BB731874B0BCC2FE6544E0BC9FF") {
        throw "Modelo diferente do esperado. Consulte o README."
    }
    .\.venv\Scripts\python.exe -m PyInstaller --noconfirm --workpath build-win --distpath release ControleFacial.spec
    if ($LASTEXITCODE) { throw "Falha na compilação." }
    $hash = (Get-FileHash -LiteralPath release\ControleFacial.exe -Algorithm SHA256).Hash.ToLower()
    "$hash  ControleFacial.exe" | Set-Content -Encoding ascii release\SHA256SUMS.txt
} finally {
    Pop-Location
}
