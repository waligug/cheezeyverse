# Helper functions for tools/deploy/deploy.ps1 (dot-sourced by deploy.ps1).

function Say {
    param([string]$Text)
    [Console]::Out.WriteLine($Text)
}

function Sanitize-Text {
    param([string]$Text)
    if (-not $Text) { return '' }
    $s = [regex]::Replace($Text, 'postgres(?:ql)?://[^\s''"]+', '[REDACTED]', 'IgnoreCase')
    $s = [regex]::Replace($s, '([?&]password=)[^&\s''"]+', '$1[REDACTED]', 'IgnoreCase')
    $s = [regex]::Replace($s, '(\bpassword\s*=\s*)(?:''(?:\\.|[^''])*''|(?:\\.|[^\s''])+)', '$1[REDACTED]', 'IgnoreCase')
    return $s
}

function Get-ActualPauseState {
    return [bool](Test-Path -LiteralPath (Join-Path $LiveDir 'var\PAUSED'))
}

function Get-ActualPauseText {
    $p = Join-Path $LiveDir 'var\PAUSED'
    if (-not (Test-Path -LiteralPath $p -PathType Leaf)) { return '' }
    try { return (Get-Content -LiteralPath $p -Raw -Encoding UTF8).Trim() } catch { return '' }
}

function Write-Utf8NoBom {
    param([string]$Path, [string]$Content)
    $enc = New-Object System.Text.UTF8Encoding($false)
    $tmpPath = $Path + '.' + ([Guid]::NewGuid().ToString('N').Substring(0, 6)) + '.tmp'
    [System.IO.File]::WriteAllText($tmpPath, $Content, $enc)
    Move-Item -LiteralPath $tmpPath -Destination $Path -Force
}

function Flush-DeployRecord {
    if (-not $script:RecordPath) { return }
    $parent = Split-Path -Parent $script:RecordPath
    if (-not (Test-Path -LiteralPath $parent)) {
        New-Item -ItemType Directory -Force -Path $parent | Out-Null
    }
    $record = [ordered]@{
        operation_id = $script:OperationId
        timestamp = $script:Timestamp
        from = $script:RecordState.from
        to = $script:RecordState.to
        phase = $script:RecordState.phase
        classification = $script:RecordState.classification
        changed_files = @($script:RecordState.changed_files)
        current_migration = $script:RecordState.current_migration
        migrations_applied = @($script:MigrationsApplied)
        steps = @($script:Steps)
        result = $script:RecordState.result
        reverted = $false
        pre_paused = [bool]$script:RecordState.pre_paused
        pre_pause_reason = [string]$script:RecordState.pre_pause_reason
        pause_active = (Get-ActualPauseState)
        pause_reason = (Get-ActualPauseText)
        error = (Sanitize-Text $script:RecordState.error)
    }
    Write-Utf8NoBom -Path $script:RecordPath -Content ($record | ConvertTo-Json -Depth 6)
}

function Init-DeployRecord {
    param([string]$Suffix = '')
    $script:RecordPath = Join-Path $DeployLogRoot ($script:OperationId + $Suffix + '.json')
    if (Test-Path -LiteralPath $script:RecordPath) {
        throw ("refused: deploy record already exists at {0}" -f $script:RecordPath)
    }
    Flush-DeployRecord
}

function Log-Step {
    param([string]$Name, [string]$Status, [string]$Detail)
    $clean = Sanitize-Text $Detail
    Say ("[{0}] {1}: {2}" -f $Status, $Name, $clean)
    [void]$script:Steps.Add([ordered]@{
        step = $Name
        status = $Status
        detail = $clean
        at = (Get-Date).ToUniversalTime().ToString('o')
    })
    Flush-DeployRecord
}

function Acquire-SaveLock {
    $varDir = Join-Path $LiveDir 'var'
    if (-not (Test-Path -LiteralPath $varDir)) {
        New-Item -ItemType Directory -Force -Path $varDir | Out-Null
    }
    $lockPath = Join-Path $varDir 'save-operation.lock'
    $fs = $null
    try {
        $fs = [System.IO.File]::Open($lockPath, [System.IO.FileMode]::OpenOrCreate, [System.IO.FileAccess]::ReadWrite, [System.IO.FileShare]::ReadWrite)
        if ($fs.Length -eq 0) {
            $fs.WriteByte(0)
            $fs.Flush()
        }
        $fs.Lock(0, 1)
        $script:SaveLockStream = $fs
        Log-Step 'lock' 'OK' ("acquired runner SaveLock ({0})" -f $lockPath)
    } catch {
        if ($fs) { try { $fs.Dispose() } catch {} }
        throw ("BUSY: could not acquire runner SaveLock at {0} (a sim or another deploy is active)" -f $lockPath)
    }
}

