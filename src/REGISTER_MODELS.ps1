param(
    [string]$QwenGGUF = (Join-Path $PSScriptRoot 'models\Qwen3.5-9B-Q4_K_M.gguf'),
    [string]$GigaGGUF = (Join-Path $PSScriptRoot 'models\giga-embeddings-0826-480m-q8_0.gguf')
)
$ErrorActionPreference = 'Stop'
$env:OLLAMA_HOST = '127.0.0.1:11434'
$env:OLLAMA_NO_CLOUD = '1'
$spec = Get-Content -Raw (Join-Path $PSScriptRoot 'models\EXPECTED_MODEL.json') | ConvertFrom-Json
function Assert-ExactFile($file, $entry) {
    if (!(Test-Path -LiteralPath $file -PathType Leaf)) { throw "Required GGUF is missing: $file" }
    $item = Get-Item -LiteralPath $file
    if ($item.Length -ne $entry.size_bytes) { throw "Wrong GGUF size: $file" }
    $hash = (Get-FileHash -LiteralPath $item.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($hash -ne $entry.sha256) { throw "Wrong GGUF SHA256: $file" }
    return $item.FullName
}
$qwen = Assert-ExactFile $QwenGGUF $spec.qwen
$giga = Assert-ExactFile $GigaGGUF $spec.giga
Write-Host 'Both exact model files match the pinned byte sizes and SHA256.'
& ollama list
if ($LASTEXITCODE -ne 0) { throw 'Start local Ollama first; no remote service or downloads allowed.' }
$dir = Join-Path $PSScriptRoot 'models'
$q = Join-Path $dir 'Modelfile.qwen.pinned'
$g = Join-Path $dir 'Modelfile.giga.pinned'
@"
FROM "$qwen"
PARAMETER num_ctx 6144
PARAMETER temperature 0
PARAMETER num_predict 460
PARAMETER seed 42
"@ | Set-Content -Encoding utf8 -LiteralPath $q
@"
FROM "$giga"
PARAMETER num_ctx 2048
"@ | Set-Content -Encoding utf8 -LiteralPath $g
& ollama create $spec.qwen.ollama_tag -f $q
if ($LASTEXITCODE -ne 0) { throw 'Qwen registration failed' }
& ollama create $spec.giga.ollama_tag -f $g
if ($LASTEXITCODE -ne 0) { throw 'Giga registration failed' }
Write-Host 'Pinned local tags registered. Start START_MGTU.cmd and verify runtime before use.'
