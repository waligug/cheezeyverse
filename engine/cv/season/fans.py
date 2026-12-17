"""Fans: who follows a friend and why. Every sim turns what happened in his games into new fans, split three ways:
hometown (where he grew up, sticky), local (his current team's town) and national (everyone else, fickle).

Values below are in prep units and get multiplied by SCALE for the level. A ZenGM prep game is 32 minutes and a season
is about 30 games; college is 40 minutes and about 30 games; pro is 48 minutes and about 57 games (zengm/world.RULES).
Checked against one real ZenGM season per league (tests/fans_calibration.json: prep starters score 8-11, the top scorer
~26; college tops out near 19; pro near 23). Games, wins and a Player of the Week alone give a season of:
  prep bench ~320, prep starter ~420, prep star ~1,200
  college role player ~950, college starter ~1,650, college star ~3,300
  pro bench ~8,000, pro starter ~21,000, pro star ~32,000
Cards (-45..+180, unscaled, about one every three sims) add roughly 100 a season, which is a lot in prep and nothing
for a pro star. Awards, playoff runs, highlights and brand deals add the rest. SOFT_CAP slows growth for a player who
is already big for his level, so a four-year prep legend lands at a few thousand, never 50,000."""
from __future__ import annotations

from .cards import options_of
from .traits import played
from .util import identity

LEVELS = ("prep", "college", "pro")
SCALE = {"prep": 1.0, "college": 4.0, "pro": 18.0}
SOFT_CAP = {"prep": 3_000, "college": 30_000, "pro": 300_000}
STARTER_MIN = {"prep": 24, "college": 30, "pro": 34}

PER_GAME = 6
PER_POINT = 0.6
PER_STOCK = 0.25
BIG_NIGHTS = ((40, 60), (30, 30), (20, 12))
DOUBLE_DOUBLE = 10
TRIPLE_DOUBLE = 40
WIN = 3
PLAYOFF_WIN = 8
SERIES_WIN = 25
TITLE = 120
SERIES_NEED = {"prep": 2, "college": 1, "pro": 4}
AWARD = {"major": 150, "all_league": 80, "all_defense": 50, "all_rookie": 40}
AWARD_OTHER = 30
PLAYER_OF_WEEK = 40
HIGHLIGHT = 15

SHARE = {
    "prep": {"base": (0.35, 0.55, 0.10), "spot": (0.20, 0.40, 0.40)},
    "college": {"base": (0.20, 0.50, 0.30), "spot": (0.10, 0.35, 0.55)},
    "pro": {"base": (0.08, 0.42, 0.50), "spot": (0.04, 0.26, 0.70)},
}
DECAY = {"dnp": {"home": 0.0, "local": 0.02, "national": 0.04}, "idle": {"home": 0.0, "local": 0.01, "national": 0.02}}
TEAM_CHANGE_KEEP = 0.25
MILESTONES = (250, 1_000, 2_500, 5_000, 10_000, 25_000, 50_000, 100_000, 250_000, 500_000, 1_000_000)
SOURCES = ("games", "wins", "playoffs", "awards", "highlights", "cards", "deals", "decay")
KINDS = ("home", "local", "national")
MAX_MOMENTS = 3
KEEP_PENDING = 12


def enabled(uni):
    return bool(uni.get("fans_v2"))


def friends(uni):
    return [p for _, p in sorted(uni["players"].items()) if p.get("friend") and p.get("status") == "active"]


def emit(uni, event_id, kind, **payload):
    if all(e["id"] != event_id for e in uni.setdefault("events", [])):
        uni["events"].append({"id": event_id, "type": kind, "payload": payload})


def total(split):
    return sum(int(split.get(k, 0)) for k in KINDS)


def state(player):
    st = player.setdefault("fan_state", {})
    st.setdefault("milestones", [])
    st.setdefault("pending", [])
    st.setdefault("po", {})
    return st


def seed_split(player, cards_delta=0):
    """First look at a player under fans v2: whatever he had before this sim (card fans) gets his level's usual mix,
    and the milestones he already passed are marked so they are not announced late."""
    if isinstance(player.get("fan_split"), dict):
        return player["fan_split"]
    fans = max(0, int(player.get("fans", 0)) - int(cards_delta))
    player["fan_split"] = split_amount(fans, shares(player, "base"))
    state(player)["milestones"] = [m for m in MILESTONES if m <= fans]
    return player["fan_split"]


def shares(player, kind):
    home, local, national = SHARE.get(player.get("level"), SHARE["prep"])[kind]
    if not player.get("hometown"):
        local, home = local + home, 0.0
    return home, local, national


def split_amount(amount, mix):
    home = round(amount * mix[0])
    local = round(amount * mix[1])
    return {"home": home, "local": local, "national": amount - home - local}


