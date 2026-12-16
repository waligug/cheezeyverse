# Cheezeyverse v2 build spec

Source of truth for every v2 builder. The approved design doc is
https://claude.ai/artifact/XS1KWAo4v16yeAjPdfsPZ9 ; this file turns it into contracts.

## Hard rules

- No file over 1,000 lines. Aim for under 400. Split by responsibility.
- Almost no comments. Clear names instead. A comment only where the code cannot say why
  (a magic byte offset, a game quirk). No docstrings on obvious functions. No banner comments.
- Plain, simple English in anything a player reads. No em-dashes, no "dive in", no "testament",
  no "elevate", no "journey", no exclamation spam. Talk like a friend at the gym. Funny when it
  fits, never forced. If it sounds like an AI wrote it, rewrite it.
- Never commit secrets. Config comes from environment variables / `.env` (gitignored).
- v1 code (`commissioner/`, `site/`, `supabase/`, `tools/`, `tests/`) is read-only reference.
  v2 lives only in the folders below.

## Layout

```
engine/        Python 3.12 sim runner on SERVERPC (Windows). Codec, FBPB3 driver, season flow, export.
  cv/          package
  tests/       plain `python engine/tests/test_x.py` scripts, no pytest dependency
bot/           Python Discord bot (discord.py 2.x) on SERVERPC
db/            Supabase SQL: schema.sql, functions, seed. Idempotent.
web/           The site. Plain HTML + CSS + JS ES modules. No build step, no framework, no npm.
  css/         tokens.css (shared, owned by spec), base.css, components.css, page css
  js/          modules; one module per page + shared lib/
  img/         pixel art (SVG or PNG), favicon
  data/        JSON the engine publishes (fixtures for dev live in web/data/sample/)
content/       Writing pools as JSON (choice cards, challenges, Colby lines, templates)
game/          Pure game-rules data shared by web, db and engine: tree.json, training.json,
               creator.json, interview.json, archetypes.json
```

## The game in numbers

- Leagues: prep (16 teams, ages 14-17), college (16, 18-22), pro (20, 19+). 15-man rosters in
  FBPB3, of which at least 3 per team are spare "reserve" seats for incoming characters.
- One sim per day at 19:00 America/Chicago (the engine reads the Chicago clock, not the Windows zone),
  up to 14 in-game days per sim, all three leagues.
  Phase lengths are per league but measured identical in all three: preseason 14 days (day 1 to 15), regular
  season 172 days (day 15 to 187), playoffs 58 SIM DAY clicks (day 187 to 245, END SEASON then shows; it is
  END SEASON on screen, not the count, that ends them), offseason from day 245. They come from the league's own
  schedule when readable, else that measured calendar, else `CV_PRESEASON_DAYS_<LEAGUE>` and
  `CV_REGULAR_DAYS_<LEAGUE>`. Preseason is one sim per league of its own length. The last regular sim of a
  league is clipped to its remaining days and never crosses the end of its regular season, so leagues can be
  in different phases on the same day (prep in the playoffs while pro still plays regular games). The playoffs
  are one sim per league that runs until the champion is decided. The season moves to the offseason only when
  all three leagues are done with the playoffs, then 1 offseason sim. About 13 regular sims per league.
- Points: flat 10 per sim for every active friend, games or not (the offseason sim too). Bonuses (capped at 10 per sim total): double-double 2, triple-double
  5, career high in points 2, player of the week 4, challenge easy 3 / medium 6 / hard 10
  (challenge payout is outside the cap). Season awards and playoff wins pay in the offseason sim.
- No buying ratings. Growth = tree nodes + training focus + choice cards + FBPB3 development.
- Training (`game/training.json`): each sim a friend's focus earns `per_sim` x level x age x
  rating multipliers x (1 + node bonus, capped). The focus carries over at full rate (`unset_mult` 1.0),
  so a player who never picks still grows. Raising a rating past its potential raises the potential.
- Soft cap: above 100 a rating or potential keeps 35% of each step. Pros 34 and over give back rating
  each sim (`aging_cap` nodes limit it). Promotion pays prestige points (5% of points spent, 40 max) and
  opens a 7 day respec window (`respec_until`); the one paid respec refunds every non-core node of every level
  (path, specialty and signature picks) and keeps core. Prestige already paid stays paid.
