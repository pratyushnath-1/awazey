# Puts the icons of Awazey and Nazarey on the Desktop of a Windows computer, or only the one named behind it. Run by the installer.
param([string[]]$names = @('Awazey', 'Nazarey'))
$folder = Split-Path $PSScriptRoot -Parent
$data = if ($env:AWAZEY_DATA) { $env:AWAZEY_DATA } else { Join-Path $folder 'data' }
try {
  foreach ($name in $names) {
    $place = Join-Path ([Environment]::GetFolderPath('Desktop')) "$name.lnk"
    $link = (New-Object -ComObject WScript.Shell).CreateShortcut($place)
    $link.TargetPath = Join-Path $folder '.venv\Scripts\pythonw.exe'  # the Python without a black window
    $link.Arguments = '"' + (Join-Path $folder 'window.py') + '"' + $(if ($name -eq 'Nazarey') { ' pictures' })
    $link.WorkingDirectory = $folder
    $link.IconLocation = (Join-Path $folder "icon\$($name.ToLower()).ico") + ',0'
    $link.Description = "$name by Pratyush Nath"
    $link.Save()
  }
  New-Item -ItemType Directory -Force $data | Out-Null
  Set-Content (Join-Path $data 'two-icons') ''  # window.py looks for this
  exit 0
} catch { exit 1 }
