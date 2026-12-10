# LawSpeak Unified Startup Script
# Run this from the lawspeak_final root directory

Set-Location -Path $PSScriptRoot

Clear-Host
Write-Host "[*] Starting LawSpeak Unified Server..." -ForegroundColor Cyan
Write-Host "----------------------------------------"

# 1. Start Unified FastAPI Server (Frontend + Backend on Port 8000)
Write-Host "[1] Starting Unified App (Frontend + API on Port 8000)..." -ForegroundColor Yellow
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Write-Host '--- LawSpeak Unified Server ---' -ForegroundColor Yellow; Set-Location '$PSScriptRoot\backend'; uvicorn main:app --reload --port 8000"

Write-Host "[+] LawSpeak is running at a single link!" -ForegroundColor White
Write-Host "[*] Open App: http://localhost:8000" -ForegroundColor Cyan
