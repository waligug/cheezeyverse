"""Coach's trust: how much the coach believes in a friend, earned from his real box scores. It scales his playing
time in the sim (ZenGM's ptModifier) and his place in the starting order. Every change is logged with its reason.

trust_last is the one list the page shows: opened when a sim is judged, it takes every real change after that (cards,
a new coach, summer) until the next sim is judged, so each change shows once, as it really landed."""
from .challenges import on_floor
from .util import clamp, rng_for

START = 50
PT_SWING = 0.06
LOG_KEEP = 12
ASK_HIT, ASK_MISS, ASK_POINTS = 5, -3, 3
PRACTICE_HIT, PRACTICE_MISS, PRACTICE_POINTS, PRACTICE_CAP = 2, -2, 1, 62
NO_SHOW = -1
FORM_CAP = (-5, 6)
FORM_SCALE = 3.0
FORM_FULL_MIN = 24
PEER_SPREAD, PEER_KEEP = 5, 101
PULL = 0.08
NEW_TEAM_KEEP = 0.4
NEW_TEAM_TEXT = "New coach. Some of your standing came with you, the rest you earn again."
ASK_ODDS = (0.45, 0.6, 0.78)
PRACTICE_SHARE = 0.3
PRACTICE_MPG = 6.0
MIN_GAMES = 4
LABELS = ((85, "Coach's favorite"), (68, "Trusted"), (45, "Proving it"), (28, "On thin ice"), (0, "Doghouse"))
LEVEL_NAMES = {"prep": "Prep", "college": "College", "pro": "Pro"}

ASKS = (
    {"id": "tov", "stat": "tov", "op": "<=", "text": "Keep it to {n} turnover{s} or fewer"},
    {"id": "pf", "stat": "pf", "op": "<=", "text": "Keep it to {n} foul{s} or fewer"},
    {"id": "reb", "stat": "reb", "op": ">=", "text": "Grab at least {n} rebound{s}"},
    {"id": "ast", "stat": "ast", "op": ">=", "text": "Hand out at least {n} assist{s}"},
    {"id": "stl", "stat": "stl", "op": ">=", "text": "Come up with at least {n} steal{s}"},
    {"id": "blk", "stat": "blk", "op": ">=", "text": "Block at least {n} shot{s}", "positions": ("PF", "C")},
    {"id": "fgm", "stat": "fgm", "op": ">=", "text": "Make at least {n} shot{s}"},
    {"id": "miss", "stat": "miss", "op": "<=", "text": "Miss no more than {n} shot{s}"},
)
PRACTICE = {"PG": ("handles", "passing", "perimeter_d"), "SG": ("shooting", "perimeter_d", "handles"),
            "SF": ("shooting", "finishing", "perimeter_d"), "PF": ("finishing", "rebounding", "post_d"),
            "C": ("finishing", "rebounding", "post_d")}


COACHES = ("Duffy", "Marsh", "Okoye", "Reyes", "Lindqvist", "Hale", "Brandt", "Castillo", "Novak", "Pruitt", "Adeyemi",
           "Sorensen", "Vance", "Delgado", "Whitlock", "Tanaka")


def coach_name(seed, team):
    """One coach per team, the same every sim, so a card and the trust panel name the same man."""
    return "Coach " + rng_for(seed, "coach", team or "").choice(COACHES)


def game_score(line):
    g = lambda k: line.get(k, 0) or 0
    return (g("pts") + 0.4 * g("fgm") - 0.7 * g("fga") - 0.4 * (g("fta") - g("ftm")) + 0.7 * g("oreb")
            + 0.3 * (g("reb") - g("oreb")) + g("stl") + 0.7 * g("ast") + 0.7 * g("blk") - 0.4 * g("pf") - g("tov"))


def value(player):
    return int(clamp(player.get("trust", START), 0, 100))


def label(trust):
    return next(name for floor, name in LABELS if trust >= floor)


def pt_factor(player):
    """1.0 at neutral trust, 0.94 at none, 1.06 at full. CPU players are always 1.0. Measured 2026-12-15 on the live
    prep rosters in the real runner: rosters are packed so tightly that 0.06 already moves a friend one to three
    roster spots each way (a 10 minute bench player to about 17 and a fringe start at full trust, to under 1 at none).
    At 0.25 every friend started at trust 75 and vanished at trust 25, which made ratings beside the point."""
    if not player.get("friend") or "trust" not in player:
        return 1.0
    return round(1.0 + (value_now(player) - START) / START * PT_SWING, 3)


