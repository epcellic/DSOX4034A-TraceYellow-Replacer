@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
if exist "%~dp0示波器黄色替换_v2.1.0.exe" (
    start "" "%~dp0示波器黄色替换_v2.1.0.exe" %*
    exit /b 0
)
if exist "%~dp0示波器黄色替换.exe" (
    start "" "%~dp0示波器黄色替换.exe" %*
    exit /b 0
)
set "WAVE_PYTHON="
for %%V in (314 313 312 311 310) do (
    if not defined WAVE_PYTHON if exist "%UserProfile%\AppData\Local\Programs\Python\Python%%V\python.exe" set "WAVE_PYTHON=%UserProfile%\AppData\Local\Programs\Python\Python%%V\python.exe"
    if not defined WAVE_PYTHON if exist "%ProgramFiles%\Python%%V\python.exe" set "WAVE_PYTHON=%ProgramFiles%\Python%%V\python.exe"
)
if defined WAVE_PYTHON (
    "%WAVE_PYTHON%" "%~dp0waveform_app.py" %*
) else (
    powershell.exe -NoProfile -WindowStyle Hidden -Command "Add-Type -AssemblyName PresentationFramework; [System.Windows.MessageBox]::Show('请使用随包提供的“示波器黄色替换.exe”，无需安装 Python。运行源码需要 Python 及 requirements.txt 中列出的依赖。','请使用便携程序',0,16)" >nul
    exit /b 2
)
