param(
    [string]$Repo = "C:\claude\cheezeyverse",
    [string]$Time = "19:00",
    [string]$TaskName = "Cheezeyverse Daily Sim"
)

$ErrorActionPreference = "Stop"

$zone = (tzutil /g).Trim()
if ($zone -ne "Central Standard Time") {
    Write-Warning "This PC is on '$zone'. The task fires on the PC's clock, so 19:00 will not be 19:00 Chicago. Fix with: tzutil /s 'Central Standard Time'"
}

$script = Join-Path $Repo "engine\scripts\run_daily.cmd"
if (-not (Test-Path $script)) { throw "Not found: $script" }

$user = "$env:USERDOMAIN\$env:USERNAME"
$action = New-ScheduledTaskAction -Execute $script -Argument "daily" -WorkingDirectory $Repo
$trigger = New-ScheduledTaskTrigger -Daily -At $Time
$settings = New-ScheduledTaskSettingsSet `
    -StartWhenAvailable `
    -MultipleInstances IgnoreNew `
    -ExecutionTimeLimit (New-TimeSpan -Hours 3) `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
# Interactive only: the game is driven with real mouse clicks, so the task must run inside the
# logged-in desktop session. Never "run whether user is logged on or not".
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited

Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger `
    -Settings $settings -Principal $principal -Force | Out-Null

Get-ScheduledTask -TaskName $TaskName | Get-ScheduledTaskInfo | Format-List TaskName, NextRunTime
Write-Host "Registered '$TaskName' for $Time daily as $user. Test it with: schtasks /Run /TN `"$TaskName`""
