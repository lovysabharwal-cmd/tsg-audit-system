# Starts the phone test server and prints its HTTPS address. Needs Docker Desktop running.
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
function Rnd($n) { -join ((48..57) + (65..90) + (97..122) | Get-Random -Count $n | ForEach-Object { [char]$_ }) }
if (-not (Test-Path .env)) {
  "SECRET_KEY=$(Rnd 60)`nPOSTGRES_PASSWORD=$(Rnd 24)`nDEMO_PASSWORD=Tsg$(Rnd 8)7" | Set-Content -NoNewline -Encoding ascii .env
}
docker compose up -d --build
Write-Host "Waiting for the HTTPS link..."
$url = $null
for ($i = 0; $i -lt 60 -and -not $url; $i++) {
  $m = (docker compose logs tunnel 2>$null | Select-String -Pattern 'https://[a-z0-9-]+\.trycloudflare\.com' -AllMatches).Matches
  if ($m) { $url = $m[-1].Value } else { Start-Sleep 2 }
}
Write-Host ""
Write-Host "Server address for the app and portal: $url"
Write-Host ("Demo password: " + ((Get-Content .env | Select-String '^DEMO_PASSWORD=').Line -replace 'DEMO_PASSWORD=',''))
