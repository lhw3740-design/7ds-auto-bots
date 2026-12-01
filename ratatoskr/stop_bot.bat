@echo off
cd /d "%~dp0"
> cmd.txt (echo id %RANDOM%& echo stop& echo end)
echo stop sent (the bot window stays open; close it to quit completely)
ping -n 3 127.0.0.1 >nul
