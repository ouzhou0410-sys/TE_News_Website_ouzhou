@echo off
cd /d %~dp0
%~dp0venv\Scripts\python.exe auto_run.py --date-mode last_week --categories technique
