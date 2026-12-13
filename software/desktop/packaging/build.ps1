# Tek dosyalık dist\XYPlotter.exe üretir ve kendi denemesini çalıştırır.
# Kullanım (software\desktop içinden):  powershell -ExecutionPolicy Bypass -File packaging\build.ps1
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
$py = '.venv\Scripts\python.exe'

& $py tools\make_icon.py
if ($LASTEXITCODE) { throw 'ikon üretilemedi' }
& $py -m PyInstaller --noconfirm --clean --distpath dist --workpath build packaging\xyplotter.spec
if ($LASTEXITCODE) { throw 'PyInstaller hata verdi' }

$report = Join-Path (Resolve-Path 'dist') 'selftest.txt'
$p = Start-Process 'dist\XYPlotter.exe' -ArgumentList '--selftest', "`"$report`"" -Wait -PassThru
Get-Content $report -Encoding utf8
if ($p.ExitCode) { throw 'exe kendi denemesinden kaldı' }
$mb = [math]::Round((Get-Item 'dist\XYPlotter.exe').Length / 1MB)
"dist\XYPlotter.exe hazır ($mb MB)"
