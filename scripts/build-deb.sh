#!/usr/bin/env bash
# Build a Debian package for AI Usage.
#
# Usage: scripts/build-deb.sh [VERSION]
#   VERSION defaults to the version in pyproject.toml.
#
# Output: dist/ai-usage_<version>_all.deb
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT_DIR"

VERSION="${1:-$(grep -E '^version\s*=' pyproject.toml | head -1 | sed -E 's/.*"([^"]+)".*/\1/')}"
ARCH="all"
PKG_NAME="ai-usage"
STAGE_NAME="${PKG_NAME}_${VERSION}_${ARCH}"

BUILD_DIR="$(mktemp -d)"
trap 'rm -rf "$BUILD_DIR"' EXIT
STAGE="$BUILD_DIR/$STAGE_NAME"

echo "==> Staging deb in $STAGE"

# Layout
install -d -m 0755 \
  "$STAGE/DEBIAN" \
  "$STAGE/usr/bin" \
  "$STAGE/usr/lib/python3/dist-packages/ai_usage" \
  "$STAGE/usr/lib/systemd/user" \
  "$STAGE/usr/share/applications" \
  "$STAGE/usr/share/icons/hicolor/scalable/apps" \
  "$STAGE/usr/share/doc/ai-usage"

# Python package (sources + stylesheet)
install -m 0644 ai_usage/*.py "$STAGE/usr/lib/python3/dist-packages/ai_usage/"
install -m 0644 ai_usage/style.css "$STAGE/usr/lib/python3/dist-packages/ai_usage/"

# /usr/bin launcher
cat > "$STAGE/usr/bin/ai-usage" <<'EOF'
#!/usr/bin/env bash
exec python3 -m ai_usage "$@"
EOF
chmod 0755 "$STAGE/usr/bin/ai-usage"

# systemd --user unit (rewritten to point at /usr/bin/ai-usage)
cat > "$STAGE/usr/lib/systemd/user/ai-usage.service" <<'EOF'
[Unit]
Description=AI Usage tray indicator
Documentation=https://github.com/mr8bit/ai-usage
PartOf=graphical-session.target
After=graphical-session.target

[Service]
Type=simple
ExecStart=/usr/bin/ai-usage
Restart=on-failure
RestartSec=5
StartLimitIntervalSec=300
StartLimitBurst=5
StandardOutput=journal
StandardError=journal
SyslogIdentifier=ai-usage

[Install]
WantedBy=graphical-session.target
EOF
chmod 0644 "$STAGE/usr/lib/systemd/user/ai-usage.service"

# Desktop entry + icon
install -m 0644 data/io.github.aiusage.AIUsage.desktop "$STAGE/usr/share/applications/"
install -m 0644 data/io.github.aiusage.AIUsage.svg     "$STAGE/usr/share/icons/hicolor/scalable/apps/"

# Docs
install -m 0644 README.md "$STAGE/usr/share/doc/ai-usage/README.md"
install -m 0644 LICENSE   "$STAGE/usr/share/doc/ai-usage/copyright"
gzip -9 -n -c CHANGELOG.md > "$STAGE/usr/share/doc/ai-usage/changelog.gz"
chmod 0644 "$STAGE/usr/share/doc/ai-usage/changelog.gz"

# DEBIAN/control
INSTALLED_SIZE=$(du -sk "$STAGE/usr" | cut -f1)
cat > "$STAGE/DEBIAN/control" <<EOF
Package: ${PKG_NAME}
Version: ${VERSION}
Architecture: ${ARCH}
Maintainer: Artemiy Mazaew <a.mazaew@lambda-it.ru>
Section: gnome
Priority: optional
Installed-Size: ${INSTALLED_SIZE}
Depends: python3 (>= 3.10), python3-gi, gir1.2-gtk-3.0, gir1.2-ayatanaappindicator3-0.1, libnotify-bin
Recommends: gnome-shell-extension-appindicator
Homepage: https://github.com/mr8bit/ai-usage
Description: GTK3 tray indicator for Claude and Codex usage limits
 AI Usage shows your Anthropic Claude and OpenAI Codex/ChatGPT usage
 limits at a glance via a GNOME tray indicator and an optional desktop
 window. Single-process, no third-party Python dependencies, runs as a
 systemd --user service with auto-restart.
EOF

# postinst — refresh icon / desktop caches
cat > "$STAGE/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
if [ "$1" = "configure" ]; then
    if command -v update-desktop-database >/dev/null 2>&1; then
        update-desktop-database -q || true
    fi
    if command -v gtk-update-icon-cache >/dev/null 2>&1; then
        gtk-update-icon-cache -f -t /usr/share/icons/hicolor 2>/dev/null || true
    fi
fi
exit 0
EOF
chmod 0755 "$STAGE/DEBIAN/postinst"

# postrm — same refresh on removal/purge
cat > "$STAGE/DEBIAN/postrm" <<'EOF'
#!/bin/sh
set -e
if [ "$1" = "remove" ] || [ "$1" = "purge" ]; then
    if command -v update-desktop-database >/dev/null 2>&1; then
        update-desktop-database -q || true
    fi
    if command -v gtk-update-icon-cache >/dev/null 2>&1; then
        gtk-update-icon-cache -f -t /usr/share/icons/hicolor 2>/dev/null || true
    fi
fi
exit 0
EOF
chmod 0755 "$STAGE/DEBIAN/postrm"

# Build
mkdir -p "$ROOT_DIR/dist"
OUT="$ROOT_DIR/dist/${STAGE_NAME}.deb"
echo "==> dpkg-deb --build $STAGE -> $OUT"
fakeroot dpkg-deb --build "$STAGE" "$OUT" >/dev/null

echo
echo "Built: $OUT"
ls -lh "$OUT"
echo
echo "Inspect with: dpkg-deb -I $OUT"
echo "Install with: sudo apt install $OUT"
