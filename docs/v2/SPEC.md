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
- One sim per day at 19:00 America/Chicago, 14 in-game days per sim, all three leagues.
  Preseason is simmed in one go before the first regular sim. About 12 regular sims, 1 playoff
  sim, 1 offseason sim per season.
- Points: flat 10 per sim. Bonuses (capped at 10 per sim total): double-double 2, triple-double
  5, career high in points 2, player of the week 4, challenge easy 3 / medium 6 / hard 10
  (challenge payout is outside the cap). Season awards and playoff wins pay in the offseason sim.
- No buying ratings. Growth = tree nodes + training focus + choice cards + FBPB3 development.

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
  "respec_cost": {"college": 40, "pro": 80},
  "prestige": {"per_points_spent": 0.05, "max": 6}
}
```
`text` is vague and plain. Exact numbers never shown to players.

`game/training.json`: `{"focuses": [{"id": "shooting", "name": "Shooting", "ratings":
["3pShot","JumpShot","FtShot"], "per_sim": 0.35}]}` (fractional growth accumulates; whole
points are written to the save).

`game/creator.json`: avatar part lists (skin, face, hair, hair_color, facial_hair, headwear,
sleeve, shoes), positions with height ranges in inches, builds with rating nudges.

`game/interview.json`: 8 questions; each has `id`, `prompt`, 4 `answers` each with `id`,
`label`, `icon`, `effects` (rating deltas, slider deltas, archetype weights) and `replies`
(4+ Colby reaction lines). Plus `reveal` text per archetype.

## Content pools (`content/`)

- `choice_cards.json`: 200 cards. `{"id","level":["prep",...],"path":null|"shooter",
  "when":{"min_sims_in_season":0,"role":"starter|bench|any","context":null},
  "title","body","options":[{"id","label","result","effects":{"points":0,"ratings":{},
  "tendencies":{},"sliders":{},"morale":0,"team_move":false}}],"safe_option":"a"}`
- `challenges.json`: 150+. `{"id","tier":"easy|medium|hard","text","stat_check":{"stat":"pts",
  "op":">=","value":15,"games":1,"window":"sim"},"positions":null}`
  Stats available: pts reb oreb dreb ast stl blk tov fgm fga tpm tpa ftm fta min, dd, td, wins.
- `colby.json`: greetings, idle lines, reveal intros.
- `templates/*.json`: recap, draft_pick, signing, milestone, ping, news. Each entry is a
  template string with `{name}` style slots, grouped by situation, 25+ per situation.

## Database (Supabase, `db/`)

Tables (all `public`, RLS on): `profiles`, `players` (one active per profile), `player_nodes`,
`player_week` (training focus, challenge pick, slider values for the next sim), `choice_card_deals`
(dealt card, answer, resolved), `challenge_results`, `point_ledger`, `sims` (one row per sim
run: status, started, finished, in-game dates), `settings`, `college_offers`, `draft_picks`,
`news`.

Trust model: users insert/update only their own `player_week`, buy nodes and answer cards
through `security definer` RPC functions that validate cost, requirements, exclusions,
level and balance from `game/tree.json` data seeded into a `tree_nodes` table. Only the
service role (engine) writes ratings, points and sim results.

## Published site data (`web/data/`)

The engine writes JSON after every sim; the site only reads.
- `universe.json`: season, day, next_sim_at, leagues [{key, name, teams[]}]
- `leagues/<key>/standings.json`, `schedule.json`, `leaders.json`, `games/<id>.json` (box)
- `players/<id>.json`: bio, avatar, ratings, season and career stats, awards, path history
- `players/index.json`: notable players + all friends (id, name, team, level, avatar, line)
- `home.json`: headlines, top performers, friends' lines from the last sim
- `draft.json`: big board, combine, signing day and draft results
- `records.json`: all-time leaders, season records, hall of fame
Player ids are stable strings `p_<uuid8>` across leagues.

## Look

Frutiger Aero: sky-blue to aqua gradients, glossy glass panels with a soft top highlight,
rounded pill buttons with a gloss band that lift on hover, bubbles, light and airy, white
text-shadow-free type. Pixel art (avatars, Colby, icons) rendered crisp
(`image-rendering: pixelated`). Cheese is subtle: cheese-wedge logo, faint Swiss holes in panel
corners, cheddar `--cheddar` as the warm accent. Must not look tacky. Mobile first, works great
on desktop. All tokens in `web/css/tokens.css`; do not invent colors outside it.
