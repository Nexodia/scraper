@echo off
rem Opens the Comparador de precios screen in the browser. Only this computer can reach it (localhost).
rem Uses the environment made by instalar.bat, or the spike one when that has not been run.
cd /d "%~dp0"
set PY=.venv\Scripts\python.exe
if not exist %PY% set PY=price-spike\.venv\Scripts\python.exe
if not exist %PY% (
  echo Falta instalar: abre primero instalar.bat
  pause
  exit /b 1
)
%PY% -m streamlit run presupuestos/app.py --server.address localhost --browser.gatherUsageStats false
