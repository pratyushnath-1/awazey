# Opens Awazey and Nazarey from their Desktop icons like a person would, takes pictures, closes the windows and checks that everything stopped.
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
$desk = [Environment]::GetFolderPath('Desktop')
function Picture($name) {
  $all = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
  $image = New-Object System.Drawing.Bitmap $all.Width, $all.Height
  [System.Drawing.Graphics]::FromImage($image).CopyFromScreen($all.Location, [System.Drawing.Point]::Empty, $all.Size)
  $image.Save((Join-Path (Get-Location) $name), [System.Drawing.Imaging.ImageFormat]::Png)
}
function Answers($port) { try { Invoke-RestMethod "http://127.0.0.1:$port/api/home" -TimeoutSec 2 | Out-Null; $true } catch { $false } }
function Window($name) { Get-Process msedge, chrome -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle -like "*$name*" } | Select-Object -First 1 }
function Servers { @(Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'server\.py' -and $_.Name -like 'python*' }).Count }
function Open-App($name, $port) {
  $start = Get-Date
  Start-Process (Join-Path $desk "$name.lnk")
  $window = $null
  foreach ($i in 1..120) { Start-Sleep 1; $window = Window $name; if ($window) { break } }
  if (-not $window) { Get-Content data\app*.log -Tail 20 -ErrorAction SilentlyContinue; Picture "look-$name.png"; throw "The window of $name did not open." }
  "Window '$($window.MainWindowTitle)' of $($window.ProcessName) after $([int]((Get-Date) - $start).TotalSeconds) s"
  foreach ($n in 1..4) { Picture "look-$name-opening-$n.png"; Start-Sleep -Milliseconds 900 }
  Start-Sleep 6; Picture "look-$name.png"
  if (-not (Answers $port)) { throw "The window is open, but $name does not answer on port $port." }
}
function Close-App($name, $port) {
  foreach ($n in 1..5) { $open = Window $name; if (-not $open) { break }; $open.CloseMainWindow() | Out-Null; Start-Sleep 2 }
  foreach ($i in 1..30) { Start-Sleep 1; if (-not (Answers $port)) { break } }
  if (Answers $port) { throw "$name is still running 30 s after its window was closed." }
  "Closed ${name}: it stopped after $i s"
}
foreach ($name in 'Awazey', 'Nazarey') { if (-not (Test-Path (Join-Path $desk "$name.lnk"))) { throw "There is no icon of $name on the Desktop." } }
if ((Answers 7860) -or (Answers 7863)) { throw 'Something is already running.' }
(New-Object -ComObject Shell.Application).MinimizeAll(); Start-Sleep 2; Picture 'look-desktop.png'

# A copy from before Nazarey had an icon of its own gets it when Awazey is opened
Remove-Item (Join-Path $desk 'Nazarey.lnk'), 'data\two-icons'
Open-App 'Awazey' 7860
foreach ($i in 1..20) { if ((Test-Path (Join-Path $desk 'Nazarey.lnk')) -and (Test-Path 'data\two-icons')) { break }; Start-Sleep 1 }
if (-not (Test-Path (Join-Path $desk 'Nazarey.lnk'))) { throw 'The icon of Nazarey did not come by itself.' }
Open-App 'Nazarey' 7863
$black = Get-Process python, pythonw, powershell, cmd, conhost -ErrorAction SilentlyContinue | Where-Object { $_.Id -ne $PID -and ($_.MainWindowTitle -like '*zarey*' -or $_.MainWindowTitle -like '*wazey*' -or $_.MainWindowTitle -like '*python*') }
if ($black) { throw "A second window is showing: $($black.MainWindowTitle)" }
$before = Servers
foreach ($name in 'Awazey', 'Nazarey') { Start-Process (Join-Path $desk "$name.lnk") }  # a second click shows the same app again and starts nothing new
Start-Sleep 6
"Servers before and after a second click on both: $before, $(Servers)"
if ((Servers) -ne $before) { throw 'A second click started another one.' }
if ((Answers 7861) -or (Answers 7864)) { throw 'A second click started another one.' }
Close-App 'Nazarey' 7863
if (-not (Answers 7860)) { throw 'Awazey stopped when Nazarey was closed.' }
Close-App 'Awazey' 7860
Start-Sleep 3
$left = Get-CimInstance Win32_Process | Where-Object { $_.Name -like 'python*' -and $_.CommandLine -match 'server\.py|window\.py' }
if ($left) { throw "Left running: $($left.CommandLine)" }
'Both closed: everything stopped'

# Both together, for when the icons are missing
Start-Process -FilePath (Join-Path (Get-Location) 'Start on Windows.bat') -WindowStyle Hidden
foreach ($i in 1..60) { Start-Sleep 1; if (Answers 7866) { break } }
if (-not (Answers 7866)) { Get-Content data\app-all.log -Tail 20 -ErrorAction SilentlyContinue; throw 'Start on Windows.bat did not open.' }
if ((Invoke-WebRequest http://127.0.0.1:7866/ -UseBasicParsing).Content -match '<html[^>]*data-app') { throw 'Start on Windows.bat should open everything in one.' }
Start-Sleep 4; Close-App 'Awazey' 7866