def add(split, part):
    for k in KINDS:
        split[k] = int(split.get(k, 0)) + int(part.get(k, 0))


def take(split, amount):
    """Removes fans, the fickle ones first: national, then local, then hometown."""
    left = max(0, int(amount))
    for k in ("national", "local", "home"):
        cut = min(left, int(split.get(k, 0)))
        split[k] = int(split.get(k, 0)) - cut
        left -= cut
    return int(amount) - left


def shift(player, split, amount, kind="base"):
    """Applies a change to the split and returns what actually moved (a split never goes below zero)."""
    if amount < 0:
        return -take(split, -amount)
    add(split, split_amount(amount, shares(player, kind)))
    return amount


def big_night(pts):
    return next((value for floor, value in BIG_NIGHTS if pts >= floor), 0)


def doubles(line):
    return sum(1 for k in ("pts", "reb", "ast", "stl", "blk") if line.get(k, 0) >= 10)


def team_name(uni, tid):
    team = uni.get("teams", {}).get(tid) or {}
    return team.get("name") or tid or "somebody"


def game_moment(text, line, games, level, phase=None):
    """A game moment names its game (the box score id the site uses) and day. Preseason games count for fans, so
    they stay, marked pre so the site can say so."""
    game = games.get((level, line.get("day"), line.get("team"))) or {}
    out = {"text": text, "g": game.get("id"), "day": line.get("day")}
    if (game.get("phase") or phase) == "preseason":
        out["pre"] = True
    return out


def game_gains(player, lines, uni=None, games=None, phase=None):
    """(base, spot, wins, moments) in prep units for the games he played. games maps (league, day, team) to the
    sim's games."""
    level, games = player.get("level", "prep"), games or {}
    base = spot = wins = 0.0
    moments = []
    for line in lines:
        if not played(line):
            continue
        mins = max(0, line.get("min", 0) or 0)
        if line.get("win"):
            wins += WIN if mins > 0 else WIN * 0.3
        share = min(1.0, mins / STARTER_MIN.get(level, 24))
        base += PER_GAME * (0.3 + 0.7 * share) + PER_POINT * line.get("pts", 0)
        base += PER_STOCK * sum(line.get(k, 0) for k in ("reb", "ast", "stl", "blk"))
        pts = line.get("pts", 0)
        spot += big_night(pts)
        dd = doubles(line)
        spot += TRIPLE_DOUBLE if dd >= 3 else DOUBLE_DOUBLE if dd == 2 else 0
        opp = team_name(uni or {}, line.get("opp"))
        if dd >= 3:
            moments.append((pts + 100, game_moment(f"Triple-double against {opp}", line, games, level, phase)))
        elif pts >= 30:
            moments.append((pts, game_moment(f"Dropped {pts} on {opp}", line, games, level, phase)))
    return base, spot, wins, moments


def playoff_gains(player, sim, season):
    """Playoff wins, series won and the title, from the running count of his team's playoff wins."""
    level, team = player.get("level"), player.get("team")
    if sim.get("league_phases", {}).get(level) != "playoffs" or not team:
        return 0.0, []
    st = state(player)
    key = f"{season}:{team}"
    now = int(sim.get("playoff_wins", {}).get(team, 0))
    before = int(st["po"].get(key, 0))
    st["po"] = {key: max(now, before)}
    fresh = max(0, now - before)
    need = SERIES_NEED.get(level, 2)
    series = now // need - before // need
    gain = PLAYOFF_WIN * fresh + SERIES_WIN * max(0, series)
    moments = []
    if series > 0:
        moments.append((150, "Won a playoff series" if series == 1 else f"Won {series} playoff series"))
    if sim.get("champion", {}).get(level) == team and not st.get(f"title:{season}"):
        st[f"title:{season}"] = True
        gain += TITLE
        moments.append((300, f"Won the {level} title"))
    return gain, moments


def award_gains(uni, player, sim, flags):
    gain, moments = 0.0, []
    if flags.get("player_of_week"):
        gain += PLAYER_OF_WEEK
        moments.append((120, "Player of the Week"))
    if sim.get("pays_awards") and identity(player):
        season = str(uni.get("calendar", {}).get("season"))
        for award in uni.get("season_awards", {}).get(season, []):
            if identity(player) == (award.get("league"), str(award.get("fid"))):
                gain += AWARD.get(award.get("group"), AWARD_OTHER)
                moments.append((200, f"Won {award['award']}"))
    return gain, moments


def highlight_gains(player, sim):
    mine = [h for h in sim.get("highlights", []) if h.get("player_id") == player["id"] and h.get("phase") != "preseason"]
    moments = [(90, h["text"]) for h in mine if h.get("kind") == "clutch" and h.get("text")]
    return HIGHLIGHT * len(mine), moments


