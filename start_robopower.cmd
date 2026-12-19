@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".cache" mkdir ".cache"
set "PYTHONUTF8=1"
set "PYTHONPATH=%CD%\.cache\deps;%PYTHONPATH%"
set "TEMP=%CD%\.cache"
set "TMP=%TEMP%"
set "PIP_CACHE_DIR=%TEMP%\pip"
set "OPENBLAS_NUM_THREADS=1"
set "OMP_NUM_THREADS=1"
set "MKL_NUM_THREADS=1"
set "MODE=%~1"
set "PYTHON_CMD="
where python >nul 2>nul
if not errorlevel 1 (
    python -c "import sys,studio; assert sys.version_info >= (3,10)" >nul 2>nul
    if not errorlevel 1 set "PYTHON_CMD=python"
)
if not defined PYTHON_CMD (
    where py >nul 2>nul
    if not errorlevel 1 (
        py -3 -c "import sys,studio; assert sys.version_info >= (3,10)" >nul 2>nul
        if not errorlevel 1 set "PYTHON_CMD=py -3"
    )
)
if not defined PYTHON_CMD goto missing
if /i "%MODE%"=="--check" (
    %PYTHON_CMD% -c "import studio; data=studio.render_page(); print('RoboPower D3K2 OK',len(data))"
    if errorlevel 1 exit /b 1
    exit /b 0
)
%PYTHON_CMD% studio.py
if errorlevel 1 pause
exit /b
:missing
echo 需要 Python 3.10 或更高版本和 Shapely。可在仓库目录执行
echo python -m pip install --target .cache\deps -r requirements_studio.txt
if /i "%MODE%"=="--check" exit /b 1
echo 安装后重新运行本文件，也可以直接打开单文件版 RoboPower_D3K2.html。
pause
exit /b 1
