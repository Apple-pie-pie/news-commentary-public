param(
  [string]$HostName = "",
  [int]$Port = 22,
  [string]$User = ""
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

if ([string]::IsNullOrWhiteSpace($HostName)) {
  throw "HostName is required. Example: -HostName your.server.example"
}

if ([string]::IsNullOrWhiteSpace($User)) {
  throw "User is required. Example: -User deploy"
}

& ssh -p $Port "$User@$HostName"