def team_changed(player):
    return bool(player.get("team") and player.get("trust_team") and player["team"] != player["trust_team"])


def value_now(player):
    """His trust with the coach he plays for now. A new coach keeps only part of the old standing."""
    if not team_changed(player):
        return value(player)
    return int(round(START + (value(player) - START) * NEW_TEAM_KEEP))


def sync_team(player):
    """Settle a team change the moment it is seen: the real change is logged and the old coach's ask is dropped.
    Free agency (no team) changes nothing, and a first team is free."""
    if not player.get("friend") or not player.get("team"):
        return 0
    moved = 0
    if team_changed(player) and "trust" in player:
        moved = bump(player, value_now(player) - value(player), "new_team", NEW_TEAM_TEXT)
    ask = player.get("ask")
    if ask and (ask.get("team") or player.get("trust_team") or player["team"]) != player["team"]:
        player["ask"] = None
    player["trust_team"] = player["team"]
    return moved


def show(player, row):
    """Add a row to the open list the page shows."""
    last = player.get("trust_last")
    if isinstance(last, dict):
        last["rows"] = (last["rows"] if isinstance(last.get("rows"), list) else []) + [row]
        last["trust"] = value(player)


def bump(player, amount, reason, text="", row=None):
    before = value(player)
    player["trust"] = int(clamp(before + amount, 0, 100))
    moved = player["trust"] - before
    if moved or text:
        log = player.setdefault("trust_log", [])
        log.append({"reason": reason, "amount": moved, "text": text})
        del log[:-LOG_KEEP]
        show(player, dict({"reason": reason, "amount": moved, "text": text}, **(row or {})))
    return moved


def stat(line, key):
    if key == "miss":
        return (line.get("fga", 0) or 0) - (line.get("fgm", 0) or 0)
    return line.get(key, 0) or 0


def played(lines):
    return [l for l in lines if on_floor(l)]


def total_odds(history, key, games):
    """Chance of each total over `games` team games, from his own recent games (a DNP is a game of zeros)."""
    per = {}
    for line in history:
        n = int(stat(line, key)) if on_floor(line) else 0
        per[n] = per.get(n, 0) + 1 / len(history)
    acc = {0: 1.0}
    for _ in range(games):
        nxt = {}
        for a, pa in acc.items():
            for v, pv in per.items():
                nxt[a + v] = nxt.get(a + v, 0) + pa * pv
        acc = nxt
    return acc


def hit_odds(odds, op, n):
    return sum(p for total, p in odds.items() if (total >= n if op == ">=" else total <= n))


def practice_ask(player, focuses):
    wanted = [f for f in PRACTICE.get(player.get("pos"), PRACTICE["SF"]) if f in focuses] or sorted(focuses)
    if not wanted:
        return None
    ratings = player.get("ratings", {})
    low = lambda f: sum(ratings.get(r, 50) for r in focuses[f]["ratings"]) / max(1, len(focuses[f]["ratings"]))
    focus = min(wanted, key=lambda f: (low(f), wanted.index(f)))
    name = focuses[focus].get("name") or focus.replace("_", " ")
    return {"kind": "practice", "focus": focus, "text": f"Put your training focus on {name} this sim"}


def game_ask(player, history, games, rng):
    low, want, high = ASK_ODDS
    options = []
    for tpl in ASKS:
        if tpl.get("positions") and player.get("pos") not in tpl["positions"]:
            continue
        odds = total_odds(history, tpl["stat"], games)
        for n in range(0, max(odds) + 2):
            if tpl["op"] == ">=" and n == 0:
                continue
            p = hit_odds(odds, tpl["op"], n)
            if low <= p <= high:
                options.append((abs(p - want), tpl["id"], n, p))
    if not options:
        return None
    by_id = {}
    for gap, tid, n, p in sorted(options):
        by_id.setdefault(tid, (n, p))
    last = (player.get("ask") or {}).get("id")
    ids = sorted(t for t in by_id if t != last) or sorted(by_id)
    tid = rng.choice(ids)
    tpl = next(t for t in ASKS if t["id"] == tid)
    n, p = by_id[tid]
    span = "in your next game" if games == 1 else f"across your next {games} games"
    text = tpl["text"].replace("{n}", str(n)).replace("{s}", "" if n == 1 else "s") + f" {span}"
    return {"kind": "game", "id": tid, "stat": tpl["stat"], "op": tpl["op"], "value": n, "games": games,
            "odds": round(p, 2), "text": text}