function Release-SaveLock {
    if ($null -ne $script:SaveLockStream) {
        try { $script:SaveLockStream.Unlock(0, 1) } catch {}
        try { $script:SaveLockStream.Dispose() } catch {}
        $script:SaveLockStream = $null
    }
}

function Invoke-Git {
    param([string[]]$GitArgs)
    $prev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        $out = & git -C $RepoDir @GitArgs 2>&1
        $code = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $prev
    }
    return @{
        Code = $code
        Text = Sanitize-Text ((($out | ForEach-Object { $_.ToString() }) -join "`n").Trim())
    }
}

function Invoke-Runner {
    param([string[]]$RunnerArgs)
    $runPy = Join-Path $RepoDir 'engine\run.py'
    $prev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        $out = & $VenvPython -u $runPy @RunnerArgs 2>&1
        $code = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $prev
    }
    return @{
        Code = $code
        Text = Sanitize-Text ((($out | ForEach-Object { $_.ToString() }) -join "`n").Trim())
    }
}

function Invoke-MigrateApplyStreaming {
    param([bool]$UseForce)
    $runPy = Join-Path $RepoDir 'engine\run.py'
    $argStr = "-u `"$runPy`" migrate apply"
    if ($UseForce) { $argStr += ' --force' }
    $script:RecordState.current_migration = '(starting)'
    Flush-DeployRecord

    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $VenvPython
    $psi.Arguments = $argStr
    $psi.WorkingDirectory = $RepoDir
    $psi.UseShellExecute = $false
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.CreateNoWindow = $true
    $proc = New-Object System.Diagnostics.Process
    $proc.StartInfo = $psi
    [void]$proc.Start()
    $stderrTask = $proc.StandardError.ReadToEndAsync()
    $flushErr = ''
    try {
        while (-not $proc.StandardOutput.EndOfStream) {
            $line = $proc.StandardOutput.ReadLine()
            if ($null -eq $line) { break }
            $cleanLine = Sanitize-Text $line
            Say ("  migrate: {0}" -f $cleanLine)
            if ($line -match '^applying_json:\s*(\{.+\})$') {
                $obj = $Matches[1] | ConvertFrom-Json
                $script:RecordState.current_migration = [string]$obj.name
                try { Flush-DeployRecord } catch { $flushErr = $_.Exception.Message }
            } elseif ($line -match '^applied_json:\s*(\{.+\})$') {
                $obj = $Matches[1] | ConvertFrom-Json
                [void]$script:MigrationsApplied.Add([ordered]@{ name = [string]$obj.name; sha256 = [string]$obj.sha256 })
                $script:RecordState.current_migration = ''
                try { Flush-DeployRecord } catch { $flushErr = $_.Exception.Message }
            }
        }
    } finally {
        try {
            while (-not $proc.StandardOutput.EndOfStream) { $null = $proc.StandardOutput.ReadLine() }
        } catch {}
        $proc.WaitForExit()
        $errText = ''
        try { $errText = Sanitize-Text ($stderrTask.GetAwaiter().GetResult().Trim()) } catch {}
    }
    $exitCode = $proc.ExitCode
    if ($flushErr) {
        $msg = "record write failed while migrating ($flushErr); child exited $exitCode"
        if ($errText) { $msg += "; stderr: $errText" }
        return @{ Code = 1; Err = $msg }
    }
    return @{ Code = $exitCode; Err = $errText }
}

function Get-PythonProcesses {
    return @(Get-CimInstance Win32_Process -Filter "Name LIKE 'python%'" -ErrorAction Stop)
}

function Get-SimProcess {
    $hits = @()
    foreach ($p in (Get-PythonProcesses)) {
        if ($p.CommandLine -and ($p.CommandLine -match 'engine[\\/]run\.py["'']?\s+(daily|now|preseason)\b')) {
            $hits += $p
        }
    }
    return $hits
}

function Get-TaskProcessPattern {
    param([string]$TaskName)
    $venvScripts = [regex]::Escape((Split-Path -Parent ([System.IO.Path]::GetFullPath($VenvPython))))
    $pyExe = $venvScripts + '[\\/]pythonw?\.exe'
    if ($TaskName -eq 'Cheezeyverse v2 Watch') {
        $scriptPath = [regex]::Escape([System.IO.Path]::GetFullPath((Join-Path $RepoDir 'engine\run.py')))
        return $pyExe + '.*' + $scriptPath + '["'']?\s+watch\b'
    }
    if ($TaskName -eq 'Cheezeyverse v2 Bot') {
        $botPath = [regex]::Escape([System.IO.Path]::GetFullPath((Join-Path $LiveDir 'bot_task.py')))
        return $pyExe + '.*' + $botPath + '(?:["'']|\s|$)'
    }
    throw ("unrecognized task name '{0}'; refusing to match arbitrary processes" -f $TaskName)
}

function Get-TaskEnginePids {
    param([string]$TaskName)
    try {
        $svc = New-Object -ComObject Schedule.Service
        $svc.Connect()
        $pids = @()
        foreach ($rt in $svc.GetRunningTasks(0)) {
            if ($rt.Name -eq $TaskName -and $rt.EnginePID -gt 0) {
                $pids += [int]$rt.EnginePID
            }
        }
        return @{ Available = $true; Pids = $pids }
    } catch {
        return @{ Available = $false; Pids = @() }
    }
}

function Test-DescendsFromPid {
    param([int]$ChildPid, [int[]]$AncestorPids, [hashtable]$ParentMap)
    $cur = $ChildPid
    for ($hop = 0; $hop -lt 10; $hop++) {
        if ($AncestorPids -contains $cur) { return $true }
        if (-not $ParentMap.ContainsKey($cur)) { break }
        $nxt = $ParentMap[$cur]
        if ($nxt -le 0 -or $nxt -eq $cur) { break }
        $cur = $nxt
    }
    return $false
}

function Test-TaskProcessRunning {
    param([string]$TaskName)
    $pat = Get-TaskProcessPattern -TaskName $TaskName
    $allProcs = @(Get-CimInstance Win32_Process -ErrorAction Stop)
    $parentMap = @{}
    foreach ($ap in $allProcs) { $parentMap[[int]$ap.ProcessId] = [int]$ap.ParentProcessId }
    $matchedProcs = @()
    foreach ($p in $allProcs) {
        if ($p.Name -like 'python*' -and $p.CommandLine -and ($p.CommandLine -match $pat)) {
            $matchedProcs += $p
        }
    }
    if ($matchedProcs.Count -eq 0) { return $false }
    $eng = Get-TaskEnginePids -TaskName $TaskName
    if ($eng.Available -and $eng.Pids.Count -gt 0) {
        foreach ($m in $matchedProcs) {
            if (Test-DescendsFromPid -ChildPid ([int]$m.ProcessId) -AncestorPids $eng.Pids -ParentMap $parentMap) {
                return $true
            }
        }
        return $false
    }
    Say ("[WARN] task-ownership: COM Schedule.Service EnginePID unavailable for '{0}'; matched anchored command line only" -f $TaskName)
    return $true
}

function Get-MinutesUntilSim {
    $pyCode = "import sys; sys.path.insert(0, r'$RepoDir\engine'); from cv import config; from cv.runner.migrate import minutes_until_next_sim; print(f'{minutes_until_next_sim(config.load()):.1f}')"
    $prev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        $out = & $VenvPython -c $pyCode 2>&1
        $code = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $prev
    }
    if ($code -ne 0) {
        throw ("could not read runner sim schedule: " + (Sanitize-Text (($out | ForEach-Object { $_.ToString() }) -join ' ')))
    }
    return [double](($out | Select-Object -Last 1).ToString().Trim())
}

function Test-ReparsePoint {
    param([string]$PathToCheck)
    if (-not (Test-Path -LiteralPath $PathToCheck)) { return $false }
    $item = Get-Item -LiteralPath $PathToCheck -Force
    return [bool]($item.Attributes -band [System.IO.FileAttributes]::ReparsePoint)
}

function Assert-NoReparseAncestorsOrTree {
    param([string]$TargetPath)
    $full = [System.IO.Path]::GetFullPath($TargetPath)
    $cur = $full
    while ($cur -and ($cur -ne [System.IO.Path]::GetPathRoot($cur))) {
        if (Test-ReparsePoint $cur) { throw ("refused: reparse point detected on path {0}" -f $cur) }
        $cur = Split-Path -Parent $cur
    }
    if (Test-Path -LiteralPath $full -PathType Container) {
        Get-ChildItem -LiteralPath $full -Recurse -Force -ErrorAction Stop | ForEach-Object {
            if ($_.Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
                throw ("refused: nested reparse point detected at {0}" -f $_.FullName)
            }
        }
    }
}

function Stop-ManagedTasks {
    foreach ($name in $TaskNames) {
        $null = Get-TaskProcessPattern -TaskName $name
        $task = Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
        if (-not $task) { throw ("scheduled task '{0}' not found" -f $name) }
        if ($task.State -eq 'Running') {
            Stop-ScheduledTask -TaskName $name
            [void]$script:TasksStillStopped.Add($name)
            $stopped = $false
            for ($i = 0; $i -lt 15; $i++) {
                Start-Sleep -Seconds 1
                $t = Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
                if ($t -and $t.State -ne 'Running' -and (-not (Test-TaskProcessRunning -TaskName $name))) {
                    $stopped = $true
                    break
                }
            }
            if (-not $stopped) { throw ("task '{0}' did not stop cleanly within 15s" -f $name) }
            Log-Step 'stop-task' 'OK' ("stopped '{0}' and confirmed process exited" -f $name)
        } else {
            Log-Step 'stop-task' 'OK' ("'{0}' was already {1}" -f $name, $task.State)
        }
    }
}

function Start-OutstandingTasks {
    param([switch]$IsolateLogging)
    $outcomes = @()
    $remaining = @($script:TasksStillStopped)
    # Restart ALL outstanding tasks FIRST before any logging/disk writes
    foreach ($name in $remaining) {
        $ok = $false
        $lastErr = ''
        for ($attempt = 1; $attempt -le 2; $attempt++) {
            try {
                Start-ScheduledTask -TaskName $name
                for ($i = 0; $i -lt 10; $i++) {
                    Start-Sleep -Seconds 1
                    $t = Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
                    if ($t -and $t.State -eq 'Running' -and (Test-TaskProcessRunning -TaskName $name)) {
                        $ok = $true
                        break
                    }
                }
                if ($ok) { break }
                $lastErr = 'task did not reach Running with its expected full command-line process'
            } catch {
                $lastErr = $_.Exception.Message
            }
        }
        if ($ok) { [void]$script:TasksStillStopped.Remove($name) }
        $outcomes += @{ Name = $name; Ok = $ok; Err = $lastErr }
    }
    $failures = @()
    foreach ($o in $outcomes) {
        if ($o.Ok) {
            try { Log-Step 'start-task' 'OK' ("started '{0}' and confirmed exact process" -f $o.Name) } catch { if (-not $IsolateLogging) { throw } }
        } else {
            $failures += ("{0}: {1}" -f $o.Name, $o.Err)
            try { Log-Step 'start-task' 'FAIL' ("could not confirm '{0}': {1}" -f $o.Name, $o.Err) } catch { if (-not $IsolateLogging) { throw } }
        }
    }
    if ($failures.Count -gt 0 -and (-not $IsolateLogging)) {
        throw ("task restart verification failed: " + ($failures -join '; '))
    }
}

function Enter-MaintenancePause {
    param([bool]$WasAlreadyPaused)
    $pausePath = Join-Path $LiveDir 'var\PAUSED'
    $varDir = Split-Path -Parent $pausePath
    if (-not (Test-Path -LiteralPath $varDir)) {
        New-Item -ItemType Directory -Force -Path $varDir | Out-Null
    }
    try {
        # Atomic O_CREAT|O_EXCL: fails if PAUSED already exists (even if owner created it 1ms ago)
        $fs = [System.IO.File]::Open($pausePath, [System.IO.FileMode]::CreateNew, [System.IO.FileAccess]::Write, [System.IO.FileShare]::None)
        try {
            $bytes = [System.Text.Encoding]::UTF8.GetBytes($script:PauseToken)
            $fs.Write($bytes, 0, $bytes.Length)
            $fs.Flush()
        } finally {
            $fs.Dispose()
        }
        $script:RecordState.pre_paused = $false
        $script:RecordState.pre_pause_reason = ''
        $script:PauseSetByScript = $true
        Log-Step 'pause-gate' 'OK' ("maintenance pause atomically created ({0})" -f $script:PauseToken)
    } catch [System.IO.IOException] {
        $reason = Get-ActualPauseText
        $script:RecordState.pre_paused = $true
        $script:RecordState.pre_pause_reason = $reason
        $script:PauseSetByScript = $false
        Log-Step 'pause-gate' 'OK' ("owner pause already present ('{0}'); preserving existing pause" -f $reason)
    }
}

function Exit-MaintenancePause {
    if (-not $script:PauseSetByScript) { return }
    $currentReason = Get-ActualPauseText
    if ($currentReason -ne $script:PauseToken) {
        $script:PauseSetByScript = $false
        Log-Step 'pause-gate' 'KEEP' ("owner pause detected ('{0}' != '{1}'); leaving PAUSED active" -f $currentReason, $script:PauseToken)
        return
    }
    $r = Invoke-Runner @('resume')
    if ($r.Code -ne 0) { throw ("could not lift maintenance pause: {0}" -f $r.Text) }
    $script:PauseSetByScript = $false
    Log-Step 'pause-gate' 'OK' 'maintenance pause lifted'
}

function Classify-Changes {
    param([string[]]$AllFiles, [string[]]$AddedOrModifiedFiles, [int]$PendingMigrations)
    $hasDb = ($PendingMigrations -gt 0)
    foreach ($f in $AddedOrModifiedFiles) {
        $norm = $f.Replace('\', '/')
        if ($norm -match '^db/migrations/.+\.sql$' -and $norm -notmatch '\.down\.sql$') { $hasDb = $true }
    }
    $hasEngineOrBot = $false
    $hasWeb = $false
    $onlyWebOrContent = $true
    foreach ($f in $AllFiles) {
        $norm = $f.Replace('\', '/')
        if ($norm.Length -eq 0) { continue }
        if ($norm -notmatch '^(web|content)/') { $onlyWebOrContent = $false }
        if ($norm -match '^db/migrations/.+\.sql$' -and $norm -notmatch '\.down\.sql$') {
            continue
        } elseif ($norm -match '^(web|docs)/') {
            $hasWeb = $true
        } else {
            $hasEngineOrBot = $true
        }
    }
    $parts = @()
    if ($hasDb) { $parts += 'db migrations pending' }
    if ($hasEngineOrBot) { $parts += 'engine/bot' }
    if ($parts.Count -eq 0 -and $hasWeb) { $parts += 'web only' }
    if ($parts.Count -eq 0) { $parts += 'no changes' }
    return @{
        Label = ($parts -join ', ')
        NeedsRestart = ($hasDb -or $hasEngineOrBot)
        HasDb = $hasDb
        OnlyWebOrContent = $onlyWebOrContent
    }
}

function Copy-TreeExcludingLocks {
    param([string]$Src, [string]$Dst, [string[]]$SkipTopDirs)
    New-Item -ItemType Directory -Force -Path $Dst | Out-Null
    foreach ($item in (Get-ChildItem -LiteralPath $Src -Force)) {
        if ($item.Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
            throw ("refused: reparse point at {0}" -f $item.FullName)
        }
        if ($item.PSIsContainer) {
            if ($SkipTopDirs -contains $item.Name) { continue }
            Copy-TreeExcludingLocks -Src $item.FullName -Dst (Join-Path $Dst $item.Name) -SkipTopDirs @()
        } else {
            if ($item.Name -like '*.lock') { continue }
            Copy-Item -LiteralPath $item.FullName -Destination (Join-Path $Dst $item.Name) -Force
        }
    }
}

function Copy-LiveStateBackup {
    param([string]$CommitHash)
    Assert-NoReparseAncestorsOrTree $LiveDir
    Assert-NoReparseAncestorsOrTree $BackupRoot
    foreach ($req in @('var', 'web-data', 'bot-state')) {
        $p = Join-Path $LiveDir $req
        if (-not (Test-Path -LiteralPath $p -PathType Container)) {
            throw ("required live state directory missing: {0}" -f $p)
        }
    }
    $dest = Join-Path $BackupRoot $script:Timestamp
    if (Test-Path -LiteralPath $dest) { throw ("refused: backup destination already exists: {0}" -f $dest) }
    New-Item -ItemType Directory -Path $dest | Out-Null
    Set-Content -LiteralPath (Join-Path $dest 'commit.txt') -Value $CommitHash -Encoding ASCII

    Copy-TreeExcludingLocks -Src (Join-Path $LiveDir 'var') -Dst (Join-Path $dest 'var') -SkipTopDirs @('backups', 'pages', 'site', 'logs')
    Copy-TreeExcludingLocks -Src (Join-Path $LiveDir 'web-data') -Dst (Join-Path $dest 'web-data') -SkipTopDirs @()
    Copy-TreeExcludingLocks -Src (Join-Path $LiveDir 'bot-state') -Dst (Join-Path $dest 'bot-state') -SkipTopDirs @()

    $manifest = [ordered]@{
        created_by = 'cv2-deploy'; operation_id = $script:OperationId; timestamp = $script:Timestamp;
        commit = $CommitHash; sources = @('var', 'web-data', 'bot-state')
    }
    Write-Utf8NoBom -Path (Join-Path $dest '.backup-manifest.json') -Content ($manifest | ConvertTo-Json -Depth 4)

    $resolvedRoot = [System.IO.Path]::GetFullPath($BackupRoot).TrimEnd('\')
    if ($resolvedRoot -ieq $CanonicalBackupRoot) {
        Prune-Backups -Root $resolvedRoot -Keep $KeepBackups
        Log-Step 'backup' 'OK' ("saved to {0} (pruned to newest {1})" -f $dest, $KeepBackups)
    } else {
        Log-Step 'backup' 'OK' ("saved to {0} (pruning disabled for non-canonical root)" -f $dest)
    }
}

function Prune-Backups {
    param([string]$Root, [int]$Keep)
    if ($Root -ine $CanonicalBackupRoot) { return }
    Assert-NoReparseAncestorsOrTree $Root
    $eligible = @()
    foreach ($dir in (Get-ChildItem -LiteralPath $Root -Directory -ErrorAction SilentlyContinue)) {
        if ($dir.Attributes -band [System.IO.FileAttributes]::ReparsePoint) { continue }
        if ($dir.Name -notmatch '^\d{8}-\d{6}$') { continue }
        $mPath = Join-Path $dir.FullName '.backup-manifest.json'
        if (-not (Test-Path -LiteralPath $mPath -PathType Leaf)) { continue }
        try {
            $m = Get-Content -LiteralPath $mPath -Raw -Encoding UTF8 | ConvertFrom-Json
            if ($m.created_by -eq 'cv2-deploy') { $eligible += $dir }
        } catch { continue }
    }
    $toDelete = ($eligible | Sort-Object Name -Descending) | Select-Object -Skip $Keep
    $prefix = $Root + '\'
    foreach ($old in $toDelete) {
        $full = [System.IO.Path]::GetFullPath($old.FullName)
        if (-not $full.StartsWith($prefix, [System.StringComparison]::OrdinalIgnoreCase)) { continue }
        Assert-NoReparseAncestorsOrTree $full
        Remove-Item -LiteralPath $full -Recurse -Force
    }
}

function Invoke-PublishWithRetry {
    for ($attempt = 1; $attempt -le 3; $attempt++) {
        $pub = Invoke-Runner @('publish')
        if ($pub.Code -eq 0) { return }
        if ($pub.Code -eq 3 -and $attempt -lt 3) {
            Log-Step 'publish' 'WAIT' 'publisher busy (exit 3); waiting 10s'
            Start-Sleep -Seconds 10
            continue
        }
        throw ("run.py publish exited {0}: {1}" -f $pub.Code, $pub.Text)
    }
}

function Get-BytesSha256 {
    param([byte[]]$Bytes)
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try {
        return ([BitConverter]::ToString($sha.ComputeHash($Bytes)).Replace('-', '').ToLowerInvariant())
    } finally {
        $sha.Dispose()
    }
}

function Verify-PublicSite {
    param([string[]]$ChangedFiles = @())
    $localFile = Join-Path $LiveDir 'web-data\universe.json'
    if (-not (Test-Path -LiteralPath $localFile)) { throw ("local web-data universe.json not found at {0}" -f $localFile) }
    $localJson = Get-Content -LiteralPath $localFile -Raw -Encoding UTF8 | ConvertFrom-Json
    $localDay = $localJson.day
    $localNext = $localJson.next_sim_at
    if ($null -eq $localDay -or [string]::IsNullOrWhiteSpace([string]$localNext)) {
        throw 'local universe.json is missing day or next_sim_at'
    }

    # Verify EVERY changed served file under web/ and content/ (hash match if present, 404 if deleted)
    $assets = @()
    foreach ($f in $ChangedFiles) {
        $norm = $f.Replace('\', '/')
        $pubRel = ''
        if ($norm -match '^web/(.+)$' -and $norm -notmatch '\.test\.mjs$' -and $norm -notmatch '^web/data/sample/') {
            $pubRel = $Matches[1]
        } elseif ($norm -match '^content/(.+)$' -and $norm -notmatch '__pycache__') {
            $pubRel = 'data/content/' + $Matches[1]
        }
        if ($pubRel.Length -eq 0) { continue }
        $builtPath = Join-Path (Join-Path $LiveDir 'var\site') ($pubRel.Replace('/', '\'))
        if (Test-Path -LiteralPath $builtPath -PathType Leaf) {
            $assets += @{ Rel = $pubRel; Deleted = $false; Hash = (Get-BytesSha256 -Bytes ([System.IO.File]::ReadAllBytes($builtPath))) }
        } else {
            $assets += @{ Rel = $pubRel; Deleted = $true; Hash = '' }
        }
    }

    $deadline = (Get-Date).AddSeconds($VerifyTimeoutSeconds)
    $lastReason = 'timed out'
    while ($true) {
        $ts = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
        $uniSep = '?'; if ($PublicUniverseUrl.Contains('?')) { $uniSep = '&' }
        $uniOk = $false
        $allAssetsOk = $true
        try {
            $resp = Invoke-RestMethod -Uri ("{0}{1}t={2}" -f $PublicUniverseUrl, $uniSep, $ts) -Method Get -TimeoutSec 20
            if (($resp.day -eq $localDay) -and ($resp.next_sim_at -eq $localNext)) {
                $uniOk = $true
            } else {
                $lastReason = ("universe.json mismatch: public(day={0}, next_sim_at={1}) != local(day={2}, next_sim_at={3})" -f $resp.day, $resp.next_sim_at, $localDay, $localNext)
            }
            if ($uniOk) {
                $base = $PublicSiteBaseUrl.TrimEnd('/')
                foreach ($a in $assets) {
                    $assetUrl = "{0}/{1}?t={2}" -f $base, $a.Rel, $ts
                    if ($a.Deleted) {
                        $got404 = $false
                        try {
                            $null = Invoke-WebRequest -Uri $assetUrl -Method Get -UseBasicParsing -TimeoutSec 20
                            $lastReason = ("deleted asset {0} still returns HTTP 200" -f $a.Rel)
                        } catch {
                            $code = 0
                            try { $code = [int]$_.Exception.Response.StatusCode } catch {}
                            if ($code -eq 404) { $got404 = $true } else { $lastReason = ("deleted asset {0} returned HTTP {1}" -f $a.Rel, $code) }
                        }
                        if (-not $got404) { $allAssetsOk = $false; break }
                    } else {
                        $wr = Invoke-WebRequest -Uri $assetUrl -Method Get -UseBasicParsing -TimeoutSec 20
                        $pubBytes = if ($wr.RawContentStream) { $wr.RawContentStream.ToArray() } else { [System.Text.Encoding]::UTF8.GetBytes([string]$wr.Content) }
                        $pubHash = Get-BytesSha256 -Bytes $pubBytes
                        if ($pubHash -ne $a.Hash) {
                            $lastReason = ("stale asset {0}: public sha256 {1} != built {2}" -f $a.Rel, $pubHash.Substring(0, 12), $a.Hash.Substring(0, 12))
                            $allAssetsOk = $false
                            break
                        }
                    }
                }
            }
        } catch {
            $lastReason = $_.Exception.Message
            $allAssetsOk = $false
        }
        if ($uniOk -and $allAssetsOk) {
            Log-Step 'verify-site' 'OK' ("public site verified (day={0}, next_sim_at={1}, assets_checked={2})" -f $localDay, $localNext, $assets.Count)
            return
        }
        if ((Get-Date) -ge $deadline) {
            throw ("public site verification failed after {0}s: {1}" -f $VerifyTimeoutSeconds, $lastReason)
        }
        Start-Sleep -Seconds ([Math]::Min(10, [Math]::Max(1, [int]($deadline - (Get-Date)).TotalSeconds)))
    }
}
