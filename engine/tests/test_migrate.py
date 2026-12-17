"""Unit and CLI tests for migrate.py, setting CLI, secret redaction, SaveLock, backup, and deploy.ps1."""
from __future__ import annotations

import contextlib
import http.server
import io
import json
import os
import shutil
import socketserver
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "engine"))
sys.path.insert(0, str(HERE))

import rfakes  # noqa: E402
from cv import config as cfgmod  # noqa: E402
from cv.adapters import hub  # noqa: E402
from cv.runner import cli, migrate  # noqa: E402
from cv.store import MemoryGateway  # noqa: E402


def _run_cli(argv, cfg=None):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(argv, config=cfg)
    return code, out.getvalue(), err.getvalue()


def test_psql_env_multiline_json_and_redaction():
    secret = "s3cr3t!P@ssword99"
    url = f"postgresql://cv_admin:{secret}@db.internal.local:5433/cv_live?sslmode=require"
    seen = {}
    multiline_json = "[\n{\"name\":\"a.sql\"},\n{\"name\":\"b.sql\"},\n{\"name\":\"c.sql\"},\n{\"name\":\"d.sql\"},\n{\"name\":\"e.sql\"}\n]\n"

    def ok_run(cmd, input=None, capture_output=True, text=True, encoding="utf-8", env=None, timeout=None):
        seen["cmd"], seen["env"] = list(cmd), dict(env or {})
        return subprocess.CompletedProcess(cmd, 0, multiline_json, "")

    old_db, old_ha = os.environ.get("CV_DB_URL"), os.environ.get("PGHOSTADDR")
    os.environ["CV_DB_URL"] = "postgresql://leak:leak@prod:5432/live"
    os.environ["PGHOSTADDR"] = "1.2.3.4"
    try:
        rows = migrate.PsqlClient(url, psql_bin="psql", runner=ok_run).query("select name from cv2_migrations")
    finally:
        for k, v in (("CV_DB_URL", old_db), ("PGHOSTADDR", old_ha)):
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    assert len(rows) == 5 and "-w" in seen["cmd"]
    assert "CV_DB_URL" not in seen["env"] and "PGHOSTADDR" not in seen["env"]
    assert seen["env"]["PGPASSWORD"] == secret and seen["env"]["PGCLIENTENCODING"] == "UTF8"

    scrub_esc = migrate.redact_secrets(r"connect failed: host=x password=my\ secret\ pw dbname=d")
    assert "secret" not in scrub_esc and "pw" not in scrub_esc, scrub_esc
    q_url = "postgresql://u@host.local:5432/db?password=enc%20secret%21"
    scrub_q = migrate.redact_secrets(f"err ?password=enc%20secret%21 and decoded enc secret! from {q_url}", q_url)
    assert "enc%20secret" not in scrub_q and "enc secret!" not in scrub_q, scrub_q
    try:
        migrate.PsqlClient("postgresql://u:p@host.local:badport/db")
        assert False, "malformed port must be rejected"
    except migrate.MigrateError as exc:
        assert "badport" not in str(exc) and "p@" not in str(exc)
    print("ok test_psql_env_multiline_json_and_redaction")


def test_real_migrations_and_rehearse_no_dotenv():
    mig_dir = REPO / "db" / "migrations"
    results = {p.name: migrate.validate_migration_sql(p.read_text(encoding="utf-8"))
               for p in migrate.list_migration_files(mig_dir)}
    assert results["2026-12-15-multi.sql"] is None and results["2026-12-16-fans.sql"] is None and results["2026-12-16-moves.sql"] is None
    assert results["2026-12-17-summer.sql"] and results["2026-12-18-windows.sql"]

    # Round 3 #8: cli.main(["migrate", "rehearse"]) must NEVER read .env and must scrub Node child env
    seen_dotenv = []
    real_read = cfgmod.read_dotenv
    real_rehearse = migrate.cmd_rehearse
    cfgmod.read_dotenv = lambda path: (seen_dotenv.append(path), {})[1]
    migrate.cmd_rehearse = lambda cfg, **kw: 0
    try:
        code, _, _ = _run_cli(["migrate", "rehearse"])
        assert code == 0 and not seen_dotenv, f"rehearse must not read .env: {seen_dotenv}"
    finally:
        cfgmod.read_dotenv = real_read
        migrate.cmd_rehearse = real_rehearse
    print("ok test_real_migrations_and_rehearse_no_dotenv")


