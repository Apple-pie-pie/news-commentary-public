param(
  [string]$HostName = "",
  [int]$Port = 22,
  [string]$User = "",
  [int]$LocalPort = 18000,
  [string]$RemoteHost = "127.0.0.1",
  [int]$RemoteWebPort = 8000
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

if ([string]::IsNullOrWhiteSpace($HostName)) {
  throw "HostName is required. Example: -HostName your.server.example"
}

if ([string]::IsNullOrWhiteSpace($User)) {
  throw "User is required. Example: -User deploy"
}

Write-Host "Open SSH tunnel in background: 127.0.0.1:${LocalPort} -> ${RemoteHost}:${RemoteWebPort} @ ${User}@${HostName}:${Port}"
Write-Host "Enter the SSH password once. The command should return after the tunnel is ready."

& ssh -f -N -T `
  -o ExitOnForwardFailure=yes `
  -o ServerAliveInterval=30 `
  -o ServerAliveCountMax=3 `
  -L "${LocalPort}:${RemoteHost}:${RemoteWebPort}" `
  -p $Port `
  "$User@$HostName"