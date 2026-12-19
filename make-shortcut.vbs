Set WshShell = CreateObject("WScript.Shell")
desktop = WshShell.SpecialFolders("Desktop")
shortcutPath = desktop & "\wallpaper-rotator.lnk"
target = "cscript.exe"
arguments = "//nologo ""C:\Users\julian harris\Documents\Default Project\run-hidden.vbs"""
workingDir = "C:\Users\julian harris\Documents\Default Project"

Set shortcut = WshShell.CreateShortcut(shortcutPath)
shortcut.TargetPath = target
shortcut.Arguments = arguments
shortcut.WorkingDirectory = workingDir
shortcut.WindowStyle = 7  ' 7 = hide console window
shortcut.Save()

Wscript.Echo "Desktop shortcut created successfully!"