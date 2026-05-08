# AI Usage

[![License: MIT](https://img.shields.io/github/license/mr8bit/ai-usage?color=blue)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue?logo=python&logoColor=white)](https://www.python.org/)
[![Platform: Linux](https://img.shields.io/badge/platform-Linux-success?logo=linux&logoColor=white)](#requirements)
[![No Python deps](https://img.shields.io/badge/python%20deps-stdlib%20only-success)](pyproject.toml)
[![Latest release](https://img.shields.io/github/v/release/mr8bit/ai-usage?include_prereleases&sort=semver)](https://github.com/mr8bit/ai-usage/releases)
[![CI](https://github.com/mr8bit/ai-usage/actions/workflows/ci.yml/badge.svg)](https://github.com/mr8bit/ai-usage/actions/workflows/ci.yml)

A native Linux tray indicator and desktop window that shows your **Claude** (Anthropic) and **Codex / ChatGPT** (OpenAI) usage limits at a glance.

Inspired by the GNOME Shell extension [brainusage](https://github.com/AltairInglorious/brainusage), reimagined as a standalone, self-contained app:

- one process, GTK 3 + AyatanaAppIndicator3
- no third-party Python dependencies (only stdlib + system GIR bindings)
- always-on via `systemd --user` with auto-restart on crash
- works on any GNOME Shell that supports AppIndicators (Ubuntu's default)

---

## Screenshots

**Tray indicator** — dual-ring icon plus a compact `C % X %` label, always visible in the top panel:

![Tray indicator in the GNOME top panel](docs/screenshots/tray-panel.png)

**Tray menu** — left-click to see a quick read-only summary for both providers:

![Tray menu with provider summaries](docs/screenshots/tray-menu.png)

**Detail window** — click *Show details* for full session / weekly cards with progress bars, percentages, and reset times:

![Detail window with Claude and Codex cards](docs/screenshots/detail-window.png)

---

## Features

- **Tray label** with both providers at once: `C 7%  X 3%`
- **Dual-ring tray icon** — outer ring is Claude (orange), inner ring is Codex (green); each ring fills with usage and turns red as it crosses 60% / 80%.
- **Detail window** (click *Show details* in the tray menu) with cards for each provider, two windows each:
  - Session · 5h
  - Weekly · 7d
  - color-coded progress bar, % used, time-until-reset, full reset date
  - status pill: *Healthy* / *High* / *Critical*
- **Auto-refresh** every 3 minutes + manual refresh button
- **Desktop notifications** (`notify-send`) when any window crosses 80% used
- **Single-instance**: clicking the application icon while the service is already running just shows the existing window — no duplicate processes.

---

## Requirements

- Linux desktop with GTK 3 + AyatanaAppIndicator3 (Ubuntu 22.04 / 24.04 verified)
- Python ≥ 3.10
- A signed-in Claude or Codex CLI (or both):
  - **Claude**: `~/.claude/.credentials.json` — created by [Claude Code CLI](https://docs.anthropic.com/en/docs/claude-code)
  - **Codex**: `~/.codex/auth.json` — created by [Codex CLI](https://github.com/openai/codex)

The app reads only the local OAuth tokens and refreshes them with the provider's standard endpoints. It never asks for or stores your credentials.

### System packages

```bash
sudo apt install \
  python3 python3-gi \
  gir1.2-gtk-3.0 gir1.2-ayatanaappindicator3-0.1 \
  libnotify-bin
```

### GNOME tray support

GNOME Shell on Ubuntu 22.04+ ships the AppIndicator extension but it must be enabled:

```bash
gnome-extensions enable ubuntu-appindicators@ubuntu.com
```

---

## Install

### Option A — `.deb` package (Debian / Ubuntu)

Grab the latest `.deb` from the [Releases page](https://github.com/mr8bit/ai-usage/releases/latest) and install it:

```bash
sudo apt install ./ai-usage_*.deb
systemctl --user enable --now ai-usage
```

This installs `/usr/bin/ai-usage`, the desktop entry, the icon, and a `systemd --user`
unit at `/usr/lib/systemd/user/ai-usage.service`. After enabling, the tray indicator
starts immediately and at every login.

### Option B — pull `.deb` from GitHub Container Registry

The same `.deb` is also published as an OCI artifact at
`ghcr.io/mr8bit/ai-usage`, so it shows up in the repo's **Packages** sidebar.
Extract it with `docker` (or `podman`):

```bash
docker create --name ai-usage-extract ghcr.io/mr8bit/ai-usage:latest
docker cp ai-usage-extract:/ai-usage.deb .
docker rm  ai-usage-extract
sudo apt install ./ai-usage.deb
```

### Option C — install script (any Linux)

```bash
git clone https://github.com/mr8bit/ai-usage.git
cd ai-usage
./scripts/install.sh
```

That's it — the tray indicator is already running.

`install.sh` installs and **starts a `systemd --user` service** that:

- launches the indicator immediately (no log-out / log-in needed)
- auto-starts at every login (`graphical-session.target`)
- restarts on crash (`Restart=on-failure`, capped at 5 restarts per 5 min)

### Files written

| Path | Purpose |
| --- | --- |
| `~/.local/bin/ai-usage` | launcher script |
| `~/.config/systemd/user/ai-usage.service` | always-on service unit |
| `~/.local/share/applications/io.github.aiusage.AIUsage.desktop` | menu / search entry |
| `~/.local/share/icons/hicolor/scalable/apps/io.github.aiusage.AIUsage.svg` | app icon |

The Python package is installed editable into the user site-packages (or via `pipx` if available).

### Manage the service

```bash
systemctl --user status   ai-usage
systemctl --user restart  ai-usage
systemctl --user stop     ai-usage
journalctl --user -u ai-usage -f          # live logs
systemctl --user disable --now ai-usage   # turn off
```

### Uninstall

```bash
./scripts/uninstall.sh
```

This stops & disables the service, removes installed files, and uninstalls the Python package.

---

## Usage

Once installed, the tray icon and label appear in the top panel. The label updates every three minutes:

```
C 7%  X 3%
```

Left-click the tray icon to open the menu:

- **Show details** — opens the detail window
- *(provider summaries — read-only)*
  - `Claude 5h: 7% used · resets in 2h 59m`
  - `Claude weekly: 17% used · resets in 3d 18h`
  - `Codex 5h: 0% used · resets in 4h 57m`
  - `Codex weekly: 6% used · resets in 4d 1h`
- **Refresh now**
- **About AI Usage**
- **Quit**

### Run from source (without installing)

```bash
./scripts/run.sh                     # tray + hidden window (click tray to show)
python3 -m ai_usage --window         # tray + window opened immediately
```

---

## How it works

```
ai_usage/
├── app.py          # Tray indicator + detail window (GTK3 + AyatanaAppIndicator3)
├── icon.py         # Dynamic dual-ring SVG icon, rotated between two cache files
├── providers.py    # OAuth token refresh + usage fetch for Claude and Codex
├── normalize.py    # Maps provider responses to a unified shape (session/weekly + reset times)
├── http_client.py  # Tiny urllib-based HTTP client (no third-party deps)
├── format.py       # Human-readable date / countdown helpers
└── style.css       # GTK3 stylesheet for cards, progress bars, status pills
```

- API calls run on a background thread; results post back through `GLib.idle_add` so the UI never blocks.
- The dynamic icon is written to `$XDG_CACHE_HOME/ai-usage/indicator-{a,b}.svg` and the indicator alternates between the two filenames to defeat AppIndicator's path-based icon caching.
- Single-instance is enforced by writing the PID to `$XDG_RUNTIME_DIR/ai-usage.pid`. A second invocation with `--window` sends `SIGUSR1` to the running instance to show the window.

---

## Troubleshooting

**The tray icon doesn't appear.** Make sure the AppIndicator extension is enabled on GNOME:

```bash
gnome-extensions enable ubuntu-appindicators@ubuntu.com
```

Then restart the service: `systemctl --user restart ai-usage`.

**`Credentials not found`.** Sign in to the matching CLI:

```bash
claude   # for Claude Code
codex    # for the Codex CLI
```

The app reads tokens from `~/.claude/.credentials.json` and `~/.codex/auth.json`.

**Service refuses to start.** Inspect the journal:

```bash
journalctl --user -u ai-usage -n 50 --no-pager
```

Common causes: missing `gir1.2-ayatanaappindicator3-0.1`, missing `python3-gi`, or `python3` not on `PATH` for the `--user` systemd manager.

**The window opened twice.** Older versions had no PID lock — kill all instances and restart the service:

```bash
pkill -f "python3 -m ai_usage"
systemctl --user restart ai-usage
```

---

## Development

```bash
git clone https://github.com/mr8bit/ai-usage.git
cd ai-usage
python3 -m ai_usage --window         # run from source, opens window immediately
```

The codebase is intentionally small (~700 LoC) and dependency-free. Suggested checks before a PR:

```bash
python3 -c "from ai_usage import app, providers, icon, normalize"   # smoke import
python3 -m ai_usage --window                                         # functional test
```

---

## License

[MIT](LICENSE)
