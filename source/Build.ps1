param([string] $Python = 'python', [string] $Output = (Join-Path $PSScriptRoot '..\dist'))
$ErrorActionPreference = 'Stop'
$Python = (Get-Command $Python -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source
$work = Join-Path $PSScriptRoot '..\build'
$env:PYINSTALLER_CONFIG_DIR = Join-Path $work 'cache'
$env:PYTHONIOENCODING = 'utf-8'
New-Item -ItemType Directory -Path $work -Force | Out-Null
$manifest = Join-Path $PSScriptRoot 'app.manifest'
$identity = ([xml](Get-Content -LiteralPath $manifest -Raw)).assembly.assemblyIdentity
$version = [version]$identity.version
$displayVersion = $version.ToString(3)
$parts = $version.ToString(4).Replace('.', ',')
if (-not (Select-String -LiteralPath (Join-Path $PSScriptRoot 'app.py') -SimpleMatch ('VERSION = "' + $displayVersion + '"') -Quiet)) {
    throw "Launcher and manifest versions must agree with $displayVersion."
}
$versionFile = Join-Path $work 'win-version.txt'
@"
VSVersionInfo(
  ffi=FixedFileInfo(filevers=($parts), prodvers=($parts), mask=0x3f, flags=0, OS=0x40004, fileType=1, subtype=0, date=(0,0)),
  kids=[StringFileInfo([StringTable('040904B0', [
    StringStruct('FileDescription', 'Local Model Desk'),
    StringStruct('FileVersion', '$version'),
    StringStruct('OriginalFilename', 'LocalModelDesk.exe'),
    StringStruct('ProductName', 'Local Model Desk'),
    StringStruct('ProductVersion', '$displayVersion')])]),
    VarFileInfo([VarStruct('Translation', [1033,1200])])])
"@ | Set-Content -LiteralPath $versionFile -Encoding ascii
$buildPath = $env:Path
try {
    # Avoid collecting unrelated native DLLs from tools on the developer machine's PATH.
    $env:Path = (Split-Path $Python -Parent) + ';' + (Join-Path $env:WINDIR 'System32') + ';' + $env:WINDIR
    # PyInstaller logs to stderr. Windows PowerShell 5.1 turns redirected native stderr into error
    # records, which 'Stop' would treat as a failure; the exit code below is the real result.
    $ErrorActionPreference = 'Continue'
    # The embedded overview renders Rich panels, tables and text only.
    # Omit unused Markdown, syntax highlighting and enhanced exception formatting.
    & $Python -m PyInstaller --clean --noconfirm --onedir --windowed --noupx --name LocalModelDesk `
    --exclude-module rich.syntax --exclude-module rich.markdown --exclude-module rich.traceback `
    --exclude-module pygments --exclude-module markdown_it --exclude-module mdurl `
    --icon (Join-Path $PSScriptRoot 'assets\QwenDesk.ico') `
    --manifest $manifest --version-file $versionFile `
    --add-data ((Join-Path $PSScriptRoot 'assets') + ';assets') `
    --distpath $Output --workpath $work --specpath $work `
    (Join-Path $PSScriptRoot 'app.py')
    $code = $LASTEXITCODE
    $ErrorActionPreference = 'Stop'
    if ($code -ne 0) { throw "PyInstaller build failed (exit code $code)." }
}
finally { $env:Path = $buildPath; $ErrorActionPreference = 'Stop' }
Write-Host "Built: $(Join-Path $Output 'LocalModelDesk\LocalModelDesk.exe')"
