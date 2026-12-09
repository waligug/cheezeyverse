RATINGS = ["InsideScoring", "JumpShot", "FtShot", "3pUsage", "3pShot", "Handling", "Passing", "Quickness",
           "PostDefense", "PerimeterDefense", "Stealing", "Blocking", "OReb", "DReb", "Jumping", "Strength",
           "Stamina", "Fouling"]
POTENTIALS = ["PotInside", "PotJumpShot", "PotFtShot", "Pot3pShot", "PotHandling", "PotPassing", "PotOReb",
              "PotDReb", "PotPostDefense", "PotPerimeterDefense", "PotStealing", "PotBlocking"]
POT_OFFSET = 168
RATING_MAX = 150  # the game stores ratings above 100; a real file reaches 139

BIO_INTS = ["Height", "Weight", "_zero", "BirthMonth", "BirthDay", "BirthYear"]
E_FIELDS = {"Position": 18, "Team": 40, "Inactive": 46, "Exp": 82}  # Inactive: 0 dressed, -1 benched
TEAM2_FROM_T1 = 166
POSITIONS = {1: "C", 2: "PF", 3: "SF", 4: "SG", 5: "PG"}
FREE_AGENT_TEAM = -1
DRAFT_POOL_TEAM = -2

LINEUP_GAP = 20
LINEUP_SLOTS = 14
NATIVE_LINEUP_FROM_ARRAY = 72  # offseason saves keep a 20-slot camp area before the lineup
DEPTH_BLOCK = 162
DEPTH_PER_TEAM = 5
DEPTH_SLOTS = 80
DEPTH_READ_SCORE = 0.95
DEPTH_SEARCH_WINDOW = 262144
LARGE_LEAGUE_TEAMS = 20

ARCHIVE_ROW_BYTES = 42
FRESH_PRECEDER = b"\x01\x00\x01\x00" + bytes(48)