- Sliders: one number per style, -1..+1 normally, -2..+2 once a `slider_range` node opens the second step.
  A node opens the step on its own side only (+1 opens +2, -1 opens -2). `players.slider_ranges` stores `{lo, hi}` per style
  (default -1/+1); `cv2_slider_ranges` in `db/functions.sql` recomputes it from owned nodes.

## FBPB3 player fields (what the engine can read and write)

Ratings (int, 1-100, game allows >100): InsideScoring, JumpShot, FtShot, 3pShot, Handling,
Passing, Quickness, PostDefense, PerimeterDefense, Stealing, Blocking, OReb, DReb, Jumping,
Strength, Stamina.
Tendencies: 3pUsage (how often he shoots threes), Fouling (aggression).
Potentials (ceilings the game grows toward): PotInside, PotJumpShot, PotFtShot, Pot3pShot,
PotHandling, PotPassing, PotOReb, PotDReb, PotPostDefense, PotPerimeterDefense, PotStealing,
PotBlocking. Plus height (inches), weight, position (PG SG SF PF C), DOB.

Playstyle sliders map onto these. A slider is a number -2..+2 per style; `game/tree.json`
defines how each slider step moves ratings/tendencies/potential bias. Styles: `threes`,
`attack_rim`, `post_up`, `pass_first`, `crash_boards`, `gamble_defense`, `physical`.
Until more FBPB3 tendencies are mapped, a slider moves 3pUsage/Fouling directly and otherwise
shifts training growth toward the matching ratings.

## Shared rule data (`game/`)

All JSON, all keyed by stable string ids. Web imports them with `fetch`, db seeds from them,
engine reads them. Nobody duplicates rule numbers in code.

`game/tree.json`
```json
{
  "paths": [{"id": "shooter", "name": "Shooter", "blurb": "...", "icon": "shooter"}],
  "specialties": [{"id": "shooter.sniper", "path": "shooter", "name": "...", "blurb": "..."}],
  "signatures": [{"id": "sig.deep-range", "name": "...", "blurb": "...", "path": "shooter|any"}],
  "nodes": [{
    "id": "shooter.p.01", "level": "prep|college|pro", "path": "shooter|core",
    "specialty": null, "name": "Soft Touch", "text": "Your jumper gets a little smoother.",
    "cost": 4, "requires": ["shooter.p.00"], "excludes": ["shooter.p.02"],
    "effects": {"ratings": {"JumpShot": 1}, "potentials": {"PotJumpShot": 2},
                "tendencies": {}, "slider_range": {"threes": 1}, "training_bonus": {"shooting": 0.1},
                "points_per_sim": 0}
  }],
  "respec_cost": {"college": 30, "pro": 60},
  "prestige": {"per_points_spent": 0.05, "max": 40, "gives": "points"}
}
```
`text` is vague and plain. Exact numbers never shown to players.

`game/training.json`: focuses (`ratings`, `per_sim`), `level_mult`, `age_mult`, `rating_mult`,
`bonus_cap`, `unset_mult`; `game/sliders.json` holds slider growth, drift and tendencies. Fractional
growth accumulates; whole points are written to the save.

`game/creator.json`: avatar part lists (skin, face, hair, hair_color, facial_hair, headwear,
sleeve, shoes), positions with height ranges in inches, builds with rating nudges.

`game/interview.json`: 8 questions; each has `id`, `prompt`, 4 `answers` each with `id`,
`label`, `icon`, `effects` (rating deltas, slider deltas, archetype weights) and `replies`
(4+ Colby reaction lines). Plus `reveal` text per archetype.

## Content pools (`content/`)

- `choice_cards.json`: 200 cards. Paths: shooter, slasher, playmaker, big, stopper. `{"id","level":["prep",...],"path":null|"shooter",
  "when":{"min_sims_in_season":0,"role":"starter|bench|any","context":null},
  "title","body","options":[{"id","label","result","effects":{"points":0,"ratings":{},
  "tendencies":{},"sliders":{},"morale":0,"team_move":false}}],"safe_option":"a"}`
- `challenges.json`: 150+. `{"id","tier":"easy|medium|hard","text","stat_check":{"stat":"pts",
  "op":">=","value":15,"games":1,"window":"sim"},"positions":null}`
  Stats available: pts reb oreb dreb ast stl blk tov fgm fga tpm tpa ftm fta min, dd, td, wins.
  `games: "total"` compares the sim's sum to `value`; an integer N needs N separate games that each pass.
  Only games played (min > 0) count and at least one is needed, so a `<=` check cannot pass on a bench night.
