<#
Cheezeyverse v2 deploy and rollback script (Windows PowerShell 5.1).
Modes:
  -Check           Preflight only; prints CANDIDATE_COMMIT: <40-hex> and change classification.
  -Commit <sha>    Deploy that exact pinned commit (add -WebOnly to restrict to web/ and content/ with 0 pending SQL).
  -Rollback        Code and site only (ZERO SQL, never restores game state, never re-runs a sim).
                   Stops untouched if the release applied or started any migration.
#>
param(
    [switch]$Check,
    [switch]$Rollback,
    [switch]$WebOnly,
    [switch]$Force,
    [switch]$AllowNoDb,
    [switch]$AllowMissingTasks,
    [string]$Commit = '',
    [string]$RepoDir = 'C:\claude\cv2',
    [string]$LiveDir = 'C:\claude\cv2-live',
    [string]$VenvPython = 'C:\claude\cv2\.venv\Scripts\python.exe',
    [string]$Branch = 'v2',
    [string]$Remote = 'origin',
    [string]$BackupRoot = 'C:\claude\cv2-backups',
    [string]$DeployLogRoot = 'C:\claude\cv2-deploys',
    [string[]]$TaskNames = @('Cheezeyverse v2 Watch', 'Cheezeyverse v2 Bot'),
    [string]$PublicSiteBaseUrl = 'https://waligug.github.io/cheezeyverse',
    [string]$PublicUniverseUrl = 'https://waligug.github.io/cheezeyverse/data/universe.json',
    [int]$KeepBackups = 10,
    [int]$MinMinutesBeforeSim = 30,
    [int]$VerifyTimeoutSeconds = 180
)

$ErrorActionPreference = 'Stop'
$CanonicalBackupRoot = 'C:\claude\cv2-backups'

if ($Check -and $Rollback) {
    [Console]::Out.WriteLine('ERROR: pass either -Check or -Rollback, not both')
    exit 2
}
if ($KeepBackups -lt 1) {
    [Console]::Out.WriteLine('ERROR: -KeepBackups must be at least 1')
    exit 2
}
if ((-not $Check) -and ($AllowNoDb -or $AllowMissingTasks)) {
    [Console]::Out.WriteLine('ERROR: -AllowNoDb and -AllowMissingTasks are only permitted with -Check')
    exit 2
}
if ((-not $Check) -and (-not $Rollback) -and ($Commit -notmatch '^[0-9a-fA-F]{40}$')) {
    [Console]::Out.WriteLine('ERROR: deploy requires -Commit <40-char hex SHA> printed by -Check')
    exit 2
}

$script:Steps = New-Object System.Collections.ArrayList
$script:TasksStillStopped = New-Object System.Collections.ArrayList
$script:MigrationsApplied = New-Object System.Collections.ArrayList
$script:Timestamp = (Get-Date).ToUniversalTime().ToString('yyyyMMdd-HHmmss')
$script:OperationId = $script:Timestamp + '-' + ([Guid]::NewGuid().ToString('N').Substring(0, 8))
$script:PauseToken = 'maintenance:' + $script:OperationId
$script:SaveLockStream = $null
$script:PauseSetByScript = $false
$script:RecordPath = ''
$script:RecordState = @{
    from = ''; to = ''; phase = 'init'; result = 'in_progress'; classification = 'unknown';
    current_migration = ''; changed_files = @(); pre_paused = $false; pre_pause_reason = ''; error = ''
}

$libPath = Join-Path $PSScriptRoot 'deploy-lib.ps1'
if (-not (Test-Path -LiteralPath $libPath -PathType Leaf)) {
    [Console]::Out.WriteLine(('ERROR: required library not found: ' + $libPath))
    exit 2
}
. $libPath

