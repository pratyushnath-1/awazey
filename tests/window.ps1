# Opens Awazey from its Desktop icon like a person would, takes two pictures, closes the window and checks that everything stopped.
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
function Picture($name) {
  $all = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
  $image = New-Object System.Drawing.Bitmap $all.Width, $all.Height
  [System.Drawing.Graphics]::FromImage($image).CopyFromScreen($all.Location, [System.Drawing.Point]::Empty, $all.Size)
  $image.Save((Join-Path (Get-Location) $name), [System.Drawing.Imaging.ImageFormat]::Png)
}
function Answers { try { Invoke-RestMethod http://127.0.0.1:7860/api/home -TimeoutSec 2 | Out-Null; $true } catch { $false } }
$icon = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Awazey.lnk'
if (-not (Test-Path $icon)) { throw 'There is no icon on the Desktop.' }
if (Answers) { throw 'Something is already running on port 7860.' }
(New-Object -ComObject Shell.Application).MinimizeAll(); Start-Sleep 2; Picture 'look-desktop.png'
$start = Get-Date
Start-Process $icon
$window = $null
foreach ($i in 1..120) {
  Start-Sleep 1
  $window = Get-Process msedge, chrome -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle -like '*Awazey*' } | Select-Object -First 1
  if ($window) { break }
}
if (-not $window) { if (Test-Path data\app.log) { Get-Content data\app.log -Tail 20 }; Picture 'look-window.png'; throw 'The window did not open.' }
"Window '$($window.MainWindowTitle)' of $($window.ProcessName) after $([int]((Get-Date) - $start).TotalSeconds) s"
foreach ($n in 1..4) { Picture "look-opening-$n.png"; Start-Sleep -Milliseconds 900 }
Start-Sleep 6; Picture 'look-window.png'
if (-not (Answers)) { throw 'The window is open, but Awazey does not answer.' }
$black = Get-Process python, pythonw, cmd, conhost -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle -like '*Awazey*' -or $_.MainWindowTitle -like '*python*' }
if ($black) { throw "A second window is showing: $($black.MainWindowTitle)" }
Start-Process $icon; Start-Sleep 6  # a second click shows the same Awazey again and starts nothing new
$servers = @(Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'server\.py' -and $_.Name -like 'python*' })
"Servers after a second click: $($servers.Count)"
if (-not (Answers)) { throw 'Awazey stopped after a second click.' }
try { Invoke-WebRequest http://127.0.0.1:7861/ -TimeoutSec 2 | Out-Null; throw 'A second Awazey was started.' } catch { if ("$_" -like '*second Awazey*') { throw } }
foreach ($n in 1..5) {
  $open = Get-Process msedge, chrome -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle -like '*Awazey*' } | Select-Object -First 1
  if (-not $open) { break }
  $open.CloseMainWindow() | Out-Null; Start-Sleep 2
}
foreach ($i in 1..30) { Start-Sleep 1; if (-not (Answers)) { break } }
if (Answers) { throw 'Awazey is still running 30 s after its window was closed.' }
$left = Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'server\.py|window\.py' }
if ($left) { throw "Left running: $($left.CommandLine)" }
"Closed the window: everything stopped after $i s"
