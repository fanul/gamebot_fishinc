@echo off
title Fishing Inc - CMD Auto Fishing Bot
cd /d "%~dp0"
python bot.py %*
if errorlevel 1 (
    echo.
    echo [!] Bot berhenti dengan error. Pastikan Python 3 terpasang.
    pause
)
