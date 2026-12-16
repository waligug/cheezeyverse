"""What a friend really did this sim, as moments a card can react to. Every fact is read off his own lines or state,
so a card that quotes one is quoting the box score."""
from .challenges import on_floor
from .roles import tier_of

STRONG, SOLID, STATE = 10, 4, 1
GAME = ("points", "rebounds", "assists", "steals", "blocks", "turnovers", "fouls", "minutes", "shooting", "threes",
        "free_throws", "line", "opp", "grade")
TIERS = ("starter", "sixth_man", "rotation", "bench", "deep_bench")
PHASES = ("preseason", "playoffs", "offseason")
POINT_MARKS = (50, 100, 250, 500, 1000, 1500, 2000, 3000, 5000)
GAME_MARKS = (10, 25, 50, 100, 200, 300)
FAN_MARKS = (100, 250, 500, 1000, 2500, 5000, 10000, 25000, 50000, 100000)
BANK_MIN = 40
MOOD_HIGH, MOOD_LOW = 65, 35
MINUTES_SWING = 5
MIN_HISTORY = 3
SKILLS = {"InsideScoring": "inside scoring", "JumpShot": "jump shot", "3pShot": "three-point shot", "FtShot": "free throws",
          "Handling": "handles", "Passing": "passing", "PerimeterDefense": "perimeter defense", "PostDefense": "post defense",
          "Stealing": "steals", "Blocking": "shot blocking", "OReb": "offensive rebounding", "DReb": "defensive rebounding",
          "Quickness": "quickness", "Jumping": "hops", "Strength": "strength", "Stamina": "stamina"}

CATALOG = {
    "career_high": (STRONG, "Scored more in one game than ever before.", GAME + ("old_high",)),
    "debut": (STRONG, "Played his first game ever.", GAME),
    "first_start": (STRONG, "Started a game for the first time.", GAME),
    "game_winner": (STRONG, "Hit the shot that won a game.", GAME + ("play",)),
    "double_double": (STRONG, "Double figures in two stats in one game.", GAME),
    "player_of_game": (STRONG, "Best player on the floor in a game.", GAME),
    "player_of_week": (STRONG, "Named player of the week.", ()),
    "milestone": (STRONG, "Crossed a career total.", ("milestone",)),
    "injured": (STRONG, "Got hurt this sim.", ("injury",)),
    "big_game": (SOLID, "A game well above his usual.", GAME),
    "rough_game": (SOLID, "A game that went badly in real minutes.", GAME),
    "scoreless": (SOLID, "Played real minutes and did not score.", GAME),
    "hot_hand": (SOLID, "Made most of his shots in a game.", GAME),
    "cold_hand": (SOLID, "Missed most of his shots in a game.", GAME),
    "from_deep": (SOLID, "Made two or more threes in a game.", GAME),
    "bricks": (SOLID, "Took three or more threes and made none.", GAME),
    "free_throw_woes": (SOLID, "Missed half or more of at least four free throws.", GAME),
    "turnovers": (SOLID, "Three or more turnovers in a game.", GAME),
    "foul_trouble": (SOLID, "Four or more fouls in a game.", GAME),
    "boards": (SOLID, "A big rebounding game for him.", GAME),
    "dimes": (SOLID, "A big passing game for him.", GAME),
    "stocks": (SOLID, "Three or more steals and blocks in a game.", GAME),
    "spot_start": (SOLID, "Started a game without being a regular starter.", GAME),
    "minutes_up": (SOLID, "Played clearly more than usual.", ("sim_minutes", "usual_minutes", "games")),
    "minutes_down": (SOLID, "Played clearly less than usual.", ("sim_minutes", "usual_minutes", "games")),
    "dnp": (SOLID, "The team played and he never left the bench.", ("games",)),
    "mop_up": (SOLID, "Only got a few minutes a game, off the bench.", ("sim_minutes", "games")),
    "quest_hit": (SOLID, "Passed the challenge he picked.", ("quest", "quest_points")),
    "quest_miss": (SOLID, "Failed the challenge he picked.", ("quest",)),
    "no_show": (SOLID, "Set no training focus and picked no challenge.", ()),
    "rating_up": (SOLID, "Training raised a rating.", ("skill", "gain")),
    "new_move": (SOLID, "A skill tree node he bought kicked in.", ("node",)),
    "brand_deal": (SOLID, "Signed a brand deal.", ("brand",)),
    "fans_milestone": (SOLID, "Crossed a fan count.", ("fans",)),
    "after_win": (STATE, "His team won its last game.", GAME),
    "after_loss": (STATE, "His team lost its last game.", GAME),
    "mood_high": (STATE, "His mood is high.", ()),
    "mood_low": (STATE, "His mood is low.", ()),
    "points_banked": (STATE, "Sitting on a pile of unspent points.", ("bank",)),
    "preseason": (SOLID, "The regular season starts next sim.", ()),
    "playoffs": (SOLID, "The playoffs are next.", ()),
    "offseason": (SOLID, "The offseason is next.", ()),
    "starter": (STATE, "He is a regular starter.", ("mpg", "rank")),
    "sixth_man": (STATE, "First man off the bench.", ("mpg", "rank")),
    "rotation": (STATE, "A regular part of the rotation.", ("mpg", "rank")),
    "bench": (STATE, "Short minutes off the bench.", ("mpg", "rank")),
    "deep_bench": (STATE, "End of the bench, barely plays.", ("mpg", "rank")),
}


