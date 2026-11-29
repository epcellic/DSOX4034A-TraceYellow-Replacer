param(
    [string]$Python = "$env:USERPROFILE\AppData\Local\Programs\Python\Python312\python.exe"
)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$buildRoot = Join-Path $PSScriptRoot '.packaging'
$appBaseNameEncoded = & $Python -c 'import json; from waveform_support import EXE_NAME; print(json.dumps(EXE_NAME[:-4]))'
if ($LASTEXITCODE -ne 0) { throw 'Cannot read application version.' }
$appBaseName = ConvertFrom-Json -InputObject $appBaseNameEncoded
$iconScript = @'
from pathlib import Path
from PIL import Image, ImageDraw
folder = Path('.packaging')
folder.mkdir(exist_ok=True)
image = Image.new('RGBA', (256, 256), (0, 0, 0, 0))
draw = ImageDraw.Draw(image)
draw.rounded_rectangle((2, 2, 254, 254), radius=58, fill='#2563eb')
points = [(42,166),(74,166),(74,88),(130,88),(130,166),(182,166),(182,88),(216,88)]
draw.line(points, fill='white', width=15, joint='curve')
for x,y in points:
    draw.ellipse((x-7,y-7,x+7,y+7), fill='white')
image.save(folder / 'app.ico', sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)])
'@
& $Python -c $iconScript
if ($LASTEXITCODE -ne 0) { throw 'Icon build failed.' }
$buildArgs = @(
    '-m', 'PyInstaller', '--noconfirm', '--onefile', '--windowed',
    '--name', $appBaseName,
    '--icon', (Join-Path $buildRoot 'app.ico'),
    '--distpath', (Join-Path $buildRoot 'dist'),
    '--workpath', (Join-Path $buildRoot 'build'),
    '--specpath', $buildRoot,
    '--paths', (Join-Path $buildRoot 'deps'),
    '--collect-all', 'pillow_heif',
    '--hidden-import', 'PIL.AvifImagePlugin',
    '--exclude-module', 'matplotlib', '--exclude-module', 'scipy',
    '--exclude-module', 'pandas', '--exclude-module', 'IPython',
    '--exclude-module', 'pytest', '--exclude-module', 'cv2',
    '--exclude-module', 'tkinter', '--exclude-module', 'PyQt6',
    '--exclude-module', 'PyQt5', '--exclude-module', 'PySide2'
)
$previousPythonPath = $env:PYTHONPATH
$previousExecutablePath = $env:PATH
try {
    $env:PYTHONPATH = (Join-Path $buildRoot 'deps') + [IO.Path]::PathSeparator + $previousPythonPath
    $qtRuntimeRootEncoded = & $Python -c 'from pathlib import Path; import PySide6, json; print(json.dumps(str(Path(PySide6.__file__).parent)))'
    if ($LASTEXITCODE -ne 0) { throw 'Cannot locate the Qt runtime.' }
    $qtRuntimeRoot = ConvertFrom-Json -InputObject $qtRuntimeRootEncoded
    # Prevent unrelated applications' ICU/codec DLLs on PATH from shadowing
    # Windows' native libraries during PyInstaller dependency discovery.
    $env:PATH = @((Join-Path $env:SYSTEMROOT 'System32'), $env:SYSTEMROOT, (Split-Path -Parent $Python), $qtRuntimeRoot) -join [IO.Path]::PathSeparator
    # Use Qt's matching VC runtime pair, rather than Python's older copies.
    # Explicit inputs are kept first when PyInstaller deduplicates DLL names.
    $runtimeFiles = Get-ChildItem -LiteralPath $qtRuntimeRoot -Filter '*.dll' | Where-Object { $_.Name -match '^(msvcp140|vcruntime140|concrt140)' }
    foreach ($runtimeFile in $runtimeFiles) {
        $buildArgs += @('--add-binary', ($runtimeFile.FullName + ';.'))
    }
    $buildArgs += 'waveform_app.py'
    & $Python @buildArgs
    if ($LASTEXITCODE -ne 0) { throw 'PyInstaller build failed.' }
} finally {
    $env:PYTHONPATH = $previousPythonPath
    $env:PATH = $previousExecutablePath
}
Copy-Item -LiteralPath (Join-Path (Join-Path $buildRoot 'dist') ($appBaseName + '.exe')) -Destination (Join-Path $PSScriptRoot ($appBaseName + '.exe')) -Force
& $Python (Join-Path $PSScriptRoot 'package_release.py')
if ($LASTEXITCODE -ne 0) { throw 'Portable ZIP build failed.' }
Write-Output (Join-Path $PSScriptRoot ($appBaseName + '.exe'))
