# Installs Awazey on Windows 10 or 11. Safe to run again, to add features or to update.
# Extra words are passed on as the features to download, such as: video hindi
$ErrorActionPreference = 'Stop'
$env:PYTHONUTF8 = '1'
Set-Location (Split-Path $PSScriptRoot -Parent)
function Stop-Here($why) { Write-Host "`n$why" -ForegroundColor Yellow; exit 1 }
function Works($run) { & $run; return $LASTEXITCODE -eq 0 }

Write-Host "`nAwazey installer`n"
if (-not [Environment]::Is64BitOperatingSystem -or $env:PROCESSOR_ARCHITECTURE -eq 'ARM64') { Stop-Here 'Awazey needs a 64-bit Windows computer with an Intel or AMD processor.' }
if ((Get-Location).Path.Length -gt 90) { Stop-Here 'This folder is too deep for Windows. Move the Awazey folder to C:\Awazey and run this again.' }

$card = 0
if (Get-Command nvidia-smi -ErrorAction SilentlyContinue) {
  try { $card = [int]((& nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits | Select-Object -First 1).Trim()) } catch { $card = 0 }
}
if ($card -ge 7500) { Write-Host ("NVIDIA graphics card found, {0:N0} GB. Awazey will use it." -f ($card / 1024)) }
elseif ($card -gt 0) { Write-Host ("The NVIDIA graphics card has only {0:N0} GB, so Awazey will use the processor." -f ($card / 1024)) }
else { Write-Host 'No NVIDIA graphics card found. Video tools will work, but this computer is too slow for making voices.' }

# Make an image also runs on AMD and Intel cards, so this looks at the memory of any card. Windows itself reports at most 4 GB, the driver the true size.
$memory = 0
Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}\0*' -ErrorAction SilentlyContinue | ForEach-Object {
  $size = $_.'HardwareInformation.qwMemorySize'
  if ($size -is [long] -or $size -is [uint64]) { $memory = [Math]::Max($memory, [double]$size) }
}
if ($memory -ge 3.8e9 -or $card -ge 3800) { $env:AWAZEY_CARD = '1' }

$env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
  Write-Host "`nAwazey needs uv, a free tool from astral.sh that sets up Python for it."
  if ((Read-Host 'Download and install it now? Type y for yes') -ne 'y') { Stop-Here 'Nothing was installed.' }
  $env:UV_NO_MODIFY_PATH = '1'
  Invoke-RestMethod https://astral.sh/uv/install.ps1 | Invoke-Expression
}
$python = '.venv\Scripts\python.exe'
Write-Host "`nSetting up the engine. This takes a few minutes the first time."
$ErrorActionPreference = 'Continue'
if (-not (Test-Path $python)) { if (-not (Works { uv venv --python 3.12 .venv | Out-Host })) { Stop-Here 'Python could not be set up.' } }
if (-not (Works { uv pip install --python $python -r requirements.txt | Out-Host })) { Stop-Here 'The engine could not be downloaded. Check the internet and try again.' }

# The engine comes in two forms that replace each other: one for NVIDIA cards and one for the processor.
$kind = 'processor'
if ($card -ge 7500) {
  uv pip uninstall --python $python mlx-cpu 2>$null | Out-Null
  if (Works { uv pip install --python $python --reinstall-package mlx-cuda-12 'mlx-cuda-12==0.33.0' 'nvidia-cuda-runtime-cu12==12.9.79' | Out-Host }) {
    $said = @(& $python check.py 2>$null)
    $kind = $said | Select-Object -Last 1
  }
  if ($kind -ne 'graphics') {
    Write-Host 'The engine could not use the graphics card, so Awazey will use the processor. Updating the NVIDIA driver may help.' -ForegroundColor Yellow
    if ($said) { Write-Host "  $($said[0])" }
    uv pip uninstall --python $python mlx-cuda-12 2>$null | Out-Null
    $kind = 'processor'
  }
}
if ($kind -ne 'graphics') {
  if (-not (Works { uv pip install --python $python --reinstall-package mlx-cpu 'mlx-cpu==0.33.0' | Out-Host })) { Stop-Here 'The engine could not be downloaded. Check the internet and try again.' }
  if ((& $python check.py | Select-Object -Last 1) -ne 'processor') { Stop-Here 'The engine did not start. Install the newest "Microsoft Visual C++ Redistributable (x64)" from Microsoft and run this again.' }
}
if ($kind -ne 'graphics') { $env:AWAZEY_NO_GRAPHICS = '1' }
& $python get_models.py @args
if ($LASTEXITCODE -ne 0) { Stop-Here 'Not everything was downloaded.' }
powershell -NoProfile -ExecutionPolicy Bypass -File tools\icon.ps1
if ($LASTEXITCODE -eq 0) { Write-Host "`nDone. Two icons are on your Desktop: Awazey for voices, sound and scripts, Nazarey for video, dubbing and pictures." -ForegroundColor Green }
else { Write-Host "`nDone. The icons could not be put on your Desktop. To open everything in one window, double-click: Start on Windows.bat" -ForegroundColor Green }
exit 0
