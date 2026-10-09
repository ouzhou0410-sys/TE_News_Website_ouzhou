@echo off
cd /d %~dp0
%~dp0venv\Scripts\python.exe auto_run.py --categories tier1 competitor commodities exchange retail policy domestic_policy
