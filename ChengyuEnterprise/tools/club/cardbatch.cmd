@echo off
setlocal
set "home=%CHENGYU_TOOLS%"
if "%home%"=="" set "home=%~dp0..\..\..\Toolchain"
"%home%\python27\python.exe" -B "%~dp0cardlink.py" %*
exit /b %ERRORLEVEL%
