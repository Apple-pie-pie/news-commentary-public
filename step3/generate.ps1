param(
  [string]$TextFile = "input.txt",
  [int]$Count = 6,
  [int]$Width = 1024,
  [int]$Height = 1024
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

function Get-EnvRequired {
  param([string]$Name)
  $value = [Environment]::GetEnvironmentVariable($Name)
  if ([string]::IsNullOrWhiteSpace($value)) {
    throw "Missing environment variable: $Name"
  }
  return $value
}

function Get-NowTag {
  Get-Date -Format "yyyyMMdd_HHmmss"
}

function Parse-JsonSafe {
  param([string]$Text)
  try {
    return $Text | ConvertFrom-Json
  }
  catch {
    $start = $Text.IndexOf("{")
    $end = $Text.LastIndexOf("}")
    if ($start -ge 0 -and $end -gt $start) {
      $slice = $Text.Substring($start, $end - $start + 1)
      return $slice | ConvertFrom-Json
    }
    throw "Failed to parse JSON from DeepSeek response"
  }
}

function Invoke-DeepSeekPromptPack {
  param(
    [string]$Article,
    [int]$ImageCount
  )

  $apiKey = Get-EnvRequired "DEEPSEEK_API_KEY"
  $baseUrl = [Environment]::GetEnvironmentVariable("DEEPSEEK_BASE_URL")
  if ([string]::IsNullOrWhiteSpace($baseUrl)) { $baseUrl = "https://api.deepseek.com" }

  $model = [Environment]::GetEnvironmentVariable("DEEPSEEK_MODEL")
  if ([string]::IsNullOrWhiteSpace($model)) { $model = "deepseek-chat" }

  $systemText = "你是一名资深视觉总监与金融编辑。你的任务是把一篇宏观财经文章拆解成可直接用于文生图的多组提示词。要求：风格差异强、视觉抓眼、叙事准确、避免血腥暴力细节。必须输出严格JSON，不要输出多余文本。"

  $userPayload = @{
    task = "基于下面文章生成图片创作包"
    requirements = @{
      image_count = $ImageCount
      language = "zh-CN"
      diversity_dimensions = @("视觉风格", "构图", "色彩脚本", "镜头景别", "信息密度")
      must_include_topics = @()
      output_schema = @{
        article_title = "string"
        summary_120_cn = "string"
        prompts = @(
          @{
            id = "number"
            title = "string"
            style = "string"
            prompt = "string"
            negative_prompt = "string"
          }
        )
      }
    }
    article = $Article
  }

  $body = @{
    model = $model
    temperature = 0.8
    response_format = @{ type = "json_object" }
    messages = @(
      @{ role = "system"; content = $systemText },
      @{ role = "user"; content = ($userPayload | ConvertTo-Json -Depth 10 -Compress) }
    )
  } | ConvertTo-Json -Depth 12

  $headers = @{
    Authorization = "Bearer $apiKey"
    "Content-Type" = "application/json"
  }

  $res = Invoke-RestMethod -Uri "$baseUrl/chat/completions" -Method Post -Headers $headers -Body $body
  $content = $res.choices[0].message.content
  if ([string]::IsNullOrWhiteSpace($content)) {
    throw "DeepSeek API returned empty content"
  }

  $pack = Parse-JsonSafe -Text $content
  if (-not $pack.prompts -or $pack.prompts.Count -eq 0) {
    throw "DeepSeek output does not include prompts array"
  }

  return $pack
}

function Save-ImageFromHF {
  param(
    [string]$Prompt,
    [string]$NegativePrompt,
    [string]$OutPath,
    [int]$Width,
    [int]$Height
  )

  $token = Get-EnvRequired "HF_TOKEN"
  $model = [Environment]::GetEnvironmentVariable("HF_MODEL")
  if ([string]::IsNullOrWhiteSpace($model)) { $model = "black-forest-labs/FLUX.1-dev" }

  $headers = @{ Authorization = "Bearer $token" }
  $body = @{
    inputs = $Prompt
    parameters = @{
      negative_prompt = $NegativePrompt
      width = $Width
      height = $Height
    }
  } | ConvertTo-Json -Depth 8

  Invoke-WebRequest -Uri "https://api-inference.huggingface.co/models/$model" -Method Post -Headers $headers -ContentType "application/json" -Body $body -OutFile $OutPath
}

function Save-ImageFromA1111 {
  param(
    [string]$Prompt,
    [string]$NegativePrompt,
    [string]$OutPath,
    [int]$Width,
    [int]$Height
  )

  $baseUrl = [Environment]::GetEnvironmentVariable("A1111_BASE_URL")
  if ([string]::IsNullOrWhiteSpace($baseUrl)) { $baseUrl = "http://127.0.0.1:7860" }

  $steps = [Environment]::GetEnvironmentVariable("A1111_STEPS")
  if ([string]::IsNullOrWhiteSpace($steps)) { $steps = 28 }

  $cfgScale = [Environment]::GetEnvironmentVariable("A1111_CFG_SCALE")
  if ([string]::IsNullOrWhiteSpace($cfgScale)) { $cfgScale = 6 }

  $sampler = [Environment]::GetEnvironmentVariable("A1111_SAMPLER")
  if ([string]::IsNullOrWhiteSpace($sampler)) { $sampler = "DPM++ 2M Karras" }

  $body = @{
    prompt = $Prompt
    negative_prompt = $NegativePrompt
    width = $Width
    height = $Height
    steps = [int]$steps
    cfg_scale = [double]$cfgScale
    sampler_name = $sampler
    batch_size = 1
    n_iter = 1
  } | ConvertTo-Json -Depth 8

  $res = Invoke-RestMethod -Uri "$baseUrl/sdapi/v1/txt2img" -Method Post -ContentType "application/json" -Body $body
  if (-not $res.images -or $res.images.Count -eq 0) {
    throw "A1111 returned no images"
  }

  $b64 = $res.images[0]
  if ($b64.Contains(",")) {
    $b64 = $b64.Split(",")[1]
  }

  [IO.File]::WriteAllBytes($OutPath, [Convert]::FromBase64String($b64))
}

function Save-Image {
  param(
    [string]$Prompt,
    [string]$NegativePrompt,
    [string]$OutPath,
    [int]$Width,
    [int]$Height
  )

  $backend = [Environment]::GetEnvironmentVariable("IMAGE_BACKEND")
  if ([string]::IsNullOrWhiteSpace($backend)) { $backend = "hf" }
  $backend = $backend.ToLowerInvariant()

  if ($backend -eq "hf") {
    Save-ImageFromHF -Prompt $Prompt -NegativePrompt $NegativePrompt -OutPath $OutPath -Width $Width -Height $Height
    return
  }

  if ($backend -eq "local_a1111") {
    Save-ImageFromA1111 -Prompt $Prompt -NegativePrompt $NegativePrompt -OutPath $OutPath -Width $Width -Height $Height
    return
  }

  throw "Unsupported IMAGE_BACKEND: $backend"
}

if (-not (Test-Path -Path $TextFile)) {
  throw "Text file not found: $TextFile"
}

$article = Get-Content -Path $TextFile -Raw -Encoding UTF8
$runId = Get-NowTag
$outDir = Join-Path -Path "outputs" -ChildPath $runId
New-Item -Path $outDir -ItemType Directory -Force | Out-Null

Write-Host "[1/3] Calling DeepSeek for $Count diversified prompts..."
$pack = Invoke-DeepSeekPromptPack -Article $article -ImageCount $Count
$packJson = $pack | ConvertTo-Json -Depth 12
$promptFile = Join-Path -Path $outDir -ChildPath "prompts.json"
Set-Content -Path $promptFile -Value $packJson -Encoding UTF8

Write-Host "[2/3] Generating images via backend: $([Environment]::GetEnvironmentVariable('IMAGE_BACKEND'))"
$prompts = @($pack.prompts)
$limit = [Math]::Min($Count, $prompts.Count)

for ($i = 0; $i -lt $limit; $i++) {
  $p = $prompts[$i]
  $title = if ([string]::IsNullOrWhiteSpace([string]$p.title)) { "image-$($i + 1)" } else { [string]$p.title }
  $fileName = "{0:D2}.png" -f ($i + 1)
  $outPath = Join-Path -Path $outDir -ChildPath $fileName

  Write-Host "  - ($($i + 1)/$limit) $title"
  Save-Image -Prompt ([string]$p.prompt) -NegativePrompt ([string]$p.negative_prompt) -OutPath $outPath -Width $Width -Height $Height
}

Write-Host "[3/3] Done. Output directory: $outDir"
Write-Host "Prompt package: $promptFile"
