param([switch]$SkipFrontend, [switch]$Acceptance, [switch]$SideBySide)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$bin = Join-Path $root 'build\desktop'
if ($SideBySide) {
    $running = @(Get-Process -Name ScientificFlow -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Path)
    $bin = Join-Path $root 'build\desktop-python'
    $index = 2
    while ((Join-Path $bin 'ScientificFlow.exe') -in $running) {
        $bin = Join-Path $root "build\desktop-$index"
        $index++
    }
}
$compileOptions = @()
if ($Acceptance) {
    $bin = Join-Path $root 'build\desktop-acceptance'
    $compileOptions = @('/define:ACCEPTANCE')
}
New-Item -ItemType Directory -Path $bin -Force | Out-Null
if (!$SkipFrontend) {
    Push-Location (Join-Path $root 'frontend')
    try {
        npm.cmd run build
        if ($LASTEXITCODE) { throw 'Frontend build failed' }
    } finally { Pop-Location }
}
$lock = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'webview2.lock.json') -Raw | ConvertFrom-Json
$version = $lock.version
$package = Join-Path $HOME ".nuget\packages\microsoft.web.webview2\$version\microsoft.web.webview2.$version.nupkg"
if (!(Test-Path -LiteralPath $package)) {
    $package = Join-Path $root "build\microsoft.web.webview2.$version.nupkg"
    if (!(Test-Path -LiteralPath $package)) {
        Invoke-WebRequest -UseBasicParsing -Uri $lock.source -OutFile $package
    }
}
if ((Get-FileHash -LiteralPath $package -Algorithm SHA256).Hash -ne $lock.sha256) { throw 'WebView2 package hash mismatch' }
Add-Type -AssemblyName System.IO.Compression.FileSystem
$zip = [IO.Compression.ZipFile]::OpenRead($package)
try {
    foreach ($name in @('lib/net462/Microsoft.Web.WebView2.Core.dll','lib/net462/Microsoft.Web.WebView2.WinForms.dll',
                        'runtimes/win-x64/native/WebView2Loader.dll','LICENSE.txt','NOTICE.txt')) {
        $entry = $zip.GetEntry($name)
        $dest = Join-Path $bin $entry.Name
        [IO.Compression.ZipFileExtensions]::ExtractToFile($entry, $dest, $true)
    }
} finally { $zip.Dispose() }
$compiler = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
$exe = Join-Path $bin 'ScientificFlow.exe'
if ($Acceptance) { $exe = Join-Path $bin 'ScientificFlowAcceptance.exe' }
$icon = Join-Path $bin 'ScientificFlow.ico'
Add-Type -AssemblyName System.Drawing
$image = [Drawing.Bitmap]::new(64,64)
$graphics = [Drawing.Graphics]::FromImage($image)
$pen = [Drawing.Pen]::new([Drawing.Color]::White,5)
$pen.StartCap = $pen.EndCap = [Drawing.Drawing2D.LineCap]::Round
$brush = [Drawing.SolidBrush]::new([Drawing.ColorTranslator]::FromHtml('#625ad0'))
try {
    $graphics.SmoothingMode = [Drawing.Drawing2D.SmoothingMode]::AntiAlias
    $graphics.FillRectangle($brush,3,3,58,58)
    $graphics.DrawBezier($pen,11,35,24,-10,39,75,53,28)
    $file = [IO.File]::Create($icon)
    try { [Drawing.Icon]::FromHandle($image.GetHicon()).Save($file) } finally { $file.Dispose() }
} finally { $pen.Dispose(); $brush.Dispose(); $graphics.Dispose(); $image.Dispose() }
& $compiler @compileOptions /nologo /target:winexe /platform:x64 /codepage:65001 /optimize+ "/out:$exe" "/win32icon:$icon" "/lib:$bin" /reference:System.Windows.Forms.dll /reference:System.Drawing.dll /reference:System.Web.Extensions.dll /reference:Microsoft.Web.WebView2.Core.dll /reference:Microsoft.Web.WebView2.WinForms.dll (Join-Path $PSScriptRoot 'ScientificFlow.cs')
if ($LASTEXITCODE) { throw 'Desktop compilation failed' }
if ($Acceptance) { Write-Output $exe; return }
$shell = New-Object -ComObject WScript.Shell
$link = $shell.CreateShortcut((Join-Path $root 'ScientificFlow.lnk'))
$link.TargetPath = $exe
$link.WorkingDirectory = $root
$link.Description = 'ScientificFlow desktop'
$link.Save()
Write-Output $exe
