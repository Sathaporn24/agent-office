' Agent Office: start the local server with no console window (used at Windows sign-in).
' If the port is already in use the server prints a notice and exits, so running this twice is harmless.
' The full path of server.js stays in the command line so install.ps1 can find and stop exactly this copy on update.
Set sh = CreateObject("WScript.Shell")
dir = CreateObject("Scripting.FileSystemObject").GetParentFolderName(WScript.ScriptFullName)
sh.CurrentDirectory = dir
sh.Run "node """ & dir & "\server.js""", 0, False
