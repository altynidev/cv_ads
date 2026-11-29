@echo off
REM Clear all statistics before recording a video (deletes analytics.db)
cd /d "%~dp0"
if exist analytics.db del analytics.db
echo Stats cleared.
pause
