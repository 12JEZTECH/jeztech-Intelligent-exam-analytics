# Run elevated after configuring backup.json and PostgreSQL credentials.
$ErrorActionPreference='Stop'
$script='C:\ProgramData\JEZTECH\windows-backup.ps1'
if (!(Test-Path $script)) { throw 'Install backup script first' }
if (!(Test-Path 'C:\ProgramData\JEZTECH\backup.json')) { throw 'Configure backup.json first' }
$credential=Get-Credential -Message 'Dedicated Windows backup account'
$action=New-ScheduledTaskAction -Execute 'powershell.exe' -Argument '-NoProfile -NonInteractive -File "C:\ProgramData\JEZTECH\windows-backup.ps1"'
$trigger=New-ScheduledTaskTrigger -Daily -At 2am
$settings=New-ScheduledTaskSettingsSet -StartWhenAvailable -WakeToRun -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 4) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 15)
Register-ScheduledTask -TaskName 'JEZTECH Daily Encrypted Backup' -Action $action -Trigger $trigger -Settings $settings -User $credential.UserName -Password $credential.GetNetworkCredential().Password -RunLevel Limited -Force
Start-ScheduledTask -TaskName 'JEZTECH Daily Encrypted Backup'
