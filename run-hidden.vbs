' Run Wallpaper Rotator without CMD window
Set WshShell = CreateObject("WScript.Shell")
' Use absolute paths for reliability
Dim scriptPath : scriptPath = "rotate_wallpapers.py"
Dim pythonwPath : pythonwPath = ".venv\Scripts\pythonw.exe"
' Start pythonw.exe with the script; 0 = hide window, 1 = normal, 3 = minimized
' False = don't wait for the script to finish (run in background)
WshShell.Run pythonwPath & " " & scriptPath, 0, False