function Assert-RunnerClean {
    param([bool]$ExpectLockBusy)
    $rs = Invoke-Runner @('status')
    if ($rs.Code -ne 0) { throw ("run.py status exited {0}: {1}" -f $rs.Code, $rs.Text) }
    try { $statusObj = $rs.Text | ConvertFrom-Json } catch { throw 'run.py status returned invalid JSON' }
    if ($null -eq $statusObj) { throw 'run.py status returned null JSON' }
    if ($ExpectLockBusy -and (-not $statusObj.save_lock_busy)) {
        throw 'SaveLock mismatch: deploy holds save-operation.lock but run.py status reports save_lock_busy=false (check CV_DATA_DIR)'
    }
    if ((-not $ExpectLockBusy) -and $statusObj.save_lock_busy) { throw 'runner save lock is busy' }
    if ($null -ne $statusObj.journal) {
        if ($statusObj.journal.corrupt) { throw ("corrupt run journal: {0}" -f $statusObj.journal.corrupt) }
        if (-not $statusObj.journal.finished) { throw ("unfinished run journal: {0}" -f $statusObj.journal.run_id) }
    }
    if ($null -ne $statusObj.state -and $null -ne $statusObj.state.last_failure) {
        throw 'runner state has an uncleared last_failure'
    }
    return $statusObj
}

function Get-DbMigrateStatus {
    $ms = Invoke-Runner @('migrate', 'status', '--json')
    if ($ms.Code -ne 0) {
        if ($Check -and $AllowNoDb -and ($ms.Text -match 'CV_DB_URL is not set')) {
            Log-Step 'preflight-db' 'SKIP' 'CV_DB_URL not set (Check -AllowNoDb)'
            return $null
        }
        throw ("run.py migrate status --json failed (exit {0}): {1}" -f $ms.Code, $ms.Text)
    }
    try { $obj = $ms.Text | ConvertFrom-Json } catch { throw ("run.py migrate status --json returned invalid JSON") }
    if ($null -eq $obj) { throw 'run.py migrate status --json returned null' }
    return $obj
}

