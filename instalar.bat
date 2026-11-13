@echo off
rem One-time setup: creates .venv next to this file and installs what the tool needs.
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (
  echo Falta Python. Instalalo desde https://www.python.org/downloads/ marcando "Add python.exe to PATH" y vuelve a abrir este archivo.
  pause
  exit /b 1
)
echo Instalando, puede tardar unos minutos...
python -m venv .venv || goto :error
.venv\Scripts\python.exe -m pip install --disable-pip-version-check -r presupuestos\requirements.txt || goto :error
rem the browser used only for the manual Sonepar login
.venv\Scripts\python.exe -m playwright install chromium || goto :error
echo.
echo Listo. Ahora abre iniciar.bat
pause
exit /b 0
:error
echo.
echo No se pudo completar la instalacion. Revisa la conexion a internet y vuelve a intentarlo.
pause
exit /b 1