def test_setting_cli_strict_booleans_and_verify():
    cfg = rfakes.make_config()
    gw = MemoryGateway()
    gw.set_setting("fans_v2_enabled", False)
    gw.set_setting("sims_paused", False)
    hub.reset_hubs()
    hub.install_hub(cfg, hub.Hub(cfg, gateway=gw))
    try:
        code, out, _ = _run_cli(["setting", "set", "fans_v2_enabled", "true"], cfg)
        assert code == 0 and out.strip() == "fans_v2_enabled: false -> true"
        for bad_json in ('"true"', "1", "0", "null", "{}", "[]", "not-json"):
            assert _run_cli(["setting", "set", "sims_paused", bad_json], cfg)[0] == 2

        class StubbornGateway(MemoryGateway):
            def set_setting(self, key, value):
                pass

        sgw = StubbornGateway()
        sgw.settings_data["sims_paused"] = False
        hub.install_hub(cfg, hub.Hub(cfg, gateway=sgw))
        code, _, err = _run_cli(["setting", "set", "sims_paused", "true"], cfg)
        assert code == 2 and "did not persist" in err
    finally:
        hub.reset_hubs()
    print("ok test_setting_cli_strict_booleans_and_verify")


def test_deploy_ps1_round3_guards():
    script = REPO / "tools" / "deploy" / "deploy.ps1"
    tmp = Path(tempfile.mkdtemp(prefix="cv_deploy_r3_")).resolve()
    try:
        live = tmp / "live"
        (live / "var" / "site" / "data" / "content").mkdir(parents=True)
        (live / "var" / "state.json").write_text('{"ok":true}', encoding="utf-8")
        (live / "web-data").mkdir(parents=True)
        (live / "web-data" / "universe.json").write_text('{"day":5,"next_sim_at":"2026-12-18T01:00:00Z"}', encoding="utf-8")
        (live / "var" / "site" / "index.html").write_text("<h1>new build</h1>\n", encoding="utf-8")
        (live / "var" / "site" / "data" / "content" / "news.json").write_text('{"v":2}', encoding="utf-8")
        (live / "bot-state").mkdir(parents=True)
        (live / "bot-state" / "bot.json").write_text('{}', encoding="utf-8")
        backup_root = tmp / "backups"

        # 1. Serve a mock public site on localhost to test Item #3 (multi-asset web+content + 404 on deleted)
        pub_dir = tmp / "pub"
        (pub_dir / "data" / "content").mkdir(parents=True)
        (pub_dir / "data" / "universe.json").write_text('{"day":5,"next_sim_at":"2026-12-18T01:00:00Z"}', encoding="utf-8")
        (pub_dir / "index.html").write_text("<h1>STALE OLD BUILD</h1>\n", encoding="utf-8")
        (pub_dir / "data" / "content" / "news.json").write_text('{"v":1}', encoding="utf-8")
        (pub_dir / "old.js").write_text("stale deleted file", encoding="utf-8")

        class QuietHandler(http.server.SimpleHTTPRequestHandler):
            def __init__(self, *a, **kw):
                super().__init__(*a, directory=str(pub_dir), **kw)
            def log_message(self, *a):
                pass

        httpd = socketserver.TCPServer(("127.0.0.1", 0), QuietHandler)
        port = httpd.server_address[1]
        t = threading.Thread(target=httpd.serve_forever, daemon=True)
        t.start()
        try:
            ps_unit = f"""
$ErrorActionPreference = 'Stop'
. '{script.parent / "deploy-lib.ps1"}'
$src = Get-Content -LiteralPath '{script}' -Raw
$start = $src.IndexOf('function Assert-RunnerClean {{')
$end = $src.IndexOf('if ($Rollback)')
Invoke-Expression ($src.Substring($start, $end - $start))
$RepoDir = 'C:\\claude\\cv2'
$LiveDir = '{live}'
$VenvPython = 'C:\\claude\\cv2\\.venv\\Scripts\\python.exe'
$BackupRoot = '{backup_root}'
$KeepBackups = 10
$CanonicalBackupRoot = 'C:\\claude\\cv2-backups'
$PublicSiteBaseUrl = 'http://127.0.0.1:{port}'
$PublicUniverseUrl = 'http://127.0.0.1:{port}/data/universe.json'
$VerifyTimeoutSeconds = 2
$script:Steps = New-Object System.Collections.ArrayList
$script:Timestamp = '20261217-120000'
$script:OperationId = '20261217-120000-abcd1234'
$script:PauseToken = 'maintenance:20261217-120000-abcd1234'
$script:RecordPath = ''
$script:SaveLockStream = $null
$script:RecordState = @{{ from=''; to=''; phase='init'; result='in_progress'; classification='unknown'; current_migration=''; changed_files=@(); pre_paused=$false; pre_pause_reason=''; error='' }}

# Item #9: Full anchored command-line patterns reject other checkouts
$wPat = Get-TaskProcessPattern -TaskName 'Cheezeyverse v2 Watch'
$bPat = Get-TaskProcessPattern -TaskName 'Cheezeyverse v2 Bot'
if ('C:\\other\\.venv\\Scripts\\python.exe C:\\other\\engine\\run.py watch' -match $wPat) {{ throw 'other checkout watch matched' }}
if ('C:\\other\\.venv\\Scripts\\pythonw.exe C:\\other\\cv2-live\\bot_task.py' -match $bPat) {{ throw 'other checkout bot matched' }}
if (-not ('C:\\claude\\cv2\\.venv\\Scripts\\pythonw.exe C:\\claude\\cv2\\engine\\run.py watch' -match $wPat)) {{ throw 'real watch did not match' }}
if (-not ('{live.as_posix()}' -and ('C:\\claude\\cv2\\.venv\\Scripts\\python.exe {str(live)}\\bot_task.py' -match $bPat))) {{ throw 'real bot did not match' }}

# Round 4 #7: Parent PID lineage helper verifies task instance ownership
$pmap = @{{ 500 = 200; 200 = 100; 100 = 4; 999 = 4 }}
if (-not (Test-DescendsFromPid -ChildPid 500 -AncestorPids @(100) -ParentMap $pmap)) {{ throw 'valid lineage failed' }}
if (Test-DescendsFromPid -ChildPid 999 -AncestorPids @(100) -ParentMap $pmap) {{ throw 'unrelated pid matched' }}

# Round 4 #2: Atomic Enter-MaintenancePause does NOT overwrite an owner PAUSED created after preflight
Set-Content -LiteralPath '{str(live)}\\var\\PAUSED' -Value 'owner late pause' -Encoding UTF8
Enter-MaintenancePause -WasAlreadyPaused $false
if ($script:PauseSetByScript) {{ throw 'script claimed ownership of existing owner pause' }}
if ((Get-ActualPauseText) -ne 'owner late pause') {{ throw 'owner pause was overwritten' }}
Remove-Item -LiteralPath '{str(live)}\\var\\PAUSED' -Force

# Round 4 #3: Verify-PublicSite checks ALL changed web+content files AND requires 404 for deleted files
Copy-Item -LiteralPath '{str(live)}\\var\\site\\index.html' -Destination '{str(pub_dir)}\\index.html' -Force
$contentStale = $false
try {{ Verify-PublicSite -ChangedFiles @('web/index.html', 'content/news.json') }} catch {{ $contentStale = ($_.Exception.Message -match 'stale asset data/content/news.json') }}
if (-not $contentStale) {{ throw 'stale content/news.json was not rejected' }}

Copy-Item -LiteralPath '{str(live)}\\var\\site\\data\\content\\news.json' -Destination '{str(pub_dir)}\\data\\content\\news.json' -Force
$delStill200 = $false
try {{ Verify-PublicSite -ChangedFiles @('web/index.html', 'content/news.json', 'web/old.js') }} catch {{ $delStill200 = ($_.Exception.Message -match 'deleted asset old.js still returns HTTP 200') }}
if (-not $delStill200) {{ throw 'deleted asset returning 200 was not rejected' }}

Remove-Item -LiteralPath '{str(pub_dir)}\\old.js' -Force
Verify-PublicSite -ChangedFiles @('web/index.html', 'content/news.json', 'web/old.js')

# Round 5 #1: Test-TaskProcessRunning with mocked CimInstance + EnginePID (proves no $Matches collision!)
function Get-CimInstance {{
    param($ClassName, $ErrorAction)
    return @(
        [pscustomobject]@{{ ProcessId = 100; ParentProcessId = 4; Name = 'taskeng.exe'; CommandLine = '' }},
        [pscustomobject]@{{ ProcessId = 500; ParentProcessId = 100; Name = 'pythonw.exe'; CommandLine = 'C:\\claude\\cv2\\.venv\\Scripts\\pythonw.exe C:\\claude\\cv2\\engine\\run.py watch' }},
        [pscustomobject]@{{ ProcessId = 600; ParentProcessId = 100; Name = 'python.exe'; CommandLine = 'C:\\claude\\cv2\\.venv\\Scripts\\python.exe {str(live)}\\bot_task.py' }}
    )
}}
function Get-TaskEnginePids {{ param([string]$TaskName) return @{{ Available = $true; Pids = @(100) }} }}
if (-not (Test-TaskProcessRunning -TaskName 'Cheezeyverse v2 Watch')) {{ throw 'Watch process confirmation failed' }}
if (-not (Test-TaskProcessRunning -TaskName 'Cheezeyverse v2 Bot')) {{ throw 'Bot process confirmation failed' }}

# Round 5 #2 + Round 6: Resolve-RollbackTarget validates full schema, refuses corrupt/incomplete/bad-type records naming file, vetoes same-SHA SQL retry
$deploysDir = '{str(tmp)}\\veto_deploys'
New-Item -ItemType Directory -Force -Path $deploysDir | Out-Null
$shaA = 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa'
$shaB = 'bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb'
$h64  = '0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef'
$rec1 = [ordered]@{{ operation_id='20261217-100000-r1'; timestamp='20261217-100000'; from=$shaA; to=$shaB; phase='merged'; classification='web only'; changed_files=@('web/index.html'); current_migration=''; migrations_applied=@(); steps=@(); result='failed'; reverted=$false }}
Write-Utf8NoBom -Path "$deploysDir\\20261217-100000-r1.json" -Content ($rec1 | ConvertTo-Json -Depth 4)

Write-Utf8NoBom -Path "$deploysDir\\20261217-100500-corrupt.json" -Content '{{broken json'
$blocked = $false
try {{ $null = Resolve-RollbackTarget -RecordsDir $deploysDir -HeadCommit $shaB }} catch {{ $blocked = ($_.Exception.Message -match '20261217-100500-corrupt\\.json') }}
if (-not $blocked) {{ throw 'malformed deploy record did not refuse rollback naming file' }}
Remove-Item -LiteralPath "$deploysDir\\20261217-100500-corrupt.json" -Force

# Valid JSON but missing required keys
Write-Utf8NoBom -Path "$deploysDir\\20261217-100501-incomplete.json" -Content ('{{"from":"' + $shaB + '"}}')
$blocked = $false
try {{ $null = Resolve-RollbackTarget -RecordsDir $deploysDir -HeadCommit $shaB }} catch {{ $blocked = ($_.Exception.Message -match '20261217-100501-incomplete\\.json') }}
if (-not $blocked) {{ throw 'incomplete valid JSON record did not refuse rollback naming file' }}
Remove-Item -LiteralPath "$deploysDir\\20261217-100501-incomplete.json" -Force

# Valid JSON with wrong type (migrations_applied as string)
$badType = [ordered]@{{ operation_id='20261217-100502-bt'; timestamp='20261217-100502'; from=$shaB; to=$shaB; phase='merged'; classification='web only'; changed_files=@(); current_migration=''; migrations_applied='none'; steps=@(); result='ok'; reverted=$false }}
Write-Utf8NoBom -Path "$deploysDir\\20261217-100502-badtype.json" -Content ($badType | ConvertTo-Json -Depth 4)
$blocked = $false
try {{ $null = Resolve-RollbackTarget -RecordsDir $deploysDir -HeadCommit $shaB }} catch {{ $blocked = ($_.Exception.Message -match '20261217-100502-badtype\\.json') }}
if (-not $blocked) {{ throw 'wrong-type deploy record did not refuse rollback naming file' }}
Remove-Item -LiteralPath "$deploysDir\\20261217-100502-badtype.json" -Force

# Valid same-SHA retry record with migration applied vetoes rollback
$rec2 = [ordered]@{{ operation_id='20261217-100503-r2'; timestamp='20261217-100503'; from=$shaB; to=$shaB; phase='migrated'; classification='db migrations pending'; changed_files=@(); current_migration=''; migrations_applied=@([ordered]@{{name='m1.sql';sha256=$h64}}); steps=@(); result='ok'; reverted=$false }}
Write-Utf8NoBom -Path "$deploysDir\\20261217-100503-r2.json" -Content ($rec2 | ConvertTo-Json -Depth 4)
$vetoed = $false
try {{ $null = Resolve-RollbackTarget -RecordsDir $deploysDir -HeadCommit $shaB }} catch {{ $vetoed = ($_.Exception.Message -match 'forward fix needed:') }}
if (-not $vetoed) {{ throw 'same-SHA retry migration veto failed' }}
Remove-Item -LiteralPath "$deploysDir\\20261217-100503-r2.json" -Force

$picked = Resolve-RollbackTarget -RecordsDir $deploysDir -HeadCommit $shaB
if ($picked.Obj.from -ne $shaA) {{ throw 'clean failed post-merge web record not selected' }}

# Backup under held SaveLock
Acquire-SaveLock
try {{ Copy-LiveStateBackup -CommitHash '1111111111111111111111111111111111111111' }} finally {{ Release-SaveLock }}
Write-Output 'ROUND4_UNIT_OK'
"""
            r_u = subprocess.run(["powershell", "-NoProfile", "-Command", ps_unit], capture_output=True, text=True)
            assert r_u.returncode == 0 and "ROUND4_UNIT_OK" in r_u.stdout, f"{r_u.stdout}\n{r_u.stderr}"
        finally:
            httpd.shutdown()

        # 2. Item #1: Deploy without -Commit refuses with exit 2
        r_noc = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script)],
            capture_output=True, text=True,
        )
        assert r_noc.returncode == 2 and "-Commit" in r_noc.stdout, r_noc.stdout

        # 3. Local-only bare repo: -Check prints CANDIDATE_COMMIT; -WebOnly passes web/content and refuses engine/
        origin, work, clone = tmp / "local-bare.git", tmp / "work", tmp / "clone"
        assert str(origin).startswith(str(Path(tempfile.gettempdir()).resolve()))

        def git(cwd, *args):
            r = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True)
            assert r.returncode == 0, f"git {args}: {r.stdout} {r.stderr}"
            return r.stdout.strip()

        subprocess.run(["git", "init", "--bare", str(origin)], check=True, capture_output=True)
        subprocess.run(["git", "init", str(work)], check=True, capture_output=True)
        git(work, "config", "user.email", "test@local.invalid")
        git(work, "config", "user.name", "Local Test")
        git(work, "checkout", "-b", "v2")
        shutil.copytree(REPO / "engine", work / "engine", ignore=shutil.ignore_patterns("__pycache__", "tests"))
        (work / ".gitignore").write_text("__pycache__/\n*.pyc\n", encoding="utf-8")
        (work / "web").mkdir()
        (work / "web" / "index.html").write_text("<h1>v1</h1>\n", encoding="utf-8")
        git(work, "add", "-A")
        git(work, "commit", "-m", "initial")
        git(work, "remote", "add", "origin", str(origin))
        assert "://" not in git(work, "remote", "get-url", "origin")
        git(work, "push", "-u", "origin", "v2")
        subprocess.run(["git", "clone", "-b", "v2", str(origin), str(clone)], check=True, capture_output=True)

        (work / "web" / "index.html").write_text("<h1>v2</h1>\n", encoding="utf-8")
        git(work, "add", "web/index.html")
        git(work, "commit", "-m", "web update")
        web_sha = git(work, "rev-parse", "HEAD")
        git(work, "push", "origin", "v2")

        env = dict(os.environ)
        env["CV_DATA_DIR"] = str(live / "var")
        env["CV_WEB_DATA_DIR"] = str(live / "web-data")
        env.pop("CV_DB_URL", None)

        def run_check(*extra):
            return subprocess.run([
                "powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script),
                "-Check", "-Force", "-AllowNoDb",
                "-RepoDir", str(clone), "-LiveDir", str(live), "-VenvPython", sys.executable,
                "-Branch", "v2", "-Remote", "origin", "-BackupRoot", str(backup_root),
                "-DeployLogRoot", str(tmp / "deploys"), *extra,
            ], capture_output=True, text=True, env=env)

        r1 = run_check("-WebOnly")
        assert r1.returncode == 0 and f"CANDIDATE_COMMIT: {web_sha}" in r1.stdout, r1.stdout

        # Engine file must be refused by -WebOnly
        (work / "engine" / "touch.txt").write_text("x\n", encoding="utf-8")
        git(work, "add", "engine/touch.txt")
        git(work, "commit", "-m", "engine change")
        git(work, "push", "origin", "v2")
        r2 = run_check("-WebOnly")
        assert r2.returncode != 0 and "outside web/ and content/" in r2.stdout, r2.stdout
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("ok test_deploy_ps1_round3_guards")


if __name__ == "__main__":
    test_psql_env_multiline_json_and_redaction()
    test_real_migrations_and_rehearse_no_dotenv()
    test_setting_cli_strict_booleans_and_verify()
    test_deploy_ps1_round3_guards()
    print("ALL engine/tests/test_migrate.py PASSED")
