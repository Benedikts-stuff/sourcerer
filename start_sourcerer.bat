@echo on
setlocal
cd /d "%~dp0"

REM Tab 1: UI (Streamlit)
start "Sourcerer UI" powershell -NoExit -Command "cd '%~dp0'; .\.venv\Scripts\activate; streamlit run main.py --server.port 8501"

REM Tab 2: Listener
start "Hotkey Listener" powershell -NoExit -Command "cd '%~dp0'; .\.venv\Scripts\activate; python hotkey_listener.py"

endlocal