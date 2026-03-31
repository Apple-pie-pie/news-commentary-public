param(
  [ValidateSet("help", "bootstrap", "core", "step3", "assemble", "full", "build-frontend", "start-web", "stop-web", "status", "run-pipeline", "web-deploy", "deploy-full")]
  [string]$Mode = "help",
  [string]$HostName = "",
  [int]$Port = 22,
  [string]$User = "",
  [string]$WebHost = "127.0.0.1",
  [int]$WebPort = 8000,
  [string]$RemoteBaseDir = "~/remote-work",
  [string]$RemoteDir = "news-integration-and-commentary-writing-remote",
  [switch]$InstallDeps,
  [switch]$SkipUpload,
  [switch]$SkipRun
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

if ([string]::IsNullOrWhiteSpace($HostName)) {
  throw "HostName is required. Example: -HostName your.server.example"
}

if ([string]::IsNullOrWhiteSpace($User)) {
  throw "User is required. Example: -User deploy"
}

if ([string]::IsNullOrWhiteSpace($RemoteBaseDir)) {
  throw "RemoteBaseDir is required. Example: -RemoteBaseDir ~/autodl-tmp"
}

$repoRoot = Split-Path -Parent $PSScriptRoot
$tempArchive = Join-Path $env:TEMP "news-integration-and-commentary-writing-remote.tar.gz"
$remoteArchive = "$RemoteBaseDir/news-integration-and-commentary-writing-remote.tar.gz"
$remotePath = "$RemoteBaseDir/$RemoteDir"

function Require-Command {
  param([string]$Name)
  $cmd = Get-Command $Name -ErrorAction SilentlyContinue
  if (-not $cmd) {
    throw "Missing required command: $Name"
  }
}

Require-Command tar
Require-Command ssh
Require-Command scp

if (-not $SkipUpload) {
  if (Test-Path $tempArchive) {
    Remove-Item $tempArchive -Force
  }

  Push-Location $repoRoot
  try {
    $tarArgs = @(
      "-czf",
      $tempArchive,
      "--exclude=.git",
      "--exclude=.venv",
      "--exclude=.remote-venv",
      "--exclude=frontend/node_modules",
      "--exclude=frontend/dist",
      "--exclude=step3/node_modules",
      "--exclude=step1/data",
      "--exclude=step1/reports",
      "--exclude=step2/outputs",
      "--exclude=step3/outputs",
      "--exclude=step5/outputs",
      "--exclude=step/artifacts",
      "."
    )
    & tar @tarArgs
  }
  finally {
    Pop-Location
  }

  & ssh -p $Port "$User@$HostName" "mkdir -p $RemoteBaseDir"
  & scp -P $Port $tempArchive "${User}@${HostName}:$remoteArchive"
  & ssh -p $Port "$User@$HostName" "mkdir -p $remotePath; tar -xzf $remoteArchive -C $remotePath"
}

if (-not $SkipRun) {
  $installFlag = if ($InstallDeps) { "1" } else { "0" }
  $remoteCmd = "cd $remotePath; REMOTE_TEST_INSTALL=$installFlag REMOTE_WEB_HOST=$WebHost REMOTE_WEB_PORT=$WebPort bash remote-tests/remote_smoke.sh $Mode"
  & ssh -p $Port "$User@$HostName" $remoteCmd
}