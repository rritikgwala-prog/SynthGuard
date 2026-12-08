# SynthGuard One-Click Launcher (Windows PowerShell)
$Root = Split-Path -Parent $PSScriptRoot

Write-Host "Starting SynthGuard ML Service (port 8001)..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$Root\ml_service'; python main.py"

Write-Host "Starting SynthGuard Backend (port 3001)..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$Root\backend'; npm start"

Write-Host "Starting SynthGuard Frontend (port 5173)..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$Root\frontend'; npm run dev"

Start-Sleep -Seconds 3
Start-Process "http://localhost:5173/"
