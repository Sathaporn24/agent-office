@echo off
chcp 65001 >nul
rem Start the Agent Office server silently every time you sign in to Windows (adds a shortcut to your Startup folder).
set "LNK=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\Agent Office server.lnk"
set "VBS=%~dp0start-silent.vbs"
set "DIR=%~dp0"
powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:LNK); $s.TargetPath=$env:WINDIR+'\System32\wscript.exe'; $s.Arguments=[char]34+$env:VBS+[char]34; $s.WorkingDirectory=$env:DIR; $s.Description='Agent Office local server'; $s.Save()"
if exist "%LNK%" (echo เปิดใช้งานแล้ว: server จะรันเองทุกครั้งที่เข้า Windows) else (echo สร้าง shortcut ไม่สำเร็จ)
wscript.exe "%VBS%"
