@echo off
rem Opens the Presupuestos screen in the browser.
rem Uses the spike's virtual environment for now; instalar.bat (plan step S4) will create its own.
cd /d "%~dp0"
price-spike\.venv\Scripts\python.exe -m streamlit run presupuestos\app.py
