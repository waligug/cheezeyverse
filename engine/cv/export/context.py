from dataclasses import dataclass, field

from .notable import notable_players
from .teamdir import TeamDirectory

LEAGUE_NAMES = {"prep": "Prep League", "college": "College League", "pro": "Pro League"}


@dataclass
class LeagueContext:
    source: object
    idmap: object
    teams: TeamDirectory
    friends: dict = field(default_factory=dict)
    codec_players: dict = field(default_factory=dict)
    notable: dict = field(default_factory=dict)
    players: dict = field(default_factory=dict)

    @property
    def key(self):
        return self.source.key

    @property
    def season(self):
        return self.source.season

    @property
    def name(self):
        return LEAGUE_NAMES.get(self.key, self.source.title or self.key)

    def team(self, name, ref=""):
        return self.teams.resolve(name, ref)

    def team_id(self, name, ref=""):
        return self.team(name, ref)["id"]

    def friend_info(self, fbpb_id):
        return self.friends.get(f"{self.key}:{fbpb_id}")

    def player_id(self, fbpb_id, name):
        if not fbpb_id or fbpb_id not in self.notable or fbpb_id not in self.players:
            return None
        return self.idmap.get(self.key, fbpb_id, name)

    def is_friend(self, fbpb_id):
        return self.friend_info(fbpb_id) is not None


def build_context(source, idmap, team_list=None, friends=None, codec_players=None):
    teams = TeamDirectory(team_list)
    for row in source.standings + source.playoff_standings:
        teams.learn_ref(row["team_ref"], row["team_name"])
    for ref, roster in source.rosters.items():
        teams.learn_ref(ref, roster["team_name"])
    ctx = LeagueContext(source=source, idmap=idmap, teams=teams, friends=friends or {},
                        codec_players={p["codec_id"]: p for p in (codec_players or {}).get("players", [])})
    friend_ids = {k.split(":", 1)[1] for k in ctx.friends if k.startswith(f"{source.key}:")}
    ctx.notable = notable_players(source, friend_ids)
    for ref, roster in source.rosters.items():
        for player in roster["players"]:
            ctx.players[player["fbpb_id"]] = (player, roster, teams.resolve(roster["team_name"], ref))
    return ctx
