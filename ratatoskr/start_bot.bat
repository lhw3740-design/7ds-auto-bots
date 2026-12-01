@echo off
setlocal
cd /d "%~dp0"
echo ==== Ratatoskr bot start ====
echo  Loops : how many 1F-3F runs (default 20)
echo  Floor : 0 = start from the floor list (normal)
echo          1/2/3 = you are already inside that floor's battle
echo  Phase : battle phase when Floor is 1/2/3 (default 1)
echo.
set LOOPS=20
set FLOOR=0
set PHASE=1
set /p LOOPS=Loops [20]: 
set /p FLOOR=Floor [0]: 
set /p PHASE=Phase [1]: 
tasklist /fi "imagename eq RatBot.exe" | find /i "RatBot.exe" >nul
if errorlevel 1 (
  echo starting bot window...
  start "RatBot" "%~dp0dev_serve.bat"
  ping -n 25 127.0.0.1 >nul
) else (
  echo bot already running - stopping current run first
  > cmd.txt (echo id %RANDOM%& echo stop& echo end)
  ping -n 6 127.0.0.1 >nul
)
> cmd.txt (echo id %RANDOM%& echo run %LOOPS% %FLOOR% %PHASE%& echo end)
echo sent: run %LOOPS% %FLOOR% %PHASE%
echo Progress is written to log.txt. Close this window anytime.
ping -n 4 127.0.0.1 >nul
