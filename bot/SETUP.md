# Bot setup (Windows, SERVERPC)

## 1. Discord app
1. Go to https://discord.com/developers/applications and click New Application.
2. Bot tab: Reset Token, copy it into `DISCORD_TOKEN`. No privileged intents are needed.
3. OAuth2 > URL Generator: scopes `bot` and `applications.commands`. Bot permissions: View Channels,
   Send Messages, Embed Links. Open the URL and add the bot to your server.
4. In Discord, turn on Developer Mode (Settings > Advanced). Right-click the server and channels
   to copy ids.

## 2. Config
```
cd cheezeyverse
python -m venv .venv
.venv\Scripts\pip install -r bot\requirements.txt
copy bot\.env.example bot\.env
```
Fill in `bot\.env`:
- `CV_GUILD_ID`: server id (makes slash commands show up instantly).
- `CV_CHANNEL_DAILY`, `CV_CHANNEL_DRAFT`, `CV_CHANNEL_MILESTONES`, `CV_CHANNEL_OPS`: channel ids.
  Keep ops private.
- `CV_CHANNEL_PLAYERS` (optional): where new players are announced. Unset means the draft channel.
- `CV_NEW_PLAYER_SECONDS` (optional, default 30): how often the bot checks Supabase for new players.
- `CV_NODE` (optional, default `node`): Node, used to draw the new player's pixel portrait.
- `CV_COMMISSIONER_ID`: your user id, pinged when a sim fails.
- `CV_ADMIN_IDS`: comma separated user ids allowed to use `/sim`.
- `CV_SITE_URL`, and either `CV_WEB_DATA_DIR` (folder the engine publishes to, same name as the engine; the old `CV_WEB_DATA` still works) or leave it empty to read the site.
- `CV_EVENTS_DIR`: the folder the engine writes events to. See `bot\EVENTS.md`.
- `CV_ENGINE_DIR`: the engine folder (has `run.py`).
- `CV_SUPABASE_URL` and `CV_SUPABASE_SERVICE_KEY`, or `CV_MAPPING_FILE` for a local mapping.

`.env` must stay out of git.

## 3. Run
```
.venv\Scripts\python -m bot
```

## 4. Start on login
Task Scheduler > Create Task:
- General: run only when user is logged on.
- Triggers: At log on.
- Actions: Start a program. Program `C:\path\to\cheezeyverse\.venv\Scripts\python.exe`,
  arguments `-m bot`, start in `C:\path\to\cheezeyverse`.
- Settings: If the task fails, restart every 1 minute. Do not stop on a time limit.

Or in a terminal:
```
schtasks /Create /TN CheezeyBot /SC ONLOGON /TR "C:\path\to\cheezeyverse\.venv\Scripts\python.exe -m bot" /F
```
(set the start folder in the Task Scheduler UI afterwards.)

## Tests
`python bot\tests\test_events.py` (and test_templates, test_draftq, test_commands). No Discord needed.
