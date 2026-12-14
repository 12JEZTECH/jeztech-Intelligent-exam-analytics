$ErrorActionPreference = 'Stop'
$config = Get-Content 'C:\ProgramData\JEZTECH\backup.json' -Raw | ConvertFrom-Json
$drive = Get-Volume -DriveLetter $config.driveLetter
if ($drive.UniqueId -ne $config.volumeId) { throw 'Expected external backup volume not connected' }
$root = "$($config.driveLetter):\JEZTECH-backups"
New-Item -ItemType Directory -Force -Path $root | Out-Null
$stamp = [DateTime]::UtcNow.ToString('yyyyMMddTHHmmssfffZ')
$stage = Join-Path $root ".pending-$stamp"
$tmp = Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString())
New-Item -ItemType Directory -Path $stage,$tmp | Out-Null
try {
  $env:PGSERVICEFILE = $config.serviceFile
  $env:PGPASSFILE = $config.passwordFile
  $dump = Join-Path $tmp 'database.dump'
  & $config.pgDump --no-password --format=custom --no-owner --no-acl --dbname=service=jeztech_backup --file=$dump
  if ($LASTEXITCODE -ne 0) { throw 'Database dump failed' }
  & $config.pgRestore --list $dump | Out-Null
  if ($LASTEXITCODE -ne 0) { throw 'Archive validation failed' }
  $file = Join-Path $stage "jeztech-$stamp.dump.age"
  & $config.age -r $config.recipient -o $file $dump
  if ($LASTEXITCODE -ne 0) { throw 'Encryption failed' }
  $hash = (Get-FileHash -Algorithm SHA256 $file).Hash
  Set-Content -Encoding ASCII -Path "$file.sha256" -Value $hash
  $final = Join-Path $root $stamp
  Move-Item -LiteralPath $stage -Destination $final
  $saved = Join-Path $final "jeztech-$stamp.dump.age"
  if ((Get-FileHash -Algorithm SHA256 $saved).Hash -ne $hash) { throw 'Checksum mismatch' }
  Write-Output "Verified encrypted backup $stamp"
} finally {
  Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue
  if (Test-Path -LiteralPath $stage) { Remove-Item -LiteralPath $stage -Recurse -Force }
}
