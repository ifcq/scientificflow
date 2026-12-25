# Local project configuration. Do not replace user settings.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$python = (Resolve-Path -LiteralPath (Join-Path $root '.venv\Scripts\python.exe')).Path
$server = (Resolve-Path -LiteralPath (Join-Path $root 'scientificflow\mcp_server.py')).Path
$folder = Join-Path $root '.codex'
$path = Join-Path $folder 'config.toml'
$command = ConvertTo-Json -InputObject $python -Compress
$scriptPath = ConvertTo-Json -InputObject $server -Compress
$content = @"
[mcp_servers.scientificflow]
command = $command
args = ["-I", "-B", $scriptPath]
"@
if (Test-Path -LiteralPath $path) {
    if ([IO.File]::ReadAllText($path).Trim() -ne $content.Trim()) {
        throw "Existing config preserved. Merge this entry in $path manually if needed: $([Environment]::NewLine)$content"
    }
} else {
    New-Item -ItemType Directory -Path $folder -Force | Out-Null
    $file = [IO.File]::Open($path, [IO.FileMode]::CreateNew)
    try {
        $bytes = [Text.Encoding]::UTF8.GetBytes($content + [Environment]::NewLine)
        $file.Write($bytes, 0, $bytes.Length)
    } finally { $file.Dispose() }
}
Write-Output $path
