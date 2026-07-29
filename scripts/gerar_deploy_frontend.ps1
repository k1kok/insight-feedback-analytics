$ErrorActionPreference = "Stop"

$ProjectRoot = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot ".."))
$Source = [System.IO.Path]::GetFullPath((Join-Path $ProjectRoot "frontend"))
$Destination = [System.IO.Path]::GetFullPath((Join-Path $ProjectRoot "deploy\frontend"))
$ExpectedDestination = [System.IO.Path]::GetFullPath((Join-Path $ProjectRoot "deploy\frontend"))

if ($Destination -ne $ExpectedDestination -or -not $Destination.StartsWith($ProjectRoot)) {
    throw "Destino de deploy fora da pasta principal."
}

if (-not (Test-Path -LiteralPath $Source)) {
    throw "Frontend principal nao encontrado em: $Source"
}

if (Test-Path -LiteralPath $Destination) {
    Remove-Item -LiteralPath $Destination -Recurse -Force
}
New-Item -ItemType Directory -Path $Destination -Force | Out-Null

$Files = @(
    "index.html",
    "login.html",
    "cadastro.html",
    "dashboard.html",
    "feedback.html",
    "redefinir-senha.html",
    "_redirects",
    "_headers"
)
$Directories = @("css", "js", "assets")

foreach ($File in $Files) {
    $Origin = Join-Path $Source $File
    if (-not (Test-Path -LiteralPath $Origin)) {
        throw "Arquivo obrigatorio ausente: $Origin"
    }
    Copy-Item -LiteralPath $Origin -Destination (Join-Path $Destination $File)
}

foreach ($Directory in $Directories) {
    $Origin = Join-Path $Source $Directory
    if (-not (Test-Path -LiteralPath $Origin)) {
        throw "Diretorio obrigatorio ausente: $Origin"
    }
    Copy-Item -LiteralPath $Origin -Destination (Join-Path $Destination $Directory) -Recurse
}

$ForbiddenFiles = Get-ChildItem -LiteralPath $Destination -Recurse -Force -File | Where-Object {
    $_.Name -match "^\.env(?:\..*)?$" -or
    $_.Extension -in @(".py", ".sql", ".zip", ".log", ".pyc")
}
if ($ForbiddenFiles) {
    throw "Pacote contem arquivo proibido: $($ForbiddenFiles.FullName -join ', ')"
}

$TextFiles = Get-ChildItem -LiteralPath $Destination -Recurse -File | Where-Object {
    $_.Extension -in @(".html", ".css", ".js", ".txt") -or $_.Name -in @("_headers", "_redirects")
}
foreach ($TextFile in $TextFiles) {
    $Content = [System.IO.File]::ReadAllText($TextFile.FullName)
    if ($Content -match "(?<![A-Za-z])[A-Za-z]:\\(?!/)") {
        throw "Caminho absoluto do Windows encontrado em: $($TextFile.FullName)"
    }
    if ($Content -match "(?:localhost|127\.0\.0\.1):8000") {
        throw "Porta antiga 8000 encontrada em: $($TextFile.FullName)"
    }
    if ($Content -match "SUPABASE_SERVICE_ROLE_KEY|WHATSAPP_ACCESS_TOKEN|SMTP_PASSWORD|GEMINI_API_KEY|META_APP_SECRET|sb_secret_") {
        throw "Nome ou valor de segredo proibido no frontend: $($TextFile.FullName)"
    }
}

$Config = [System.IO.File]::ReadAllText((Join-Path $Destination "js\config.js"))
if ($Config -match 'PRODUCTION_API_URL\s*=\s*"COLOCAR_URL_DO_RENDER_AQUI"') {
    Write-Warning "Pacote gerado com placeholder. Configure a URL do Render no frontend principal e gere novamente antes de publicar."
}

Write-Output "Pacote Netlify gerado em: $Destination"
Write-Output "Arquivos: $((Get-ChildItem -LiteralPath $Destination -Recurse -File).Count)"
