$ErrorActionPreference = 'Stop'
$project = $PSScriptRoot
$name = 'AI News Relay'
$python = Join-Path $project '.venv\Scripts\pythonw.exe'
if (-not (Test-Path $python)) { throw 'Create the project virtual environment first.' }
if (Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue) { throw 'Task already exists.' }
$action = New-ScheduledTaskAction -Execute $python -Argument '-m app.background' -WorkingDirectory $project
$trigger = New-ScheduledTaskTrigger -AtLogOn -User ([System.Security.Principal.WindowsIdentity]::GetCurrent().Name)
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Settings $settings -Description 'AI News Relay local scheduler' | Out-Null

