#!/usr/bin/env bash
set -euo pipefail
APP_ID="io.github.aiusage.AIUsage"

# Stop and disable the service first so a running indicator goes away.
if command -v systemctl >/dev/null 2>&1; then
  systemctl --user disable --now ai-usage.service 2>/dev/null || true
fi

rm -f "${HOME}/.local/bin/ai-usage"
rm -f "${HOME}/.local/share/applications/${APP_ID}.desktop"
rm -f "${HOME}/.config/autostart/${APP_ID}.Tray.desktop"
rm -f "${HOME}/.config/systemd/user/ai-usage.service"
rm -f "${HOME}/.local/share/icons/hicolor/scalable/apps/${APP_ID}.svg"

if command -v systemctl >/dev/null 2>&1; then
  systemctl --user daemon-reload || true
fi

python3 -m pip uninstall -y --break-system-packages ai-usage 2>/dev/null || true

# Best-effort: kill any leftover process.
pkill -f "python3 -m ai_usage" 2>/dev/null || true

echo "Uninstalled AI Usage."
