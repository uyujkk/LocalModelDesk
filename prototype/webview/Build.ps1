param(
    [string] $Python = 'python',
    [string] $Sdk = "$env:USERPROFILE\.nuget\packages\microsoft.web.webview2\1.0.3179.45",
    [string] $Output = (Join-Path $PSScriptRoot '..\..\validation\webview-lab'),
    [switch] $HostOnly
)
$ErrorActionPreference = 'Stop'
$csc = "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
$src = (Resolve-Path (Join-Path $PSScriptRoot '..\..\source')).Path
$lib = Join-Path $Sdk 'lib\net462'
$stage = Join-Path $Output 'LocalModelDeskLab'
$work = Join-Path $Output 'work'
New-Item -ItemType Directory -Force -Path $stage, $work | Out-Null
$stage = (Resolve-Path $stage).Path
if (-not $HostOnly) {
    if (Test-Path -LiteralPath "$stage\core") {throw 'Select a fresh output directory or use -HostOnly.'}
    $env:PYINSTALLER_CONFIG_DIR = Join-Path $work 'cache'
    & $Python -m PyInstaller --onedir --noupx --log-level WARN --distpath $stage --workpath $work --specpath $work --add-data "$src\assets\models.json;assets" "$src\probe_core.py"
    if ($LASTEXITCODE -ne 0) {throw 'Core build failed.'}
    Rename-Item -LiteralPath "$stage\probe_core" -NewName core
}
if (!(Test-Path -LiteralPath "$stage\core\probe_core.exe")) {throw 'Core executable missing.'}
foreach ($file in 'Microsoft.Web.WebView2.Core.dll', 'Microsoft.Web.WebView2.WinForms.dll') {
    Copy-Item -LiteralPath (Join-Path $lib $file) -Destination $stage
}
Copy-Item -LiteralPath "$Sdk\runtimes\win-x64\native\WebView2Loader.dll" -Destination $stage
Copy-Item -LiteralPath "$Sdk\LICENSE.txt" -Destination "$stage\WebView2-LICENSE.txt"
Copy-Item -LiteralPath "$Sdk\NOTICE.txt" -Destination "$stage\WebView2-NOTICE.txt"
& $csc /nologo /target:winexe /platform:x64 /optimize+ "/out:$stage\LocalModelDeskLab.exe" "/win32icon:$src\assets\QwenDesk.ico" "/win32manifest:$src\app.manifest" /r:System.Windows.Forms.dll /r:System.Drawing.dll "/r:$stage\Microsoft.Web.WebView2.Core.dll" "/r:$stage\Microsoft.Web.WebView2.WinForms.dll" "/resource:$PSScriptRoot\workbench.html,workbench.html" "/resource:$PSScriptRoot\check.js,check.js" "$PSScriptRoot\Preview.cs"
if ($LASTEXITCODE -ne 0) {throw 'Host build failed.'}
Write-Output "Built $stage\LocalModelDeskLab.exe"