function Run-Preflight {
    param([switch]$SkipFetch, [switch]$SkipDb, [bool]$ExpectLockBusy = $false)
    if (-not (Test-Path -LiteralPath $RepoDir)) { throw ("repo directory not found: {0}" -f $RepoDir) }
    if (-not (Test-Path -LiteralPath $VenvPython)) { throw ("venv python not found: {0}" -f $VenvPython) }

    $br = Invoke-Git @('rev-parse', '--abbrev-ref', 'HEAD')
    if ($br.Code -ne 0 -or $br.Text -ne $Branch) { throw ("repo must be on branch '{0}', got '{1}'" -f $Branch, $br.Text) }
    $st = Invoke-Git @('status', '--porcelain')
    if ($st.Code -ne 0 -or $st.Text.Length -gt 0) { throw 'repo working tree is not clean' }
    $headRes = Invoke-Git @('rev-parse', 'HEAD')
    if ($headRes.Code -ne 0 -or $headRes.Text.Length -lt 40) { throw ("git rev-parse HEAD failed: {0}" -f $headRes.Text) }
    $fromCommit = $headRes.Text
    Log-Step 'preflight-git' 'OK' ("clean on {0} at {1}" -f $Branch, $fromCommit.Substring(0, 8))

    $statusObj = Assert-RunnerClean -ExpectLockBusy $ExpectLockBusy
    $wasPaused = [bool]$statusObj.paused
    Log-Step 'preflight-runner' 'OK' ("runner status clean (paused={0}, lock_busy={1})" -f $wasPaused, $statusObj.save_lock_busy)

    if (@(Get-SimProcess).Count -gt 0) { throw 'a daily/now/preseason runner process is currently active' }
    Log-Step 'preflight-proc' 'OK' 'no engine\run.py daily/now/preseason process running'

    $dbStatus = $null
    $pendingDb = 0
    if (-not $SkipDb) {
        $dbStatus = Get-DbMigrateStatus
        if ($null -ne $dbStatus) {
            if (-not $Check -and (-not $dbStatus.ledger_exists)) {
                throw 'database migration ledger does not exist; run `run.py migrate baseline --through ...` first'
            }
            if ($null -eq $dbStatus.running_sims -or [int]$dbStatus.running_sims -gt 0) {
                throw ("database reports running_sims={0} (must be 0)" -f $dbStatus.running_sims)
            }
            if (@($dbStatus.mismatches).Count -gt 0) {
                throw ("migration ledger mismatch: {0}" -f (@($dbStatus.mismatches) -join '; '))
            }
            $pendingDb = @($dbStatus.pending).Count
            if (-not $Force -and $dbStatus.sim_guard_reason) { throw ([string]$dbStatus.sim_guard_reason) }
            Log-Step 'preflight-db' 'OK' ("running_sims=0 pending={0} ledger_exists={1}" -f $pendingDb, $dbStatus.ledger_exists)
        }
    }

    $mins = Get-MinutesUntilSim
    if (-not $Force -and $mins -le $MinMinutesBeforeSim) {
        throw ("next sim is in {0} minutes (under {1}m; pass -Force to override)" -f $mins, $MinMinutesBeforeSim)
    }
    Log-Step 'preflight-clock' 'OK' ("next sim is {0} minutes away" -f $mins)

    $fetchHead = $fromCommit
    $commits = @()
    $allFiles = @()
    $amFiles = @()
    if (-not $SkipFetch) {
        $ft = Invoke-Git @('fetch', $Remote, $Branch)
        if ($ft.Code -ne 0) { throw ("git fetch {0} {1} failed: {2}" -f $Remote, $Branch, $ft.Text) }
        $fh = Invoke-Git @('rev-parse', 'FETCH_HEAD')
        if ($fh.Code -ne 0 -or $fh.Text.Length -lt 40) { throw ("git rev-parse FETCH_HEAD failed: {0}" -f $fh.Text) }
        $fetchHead = $fh.Text
        if ($Commit -and ($fetchHead -ine $Commit)) {
            throw ("refused: {0}/{1} is at {2}, not pinned -Commit {3}" -f $Remote, $Branch, $fetchHead, $Commit)
        }
        $anc = Invoke-Git @('merge-base', '--is-ancestor', 'HEAD', $fetchHead)
        if ($anc.Code -ne 0) { throw 'origin branch is not a fast-forward descendant of HEAD' }
        $logRes = Invoke-Git @('log', '--oneline', ("HEAD..{0}" -f $fetchHead))
        if ($logRes.Code -ne 0) { throw ("git log failed: {0}" -f $logRes.Text) }
        if ($logRes.Text.Length -gt 0) { $commits = $logRes.Text -split "`n" }
        Log-Step 'preflight-fetch' 'OK' ("{0} incoming commit(s) pinned at {1}" -f $commits.Count, $fetchHead.Substring(0, 8))
        foreach ($c in $commits) { Say ("  commit: {0}" -f $c) }
        $diffAll = Invoke-Git @('diff', '--no-renames', '--name-only', ("HEAD..{0}" -f $fetchHead))
        if ($diffAll.Code -ne 0) { throw ("git diff failed: {0}" -f $diffAll.Text) }
        if ($diffAll.Text.Length -gt 0) { $allFiles = $diffAll.Text -split "`n" }
        $diffAm = Invoke-Git @('diff', '--no-renames', '--diff-filter=AM', '--name-only', ("HEAD..{0}" -f $fetchHead))
        if ($diffAm.Code -ne 0) { throw ("git diff AM failed: {0}" -f $diffAm.Text) }
        if ($diffAm.Text.Length -gt 0) { $amFiles = $diffAm.Text -split "`n" }
    }

    $class = Classify-Changes -AllFiles $allFiles -AddedOrModifiedFiles $amFiles -PendingMigrations $pendingDb
    if ($WebOnly) {
        if (-not $class.OnlyWebOrContent) {
            throw 'refused (-WebOnly): diff touches files outside web/ and content/'
        }
        if ($class.HasDb -or $pendingDb -gt 0) {
            throw 'refused (-WebOnly): database migrations are pending'
        }
        if (-not $Check -and $null -eq $dbStatus) {
            throw 'refused (-WebOnly): database status could not be verified'
        }
    }
    Log-Step 'preflight-classify' 'OK' $class.Label
    return @{
        FromCommit = $fromCommit; FetchHead = $fetchHead; Commits = $commits;
        AllFiles = $allFiles; Classification = $class; WasPaused = $wasPaused; DbStatus = $dbStatus
    }
}

