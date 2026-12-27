"""Standalone splash animation for Vex CLI (frontend only).

Run:  python splash.py
Any key skips. The animation lasts at most 2 seconds, then clears the screen.
Loads custom ASCII logo from assets/logo.txt (falls back to one-line VEX CLI).
"""
import os
import shutil
import sys
import time
from contextlib import contextmanager

ROOT = os.path.dirname(os.path.abspath(__file__))
LOGO_FILE = os.path.join(ROOT, "assets", "logo.txt")

FALLBACK = "VEX CLI"
SUBTITLE = "Your friendly AI coding assistant"
BYLINE = "Vex CLI Alpha by Alief"
SPINNER = ("⠋", "⠙", "⠹", "⠸")

DURATION = 2.8            # hard cap, including hold time
REVEAL_DURATION = 0.9     # reveal logo lines/content
FADE_START = 0.7          # subtitle starts fading in
FADE_DURATION = 0.5
SPINNER_STEP = 0.15       # seconds per braille frame
FRAME_INTERVAL = 0.05     # ~20 fps
COMPACT_HOLD = 0.6

# Vex Graphite default (used before UI; can be overridden by theme colors).
THEME_COLORS = {
    "vex graphite": {"start": (180, 161, 255), "end": (214, 204, 255),
                     "subtitle": (139, 137, 146), "spinner": (180, 161, 255),
                     "byline": (110, 108, 118)},
    "tokyo night": {"start": (122, 162, 247), "end": (187, 154, 247),
                    "subtitle": (154, 165, 206), "spinner": (122, 162, 247),
                    "byline": (122, 136, 180)},
    "vex classic": {"start": (255, 212, 0), "end": (255, 240, 120),
                 "subtitle": (180, 180, 180), "spinner": (255, 212, 0),
                 "byline": (140, 140, 140)},
    "hacker": {"start": (0, 255, 102), "end": (120, 255, 170),
               "subtitle": (85, 119, 85), "spinner": (0, 255, 102),
               "byline": (70, 110, 80)},
    "cyber": {"start": (179, 102, 255), "end": (255, 120, 220),
              "subtitle": (136, 119, 170), "spinner": (179, 102, 255),
              "byline": (120, 100, 150)},
    "ocean": {"start": (0, 212, 255), "end": (120, 240, 255),
              "subtitle": (102, 136, 170), "spinner": (0, 212, 255),
              "byline": (80, 120, 150)},
    "blood": {"start": (255, 51, 68), "end": (255, 140, 120),
              "subtitle": (170, 119, 119), "spinner": (255, 51, 68),
              "byline": (140, 90, 90)},
    "sakura pink": {"start": (255, 102, 187), "end": (255, 180, 220),
                    "subtitle": (170, 136, 170), "spinner": (255, 102, 187),
                    "byline": (150, 110, 140)},
    "matrix": {"start": (51, 255, 102), "end": (160, 255, 170),
               "subtitle": (77, 122, 85), "spinner": (51, 255, 102),
               "byline": (60, 110, 70)},
    "sunset": {"start": (255, 140, 66), "end": (255, 210, 120),
               "subtitle": (168, 117, 85), "spinner": (255, 140, 66),
               "byline": (150, 100, 70)},
    "midnight": {"start": (122, 162, 255), "end": (180, 200, 255),
                 "subtitle": (95, 109, 146), "spinner": (122, 162, 255),
                 "byline": (85, 100, 140)},
    "forest": {"start": (126, 231, 135), "end": (190, 255, 190),
               "subtitle": (107, 143, 112), "spinner": (126, 231, 135),
               "byline": (90, 130, 95)},
    "mono": {"start": (232, 232, 232), "end": (255, 255, 255),
             "subtitle": (144, 144, 144), "spinner": (232, 232, 232),
             "byline": (120, 120, 120)},
    "amber crt": {"start": (255, 176, 0), "end": (255, 220, 120),
                  "subtitle": (154, 125, 74), "spinner": (255, 176, 0),
                  "byline": (130, 100, 60)},
    "vaporwave": {"start": (255, 113, 206), "end": (1, 205, 254),
                  "subtitle": (122, 106, 154), "spinner": (255, 113, 206),
                  "byline": (140, 120, 170)},
    "ice": {"start": (159, 232, 255), "end": (220, 250, 255),
            "subtitle": (106, 139, 154), "spinner": (159, 232, 255),
            "byline": (90, 130, 150)},
    "ember": {"start": (255, 107, 53), "end": (255, 190, 120),
              "subtitle": (160, 106, 85), "spinner": (255, 107, 53),
              "byline": (140, 90, 70)},
}

