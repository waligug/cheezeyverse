LEVELS = ("prep", "college", "pro")
NEXT_LEVEL = {"prep": "college", "college": "pro"}
POSITIONS = ("PG", "SG", "SF", "PF", "C")
RATINGS = (
    "InsideScoring", "JumpShot", "FtShot", "3pShot", "Handling", "Passing", "Quickness",
    "PostDefense", "PerimeterDefense", "Stealing", "Blocking", "OReb", "DReb", "Jumping",
    "Strength", "Stamina",
)
TENDENCIES = ("3pUsage", "Fouling")
POTENTIAL_OF = {
    "InsideScoring": "PotInside", "JumpShot": "PotJumpShot", "FtShot": "PotFtShot",
    "3pShot": "Pot3pShot", "Handling": "PotHandling", "Passing": "PotPassing",
    "OReb": "PotOReb", "DReb": "PotDReb", "PostDefense": "PotPostDefense",
    "PerimeterDefense": "PotPerimeterDefense", "Stealing": "PotStealing",
    "Blocking": "PotBlocking",
}
RATING_MIN = 1
RATING_MAX = 125
LEAGUE_YEARS = {"prep": 4, "college": 4, "pro": 99}