def count(n, one, many=None):
    return f"{n} {one if n == 1 else many or one + 's'}"


def ordinal(n):
    return f"{n}{'th' if 10 < n % 100 < 14 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def join(parts):
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


def game_facts(line, teams):
    opp = teams.get(line.get("opp")) or {}
    g = lambda k: int(line.get(k, 0) or 0)
    main = [count(g("pts"), "point")] + [count(g(k), w) for k, w in (("reb", "rebound"), ("ast", "assist")) if g(k)]
    return {"points": count(g("pts"), "point"), "rebounds": count(g("reb"), "rebound"), "assists": count(g("ast"), "assist"),
            "steals": count(g("stl"), "steal"), "blocks": count(g("blk"), "block"), "turnovers": count(g("tov"), "turnover"),
            "fouls": count(g("pf"), "foul"), "minutes": count(g("min"), "minute"), "shooting": f"{g('fgm')} of {g('fga')}",
            "threes": f"{g('tpm')} of {g('tpa')}", "free_throws": f"{g('ftm')} of {g('fta')}", "line": join(main),
            "opp": opp.get("name") or line.get("opp") or "the other team", "grade": line.get("grade") or "C"}


def average(lines, key):
    played = [l for l in lines if on_floor(l)]
    return sum(l.get(key, 0) for l in played) / len(played) if played else 0.0


def crossed(before, after, marks):
    return next((m for m in reversed(marks) if before < m <= after), None)


def _best(lines, test, key):
    hits = [l for l in lines if test(l)]
    return max(hits, key=key) if hits else None