DEFAULT_THEME = "vex graphite"
# Same backgrounds as the UI themes.
THEME_BG = {
    "vex graphite": "0e0e10", "tokyo night": "1a1b26", "vex classic": "0a0a0a",
    "hacker": "050505", "cyber": "0d0618", "ocean": "04121f", "blood": "120505",
    "sakura pink": "140812", "matrix": "021004", "sunset": "1a0b05",
    "midnight": "05080f", "forest": "07120b", "mono": "0b0b0b",
    "amber crt": "120c02", "vaporwave": "120a1e", "ice": "061018", "ember": "140804",
}
BACKGROUND = (10, 10, 10)

# VEX side stays neutral grey regardless of theme (CLI follows theme).
VEX_START = (214, 218, 226)
VEX_END = (150, 156, 168)

RESET = "\x1b[0m"
HOME = "\x1b[H"
CLEAR = "\x1b[2J"
ERASE_DOWN = "\x1b[J"
HIDE_CURSOR = "\x1b[?25l"
SHOW_CURSOR = "\x1b[?25h"


def _mix(start, end, amount):
    """Linear blend between two RGB tuples."""
    return tuple(round(start[i] + (end[i] - start[i]) * amount)
                 for i in range(3))


def _rgb_code(rgb):
    return f"\x1b[38;2;{rgb[0]};{rgb[1]};{rgb[2]}m"


def _paint(text, rgb):
    return _rgb_code(rgb) + text + "\x1b[39m"  # keep the theme background


def _theme_colors(theme_name=None):
    name = str(theme_name or DEFAULT_THEME).strip().lower()
    if name not in THEME_COLORS:
        name = DEFAULT_THEME
    hexcode = THEME_BG[name]
    bg = tuple(int(hexcode[i:i + 2], 16) for i in (0, 2, 4))
    return dict(THEME_COLORS[name], bg=bg)


def load_logo(width=80, path=LOGO_FILE):
    """Load ASCII logo lines, preserving spaces. Returns (lines, compact)."""
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            raw = f.read()
    except Exception:
        return [FALLBACK], True
    if not raw.strip():
        return [FALLBACK], True
    # Preserve spaces exactly; do not trim line contents.
    raw = raw.replace("\r\n", "\n").replace("\r", "\n")
    # Remove a single trailing newline from the file, keep other lines intact.
    if raw.endswith("\n"):
        raw = raw[:-1]
    lines = raw.split("\n")
    if not lines or all(line == "" for line in lines):
        return [FALLBACK], True
    max_width = max(len(line) for line in lines)
    # Too wide for terminal: fallback one-line.
    if width and max_width > max(10, width - 2):
        return [FALLBACK], True
    return lines, False


def _logo_width(lines):
    return max((len(line) for line in lines), default=len(FALLBACK))


def logo_split(lines):
    """Find split column between VEX (left, fixed) and CLI (right, themed)."""
    if not lines:
        return None
    width = max((len(line) for line in lines), default=0)
    if width < 4:
        return None
    blank = [all((i >= len(line) or line[i] == " ") for line in lines)
             for i in range(width)]
    best_start = best_end = 0
    start = None
    for i, is_blank in enumerate(blank + [False]):
        if is_blank and start is None:
            start = i
        elif not is_blank and start is not None:
            if i - start > best_end - best_start:
                best_start, best_end = start, i
            start = None
    if best_end - best_start >= 3:
        return best_start
    # Fallback one-line logo: "VEX CLI"
    if len(lines) == 1 and lines[0].startswith("VEX "):
        return 3
    return None


