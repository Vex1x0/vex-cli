"""Command: /model, /model list [search], /auto."""
from core import save_config
from providers import zen
from ui import menu, terminal


def _locked_model(config, provider, model):
    config["provider"] = provider
    config["model"] = model
    config["manual_lock"] = True
    config["zen_auto_free"] = False
    save_config(config)
    terminal.set_model(model)
    try:
        from providers import openrouter
        openrouter.reset_failures()
    except Exception:
        pass
    badge = f" [{zen.badge(model)}]" if provider == zen.NAME else ""
    terminal.ok(f"Model locked: {provider} | {model}{badge}")
    return f"{provider} | {model}"


def cmd_model(arg, state):
    text = str(arg or "").strip()
    config = state["config"]
    low = text.lower()

    if low in ("list", "models"):
        lines, _rows, (total, free, paid) = menu.format_model_rows(config)
        for line in lines:
            terminal.raw(line)
        return
    if low.startswith("list ") or low.startswith("search "):
        query = text.split(maxsplit=1)[1].strip()
        lines, _rows, _stats = menu.format_model_rows(config, query)
        for line in lines:
            terminal.raw(line)
        return
    if not text:
        name = menu.pick_model(config)
        if name:
            terminal.ok(f"Model saved to config.json: {name}")
        return

    # "/model OPENCODE_ZEN deepseek-v4.1-flash-free" or "/model zen/<id>"
    provider = ""
    parts = text.split(maxsplit=1)
    if len(parts) == 2 and parts[0].upper() in ("OPENCODE_ZEN", "ZEN"):
        provider = zen.NAME
        target = parts[1].strip()
    elif "/" in text and text.split("/", 1)[0].upper() in ("OPENCODE_ZEN", "ZEN"):
        provider = zen.NAME
        target = text.split("/", 1)[1].strip()
    else:
        target = text

    zen_ids = zen.model_ids(config)
    if not provider:
        if target in zen_ids:
            provider = zen.NAME
        else:
            matches = [m for m in zen_ids if target.lower() in m.lower()]
            if len(matches) == 1:
                target = matches[0]
                provider = zen.NAME
            elif len(matches) > 1:
                terminal.error("Ambiguous model: " + ", ".join(matches[:6]))
                return
            elif target in config.get("models", []):
                provider = "OPENROUTER"
            else:
                terminal.error(f"Unknown model: {target}. Use /model list to browse.")
                return
    _locked_model(config, provider, target)


def cmd_auto(arg, state):
    """Toggle Auto Free (OpenCode Zen free models only; paid never auto-routed)."""
    config = state["config"]
    action = str(arg or "").strip().lower()
    if action == "off":
        config["zen_auto_free"] = False
        save_config(config)
        terminal.ok("Auto Free OFF - manual lock")
        return
    if action and action not in ("on", "zen"):
        terminal.error("Usage: /auto [on|off]")
        return
    zen.fetch_models(config)
    free = zen.auto_free_models(config)
    config["provider"] = zen.NAME
    config["model"] = free[0] if free else zen.AUTO_FREE_ORDER[0]
    config["manual_lock"] = False
    config["zen_auto_free"] = True
    save_config(config)
    terminal.ok("Auto Free ON - OpenCode Zen free order: " + " > ".join(free[:5]))


__all__ = ["cmd_model", "cmd_auto"]