def deal_ask(player, sim_id, focuses, games, seed="cv"):
    """The coach's one ask for the next sim. A man who barely plays is asked to work on something instead."""
    sync_team(player)
    rng = rng_for(seed, "ask", sim_id, player["id"])
    history = [l for l in player.get("game_log", [])]
    mins = [l.get("min", 0) for l in history]
    thin = len(played(history)) < MIN_GAMES or sum(mins) / max(1, len(mins)) < PRACTICE_MPG
    ask = None
    if not thin and games and (rng.random() >= PRACTICE_SHARE or value_now(player) >= PRACTICE_CAP):
        ask = game_ask(player, history, games, rng)
    ask = ask or practice_ask(player, focuses)
    if ask:
        ask.update(sim_id=sim_id, team=player.get("team"))
    player["ask"] = ask
    return ask


def ask_games(ask, lines, days=None):
    """His lines from exactly the team games the ask promised, or None when his team played fewer than that.
    Without a schedule his own first games stand in. A game he sat or was not dressed for counts as zeros."""
    n = ask.get("games") or len(lines)
    by_day = sorted(lines, key=lambda l: l.get("day", 0))
    if days is None:
        return by_day[:n]
    if len(days) < n:
        return None
    keep = set(sorted(days)[:n])
    return [l for l in by_day if l.get("day") in keep]


def judge_ask(ask, lines, week, days=None):
    """(passed or None when there was nothing to judge, what really happened)."""
    if ask["kind"] == "practice":
        chosen = (week or {}).get("focus")
        return chosen == ask["focus"], "You did." if chosen == ask["focus"] else "You did not."
    judged = ask_games(ask, lines, days)
    if judged is None:
        return None, f"Your team played {len(days)} of those games, so the ask is called off."
    if not played(judged):
        return None, "You did not play in those games, so there was nothing to judge."
    total = sum(stat(l, ask["stat"]) for l in played(judged))
    games = ask.get("games") if days is not None and ask.get("games") else len(judged)
    passed = total >= ask["value"] if ask["op"] == ">=" else total <= ask["value"]
    return passed, f"You had {total} in {games} game{'' if games == 1 else 's'}."


def peer_sample(box, lines, fid=None, team=None, spread=PEER_SPREAD):
    """Game scores of everyone else who got about his minutes this sim, plus his team's game days. When there are too
    many, evenly spaced quantiles are kept, so the middle and the spread stay true."""
    own = {id(l) for l in lines}
    mins = [l.get("min", 0) for l in played(lines)]
    mine = sum(mins) / len(mins) if mins else 2
    fid = str(fid) if fid not in (None, "") else None
    scores = sorted(round(game_score(l), 1) for ls in box.values() for l in ls
                    if id(l) not in own and not (fid and str(l.get("fid") or "") == fid)
                    and on_floor(l) and abs(l.get("min", 0) - mine) <= spread)
    if len(scores) > PEER_KEEP:
        step = (len(scores) - 1) / (PEER_KEEP - 1)
        scores = [scores[round(i * step)] for i in range(PEER_KEEP)]
    days = sorted({l["day"] for ls in box.values() for l in ls if team and l.get("team") == team and "day" in l})
    return {"scores": scores, "days": days}


def peer_scores(peers):
    if isinstance(peers, dict):
        return sorted(peers.get("scores") or [])
    return sorted(game_score(l) for l in peers or [] if on_floor(l))


