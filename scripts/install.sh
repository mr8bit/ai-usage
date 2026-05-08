#!/usr/bin/env bash
# Install AI Usage for the current user, with a systemd --user service that
# starts at login and restarts on failure.
set -euo pipefail

REPO_DIR="$(cd "$(dirname "$0")/.." && pwd)"
APP_ID="io.github.aiusage.AIUsage"

BIN_DIR="${HOME}/.local/bin"
APP_DIR="${HOME}/.local/share/applications"
ICON_DIR="${HOME}/.local/share/icons/hicolor/scalable/apps"
SYSTEMD_DIR="${HOME}/.config/systemd/user"

mkdir -p "$BIN_DIR" "$APP_DIR" "$ICON_DIR" "$SYSTEMD_DIR"

# 1) launcher script
make_launcher() {
  cat > "$BIN_DIR/ai-usage" <<EOF
#!/usr/bin/env bash
exec python3 -m ai_usage "\$@"
EOF
  chmod +x "$BIN_DIR/ai-usage"
}

# Install the package so `python3 -m ai_usage` works from anywhere.
if command -v pip >/dev/null 2>&1; then
  python3 -m pip install --user --break-system-packages -e "$REPO_DIR" >/dev/null
  make_launcher
elif command -v pipx >/dev/null 2>&1; then
  pipx install --editable "$REPO_DIR" >/dev/null
  make_launcher
else
  # Fallback: launcher injects PYTHONPATH so the package is importable.
  cat > "$BIN_DIR/ai-usage" <<EOF
#!/usr/bin/env bash
export PYTHONPATH="$REPO_DIR:\${PYTHONPATH:-}"
exec python3 -m ai_usage "\$@"
EOF
  chmod +x "$BIN_DIR/ai-usage"
fi

# 2) icon
cp -f "$REPO_DIR/data/${APP_ID}.svg" "$ICON_DIR/${APP_ID}.svg"

# 3) desktop entry (for GNOME's app menu / search)
cp -f "$REPO_DIR/data/${APP_ID}.desktop" "$APP_DIR/${APP_ID}.desktop"

# 4) systemd --user unit (always-on + restart on failure)
cp -f "$REPO_DIR/data/ai-usage.service" "$SYSTEMD_DIR/ai-usage.service"

# Drop any stale legacy autostart entry from older installs.
rm -f "${HOME}/.config/autostart/${APP_ID}.Tray.desktop"

if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database "$APP_DIR" || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
  gtk-update-icon-cache -f -t "${HOME}/.local/share/icons/hicolor" 2>/dev/null || true
fi

# 5) enable + start the service immediately
if command -v systemctl >/dev/null 2>&1; then
  systemctl --user daemon-reload
  # Enable for next login + start now (in this session).
  systemctl --user enable --now ai-usage.service || {
    echo "Warning: could not enable ai-usage.service automatically." >&2
  }
fi

echo "Installed AI Usage."
echo "  ${BIN_DIR}/ai-usage"
echo "  ${APP_DIR}/${APP_ID}.desktop"
echo "  ${SYSTEMD_DIR}/ai-usage.service       (enabled & running)"
echo "  ${ICON_DIR}/${APP_ID}.svg"
echo
echo "The tray indicator is now running and will start automatically at login."
echo "Manage it with:"
echo "  systemctl --user status  ai-usage    # view status"
echo "  systemctl --user restart ai-usage    # restart"
echo "  systemctl --user stop    ai-usage    # stop until next login"
echo "  systemctl --user disable --now ai-usage   # turn off"
echo
echo "Tray needs the 'ubuntu-appindicators' GNOME extension enabled:"
echo "  gnome-extensions enable ubuntu-appindicators@ubuntu.com"