function Assert-DeployRecordShape {
    param($Obj, [string]$FileName)
    if ($null -eq $Obj -or (-not ($Obj -is [System.Management.Automation.PSCustomObject]))) {
        throw 'record is not a JSON object'
    }
    $props = @($Obj.PSObject.Properties | ForEach-Object { $_.Name })
    $required = @('operation_id', 'timestamp', 'from', 'to', 'phase', 'classification', 'changed_files', 'current_migration', 'migrations_applied', 'steps', 'result', 'reverted')
    foreach ($k in $required) {
        if ($props -notcontains $k) { throw ("missing required key '{0}'" -f $k) }
    }
    if (-not ($Obj.operation_id -is [string]) -or [string]::IsNullOrWhiteSpace($Obj.operation_id)) { throw 'invalid operation_id' }
    if (-not ($Obj.timestamp -is [string]) -or [string]::IsNullOrWhiteSpace($Obj.timestamp)) { throw 'invalid timestamp' }
    if (-not ($Obj.classification -is [string])) { throw 'invalid classification' }
    if (-not ($Obj.current_migration -is [string])) { throw 'invalid current_migration' }
    if (-not ($Obj.reverted -is [bool])) { throw 'reverted must be boolean' }
    $validPhases = @('init', 'preflight', 'merged', 'migrated', 'published', 'done')
    if (-not ($Obj.phase -is [string]) -or ($validPhases -notcontains $Obj.phase)) { throw ("unknown phase '{0}'" -f $Obj.phase) }
    $validResults = @('in_progress', 'ok', 'failed')
    if (-not ($Obj.result -is [string]) -or ($validResults -notcontains $Obj.result)) { throw ("unknown result '{0}'" -f $Obj.result) }
    if (-not ($Obj.from -is [string]) -or -not ($Obj.to -is [string])) { throw 'from/to must be strings' }
    if ($Obj.phase -ne 'init') {
        if ($Obj.from -notmatch '^[0-9a-fA-F]{40}$' -or $Obj.to -notmatch '^[0-9a-fA-F]{40}$') {
            throw 'from/to must be 40-char hex SHAs'
        }
    }
    if (-not ($Obj.migrations_applied -is [System.Object[]])) { throw 'migrations_applied must be an array' }
    if (-not ($Obj.changed_files -is [System.Object[]])) { throw 'changed_files must be an array' }
    if (-not ($Obj.steps -is [System.Object[]])) { throw 'steps must be an array' }
    foreach ($m in $Obj.migrations_applied) {
        if (-not ($m -is [System.Management.Automation.PSCustomObject]) -or -not ($m.name -is [string]) -or [string]::IsNullOrWhiteSpace($m.name) -or -not ($m.sha256 -is [string]) -or ($m.sha256 -notmatch '^[0-9a-fA-F]{64}$')) {
            throw 'invalid entry in migrations_applied'
        }
    }
}

function Resolve-RollbackTarget {
    param([string]$RecordsDir, [string]$HeadCommit)
    $records = @(Get-ChildItem -LiteralPath $RecordsDir -Filter '*.json' -ErrorAction Stop |
        Where-Object { $_.Name -notlike '*-rollback.json' } |
        Sort-Object Name -Descending)
    $parsed = @()
    foreach ($f in $records) {
        try {
            $obj = Get-Content -LiteralPath $f.FullName -Raw -Encoding UTF8 -ErrorAction Stop | ConvertFrom-Json
            Assert-DeployRecordShape -Obj $obj -FileName $f.Name
        } catch {
            throw ("refused: unreadable or malformed deploy record '{0}' ({1}); nothing was changed" -f $f.Name, $_.Exception.Message)
        }
        $parsed += @{ File = $f; Obj = $obj }
    }
    foreach ($entry in $parsed) {
        $obj = $entry.Obj
        if ($obj.to -eq $HeadCommit -and $obj.reverted -ne $true) {
            $migs = @($obj.migrations_applied)
            if ($migs.Count -gt 0 -or (-not [string]::IsNullOrWhiteSpace([string]$obj.current_migration)) -or ($obj.phase -eq 'migrated')) {
                $names = ($migs | ForEach-Object { $_.name }) -join ', '
                throw ("forward fix needed: migration activity recorded for commit {0} in {1} ([{2} {3}]); rollback runs zero SQL and nothing was changed" -f $HeadCommit.Substring(0, 8), $entry.File.Name, $names, $obj.current_migration)
            }
        }
    }
    foreach ($entry in $parsed) {
        $obj = $entry.Obj
        if ($obj.reverted -ne $true -and $obj.from -and $obj.to -and ($obj.from -ne $obj.to) -and ($obj.result -in @('ok', 'failed'))) {
            return $entry
        }
    }
    throw ("no unreverted merged deploy record found in {0}" -f $RecordsDir)
}

