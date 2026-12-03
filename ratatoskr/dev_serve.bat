@echo off
setlocal
cd /d "%~dp0"
set CSC=%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe
if not exist "%CSC%" set CSC=%WINDIR%\Microsoft.NET\Framework\v4.0.30319\csc.exe
ping -n 3 127.0.0.1 >nul
taskkill /im RatBot.exe /f >nul 2>&1
"%CSC%" /nologo /optimize+ /out:RatBot.exe /r:System.Drawing.dll ..\common\*.cs *.cs > build_log.txt 2>&1
if errorlevel 1 (
  type build_log.txt
  echo BUILD FAILED
  pause
  exit /b 1
)
RatBot.exe serve
