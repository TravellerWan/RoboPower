@echo off
setlocal
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "%~dp0"
where py >nul 2>nul
if not errorlevel 1 (
    py -3 -c "import sys; raise SystemExit(sys.version_info < (3, 10))" >nul 2>nul
    if not errorlevel 1 (
        py -3 -c "import tkinter" >nul 2>nul
        if errorlevel 1 (
            py -3 "%~dp0quick_start.py"
            goto finished
        )
        where pyw >nul 2>nul
        if not errorlevel 1 (
            pyw -3 "%~dp0desktop_app.py"
        ) else (
            py -3 "%~dp0desktop_app.py"
        )
        goto finished
    )
)
python -c "import sys; raise SystemExit(sys.version_info < (3, 10))" >nul 2>nul
if errorlevel 1 (
    echo Python 3.10 or newer is required.
    pause
    goto finished
)
python -c "import tkinter" >nul 2>nul
if errorlevel 1 (
    python "%~dp0quick_start.py"
    goto finished
)
where pythonw >nul 2>nul
if not errorlevel 1 (
    pythonw "%~dp0desktop_app.py"
) else (
    python "%~dp0desktop_app.py"
)
if errorlevel 1 pause
:finished
endlocal
