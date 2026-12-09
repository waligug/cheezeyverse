# Bot events feed

The engine appends one JSON object per line to `*.jsonl` files in `CV_EVENTS_DIR`
(for example `events-2026-12.jsonl`). Files are read in name order, lines in file order.
Append only, never rewrite a line. Write the whole line in one write and end it with a newline.

```json
{"id": "000123", "type": "recap", "at": "2026-12-09T19:21:05-06:00", "payload": {}}
```

- `id`: unique string, never reused. The bot remembers the last 5000 ids it handled and skips
  repeats, so re-writing an old event is harmless. Order does not matter for dedupe.
- `type`: one of the types below. Unknown types are ignored.
- `at`: ISO 8601 time.
- Player ids are `p_<uuid8>`. A "friend" is any player id that maps to a Discord user. Only
  friends get pings. Teams may be a string or `{"name", "abbr", "color": "#rrggbb"}`.
- `avatar` (optional): a URL or site path to a PNG. Anything else is ignored.

## Types and payloads

| type | channel | payload |
|---|---|---|
| `sim_started` | ops | `sim_id`, `kind` (regular, playoff, offseason, preseason) |
| `sim_finished` | ops | `sim_id`, `duration_s` |
| `sim_failed` | ops, pings commissioner | `sim_id`, `step`, `error` |
| `recap` | daily | `sim_id`, `season`, `day`, `headline`, `leagues`: `[{key, name, top: [{player_id, name, team, line}]}]`, `friends`: `[{player_id, name, team, line}]` |
| `milestone` | milestones | `kind` (career_high, record, hall_of_fame, or any), `player_id`, `name`, `team`, `stat`, `value`, optional `text` (replaces the template), `title`, `avatar` |
| `award` | milestones | `award`, `player_id`, `name`, `team`, `season`, `league`, `avatar` |
| `card_dealt` | daily, ping | `player_id`, `name`, `title` |
| `challenge_result` | daily, ping | `player_id`, `name`, `challenge`, `tier`, `passed`, `points` (only passed ones post) |
| `signing_day_start` | draft | `season`, `count` |
| `signing` | draft | `player_id`, `name`, `school`, `team`, `pos`, `team_color`, `avatar` |
| `draft_start` | draft (paced) | `season`, `league`, `picks_total` |
| `draft_pick` | draft (paced) | `pick`, `round`, `team`, `team_color`, `player_id`, `name`, `pos`, `school`, `line`, `avatar` |
| `draft_end` | draft (paced) | `season` |

`draft_start`, `draft_pick` and `draft_end` go into a queue and post one every
`CV_DRAFT_PICK_SECONDS` (default 20). Write the whole draft in one go, in pick order. The
queue is saved to the state file, so a restart picks up where it left off.

Card and challenge events for a player with no Discord link are dropped.

## Template situations the bot asks for

Files in `content/templates/`, each `{"situation": ["text with {placeholders}", ...]}`.
A template is only used if every placeholder in it has a value. The bot falls back to
`default`, then to built-in lines.

- `recap.json`: `friends` (any friend line in the sim), `default`. Slots: headline, day, season, name.
- `draft_pick.json`: `friend`, `first_overall`, `default`. Slots: name, pick, round, team, pos, school, line.
- `signing.json`: `friend`, `default`. Slots: name, school, team, pos.
- `milestone.json`: the milestone `kind` (career_high, record, hall_of_fame) and `award`. Slots: name, team, stat, value, text, award, season.
- `ping.json`: card_dealt, challenge_done, drafted, signed, award, career_high, default. Slots: name, award, team, school.
- `news.json`: `default`. Slots: headline.

## State

`CV_STATE_FILE` (default `bot/state/state.json`) holds `seen_event_ids`, `last_event_id`,
`draft_queue` and `recent_templates`. Delete it to make the bot treat every event as new.

## Other data the bot reads

Site JSON from `CV_WEB_DATA` (folder) or `CV_SITE_URL/data/`: `universe.json`,
`players/index.json`, `players/<id>.json`, `leagues/<key>/{standings,schedule,leaders}.json`,
`draft.json`. Field names are read loosely: `teams` or `rows` for standings, `categories` for
leaders, `games` for schedule, `board` for the draft board.

Supabase (PostgREST, service key): `cv2_profiles(id, discord_id)` and
`cv2_players(id, profile_id, active)`. Fallback file `CV_MAPPING_FILE`:
`[{"discord_id": "123", "player_id": "p_abcd1234"}]`.
Site links used: `player.html?id=`, `league.html?league=&view=`, `draft.html`, `tree.html`, `me.html`
(all in `bot/links.py`).

Engine CLI called by `/sim`: `python engine/run.py pause|resume|now|status` in `CV_ENGINE_DIR`.
