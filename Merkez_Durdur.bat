@echo off
chcp 65001 >nul
title APEX Control Center - Durdur
rem Merkeze baglanmayi durdurur. Kayit ve yerel ayarlar silinmez; tekrar acmak icin: Merkez_Esle.bat --baslat
set "KOK=%~dp0"
if exist "C:\PC_Kumanda\kurulum\python_yolu.txt" (
  set /p PYW=<"C:\PC_Kumanda\kurulum\python_yolu.txt"
  set "KOK=C:\PC_Kumanda\"
) else (
  set "PYW=pythonw.exe"
)
set "PY=%PYW:pythonw.exe=python.exe%"
pushd "%KOK%"
"%PY%" -m merkez.agent.pair --durdur
popd
echo.
pause