def game_moments(played, history, flags, career, season_starts):
    """(id, line) pairs for single games. `history` is his games before this sim."""
    v = lambda l, k: l.get(k, 0) or 0
    pra = lambda l: v(l, "pts") + v(l, "reb") + v(l, "ast")
    seasoned = len([h for h in history if on_floor(h)]) >= MIN_HISTORY
    usual = {k: average(history, k) for k in ("reb", "ast")}
    usual_pra = sum(average(history, k) for k in ("pts", "reb", "ast"))
    games_before = career.get("games", 0) - len(played)
    out = []
    add = lambda mid, line: out.append((mid, line)) if line else None
    if games_before <= 0 and played:
        add("debut", played[0])
    old = flags.get("career_high")
    if old is not None:
        add("career_high", _best(played, lambda l: v(l, "pts") > old and v(l, "pts") >= 6, lambda l: v(l, "pts")))
    started = [l for l in played if l.get("gs")]
    if started and season_starts.get("career", 0) == 0:
        add("first_start", started[0])
    elif started and not season_starts.get("regular"):
        add("spot_start", started[0])
    doubles = lambda l: sum(1 for k in ("pts", "reb", "ast", "stl", "blk") if v(l, k) >= 10)
    add("double_double", _best(played, lambda l: doubles(l) >= 2, pra))
    add("player_of_game", _best(played, lambda l: l.get("pog"), pra))
    if seasoned:
        add("big_game", _best(played, lambda l: v(l, "min") >= 8 and pra(l) >= 8 and pra(l) >= 1.6 * usual_pra, pra))
        add("boards", _best(played, lambda l: v(l, "reb") >= 6 and v(l, "reb") >= 1.5 * usual["reb"], lambda l: v(l, "reb")))
        add("dimes", _best(played, lambda l: v(l, "ast") >= 4 and v(l, "ast") >= 1.5 * usual["ast"], lambda l: v(l, "ast")))
    add("rough_game", _best(played, lambda l: v(l, "min") >= 6 and l.get("grade") == "F", lambda l: -pra(l)))
    add("scoreless", _best(played, lambda l: v(l, "min") >= 6 and v(l, "pts") == 0, lambda l: v(l, "min")))
    add("hot_hand", _best(played, lambda l: v(l, "fga") >= 5 and v(l, "fgm") >= 0.6 * v(l, "fga"), lambda l: v(l, "fgm")))
    add("cold_hand", _best(played, lambda l: v(l, "fga") >= 5 and v(l, "fgm") <= 0.25 * v(l, "fga"), lambda l: v(l, "fga")))
    add("from_deep", _best(played, lambda l: v(l, "tpm") >= 2, lambda l: v(l, "tpm")))
    add("bricks", _best(played, lambda l: v(l, "tpa") >= 3 and v(l, "tpm") == 0, lambda l: v(l, "tpa")))
    add("free_throw_woes", _best(played, lambda l: v(l, "fta") >= 4 and v(l, "ftm") <= 0.5 * v(l, "fta"), lambda l: v(l, "fta")))
    add("turnovers", _best(played, lambda l: v(l, "tov") >= 3, lambda l: v(l, "tov")))
    add("foul_trouble", _best(played, lambda l: v(l, "pf") >= 4, lambda l: v(l, "pf")))
    add("stocks", _best(played, lambda l: v(l, "stl") + v(l, "blk") >= 3, lambda l: v(l, "stl") + v(l, "blk")))
    return out


def minutes_moments(lines, played, history):
    games = count(len(lines), "game")
    if lines and not played:
        return [("dnp", {"games": games})]
    if not played:
        return []
    mine = sum(l.get("min", 0) for l in played) / len(lines)
    facts = {"sim_minutes": count(round(mine), "minute"), "games": games}
    if max(l.get("min", 0) for l in played) <= 4:
        return [] if any(l.get("gs") for l in played) else [("mop_up", facts)]
    before = [h for h in history if "min" in h]
    if len(before) < MIN_HISTORY:
        return []
    usual = sum(h.get("min", 0) for h in before) / len(before)
    facts["usual_minutes"] = count(round(usual), "minute")
    if mine >= usual + MINUTES_SWING:
        return [("minutes_up", facts)]
    return [("minutes_down", facts)] if mine <= usual - MINUTES_SWING else []