def card_fans(uni, player, sim, cards):
    """Fan effects of cards that settled in this sim (cards.apply_effects already added them to player['fans'])."""
    out = 0
    for deal in uni.get("deals", {}).values():
        if deal.get("player_id") != player["id"] or deal.get("resolved_sim_no") != sim.get("sim_no_global"):
            continue
        card = (cards or {}).get(deal.get("card_id")) or {}
        option = next((o for o in options_of(deal, card) if o.get("id") == deal.get("answer")), {})
        out += int(option.get("effects", {}).get("fans", 0) or 0)
    return out


def deal_exposure(player, sim_key):
    return sum(int(d.get("exposure", 0)) for d in player.get("brand", {}).get("deals", {}).values()
               if sim_key in d.get("paid_sims", []))


def damp(player, fans_now):
    cap = SOFT_CAP.get(player.get("level"), SOFT_CAP["prep"])
    return 1.0 / (1.0 + max(0, fans_now) / cap)


def quiet_kind(lines):
    if any(played(l) for l in lines):
        return None
    return "dnp" if lines else "idle"


def sim_fans(uni, player, sim, lines, flags, cards=None):
    """Everything this sim did to one player's fans. Updates fan_split and fans and returns the fan log row.
    player['fans'] already holds this sim's card effects (cards_settle runs first) and any fans the site took
    (a transfer ask, a dropped deal); the split catches up to both before the games are counted."""
    level = player.get("level", "prep")
    season = uni.get("calendar", {}).get("season")
    cards_delta = card_fans(uni, player, sim, cards)
    split = seed_split(player, cards_delta)
    pre = total(split)
    other = shift(player, split, int(player.get("fans", 0)) - max(0, pre + cards_delta))
    cards_moved = shift(player, split, cards_delta)
    before = total(split)
    k = damp(player, before) * SCALE.get(level, 1.0)
    games = {(g.get("league"), g.get("day"), team): g for g in sim.get("games") or [] if isinstance(g, dict)
             for team in (g.get("home"), g.get("away"))}
    base, spot, wins, moments = game_gains(player, lines, uni, games, (sim.get("league_phases") or {}).get(level))
    po, po_moments = playoff_gains(player, sim, season)
    aw, aw_moments = award_gains(uni, player, sim, flags or {})
    hl, hl_moments = highlight_gains(player, sim)
    moments += po_moments + aw_moments + hl_moments
    games_base = round(base * k)
    sources = {"games": round((base + spot) * k), "wins": round(wins * k), "playoffs": round(po * k),
               "awards": round(aw * k), "highlights": round(hl * k), "cards": cards_moved,
               "deals": round(deal_exposure(player, sim.get("sim_id")) * damp(player, before)), "decay": 0}
    shift(player, split, games_base + sources["wins"] + sources["playoffs"])
    shift(player, split, sources["games"] - games_base + sources["awards"] + sources["highlights"], "spot")
    add(split, {"national": sources["deals"]})
    quiet = quiet_kind(lines)
    if quiet:
        lost = {kind: int(split[kind] * DECAY[quiet][kind]) for kind in KINDS}
        for kind in KINDS:
            split[kind] -= lost[kind]
        sources["decay"] = -sum(lost.values())
    if other:
        sources["other"] = other
    player["fans"] = total(split)
    picked = [m if isinstance(m, dict) else {"text": m} for _, m in sorted(moments, key=lambda m: -m[0])[:MAX_MOMENTS]]
    return {"sim_id": sim.get("sim_id"), "season": season, "level": level, "team": player.get("team"), "total": player["fans"],
            "split": dict(split), "sources": sources, "moments": picked}


def crossed(before, after, reached):
    return [m for m in MILESTONES if before < m <= after and m not in reached]


def milestone_news(player, value):
    first = player.get("name", "He").split()[0]
    words = {250: f"{first} has 250 fans now. The group chat is officially bigger than his family.",
             1_000: f"{player.get('name')} hits 1,000 fans. Someone made a poster.",
             10_000: f"{player.get('name')} passes 10,000 fans. Strangers know his name now."}
    return words.get(value) or f"{player.get('name')} passes {value:,} fans."


def on_team_change(player, keep=TEAM_CHANGE_KEEP):
    """A move: most local fans stay with the old team, about a quarter follow him and become national followers.
    Anything the site already took off player['fans'] (the transfer ask) comes out of the split first, national first,
    so fans and fan_split always agree afterwards. moves._settle calls this when fans v2 is on."""
    split = seed_split(player)
    other = shift(player, split, int(player.get("fans", 0)) - total(split))
    local = int(split.get("local", 0))
    kept = int(round(local * keep))
    split["local"] = 0
    split["national"] = int(split.get("national", 0)) + kept
    player["fans"] = total(split)
    note(player, {"other": other, "move": kept - local})
    return local - kept


