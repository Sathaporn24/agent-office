@echo off
chcp 65001 >nul
rem Stop starting the Agent Office server at sign-in. A server that is already running keeps running until you sign out.
set "LNK=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\Agent Office server.lnk"
if exist "%LNK%" (del "%LNK%" & echo ปิดการรันอัตโนมัติแล้ว) else (echo ยังไม่ได้เปิดใช้งานอยู่แล้ว)
