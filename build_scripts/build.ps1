$ErrorActionPreference = "Stop"
$ProjectDir = "C:\Users\Admin\MediaBatchStudio"
$ISCC = "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"

Set-Location $ProjectDir

Write-Host "[1/3] Tao icon..." -ForegroundColor Cyan
python "$ProjectDir\build_scripts\make_icon.py"

Write-Host "[2/3] Dong goi app bang PyInstaller..." -ForegroundColor Cyan
python -m PyInstaller --noconfirm --clean --onedir --windowed `
    --name "MediaBatchStudio" `
    --icon "$ProjectDir\assets\app.ico" `
    --add-data "$ProjectDir\assets\app.ico;assets" `
    --collect-data customtkinter `
    --collect-all tkinterdnd2 `
    "$ProjectDir\main.py"

if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed!" }

Write-Host "[3/3] Dong goi bo cai Windows .exe bang Inno Setup..." -ForegroundColor Cyan
if (-not (Test-Path $ISCC)) { throw "Khong tim thay ISCC.exe tai $ISCC" }
& $ISCC "$ProjectDir\build_scripts\MediaBatchStudio.iss"
if ($LASTEXITCODE -ne 0) { throw "Inno Setup failed!" }

Write-Host "HOAN TAT!" -ForegroundColor Green
Get-ChildItem "$ProjectDir\installer\*.exe" | Select-Object Name, @{Name="MB";Expression={[math]::Round($_.Length/1MB,1)}}, FullName
