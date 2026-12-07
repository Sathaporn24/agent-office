@echo off
rem Agent Office: one dashboard for every project. Opens the browser and starts the local server.
cd /d "%~dp0"
start "" http://localhost:4317
node server.js %*
