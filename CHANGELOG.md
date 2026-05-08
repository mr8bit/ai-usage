# Changelog

All notable changes to **AI Usage** are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.0] - 2026-05-08

### Added
- GTK3 tray indicator (AyatanaAppIndicator3) with combined `C % X %` label.
- Dual-ring tray icon — outer ring Claude (orange), inner ring Codex (green); each
  ring fills with usage and turns red as it crosses 60% / 80%.
- Detail window with cards for both providers showing session (5h) and weekly (7d)
  windows: progress bar, percent used, time-until-reset, full reset date, and a
  status pill (*Healthy* / *High* / *Critical*).
- OAuth token refresh + usage fetch for Claude (`~/.claude/.credentials.json`) and
  Codex (`~/.codex/auth.json`). Tokens never leave the machine.
- Auto-refresh every 3 minutes plus a manual *Refresh now* menu item.
- Desktop notifications (`notify-send`) when any window crosses 80% used.
- Single-instance enforcement via PID file in `$XDG_RUNTIME_DIR`; second invocation
  with `--window` raises the existing window via `SIGUSR1`.
- `systemd --user` service unit with `Restart=on-failure` and login auto-start.
- `scripts/install.sh` / `scripts/uninstall.sh` for end-user setup.
- `.deb` package for Debian/Ubuntu, attached to the GitHub Release.
- OCI artifact mirror of the `.deb` published to GitHub Container Registry
  (`ghcr.io/mr8bit/ai-usage`) — visible in the repo's **Packages** sidebar.

[Unreleased]: https://github.com/mr8bit/ai-usage/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/mr8bit/ai-usage/releases/tag/v0.1.0