def note(player, parts):
    """Fans that changed after this sim's row was made go onto that row as their own sources, so the row, last_total
    and the split all match player['fans']. Milestones already reached stay reached."""
    st = state(player)
    rows = st["pending"]
    if rows and rows[-1]["sim_id"] == st.get("last_sim"):  # this sim's own row, not pushed yet
        for key, value in parts.items():
            if value:
                rows[-1]["sources"][key] = rows[-1]["sources"].get(key, 0) + value
        rows[-1].update(total=player["fans"], split=dict(seed_split(player)))
    st["last_total"] = player["fans"]


def close_log(uni, cfg=None):
    """Last offseason step: after the summer, trades and transfers each friend's open row ends at his real total."""
    if not enabled(uni):
        return {}
    fixed = []
    for p in friends(uni):
        st = p.get("fan_state")
        if not st or not isinstance(p.get("fan_split"), dict):
            continue
        shift(p, p["fan_split"], int(p.get("fans", 0)) - total(p["fan_split"]))
        p["fans"] = total(p["fan_split"])
        rows = st["pending"]
        logged = rows[-1]["total"] if rows and rows[-1]["sim_id"] == st.get("last_sim") else st.get("last_total")
        if logged != p["fans"] or st.get("last_total") != p["fans"]:
            note(p, {"other": p["fans"] - logged if logged is not None else 0})
            fixed.append(p["id"])
    return {"fixed": fixed}


def summer_fans(uni, player, amount):
    """Fans the summer paid (or cost). The summer runs after this offseason's fan row was made, so the fans go into the
    split as their own source and onto that row: the total always equals home + local + national."""
    if not enabled(uni) or not amount:
        return 0
    split = seed_split(player, amount)
    other = shift(player, split, int(player.get("fans", 0)) - amount - total(split))
    moved = shift(player, split, amount)
    player["fans"] = total(split)
    st = state(player)
    before = st.get("last_total", player["fans"] - moved - other)
    note(player, {"summer": moved, "other": other})
    for value in crossed(before, player["fans"], st["milestones"]):
        st["milestones"].append(value)
        text = milestone_news(player, value)
        emit(uni, f"fans:{player['id']}:{value}", "fan_milestone", player_id=player["id"], name=player["name"], fans=value,
             total=player["fans"], level=player.get("level"), text=text)
        uni.setdefault("news", []).append({"key": f"fans:{player['id']}:{value}", "kind": "fans", "player_id": player["id"],
                                           "headline": text, "values": {"fans": value}})
    return moved


def step_fans(uni, sim, boxes, flags, content):
    if not enabled(uni):
        return {}
    logged = 0
    for p in friends(uni):
        st = state(p)
        if st.get("last_sim") == sim["sim_id"]:
            continue
        row = sim_fans(uni, p, sim, boxes.get(p["id"], []), flags.get(p["id"]), content.get("cards"))
        before = st.get("last_total", row["total"] - sum(v for v in row["sources"].values() if v > 0))
        st.update(last_sim=sim["sim_id"], last_total=row["total"])
        st["pending"] = (st["pending"] + [row])[-KEEP_PENDING:]
        for value in crossed(before, row["total"], st["milestones"]):
            st["milestones"].append(value)
            text = milestone_news(p, value)
            emit(uni, f"fans:{p['id']}:{value}", "fan_milestone", player_id=p["id"], name=p["name"], fans=value,
                 total=row["total"], level=p.get("level"), text=text)
            uni.setdefault("news", []).append({"key": f"fans:{p['id']}:{value}", "kind": "fans", "player_id": p["id"],
                                               "headline": text, "values": {"fans": value}})
        logged += 1
    return {"logged": logged}


CONTRACT_PULL = ((10_000, 0.01), (25_000, 0.02), (50_000, 0.03), (100_000, 0.04), (200_000, 0.05))
COLLEGE_PULL_FANS = 1_200


def contract_boost(uni, player):
    """Fan pull on a pro contract offer: up to +5% salary at 200,000 fans. 1.0 when fans v2 is off."""
    if not enabled(uni) or player.get("level") != "pro":
        return 1.0
    fans_now = int(player.get("fans", 0))
    return 1.0 + max((bump for need, bump in CONTRACT_PULL if fans_now >= need), default=0.0)


def college_extra(uni, player):
    """A prep player with a real following gets one more college offer."""
    return int(enabled(uni) and player.get("level") == "prep" and int(player.get("fans", 0)) >= COLLEGE_PULL_FANS)
