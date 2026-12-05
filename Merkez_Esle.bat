@echo off
chcp 65001 >nul
title APEX Control Center - Cihaz eslestirme
rem Yonetici izni GEREKMEZ. Kumandanin kurulu oldugu Python ile, bu kullanici adina calisir.
set "KOK=%~dp0"
if exist "C:\PC_Kumanda\kurulum\python_yolu.txt" (
  set /p PYW=<"C:\PC_Kumanda\kurulum\python_yolu.txt"
  set "KOK=C:\PC_Kumanda\"
) else (
  set "PYW=pythonw.exe"
)
set "PY=%PYW:pythonw.exe=python.exe%"
pushd "%KOK%"
"%PY%" -m merkez.agent.pair %*
popd
echo.
pause
