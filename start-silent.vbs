' Agent Office: start the local server with no console window (used at Windows sign-in).
' If the port is already in use the server prints a notice and exits, so running this twice is harmless.
' The full path of server.js stays in the command line so install.ps1 can find and stop exactly this copy on update.
Set sh = CreateObject("WScript.Shell")
dir = CreateObject("Scripting.FileSystemObject").GetParentFolderName(WScript.ScriptFullName)
sh.CurrentDirectory = dir
' At sign-in node may not be on PATH (fnm, nvm, shims), so use the node.exe that install.ps1 found when it is still there.
node = "node"
home = sh.ExpandEnvironmentStrings("%AGENT_OFFICE_HOME%")
If home = "%AGENT_OFFICE_HOME%" Then home = sh.ExpandEnvironmentStrings("%USERPROFILE%") & "\.agent-office"
Set fso = CreateObject("Scripting.FileSystemObject")
If fso.FileExists(home & "\node.path") Then
  Set f = fso.OpenTextFile(home & "\node.path", 1, False, -1)
  If Not f.AtEndOfStream Then p = Trim(f.ReadLine)
  f.Close
  If p <> "" And fso.FileExists(p) Then node = """" & p & """"
End If
sh.Run node & " """ & dir & "\server.js""", 0, False
