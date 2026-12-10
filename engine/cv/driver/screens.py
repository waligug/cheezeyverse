"""Every coordinate the driver clicks or reads, measured on the 1019x762 FBPB3 window."""
from __future__ import annotations

from typing import NamedTuple


class Point(NamedTuple):
    x: int
    y: int


class Box(NamedTuple):
    left: int
    top: int
    right: int
    bottom: int


CLICK_EXTENT = (960, 670)
WINDOW_SIZE = (1019, 762)

TOP_TOOLS = Point(281, 25)
TOP_LOAD = Point(132, 25)
TOP_SAVE = Point(207, 25)
TOP_EXIT = Point(955, 25)
NAV_HOT_SEAT = Point(55, 95)

LOAD_FIRST_ROW = Point(300, 170)
LOAD_ROW_HEIGHT = 18
LOAD_ROWS_VISIBLE = 12
LOAD_BUTTON = Point(804, 662)
LOAD_BUTTON_RECT = (748, 650, 113, 25)
SAVE_NAME_OK = Point(622, 495)

TOOLS_HTML_OUTPUT = Point(264, 174)

HOTSEAT_SIM_DAY = Point(794, 585)
HOTSEAT_SIM_PRESEASON = Point(910, 585)
# SIM TO PLAYOFFS was seen to stop on the first playoff day without simming a playoff game, but no real
# "finished" signal for a multi-day button is confirmed yet (to be confirmed on SERVERPC). Until it is, the
# runner waits on no multi-day completion: every regular-season day is a SIM DAY click, the last regular sim
# of each league is clipped to its remaining days, and SIM MONTH is never used (it crosses the season end).
HOTSEAT_SIM_TO_GAME = Point(794, 651)
HOTSEAT_SIM_TO_PLAYOFFS = Point(910, 651)
# The offseason panel replaces the sim buttons once the season is over, one row higher.
HOTSEAT_END_SEASON = Point(794, 552)
HOTSEAT_OFFSEASON = Point(910, 552)
HOTSEAT_HIRE_STAFF = Point(910, 585)
HOTSEAT_TRAINING_CAMPS = Point(910, 651)
PHASE_PROCESS_ALL = Point(805, 662)

HTML_PLAYER_PAGES = Point(372, 140)
HTML_COACH_PAGES = Point(372, 188)
HTML_OLD_BOXES = Point(372, 236)
HTML_BOX_LINKS = Point(372, 284)
HTML_OUTPUT_BTN = Point(691, 662)
HTML_EXIT = Point(917, 662)
HTML_STYLE_BOXES = {
    "menu_bg_image": Point(760, 138), "bg_image": Point(760, 162),
    "menu_text": Point(760, 186), "menu_bg": Point(760, 210), "background": Point(760, 234),
    "header_text": Point(760, 258), "text": Point(760, 282), "link": Point(760, 306),
    "human_link": Point(760, 330), "table_header_bg": Point(760, 354),
    "table_header_font": Point(760, 378), "row": Point(760, 402), "row_alt": Point(760, 426),
}

HOTSEAT_DATE_BOX = Box(775, 247, 935, 268)
STAGE_BOX = Box(20, 712, 175, 728)
BUTTON_HALF_WIDTH, BUTTON_HALF_HEIGHT = 57, 12

# The offseason panel and the sim buttons share pixels: the same point means a different button
# depending on the stage, which is why every click is preceded by reading the label.
SHARED_POINTS = (
    {"HOTSEAT_SIM_PRESEASON", "HOTSEAT_HIRE_STAFF"},
    {"HOTSEAT_SIM_TO_PLAYOFFS", "HOTSEAT_TRAINING_CAMPS"},
)

CLICKABLE = {
    name: value for name, value in globals().items()
    if isinstance(value, Point) and name.isupper()
} | {f"HTML_STYLE.{k}": v for k, v in HTML_STYLE_BOXES.items()}

# What each button must read (letters only, as OCR normalises) before it is clicked.
LABELS = {
    "HOTSEAT_SIM_DAY": "SIMDAY",
    "HOTSEAT_SIM_PRESEASON": "SIMPRESEASON",
    "HOTSEAT_SIM_TO_GAME": "SIMTOGAME",
    "HOTSEAT_SIM_TO_PLAYOFFS": "SIMTOPLAYOFFS",
    "HOTSEAT_END_SEASON": "ENDSEASON",
    "HOTSEAT_OFFSEASON": "OFFSEASON",
    "HOTSEAT_HIRE_STAFF": "HIRESTAFF",
    "HOTSEAT_TRAINING_CAMPS": "TRAININGCAMPS",
}
ACTION_WORDS = ("PROCESSALL", "RUNALLDAYS")
SIM_BUTTON_WORDS = ("SIMTOPLAYOFFS", "SIMDAY", "SIMPRESEASON", "SIMTOGAME")

CHEEZEY_STYLE = {
    "menu_bg_image": "", "bg_image": "",
    "menu_text": "#2E2100", "menu_bg": "#F2B705", "background": "#FFF8E6",
    "header_text": "#2E2100", "text": "#2E2100", "link": "#7A4B00",
    "human_link": "#1D5C8A", "table_header_bg": "#D9901A", "table_header_font": "#2E2100",
    "row": "#FFF8E6", "row_alt": "#F3E4BE",
}
