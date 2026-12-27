"""Model menu: numbered list, FREE/PAID badges, search, current model marked."""
from core import save_config
from providers import zen
from ui import terminal
from ui.colors import (
    AMBER,
    BOLD,
    GREEN,
    GREY,
    ON_YELLOW,
    WHITE,
    YELLOW,
    paint,
)


def _badge_text(badge):
    if badge == "FREE":
        return paint("[FREE]", BOLD + GREEN)
    if badge == "PAID":
        return paint("[PAID]", AMBER)
    if badge and badge.startswith("PAID"):
        return paint(f"[{badge}]", AMBER)
    return ""


def _stats(entries):
    zen_entries = [e for e in entries if e[0] == zen.NAME]
    free = sum(1 for e in zen_entries if e[2] == "FREE")
    paid = len(zen_entries) - free
    return len(zen_entries), free, paid


def format_model_rows(config, query=""):
    """Return (lines, filtered_entries, stats) for /model list and the menu."""
    from providers import catalog_entries

    entries = catalog_entries(config)
    total, free, paid = _stats(entries)
    if query:
        low = query.lower()
        filtered = [e for e in entries
                    if low in (e[0] + " " + e[1]).lower()]
    else:
        filtered = entries
    lines = [
        paint(f"MODELS  {zen.DISPLAY}: {total} models fetched "
              f"({free} FREE, {paid} PAID)", BOLD + YELLOW),
    ]
    if query:
        lines.append(paint(f"  search: {query} -> {len(filtered)} matches", GREY))
    row_width = max(20, min(terminal.width() - 4, 72))
    for number, (provider, name, badge) in enumerate(filtered, 1):
        label = f"{provider} | {name}"
        row = f" {number:3}. {terminal.cut(label, row_width - 14)}"
        mark = _badge_text(badge)
        if mark:
            row += " " + mark
        lines.append(paint(row, WHITE))
    return lines, filtered, (total, free, paid)


def pick_model(config):
    """Let the user choose a provider + model by number or search. Returns label or None."""
    entries = getattr(pick_model, "_entries", [])
    query = ""
    while True:
        lines, entries, (total, free, paid) = format_model_rows(config, query)
        pick_model._entries = entries
        terminal.raw()
        for line in lines:
            terminal.raw(line)
        current = (str(config.get("provider", "")).upper(), config.get("model"))
        for number, (provider, name, _badge) in enumerate(entries, 1):
            if (provider.upper(), name) == current:
                row = f" {number:3}. {provider} | {name}"
                terminal.raw(paint(row.ljust(min(terminal.width() - 4, 72)), ON_YELLOW))
        terminal.raw(paint("  enter a number, text to search, or Enter to cancel", GREY))
        answer = terminal.ask_text("  number / search > ").strip()
        if not answer:
            return None
        if answer.isdigit():
            if not 1 <= int(answer) <= len(entries):
                terminal.error("Not a valid number.")
                query = ""
                continue
            provider, name, _badge = entries[int(answer) - 1]
            from providers import openrouter
            config["provider"] = provider
            config["model"] = name
            config["manual_lock"] = True
            if provider == zen.NAME:
                config["zen_auto_free"] = False
            save_config(config)
            terminal.set_model(name)
            try:
                openrouter.reset_failures()
            except Exception:
                pass
            suffix = f" [{zen.badge(name)}]" if provider == zen.NAME else ""
            if provider == "KILO":
                suffix = " [FREE]" if name.endswith(":free") or "free" in name.lower() \
                    else " [PAID - uses credit]"
            return f"{provider} | {name}{suffix}"
        query = answer


def session_table(sessions, active_name=None):
    """Return a numbered session list with the active one highlighted."""
    name_width = max(len(s["name"]) for s in sessions)
    room = max(12, min(terminal.width() - 12, 48))
    lines = ["  " + "NO".ljust(5) + "SESSION".ljust(name_width + 2) + "MESSAGES"]
    for number, session in enumerate(sessions, 1):
        name = terminal.cut(session["name"], room)
        row = (f"  {number:<5}{name.ljust(room + 2)}"
               f"{len(session['messages']):>4}")
        if session["name"] == active_name:
            row = row.ljust(terminal.width() - 2)
            lines.append("  " + paint(row.rstrip(), GREEN))
        else:
            lines.append(row)
    return "\n".join(lines)
