@echo off
cd /d "%~dp0"
title Editor de iconos del mapa
python editor.py
if errorlevel 1 pause
