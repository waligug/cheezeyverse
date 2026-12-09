# v2 balance: tree, training, sliders

Data: `game/tree.json`, `game/training.json`, `game/sliders.json`.
Check: `python game/tree_check.py -v`. Model: `python tools/v2/balance_sim.py` (last run saved in
`tools/v2/balance_sim_output.txt`).

## The shape

- **244 nodes.** Prep 91, college 81, pro 72.
- **Prep:** 26 core nodes, then pick 1 of 5 Paths (Shooter, Slasher, Playmaker, Big, Stopper) with
  12 nodes each. Costs 8 to 48. The first season always has something under 12 points.
- **College:** 11 core nodes, 2 path nodes, then pick 1 of 3 Specialties per path (15 in all), each
  with 3 college nodes and 1 pro capstone. Costs 30 to 90.
- **Pro:** 25 core nodes (trainers, longevity, late career), 4 path nodes, 1 Signature out of 12
  (2 per path plus 2 for anybody). Costs 40 to 250. Signatures cost 202.
- **Lockouts** are plain `excludes` pairs, always both ways: the 5 path picks, the 3 specialty picks
  of a path, the 12 signatures, and 9 either-or pairs (Pest or Stay Home, Summer Job or AAU Circuit,
  Green Light or Pass Fake, Walk-On Grind or Campus Star, Endorsement Deal or Training Camp Legend...).
- Pick nodes carry `kind`: `path`, `specialty`, `signature`; everything else is `node`.
- A node's `level` is the level it opens at. Lower level nodes stay buyable later, so a casual player
  can catch up.

## Economy

Pay is the spec's: 10 a sim plus capped bonuses, so 150 to 190 a season.

| one build, everything | prep | college | pro |
|---|---|---|---|
| total cost (before either-or picks) | 776 | 884 | 3347 |
| engaged player runs out at | after 4 seasons | after 4 seasons | about age 33 |

- `tree_check` plays an engaged buyer (12 a sim, buys the cheapest thing he can) through every one
  of the 60 path/specialty/signature builds: something affordable after every sim of the first prep
  season, never more than 3 sims without a purchase in prep, 6 in college, 16 in pro, and never out
  of nodes before the level ends.
- **Respec:** once, on promotion only. 30 points into college, 60 into pro. Refunds path, specialty
  and signature nodes (cost back, effects taken off); core nodes stay.
- **Prestige:** on promotion, 5% of what you spent at the level you are leaving, as points, max 40.
- **Points per sim nodes:** Summer Job (+1), Campus Star (+1), Endorsement Deal (+2). Each sits
  in an either-or pair against a growth node, so taking money is a real choice.

## Rules the engine applies (numbers live in the JSON, not code)

1. **Ratings** from a node go straight onto the save. If a rating passes its potential, the
   potential is raised to match (FBPB3 pulls ratings down to their potential otherwise).
2. **Potentials** from a node add to the save, but the part above `potential_soft_cap.above` (100)
   only counts `keep` (0.35). `pALL` style nodes simply list all 12 potentials.
3. **Training:** each sim, the focus's `per_sim` (0.26 for three-rating focuses, 0.36 for two) x
   level mult x age mult x rating mult x (1 + owned `training_bonus` for that focus plus `all`,
   capped at 0.5). If the player did not confirm a focus for that sim, the last one carries over at the full
   rate (`unset_mult` is 1.0, the owner's call: "if you don't update it, it just repeats last week's").
   The engine keeps a `focus_confirmed` flag per sim. Fractions accumulate; whole points get written.
4. **Sliders:** default range -1..+1. A `slider_range` of +1 opens +2, -1 opens -2 (the engine tracks each side; the db stores the
   widest open step per style as a validation bound and a trigger recomputes it from owned nodes). Each step moves
   tendencies (3pUsage, Fouling) off the creator base, and adds per sim growth on some ratings and
   drift (a small loss) on others, through the same accumulator. Drift stops at 25. The losses are
   about the size of the gains, so a slider is a choice about where your points go, not free stats.
5. **Aging:** `effects.aging` adds up, capped at `aging_cap` (0.5), and multiplies every decline the
   engine applies from 34 on by (1 - aging). Pro nodes only.

## What the model assumes

- FBPB3 (measured in v1): each season a rating moves this share of the way to its potential:
  0.06 to 17, 0.10 to 21, 0.20 to 30, 0.10 to 33, none after. Ratings fall from 34 (about 2, 3,
  4, then 5 a season). Athletic ratings have no potential: +1.5 a season in prep, +1 in college,
  flat to 29, then fall. 8% chance a pro season costs 3 on two ratings.
- Character start: best rating about 57, other key ratings 36 to 52, the rest 20 to 36. Key
  potentials 8 to 16 above the rating, others 3 to 10. **The creator should land near this.**
- Rank = mean of the best 8 of 15 skill ratings, compared with the AI players in
  `fixtures/exports/cv-pro-aged.csv` (pro #1 95, #3 91, #10 83, #50 62) and `cv-prep-young.csv`.
  College is the halfway point of the two, an estimate.
- Casual play in the model below assumed the old half rate for unconfirmed focus; with full carry-over
  casual players grow somewhat faster than the table shows.
- Strategies: **focused** (13.5 a sim, right path for his sheet, best value node first, training
  on his weakest key ratings, sliders pushed toward his ratings), **scattered** (same pay, random
  path, random nodes, random focus, no sliders), **casual** (10.7 a sim, logs in half the sims,
  sets focus once a season, random nodes, no sliders).

## Results (250 careers each)

| | rookie rank (22) | rank at 29 | peak rank 27-31 | top 3 at peak | 3+ seasons in top 3 |
|---|---|---|---|---|---|
| focused | 17 | 5 | 3 | 53% | 59% |
| scattered | 27 | 11 | 10 | 0% | 0% |
| casual | 25 | 11 | 9 | 0% | 0% |

- Prep: everyone starts around #11 and the focused player reaches #5 by 17. College #8 at 21.
- Focused peaks at 30 to 33 and stays top 7 to 36. Nobody falls out of the top 20.
- Without the tree the same focused player peaks around #18; without training #8; without
  sliders #7; with neither tree nor training #74. The tree is the biggest lever. Sliders are worth
  only about 2 points of the rank metric, but at the top of the league that is #7 against #3:
  setting them well is a big part of what "playing well" means. The drift lands on ratings a
  focused player does not lean on, which is the trade the sliders are meant to force.
- By path the focused peak is Big 2, Shooter 3, Playmaker 3, Slasher 5, Stopper 5. The slasher and
  stopper lean on Quickness, Jumping and Strength, which have no potentials in FBPB3; their path
  nodes carry more potential and more athletic ratings to make up for it.

## Things to know

- Every friend is in the same league. Ten focused friends cannot all be top 3; the model only
  ranks against the AI.
- The rank metric does not know positions or minutes. It is a rough guide, so watch the real
  league after the first pro season and move costs, not effects, first.
- Ratings above 100 happen for focused players (best rating around 108 at 29). The soft cap keeps
  that from running away. Lower `potential_soft_cap.keep` if it looks silly in game.
- The knobs, in order of how much they move things: node potentials on path and specialty nodes,
  training `per_sim`, `unset_mult` (now 1.0, so no gap between daily and casual players; lower it to bring the gap back), `potential_soft_cap`,
  pay per sim.
