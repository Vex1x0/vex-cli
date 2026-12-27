"""ANSI colors: Vex palette (warm white, lavender accent) for EXPOSURE CODE."""
import os
import re

if os.name == "nt":
    os.system("")  # turns on ANSI colors in the Windows terminal


def _fg(hex_color):
    r = int(hex_color[1:3], 16); g = int(hex_color[3:5], 16); b = int(hex_color[5:7], 16)
    return f"\033[38;2;{r};{g};{b}m"


def _bg(hex_color):
    r = int(hex_color[1:3], 16); g = int(hex_color[3:5], 16); b = int(hex_color[5:7], 16)
    return f"\033[48;2;{r};{g};{b}m"


# Palette (default theme)
ACCENT_HEX = "#B7A6FF"
ACCENT_BRIGHT_HEX = "#C4B5FD"
TEXT_HEX = "#F2F0EB"
SECONDARY_HEX = "#A7A3B3"
DIM_HEX = "#6F6C7D"
ORANGE_HEX = "#E8A33D"
RED_HEX = "#E5534B"
GREEN_HEX = "#57AB5A"
PANEL_HEX = "#15151A"
DIFF_ADDED_HEX = "#17301F"
DIFF_REMOVED_HEX = "#3A1D22"

# Legacy names kept so older code keeps working (YELLOW == accent)
YELLOW = _fg(ACCENT_HEX)          # lavender accent (bright hacker yellow before)
AMBER = _fg(ACCENT_BRIGHT_HEX)    # softer lavender for borders/diff @@
WHITE = _fg(TEXT_HEX)             # warm white main text, not pure #FFFFFF
GREY = _fg(SECONDARY_HEX)         # secondary text
DARK = _fg(DIM_HEX)               # dim labels/footer only
ORANGE = _fg(ORANGE_HEX)          # ASK / permission warning
GREEN = _fg(GREEN_HEX)
RED = _fg(RED_HEX)
BLACK = "\033[30m"
ON_YELLOW = _bg(ACCENT_HEX) + "\033[38;2;17;18;22m"  # #111116 on lavender
BG_DARK = _bg(PANEL_HEX)          # dark panel for code blocks
DIFF_ADDED_BG = _bg(DIFF_ADDED_HEX)
DIFF_REMOVED_BG = _bg(DIFF_REMOVED_HEX)
BOLD = "\033[1m"
RESET = "\033[0m"

# Old names kept so older code keeps working
ACCENT = YELLOW
ACCENT_BOLD = BOLD + YELLOW
TEXT = WHITE
MUTED = GREY
SUBTLE = DARK
BAR = AMBER
GRAY = GREY


def paint(text, color):
    """Return text in a color."""
    return f"{color}{text}{RESET}"


def readline_safe(text):
    """Wrap color codes so the cursor stays correct inside input()."""
    if os.name == "nt":
        return text
    return re.sub(r"(\033\[[0-9;]*m)", "\001\\1\002", text)