function Run-Rollback {
    $script:RecordState.classification = 'rollback'
    try {
        Acquire-SaveLock
        try {
            Init-DeployRecord -Suffix '-rollback'
            # Rollback runs ZERO SQL: -SkipDb skips all database queries and reads the deploy record on disk
            $pre = Run-Preflight -SkipFetch -SkipDb -ExpectLockBusy $true
            $script:RecordState.from = $pre.FromCommit
            $script:RecordState.to = $pre.FromCommit
            $script:RecordState.phase = 'preflight'
            Flush-DeployRecord

            $chosen = Resolve-RollbackTarget -RecordsDir $DeployLogRoot -HeadCommit $pre.FromCommit
            $lastFile = $chosen.File
            $last = $chosen.Obj
            if ($pre.FromCommit -ne $last.to) {
                throw ("refused: HEAD ({0}) does not match last deploy 'to' ({1})" -f $pre.FromCommit.Substring(0, 8), ([string]$last.to).Substring(0, 8))
            }
            $targetCommit = [string]$last.from
            $anc = Invoke-Git @('merge-base', '--is-ancestor', $targetCommit, 'HEAD')
            if ($anc.Code -ne 0) { throw ("refused: target commit {0} is not an ancestor of HEAD" -f $targetCommit.Substring(0, 8)) }
            Log-Step 'rollback-plan' 'OK' ("reverting code+site {0} -> {1} (from {2}, prev_result={3})" -f $pre.FromCommit.Substring(0, 8), $targetCommit.Substring(0, 8), $lastFile.Name, $last.result)

            Enter-MaintenancePause -WasAlreadyPaused $pre.WasPaused
            $needsRestart = ($last.classification -ne 'web only')
            if ($needsRestart) { Stop-ManagedTasks }

            $stCheck = Invoke-Git @('status', '--porcelain')
            if ($stCheck.Code -ne 0 -or $stCheck.Text.Length -gt 0) { throw 'working tree became dirty before reset' }
            $rst = Invoke-Git @('reset', '--hard', $targetCommit)
            if ($rst.Code -ne 0) { throw ("git reset --hard failed: {0}" -f $rst.Text) }
            $script:RecordState.to = $targetCommit
            $script:RecordState.phase = 'reverted_code'
            Log-Step 'rollback-code' 'OK' ("code reset to {0}" -f $targetCommit.Substring(0, 8))

            Invoke-PublishWithRetry
            $script:RecordState.phase = 'published'
            Log-Step 'rollback-publish' 'OK' 'published previous site'

            if ($needsRestart) { Start-OutstandingTasks }
            $null = Assert-RunnerClean -ExpectLockBusy $true
            Verify-PublicSite -ChangedFiles @($last.changed_files)

            $last.reverted = $true
            $last | Add-Member -NotePropertyName reverted_by -NotePropertyValue $script:OperationId -Force
            Write-Utf8NoBom -Path $lastFile.FullName -Content ($last | ConvertTo-Json -Depth 6)

            $script:RecordState.phase = 'done'
            $script:RecordState.result = 'ok'
            Flush-DeployRecord
            Exit-MaintenancePause
            Flush-DeployRecord
            Say ("ROLLBACK OK (code+site reverted; zero SQL; pause_active={0})" -f (Get-ActualPauseState))
            exit 0
        } catch {
            $err = Sanitize-Text $_.Exception.Message
            $script:RecordState.result = 'failed'
            $script:RecordState.error = $err
            try { Log-Step 'rollback' 'FAIL' $err } catch {}
            Say ("ROLLBACK FAILED: {0} (pause_active={1})" -f $err, (Get-ActualPauseState))
            if ((Get-ActualPauseText) -eq $script:PauseToken) { Say 'Clear maintenance pause when ready: python engine\run.py resume' }
            if ($err -like 'BUSY:*') { exit 3 }
            exit 1
        } finally {
            if ($script:TasksStillStopped.Count -gt 0) { Start-OutstandingTasks -IsolateLogging }
            try { Flush-DeployRecord } catch {}
        }
    } finally {
        Release-SaveLock
    }
}

if ($Rollback) {
    Run-Rollback
}

