# Reset the demo database, create the staff accounts and reload the demo data. Run it yourself, from any folder:
#   powershell -ExecutionPolicy Bypass -File scripts\reset_demo.ps1
# It asks you to type the database name before it deletes anything. Passwords are typed at prompts and never stored.
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$python = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) { Write-Error "Chưa có .venv. Xem README, mục Cài đặt lần đầu."; exit 2 }
$env:PYTHONIOENCODING = "utf-8"
& $python -m scripts.reset_demo
exit $LASTEXITCODE