def _paint_logo_line(line, line_index, total_lines, colors, split=None):
    start = colors["start"]
    end = colors["end"]
    out = []
    total = max(1, total_lines - 1)
    base = _mix(start, end, line_index / total)
    vex_base = _mix(VEX_START, VEX_END, line_index / total)
    for col, ch in enumerate(line):
        if ch == " ":
            out.append(ch)
            continue
        if split is not None and col < split:
            horiz = _mix(vex_base, VEX_END, col / max(1, split - 1) * 0.25)
            out.append(_paint(ch, horiz))
        else:
            denom = max(1, len(line) - 1)
            horiz = _mix(base, end, col / denom * 0.35)
            out.append(_paint(ch, horiz))
    return "".join(out)


def _letter_spans(lines):
    """Column ranges of each letter (split at fully blank columns)."""
    spans, start = [], None
    for col in range(_logo_width(lines) + 1):
        used = any(col < len(line) and line[col] != " " for line in lines)
        if used and start is None:
            start = col
        elif not used and start is not None:
            spans.append((start, col))
            start = None
    return spans


def _logo_rows(lines, elapsed, colors, split):
    """Letters fade in one by one, then a slanted shine slides across."""
    bg = colors.get("bg", BACKGROUND)
    spans = _letter_spans(lines)
    width = _logo_width(lines)
    shine = (elapsed - 1.2) / 0.8 * (width + 16) - 8
    rows = []
    for row, line in enumerate(lines):
        cells = [(" ", None)] * width
        for index, (left, right) in enumerate(spans):
            age = elapsed - index * 0.17
            if age < 0:
                continue
            alpha = min(1.0, 0.2 + age / 0.3)
            for col in range(left, min(right, len(line))):
                if line[col] == " ":
                    continue
                if split is not None and col < split:
                    base = VEX_START
                else:
                    base = _mix(colors["start"], colors["end"], col / width)
                glow = max(0.0, 1 - abs(col + row * 1.5 - shine) / 5)
                base = _mix(base, (255, 255, 255), glow)
                cells[col] = (line[col], _mix(bg, base, alpha))
        rows.append(cells)
    return rows


def _cells_text(cells, flip=None, bg=BACKGROUND, strength=1.0):
    out = []
    for ch, rgb in cells:
        if rgb is None:
            out.append(" ")
            continue
        out.append(_paint(ch.translate(flip) if flip else ch, _mix(bg, rgb, strength)))
    return "".join(out)


def _fade_text(text, elapsed, start, duration, rgb):
    alpha = max(0.0, min(1.0, (elapsed - start) / max(0.01, duration)))
    if alpha <= 0.02:
        return ""
    return _paint(text, _mix(BACKGROUND, rgb, alpha))


def _spinner_frame(elapsed, rgb):
    frame = SPINNER[int(elapsed / SPINNER_STEP) % len(SPINNER)]
    return _paint(frame, rgb)