try {
    if (-not $Check) { Acquire-SaveLock }
    try {
        if (-not $Check) { Init-DeployRecord }
        $pre = Run-Preflight -ExpectLockBusy (-not $Check)
        $script:RecordState.from = $pre.FromCommit
        $script:RecordState.to = $pre.FromCommit
        $script:RecordState.phase = 'preflight'
        $script:RecordState.classification = $pre.Classification.Label
        $script:RecordState.changed_files = @($pre.AllFiles)
        Flush-DeployRecord

        if ($Check) {
            Say ("CANDIDATE_COMMIT: {0}" -f $pre.FetchHead)
            Say ("CHECK OK: {0} ({1} incoming commit(s); pause_active={2})" -f $pre.Classification.Label, $pre.Commits.Count, (Get-ActualPauseState))
            exit 0
        }

        Copy-LiveStateBackup -CommitHash $pre.FromCommit
        Enter-MaintenancePause -WasAlreadyPaused $pre.WasPaused
        $null = Assert-RunnerClean -ExpectLockBusy $true

        if ($pre.Classification.NeedsRestart -and (-not $WebOnly)) {
            Stop-ManagedTasks
        } else {
            Log-Step 'stop-task' 'SKIP' 'web-only release; leaving tasks running'
        }

        $mg = Invoke-Git @('merge', '--ff-only', $pre.FetchHead)
        if ($mg.Code -ne 0) { throw ("git merge --ff-only failed: {0}" -f $mg.Text) }
        $headNow = Invoke-Git @('rev-parse', 'HEAD')
        if ($headNow.Code -ne 0 -or $headNow.Text -ine $Commit) { throw 'HEAD does not match pinned -Commit after merge' }
        $script:RecordState.to = $headNow.Text
        $script:RecordState.phase = 'merged'
        Log-Step 'merge' 'OK' ("fast-forwarded to {0}" -f $headNow.Text.Substring(0, 8))

        $postMergeDb = Get-DbMigrateStatus
        if ($WebOnly -and ($null -eq $postMergeDb -or @($postMergeDb.pending).Count -gt 0)) {
            throw 'refused (-WebOnly): pending migrations detected after merge'
        }
        if ($null -ne $postMergeDb -and @($postMergeDb.pending).Count -gt 0) {
            $ma = Invoke-MigrateApplyStreaming -UseForce ([bool]$Force)
            if ($ma.Code -ne 0) { throw ("run.py migrate apply failed (exit {0}): {1}" -f $ma.Code, $ma.Err) }
            $script:RecordState.phase = 'migrated'
            Log-Step 'migrate' 'OK' ("applied {0} migration(s)" -f $script:MigrationsApplied.Count)
        } else {
            Log-Step 'migrate' 'SKIP' 'no pending migrations'
        }

        $null = Assert-RunnerClean -ExpectLockBusy $true
        Log-Step 'status' 'OK' 'run.py status clean'

        Invoke-PublishWithRetry
        $script:RecordState.phase = 'published'
        Log-Step 'publish' 'OK' 'site published'

        if ($script:TasksStillStopped.Count -gt 0) { Start-OutstandingTasks }
        Verify-PublicSite -ChangedFiles @($pre.AllFiles)

        $script:RecordState.phase = 'done'
        $script:RecordState.result = 'ok'
        Flush-DeployRecord
        Exit-MaintenancePause
        Flush-DeployRecord
        Say ("DEPLOY OK: {0} -> {1} ({2}; pause_active={3})" -f $script:RecordState.from.Substring(0, 8), $script:RecordState.to.Substring(0, 8), $script:RecordState.classification, (Get-ActualPauseState))
        exit 0
    } catch {
        $err = Sanitize-Text $_.Exception.Message
        $script:RecordState.result = 'failed'
        $script:RecordState.error = $err
        if (-not $Check) { try { Log-Step 'deploy' 'FAIL' $err } catch {} }
        $appliedNames = ($script:MigrationsApplied | ForEach-Object { $_.name }) -join ','
        $stillStopped = ($script:TasksStillStopped) -join ','
        Say ("STATE: repo={0} commit={1} phase={2} migrations_applied={3} tasks_still_stopped={4} pause_active={5}" -f $RepoDir, $script:RecordState.to, $script:RecordState.phase, $appliedNames, $stillStopped, (Get-ActualPauseState))
        Say ("FAILED: {0}" -f $err)
        if ((Get-ActualPauseText) -eq $script:PauseToken) { Say 'Clear maintenance pause when ready: python engine\run.py resume' }
        if ($err -like 'BUSY:*') { exit 3 }
        exit 1
    } finally {
        if ($script:TasksStillStopped.Count -gt 0) { Start-OutstandingTasks -IsolateLogging }
        try { Flush-DeployRecord } catch {}
    }
} finally {
    Release-SaveLock
}