def state_moments(player, sim, extra):
    out = []
    week = player.get("week", {})
    result = extra.get("challenge")
    if result:
        out.append(("quest_hit", {"quest": result["text"], "quest_points": count(result["points"], "point")}) if result["passed"]
                   else ("quest_miss", {"quest": result["text"]}))
    elif not week.get("focus") and extra.get("had_offers"):
        out.append(("no_show", {}))
    gains = {k: n for k, n in (extra.get("gains") or {}).items() if n > 0}
    if gains:
        skill = max(sorted(gains), key=lambda k: gains[k])
        out.append(("rating_up", {"skill": SKILLS.get(skill, skill), "gain": count(gains[skill], "point")}))
    if extra.get("nodes"):
        out.append(("new_move", {"node": extra["nodes"][0]}))
    if extra.get("brand"):
        out.append(("brand_deal", {"brand": extra["brand"]}))
    if extra.get("injury"):
        out.append(("injured", {"injury": extra["injury"]}))
    fans = int(player.get("fans", 0))
    mark = crossed(player.get("fans_seen", fans), fans, FAN_MARKS)
    if mark:
        out.append(("fans_milestone", {"fans": f"{mark:,} fans"}))
    mood = player.get("morale", 50)
    if mood >= MOOD_HIGH or mood <= MOOD_LOW:
        out.append(("mood_high" if mood >= MOOD_HIGH else "mood_low", {}))
    if player.get("points", 0) >= BANK_MIN:
        out.append(("points_banked", {"bank": count(int(player["points"]), "point")}))
    out += [(c, {}) for c in sim.get("contexts", ()) if c in PHASES]
    depth = player.get("depth") or {}
    if depth.get("gp"):
        tier = depth.get("tier") or tier_of(depth.get("role", "bench"), depth.get("mpg", 0))
        facts = {"mpg": f"{depth.get('mpg', 0):g} minutes a game"}
        if depth.get("minutes_rank"):
            facts["rank"] = ordinal(depth["minutes_rank"])
        if tier in TIERS and "rank" in facts:
            out.append((tier, facts))
    return out


def detect(player, lines, flags, sim, teams, extra=None):
    """Moments for one friend, strongest first. `lines` are his team's games this sim, DNPs included."""
    extra = extra or {}
    played = [l for l in lines if l.get("min", 0) > 0 or l.get("played")]
    history = list(player.get("game_log", []))
    career = player.get("career", {})
    depth = player.get("depth") or {}
    regular = bool(depth.get("gp")) and depth.get("role") == "starter"
    starts = sum(w.get("gs", 0) for w in player.get("workload", {}).values())
    found = [(mid, game_facts(line, teams)) for mid, line in
             game_moments(played, history, flags, career, {"career": starts, "regular": regular})]
    by_id = dict(found)
    if "career_high" in by_id:
        by_id["career_high"]["old_high"] = count(flags["career_high"], "point")
    winner = next((h for h in sim.get("highlights", []) if h.get("kind") == "clutch" and h.get("player_id") == player["id"]), None)
    if winner and played:
        line = next((l for l in played if l.get("day") == winner.get("day")), played[-1])
        found.append(("game_winner", dict(game_facts(line, teams), play=winner.get("play") or "the game-winning shot")))
    if flags.get("player_of_week"):
        found.append(("player_of_week", {}))
    points = career.get("pts", 0)
    mark = crossed(points - sum(l.get("pts", 0) for l in played), points, POINT_MARKS)
    game_mark = crossed(career.get("games", 0) - len(played), career.get("games", 0), GAME_MARKS)
    if mark or game_mark:
        found.append(("milestone", {"milestone": f"{mark:,} career points" if mark else f"{game_mark} career games"}))
    if not extra.get("hurt"):
        found += minutes_moments(lines, played, history)
    found += state_moments(player, sim, extra)
    if played:
        found.append(("after_win" if played[-1].get("win") else "after_loss", game_facts(played[-1], teams)))
    player["fans_seen"] = max(player.get("fans_seen", 0), int(player.get("fans", 0)))
    order = {mid: n for n, mid in enumerate(CATALOG)}
    moments = [{"id": mid, "weight": CATALOG[mid][0], "facts": facts} for mid, facts in found]
    moments.sort(key=lambda m: (-m["weight"], order[m["id"]]))
    return moments
