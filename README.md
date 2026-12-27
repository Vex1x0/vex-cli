# Vex CLI

**Vex CLI** is a terminal AI coding assistant for Windows (version 1.3.2 Alpha).

You chat with an AI in your terminal. The AI can read your project files,
explain code, create and edit files, run commands, check tests, and work with
git — with your approval at every step. It uses free models from OpenRouter,
Groq, Cloudflare, and OpenCode Zen, and switches automatically when one fails.

After installation, the command you type in CMD is **`Vex-CLI`**.

---

## Quick start

You need **Python 3.9 or newer**.

**1. Install dependencies and the global command**

Double-click `install.bat` inside this folder, or run it from CMD:

```bat
cd "path\to\Vex CLI"
install.bat
```

This runs `python -m pip install -e .`, checks `where Vex-CLI`, and adds the
Python Scripts folder to your PATH if needed. Open a **new** CMD window after
installing.

**2. Add an API key**

Copy `.env.example` to `.env` in this project folder, or put it in your home
folder at `%USERPROFILE%\.vex-cli\.env` (recommended — outside cloud-synced
folders), and add at least one key:

```ini
OPENROUTER_API_KEY=your_key_here
```

Get a free OpenRouter key at <https://openrouter.ai/keys>. You can also add
`GROQ_API_KEY`, `CLOUDFLARE_API_TOKEN` + `CLOUDFLARE_ACCOUNT_ID`, and
`OPENCODE_API_KEY`. Keys are never committed and `.env` is never read by the AI.
To use a different location, set the `VEX_ENV_FILE` environment variable.

**3. Run it**

From **any** folder in CMD:

```bat
Vex-CLI
```

The folder where you type the command becomes your workspace. To open a
specific project instead:

```bat
Vex-CLI C:\path\to\your\project
```

---

## Ways to run

| Command | What it does |
| --- | --- |
| `Vex-CLI` | Open the full Textual UI (Home → Commands → Chat) |
| `Vex-CLI C:\path\to\project` | Open the UI with that folder as the workspace |
| `Vex-CLI --cli` | Classic plain-terminal chat (no TUI) |
| `Vex-CLI update` | Check for updates and install safely (asks first) |
| `python vex_cli.py` | Run directly from the project folder |
| `install.bat` | Install / repair the global `Vex-CLI` command |

If CMD says `'Vex-CLI' is not recognized`, run `install.bat` and then open a
**new** CMD window. `install.bat` prints the exact Scripts folder if you need to
add it to PATH manually.

---

## Using the interface

Vex CLI has three screens:

- **Home** — quick buttons for Commands, MCP, Models, Themes, and Help.
- **Commands** — the Command Center (`Ctrl+P`): every entry is clickable. Pick
  a command to read a plain-language explanation, examples, and the slash
  command, then click the action button to run it. Type to filter; `Enter`
  runs the selected entry and `Esc` closes it.
- **Session Chat** — your conversation, with a sidebar showing the session
  name, context/token usage, models, personality, safety switches, and memory.
  Press `Ctrl+B` to show/hide the sidebar.

Type `/` in the chat input to open the slash-command menu; type more letters to
filter, use the arrow keys, then `Enter` or `Tab` to complete. Or just type a
normal message — the AI reads your project files by itself when answering
coding questions.

### Keyboard shortcuts

| Key | Action |
| --- | --- |
| `Ctrl+P` | Open the Command Center |
| `Ctrl+B` | Show / hide the sidebar |
| `Ctrl+C` | Copy selected text (or cancel if nothing is selected) |
| `Ctrl+V` | Paste text or an image |
| `Ctrl+O` / `Ctrl+Shift+O` | Expand / delete the last long paste block |
| `Ctrl+M` / `Alt+M` | Toggle mouse mode (chat-only themed / native) |
| `Ctrl+Tab` | Switch to the next session tab |
| Double-click a tab | Rename that session |

### Themes and personalities

`Ctrl+P` includes **17 color themes** (including **Vex Graphite** and
**Vex Classic**) and a personality switcher (`teacher`, `lazy`, `hacker`, `yandere`, `normal`,
`student`, `roast`). Each personality is a Markdown file in `personalities/`;
drop in a new `.md` file, reload behavior, and it shows up in the menu.
Changes take effect on the next message without restarting.

---

## Slash commands

Type any of these inside chat (or run them from `Ctrl+P`):

### Chat & sessions
| Command | Description |
| --- | --- |
| `/help` | Show all commands and shortcuts |
| `/new [name]` | Start a new session |
| `/sessions` | List saved sessions |
| `/switch <number>` | Switch to a session |
| `/rename <name>` | Rename the current session |
| `/delete <number>` | Delete a session (asks y/n) |
| `/clear` | Clear the screen and chat memory |
| `/exit` | Quit |

### Models & providers
| Command | Description |
| --- | --- |
| `/model [list\|search\|<name>]` | Browse, search, or lock a model |
| `/auto [on\|off]` | OpenCode Zen Auto Free (free models only) |
| `/route <text>` | Show which model the router picks for a message |
| `/tokens` | Show context and token usage |
| `/keys [OpenCode test]` | Show masked key status; test `/zen/v1/models` |

