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
| `sim_failed` | ops, pings commissioner | `sim_id`, `step`, `error`, optional `league`, `player_id`, `name` (a friend the saves could not take: no seat, cut by the AI and not put back, or a write that failed) |
| `recap` | daily | `sim_id`, `season`, `day`, `headline`, `situation`, `leagues`: `[{key, name, top: [{player_id, name, team, line}]}]`, `friends`: `[{player_id, name, team, line, blurb}]` |
| `milestone` | milestones | `kind` (career_high, career_total, record, hall_of_fame, or any), `prev`, `opp`, `player_id`, `name`, `team`, `stat`, `value`, optional `text` (replaces the template), `title`, `avatar` |
| `award` | milestones | `award`, `player_id`, `name`, `team`, `season`, `league`, `avatar` |
| `highlight` | milestones, pings a friend for clutch, triple_double, big_night | `kind` (clutch, triple_double, big_night, all_star, marathon), `player_id` (friend or null), `name`, `team`, `opp`, `score` (winner first, "88-86"), `pts`, `reb`, `ast`, `overtimes`, `play` (clutch only, "a game-winning three pointer at the buzzer"), `contest` (all_star only, "three-point contest"), `rivalry`, `text` (plain engine line), `league`, `season`, `day`, `title` |
| `audit` | ops | `sim_id`, `problems` (up to 20 plain lines: league averages or a stat line outside realistic bands, junk overall ratings, twin names). Sent at most once per sim and once per offseason |
| `card_dealt` | daily, ping | `player_id`, `name`, `title` |
| `trait_earned` | daily, ping | `player_id`, `name`, `trait`, `tier`, `count`, `what` |
| `challenge_result` | daily, ping | `player_id`, `name`, `challenge`, `tier`, `passed`, `points` (only passed ones post) |
| `signing_day_start` | draft | `season`, `count` |
| `signing` | draft | `rank`, `hometown`, `situation`, `player_id`, `name`, `school`, `team` (the college, same as `school`), `from_team` (his prep team's full name, missing when unknown), `pos`, `team_color`, `avatar` |
| `draft_start` | draft (paced) | `season`, `league`, `picks_total` |
| `draft_pick` | draft (paced) | `rank` (board rank), `slot`, `pick`, `round`, `team`, `team_color`, `player_id`, `name`, `pos`, `school`, `line`, `avatar` |
| `draft_end` | draft (paced) | `season` |
| `move_request` | daily, ping | `player_id`, `name`, `kind` (transfer, portal, trade), `level`, `team`, `season`. A buried friend asked out |
| `transfer_offers` | daily, ping | `player_id`, `name`, `kind`, `count`, `teams` (full names), `team`, `season` |
| `transfer` | milestones, ping | `player_id`, `name`, `team` (new), `from_team`, `level`, `would_be` (projected depth spot), `season` |
| `trade` | milestones, ping | same as `transfer`, plus `partner` (the AI player who went the other way) |
| `move_denied` | daily, ping | `player_id`, `name`, `kind`, `reason` (no_offers, no_deal, no_fit, no_pick, no_seat, too_late, moved_on), `team`, `season` |
| `fan_milestone` | milestones, ping | `player_id`, `name`, `fans` (the mark passed: 250, 1000, 2500 ... 1M), `total` (his count now), `level`, `text`. Fans v2 only, once per mark per player |
| `brand_deal_signed` | milestones, ping | `player_id`, `name`, `brand`, `pay` (points a sim), `sims`, `level`, `text`. Fans v2 only, posted the sim after he signs |

`draft_start`, `draft_pick` and `draft_end` go into a queue and post one every
`CV_DRAFT_PICK_SECONDS` (default 20). Write the whole draft in one go, in pick order. The
queue is saved to the state file, so a restart picks up where it left off.

Card and challenge events for a player with no Discord link are dropped.

## Template situations the bot asks for

Files in `content/templates/*.json`: `{"placeholders": [...], "situations": {name: [lines]}}`. In
`recap.json` each situation is `{"headlines": [...], "lines": [...]}` and the bot uses the
engine's `headline`. A template is only used if every placeholder in it has a value; the bot falls
back to `default`, then to built-in lines. Every scalar payload field is available as a placeholder,
plus `team` as the full team name ("City Nickname").

- `recap`: `headline` (payload headline), `default`.
- `draft_pick`: first_overall, top_five, lottery, late_first, second_round, reach, slide (from `pick`, `round`, `rank`).
- `signing`: payload `situation` (top_recruit, sleeper, hometown, surprise), else top_recruit for `rank` 3 or better, hometown when `hometown` is set. Lines may use `{from_team}` (the prep team); they are skipped when it is missing.
- `milestone`: payload `kind` (career_high, record, career_total, hall_of_fame) and `award`.
- `highlight`: payload `kind`. Marathon lines have no player, so they use `{team}`, `{opp}`, `{score}`, `{overtimes}`.
  The engine sends at most 3 per sim (one sim a day), friends first, then clutch > triple-double > big night >
  All-Star contest > marathon, with a bump for rivalry and playoff games. Preseason and game-tying shots never post.
- `ping`: highlight, card_waiting, challenge_done, trait_earned, drafted, signed, award.
- `news.json` is posted by the engine into the site news feed, not by the bot.

## State

`CV_STATE_FILE` (default `bot/state/state.json`) holds `seen_event_ids`, `last_event_id`,
`draft_queue` and `recent_templates`. Delete it to make the bot treat every event as new.

## Other data the bot reads

Site JSON from `CV_WEB_DATA_DIR` (folder; `CV_WEB_DATA` still works) or `CV_SITE_URL/data/`: `universe.json`,
`players/index.json`, `players/<id>.json`, `leagues/<key>/{standings,schedule,leaders}.json`,
`draft.json`. Field names are read loosely: `teams` or `rows` for standings, `categories` for
leaders, `games` for schedule, `board` for the draft board.

Supabase (service key): Discord ids from the auth admin API (`/auth/v1/admin/users`, the Discord
identity), and `cv2_players(id, profile_id, public_id)` with status pending or active. Fallback file `CV_MAPPING_FILE`:
`[{"discord_id": "123", "player_id": "p_abcd1234"}]`.
New players are not engine events. Every `CV_NEW_PLAYER_SECONDS` (default 30) the bot reads new
`cv2_players` rows and posts each one it has not seen to `CV_CHANNEL_PLAYERS` (default: the draft
channel). The message pings the creator (Discord id from `/auth/v1/admin/users/<profile_id>`) with a
line from `content/templates/new_player.json` ({comps}: "Shades of X, Y and Z"), plus a card
(`bot/playercard.py`): position, height and dream height, weight and build, country with a line from
`content/country_sayings.json`, jersey, archetype, play style, best ratings, and the three NBA
players at the same position whose rating shape is closest (`commissioner/archetypes.py`,
`site/data/nba-archetypes.json`). Labels come from `game/*.json`. The pixel portrait is drawn by
`tools/v2/avatar_png.mjs` (needs Node, `CV_NODE`), saved next to the state file in `portraits/`
and attached as `portrait.png`. When it cannot be drawn the card goes without it. The first poll
marks every existing player as seen and posts nothing. State: `new_players` in the state file.
Site links used: `player.html?id=`, `league.html?league=&view=`, `draft.html`, `tree.html`, `me.html`
(all in `bot/links.py`).

Engine CLI called by `/sim`: `python engine/run.py pause|resume|now|status` in `CV_ENGINE_DIR`.