- `colby.json`: greetings, idle lines, reveal intros.
- `templates/*.json`: recap, draft_pick, signing, milestone, ping, news. Each entry is a
  template string with `{name}` style slots, grouped under `situations`, 25+ per situation (recap
  situations hold `headlines` and `lines`). Team names are "City Nickname". The engine picks the recap
  situation from the sim's games and posts `news.json` items to `cv2_news`; the bot uses the same
  situation names (see `bot/EVENTS.md`).

## Database (Supabase, `db/`)

Apply order: `schema.sql`, `functions.sql`, `functions_windows.sql`, `policies.sql`, the seed from `seed_tree.py`, then
`engine.sql` (all re-runnable). Tables are `cv2_*`: `profiles`, `players` (one live per profile),
`player_nodes`, `player_week`, `choice_card_deals`, `challenge_offers`, `challenge_results`,
`point_ledger`, `sims`, `settings`, `college_offers`, `draft_board`, `draft_picks`, `news`, `respecs`.

Trust model: users insert/update only their own `player_week`, buy nodes and answer cards
through `security definer` RPC functions that validate from the seeded tree. Only the service role
(engine) writes ratings, points and sim results.

Engine side (`db/engine.sql`): `cv2_engine_state` and `cv2_run_journal` are key/value tables for the
engine's universe and run journal (service role only). `cv2_ledger_once` and `cv2_news_once` make ledger
and news writes idempotent. Settings `sims_paused` and `run_now_requested` are the admin switches;
`python engine/run.py watch` honours them. `cv2_sims` gets one row per sim, and the next one is scheduled
at 19:00 the day after a run. The universe (AI players included) lives in the kv table; user-facing rows
(ratings, level, team, points, offers, deals, results, draft, news) are synced to the typed tables.
`db/tests/run_engine.py` checks this against real Postgres.

Player body: `cv2_create_player` takes `height_in` 62..88 for every position (setting `height_range`; the old
per-position `position_heights` setting is gone), `height_target` (dream height, 66..88 from `height_target_range`,
never below `height_in`), `growth` (`giants|normal|short|unknown`, setting `growth_types`, `unknown` when not sent) and
`archetype2` (null, or an id from the `archetype_ids` setting that `seed_tree.py` copies from `game/archetypes.json`,
different from `archetype`). All three are columns on `cv2_players`, readable like `archetype` and returned by `cv2_me`.
`height_in` is the current height: the engine writes it back after the save grows the player. `cv2_sims.seq` is the engine's running sim number; a choice card's
`deadline_seq` is the last sim it can still be answered before, and `cv2_answer_card` compares the two.

## Published site data (`web/data/`)

The engine writes JSON after every sim; the site only reads.
- `universe.json`: season, day, next_sim_at, leagues [{key, name, teams[]}]
- `leagues/<key>/standings.json`, `schedule.json`, `leaders.json`, `games/<id>.json` (box)
- `players/<id>.json`: bio, avatar, ratings, season and career stats, awards, path history
- `players/index.json`: notable players + all friends (id, name, team, level, avatar, line)
- `home.json`: headlines, top performers, friends' lines from the last sim
- `draft.json`: big board, combine, signing day and draft results
- `records.json`: all-time leaders, season records, hall of fame
- `game/*.json` and `content/*.json`: copies of the rule data, so the site reads them from `data/`
- `players/<id>.json` also carries a `depth` block (role, depth chart slot, minutes)
- `players/<id>.json` `game_log`: this season's games from parsed box pages, regular season and playoffs only:
  `{season, level, cols, rows}`, one array per game, oldest first. `cols` is `g` (game id, links the box), `day`,
  `date`, `ph` (`r` regular, `p` playoffs), `opp`, `home` (1/0), `tm` and `op` (final score for his team and
  the other team), then his line `min pts reb oreb ast stl blk tov pf fgm fga tpm tpa ftm fta` (`oreb` is null when
  the box has no OReb column), then his team's `tm_min tm_fga tm_fta tm_tov` for usage. Rows an earlier export saw
  for the same season and level stay when their box page is gone. No box pages, no `game_log`.
- `players/<id>.json` `game_highs`: career single-game highs `{pts|reb|ast|stl|blk|tpm: {v, season, level, g, opp}}`,
  carried across seasons; a tie keeps the earlier game.
- `leagues/<key>/stats.json`: every rostered player with a game this season, for the leaders board:
  `{league, season, team_games, cols, rows}` with `cols` `id name team pos friend gp gs min pts reb oreb ast stl blk
  tov pf fgm fga tpm tpa ftm fta`, all season totals. `id` is null for players without a page. Shooting totals
  come straight from FBPB3; the rest are its per-game averages times games, so they can be off by one.
