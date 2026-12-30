# Puts the Awazey icon on the Desktop of a Windows computer. Run by the installer.
$folder = Split-Path $PSScriptRoot -Parent
$place = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Awazey.lnk'
try {
  $link = (New-Object -ComObject WScript.Shell).CreateShortcut($place)
  $link.TargetPath = Join-Path $folder '.venv\Scripts\pythonw.exe'  # the Python without a black window
  $link.Arguments = '"' + (Join-Path $folder 'window.py') + '"'
  $link.WorkingDirectory = $folder
  $link.IconLocation = (Join-Path $folder 'icon\awazey.ico') + ',0'
  $link.Description = 'Awazey by Pratyush Nath'
  $link.Save()
  exit 0
} catch { exit 1 }