def form_delta(lines, peers):
    """How he played next to other players who got about his minutes, worth its full size only once he has had
    FORM_FULL_MIN real minutes. Zero when there is nobody to compare with."""
    mine = [game_score(l) for l in played(lines)]
    theirs = peer_scores(peers)
    if not mine or len(theirs) < 8:
        return 0, None
    median = theirs[len(theirs) // 2]
    spread = max(1.5, (theirs[(3 * len(theirs)) // 4] - theirs[len(theirs) // 4]) / 1.35)
    z = (sum(mine) / len(mine) - median) / spread
    weight = min(1.0, sum(l.get("min", 0) for l in played(lines)) / FORM_FULL_MIN)
    delta = int(round(clamp(round(FORM_SCALE * z), *FORM_CAP) * weight))
    return delta, {"mine": round(sum(mine) / len(mine), 1), "peers": round(median, 1)}


def ask_stakes(ask):
    if ask["kind"] == "practice":
        return PRACTICE_HIT, PRACTICE_MISS, PRACTICE_POINTS
    return ASK_HIT, ASK_MISS, ASK_POINTS


def settle_ask(player, ask, lines, week, days):
    """(row, points). Practice can lift him only up to PRACTICE_CAP. Minutes and real games do the rest."""
    passed, what = judge_ask(ask, lines, week, days)
    text = f"{ask['text']}. {what}"
    if passed is None:
        row = {"reason": "ask", "amount": 0, "passed": None, "text": text}
        show(player, row)
        return row, 0
    hit, miss, pay = ask_stakes(ask)
    amount = hit if passed else miss
    if passed and ask["kind"] == "practice":
        amount = min(hit, max(0, PRACTICE_CAP - value(player)))
        if amount < hit:
            text += f" Practice alone gets you to {PRACTICE_CAP}. Real minutes do the rest."
    moved = bump(player, amount, "ask", f"Coach asked: {text}", {"passed": passed, "text": text})
    return {"reason": "ask", "amount": moved, "passed": passed, "text": text}, pay if passed else 0


def settle_sim(player, lines, peers, week, sim_id):
    """Everything that moved his trust this sim, from his own games and choices. Returns the rows for the page.
    `peers` is peer_sample() (an old list of peer lines still works)."""
    if "trust" not in player:
        player["trust"] = START
    sync_team(player)  # a team change seen now belongs to the list still open, the one the page showed
    pending = [r for r in player.pop("trust_pending", None) or [] if isinstance(r, dict)]  # saves from before the list
    start = value(player) - sum(int(r.get("amount") or 0) for r in pending)
    player["trust_last"] = {"sim_id": sim_id, "from": start, "rows": pending, "trust": value(player)}
    points = 0
    ask = player.get("ask")
    practiced = False
    if ask and ask.get("sim_id") == sim_id:
        _, points = settle_ask(player, ask, lines, week, peers.get("days") if isinstance(peers, dict) else None)
        practiced = ask["kind"] == "practice"
    delta, detail = form_delta(lines, peers)
    if detail:
        n_games = len(played(lines))
        level = LEVEL_NAMES.get(player.get("level"))
        group = f"other {level} games" if level else "other league games"
        mine_text = (f"Last sim your game score was {detail['mine']}" if n_games == 1
                     else f"Last sim your game score averaged {detail['mine']} over {n_games} games")
        bump(player, delta, "form",
             f"{mine_text}. The middle score was {detail['peers']} for {group} within {PEER_SPREAD} minutes of your average.")
    if (lines or week) and not practiced and not (week or {}).get("focus"):
        bump(player, NO_SHOW, "practice", "You did not set a training focus.")
    pull = -int(round((value(player) - START) * PULL))
    if pull:
        bump(player, pull, "drift", "Trust fades toward the middle unless you keep earning it.")
    return list(player["trust_last"]["rows"]), points


def public(player):
    """What the player page shows. A team change not yet settled is shown as it will land, without touching the save."""
    last = player.get("trust_last") if isinstance(player.get("trust_last"), dict) else None
    p = dict(player, trust_log=list(player.get("trust_log") or []),
             trust_last=dict(last, rows=list(last.get("rows") or [])) if last else None)
    sync_team(p)
    trust = value(p)
    last = p.get("trust_last")
    ask = p.get("ask")
    if ask:
        hit, miss, pay = ask_stakes(ask)
        ask = dict({k: v for k, v in ask.items() if k in ("kind", "text", "focus", "sim_id")}, hit=hit, miss=miss, points=pay)
        if ask["kind"] == "practice":
            ask["cap"] = PRACTICE_CAP
    out = {"trust": trust, "label": label(trust), "lean": (trust > START + 5) - (trust < START - 5), "ask": ask, "last": last}
    if isinstance(player.get("card_room"), dict):  # rides with the coach block so the card page can warn before a pick
        out["card_room"] = player["card_room"]
    return out