- JSON is written indented, except that a list of plain values stays on one line (keeps the compact rows small).
- `tools/v2/sample_stats.py` fills `web/data/sample` with the same `game_log`, `game_highs` and `stats.json` shapes
  (seeded, rerun after changing the sample players).
- Site use: the player page adds collapsed Advanced (TS%, eFG%, usage from `game_log`, AST/TO, game score, per 36,
  shot profile), Splits and Game log sections, built only when opened. The Leagues page Leaders tab reads
  `stats.json` (stat picker, per game or totals, qualified only: half the team's games, plus 3 shots a game for
  FG% and TS%) and falls back to `leaders.json` when it is missing.
Player ids are stable strings `p_<uuid8>` across leagues.

## Events (engine to bot)

One JSON line per event in `var/events.jsonl`: `{id, type, at, payload}`. Ids are deterministic
(`<sim>:<type>`), so re-emitting is harmless. Types: sim_started, sim_finished, sim_failed, recap,
milestone, award, card_dealt, challenge_result, signing_day_start, signing, draft_start, draft_pick,
draft_end. Payloads are listed in `bot/EVENTS.md`. A `signing` carries `school` and `team` (the college) and
`from_team` (the prep team he leaves, from the pre-offseason school snapshot), so templates can name both.

## Engine layout

`cv/runner` (daily state machine, journal, lock, publish, events, `watch`), `cv/season` (rules on a
plain `uni` dict: calendar, tree, training, cards, challenges, offseason), `cv/codec` (save
read/write), `cv/export` (site JSON), `cv/store` (kv stores and the REST gateway), `cv/adapters`
(season, store, savewriter, exporter: the defaults in `cv/config.py`, so `daily` needs only paths and
Supabase keys). Daily sequence: backup, roster guard, apply pending changes to the saves (destination
leagues first), sim, save, roster guard, HTML export, record (ingest results, pay points, challenges, cards,
offseason when due), export site data, notify the bot, build and publish the site.

Height growth (`cv/season/height.py`, run inside the offseason `growth` step): the final height is `height_target`
plus an offset rolled once from the player id (giants 0..+2, normal -1..+1, short -2..+1, unknown -2..+2), clamped
62..90 and kept in `height_plan` on the friend. The gap from the starting height grows 40%, 30%, 15% after prep years
1, 2, 3 and the last 15% after college year 1, rounded on the running total so the last step lands exactly on the final
height. Never shrinks. A friend first seen past prep year 1 only gets the steps still ahead of him (their shares, not
the whole gap). Each step is recorded in `height_plan.done`, so a re-run grows nothing. Every inch nudges ratings by
`game/creator.json` `height_per_inch`, through the same fractional accumulator as training. The new height goes to
FBPB3 as `height` on a `sync` change (written and read back by the save writer) and to `cv2_players.height_in`.
`archetype2` only backs up `archetype` when picking the default training focus.

Driver rules (`cv/driver`, details in `engine/SERVERPC.md`): a multi-day sim (SIM PRESEASON, SIM MONTH, SIM TO
PLAYOFFS) is finished only when the button at (910,651) no longer reads STOP SIMMING, the date box has been still
for 2.5 s and FBPB3 has used under 0.15 core for 2 s; SIM DAY needs the date to move then 0.5 s of idle CPU. Every
click is refused while STOP SIMMING shows. Pollers grab with BitBlt (`cheap=True`), never PrintWindow. The
offseason step list is per league: pro adds FREE AGENCY between HIRE STAFF and TRAINING CAMPS. A sim that fails or
times out is retried once from the prepared copy, then reported to #ops; a recorded league is never re-simmed.
`run.py rehearse` runs the real daily flow on save copies with steps read from each save's day.

## Look

Frutiger Aero: sky-blue to aqua gradients, glossy glass panels with a soft top highlight,
rounded pill buttons with a gloss band that lift on hover, bubbles, light and airy, white
text-shadow-free type. Pixel art (avatars, Colby, icons) rendered crisp
(`image-rendering: pixelated`). Cheese is subtle: cheese-wedge logo, faint Swiss holes in panel
corners, cheddar `--cheddar` as the warm accent. Must not look tacky. Mobile first, works great
on desktop. All tokens in `web/css/tokens.css`; do not invent colors outside it.