### Files & coding
| Command | Description |
| --- | --- |
| `/read <file>` | Show a file with line numbers |
| `/list` | List files in the workspace |
| `/open <path>` | Change the workspace folder |
| `/create <file>` | AI creates a file (preview, then y/n) |
| `/edit <file> <instruction>` | AI edits a file (diff, then y/n) |
| `/undo` | Restore the last file edit |
| `/rollback [n]` | Restore the last *n* file edits |
| `/image <path>` | Send a local image to the vision model |
| `/screenshot [code]` | Capture the screen (`code` = turn UI into code) |

### Tools & project
| Command | Description |
| --- | --- |
| `/run <command>` | Run a shell command (asks y/n first) |
| `/git [cmd]` | `status`, `diff`, `log`, `add`, `commit`, `branch`, `checkout` |
| `/test [args]` | Run project tests (AI fixes a failure if auto-fix is on) |
| `/lint [path]` | Check syntax and simple style issues |
| `/structure [path]` | List imports, functions, and classes |
| `/format <file>` | Clean whitespace (diff + y/n + backup) |
| `/diff [path]` | Show the git diff |
| `/index [build\|search]` | Build or search the codebase index |

### Settings, safety & account
| Command | Description |
| --- | --- |
| `/permission [ask\|read\|full]` | Permission mode for writes and commands |
| `/sandbox` | Show command sandbox limits |
| `/secrets` | Scan project files for keys (never shows values) |
| `/remember <fact>` | Save a project fact for every chat |
| `/memory [clear]` | Show or clear project memory |
| `/config [get\|set\|reset]` | View or change `config.json` settings |
| `/export [n] [md\|json] [path]` | Export a session transcript (secrets redacted) |
| `/import <file>` | Import a Markdown or JSON transcript |
| `/mcp [reload]` | MCP server discovery and status |
| `/account [status]` | Account / paid features (all OFF by default) |
| `/update` | Check for updates and install safely (asks first) |

---

## Configuration

### `VEX_CLI.md` — behavior file

Created in your workspace on first start. Edit it, then use `Ctrl+P` →
**Reload behavior**:

```ini
guardrail = true        # safe commands only, ask before running
confirm_write = true    # ask before file create / edit / delete
auto_fix = true         # agent mode fixes a failed test by itself
auto_switch = false     # pick a model for each message
personality = normal    # one of personalities/*.md

## Instructions
# Your own rules for the AI go here (added to the system prompt).
```

The `Ctrl+P` menu also has one-click toggles for Guardrail, Confirm write,
Auto fix, Auto switch, and Agent mode.

### `config.json` — model list and settings

Lives in the project folder. Holds the provider/model list, streaming,
context limit, agent settings, default theme, and sidebar layout.

**Provider fallback:** Groq → Cloudflare → OpenRouter. If a model fails (404,
429 rate limit, timeout, empty answer), Vex CLI tries the next model and skips
the failed one briefly. Edit the `models` array in `config.json` to change the
list. Streaming is on by default (`"stream": false` turns it off).

**Auto model:** when auto switch is on, Vex CLI picks a model by task — coding
questions, vision/images, or fast simple replies. A `/model` choice is manual
and stays locked until you select "Auto (pick for me)" again.

**Agent mode:** the AI makes a plan, reads files, edits files, and runs the
test. If the test fails, it reads the error, fixes the code, and retries (up
to 3 loops).

---

## Safety

- File create, edit, delete, and command execution ask for confirmation
  first (controlled by `VEX_CLI.md`).
- With **guardrail** on, destructive commands are blocked and every command
  asks before running.
- Edits and creates show a **diff** before anything is saved.
- File tools only touch files inside the current workspace folder.
- Commands run with API keys stripped from the environment, a timeout, and
  capped output.
- Before every edit, overwrite, or delete, the previous file is copied to
  `memory/backups/` so `/undo` can restore it.
- `.env` files are never read by the AI; session exports redact secrets.

---

## Troubleshooting

| Problem | Fix |
| --- | --- |
| `No API key` | Add your key to `.env` or `%USERPROFILE%\.vex-cli\.env` (see Quick start) |
| `'Vex-CLI' is not recognized` | Run `install.bat`, then open a **new** CMD window |
| `Missing library` | Run `python -m pip install -r requirements.txt` |
| `All models failed` | Free models get busy; wait a minute and try again. Check `logs/error.log` |

---

## Project layout

```
vex_cli.py          Entry point (main)
pyproject.toml      Package metadata; global command: Vex-CLI = vex_cli:main
install.bat         Installs the global command and checks PATH
config.json         Model list and settings
.env.example        API key template (copy to .env or ~/.vex-cli/.env)
VEX_CLI.md          Behavior settings and custom AI instructions
core/               Chat loop, prompt, behavior, router, memory, config,
                    personalities, permissions, index, MCP, updater
providers/          OpenRouter, Groq, Cloudflare, OpenCode Zen + fallback
tools/              File, shell, git, test, screenshot, and code-quality tools
ui/                 Textual UI, themes (style.tcss), guides, menus, sidebar
commands/           Slash command implementations
personalities/      One Markdown file per personality mode
memory/             Chat history, sessions, backups, usage (not committed)
logs/error.log      Error log, rotated at 1 MB
```

## Development

```bat
python -m pip install -r requirements.txt
python -m pip install pytest ruff
python -m pytest
python -m ruff check .
```

Tests also run automatically on every push via GitHub Actions
(`.github/workflows/tests.yml`).

## About

```
Vex CLI Alpha
Built by curiosity, powered by AI.
Created by Alief, 18, passionate in IT field.
Ac 2026 Alief | GitHub: khai88078-byte
Alpha version. Expect bugs.
```
