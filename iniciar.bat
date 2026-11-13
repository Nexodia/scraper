@echo off
rem Opens the Presupuestos screen in the browser. Only this computer can reach it (localhost).
rem Uses the spike virtual environment for now; instalar.bat (plan step S4) will create its own.
cd /d "%~dp0"
price-spike\.venv\Scripts\python.exe -m streamlit run presupuestos/app.py --server.address localhost --browser.gatherUsageStats false