def render_frame(elapsed, width, height, *, logo_lines=None, colors=None,
                 clear=False, compact=False):
    """Build one complete centered frame as a single ANSI string."""
    colors = colors or _theme_colors(DEFAULT_THEME)
    logo_lines = logo_lines or [FALLBACK]
    bg = colors.get("bg", BACKGROUND)
    out = [f"\x1b[48;2;{bg[0]};{bg[1]};{bg[2]}m",
           HOME + CLEAR if clear else HOME + ERASE_DOWN]
    logo_w = _logo_width(logo_lines)
    split = logo_split(logo_lines)

    if compact:
        line = logo_lines[0]
        left = max(0, (width - len(line)) // 2)
        row = max(1, (height - 1) // 2 + 1)
        out.append(f"\x1b[{row};1H" + " " * left + _paint_logo_line(
            line, 0, 1, colors, split=logo_split([line])))
        out.append(RESET)
        return "".join(out)

    def put(row, text, length):
        left = max(0, (width - length) // 2)
        out.append(f"\x1b[{row};1H" + " " * left + text)

    top = max(1, (height - (len(logo_lines) + 3)) // 2 + 1)
    rows = _logo_rows(logo_lines, elapsed, colors, split)
    for i, cells in enumerate(rows):
        put(top + i, _cells_text(cells), logo_w)

    row = top + len(logo_lines)
    if height >= row + 5:  # mirror reflection, only when there is room
        flip = str.maketrans("▀▄", "▄▀")
        for i, strength in enumerate((0.3, 0.14)):
            put(row + i, _cells_text(rows[-1 - i], flip, bg, strength), logo_w)
        row += 2

    typed = int(max(0.0, elapsed - 0.7) / 0.4 * len(SUBTITLE))
    if typed:
        shown = SUBTITLE[:typed]
        put(row, _paint(shown, colors["subtitle"]), len(SUBTITLE))

    byline = _fade_text(BYLINE, elapsed, 0.85, 0.3, colors.get("byline", colors["subtitle"]))
    if byline:
        put(row + 1, byline, len(BYLINE))

    progress = min(1.0, max(0.0, (elapsed - 1.2) / 1.3))
    filled = int(progress * 28)
    status = ("loading tools" if progress < 0.5 else
              "connecting models" if progress < 1 else "ready")
    bar = (_paint("━" * filled, colors["spinner"]) +
           _paint("━" * (28 - filled), _mix(bg, (255, 255, 255), 0.12)))
    put(row + 2, _spinner_frame(elapsed, colors["spinner"]) + " " + bar + "  " +
        _paint(f"{status:<17}", colors["subtitle"]), 49)
    out.append(RESET)
    return "".join(out)


def _terminal_size():
    return shutil.get_terminal_size(fallback=(80, 24))


def _write_stdout(text):
    """Write UTF-8 bytes directly so braille works on any Windows codepage."""
    buffer = getattr(sys.stdout, "buffer", None)
    if buffer is not None:
        buffer.write(text.encode("utf-8", errors="replace"))
        buffer.flush()
    else:
        sys.stdout.write(text)
        sys.stdout.flush()


@contextmanager
def _key_input():
    """Best-effort single-key detection without blocking."""
    if not sys.stdin.isatty():
        yield
        return
    old = None
    fd = None
    if os.name != "nt":
        import termios
        import tty
        fd = sys.stdin.fileno()
        old = termios.tcgetattr(fd)
        tty.setcbreak(fd)
    try:
        yield
    finally:
        if old is not None:
            import termios
            termios.tcsetattr(fd, termios.TCSADRAIN, old)


def _default_key_pressed():
    if not sys.stdin.isatty():
        return False
    if os.name == "nt":
        import msvcrt
        if msvcrt.kbhit():
            msvcrt.getwch()  # consume so the key does not leak into the UI
            return True
        return False
    import select
    if select.select([sys.stdin], [], [], 0)[0]:
        os.read(sys.stdin.fileno(), 1)
        return True
    return False


def resolve_theme_name(config=None):
    """Best-effort theme name from config (for splash before UI starts)."""
    if isinstance(config, dict):
        for key in ("theme", "ui_theme"):
            value = str(config.get(key) or "").strip()
            if value:
                return value
    # try reading config.json directly
    try:
        import json
        cfg_path = os.path.join(ROOT, "config.json")
        with open(cfg_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            for key in ("theme", "ui_theme"):
                value = str(data.get(key) or "").strip()
                if value:
                    return value
    except Exception:
        pass
    return "Vex Graphite"


def play(duration=DURATION, *, key_pressed=None, size=None,
         sleep=time.sleep, monotonic=time.monotonic, write=_write_stdout,
         theme_name=None, logo_path=LOGO_FILE):
    """Run the splash animation, then leave a clean screen and restored cursor."""
    key_pressed = key_pressed or _default_key_pressed
    size = size or _terminal_size
    colors = _theme_colors(theme_name or resolve_theme_name())
    start = monotonic()
    write(HIDE_CURSOR + HOME + CLEAR)
    try:
        with _key_input():
            while True:
                elapsed = monotonic() - start
                width, height = size()
                logo_lines, compact = load_logo(width, path=logo_path)
                # also compact when terminal is too short for logo block
                needed = len(logo_lines) + 4
                if height < needed:
                    compact = True
                    logo_lines = [FALLBACK]
                write(render_frame(elapsed, width, height, logo_lines=logo_lines,
                                   colors=colors, compact=compact))
                limit = COMPACT_HOLD if compact else duration
                if elapsed >= min(duration, limit) or key_pressed():
                    break
                sleep(min(FRAME_INTERVAL, max(0.0, limit - elapsed)))
    finally:
        write(HOME + CLEAR + RESET + SHOW_CURSOR)


if __name__ == "__main__":
    play()
