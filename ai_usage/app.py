"""AI Usage — single-process GTK3 app with tray indicator and detail window."""
from __future__ import annotations

import os
import signal
import sys
import threading
from datetime import datetime, timezone
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("AyatanaAppIndicator3", "0.1")

from gi.repository import AyatanaAppIndicator3 as AppIndicator  # noqa: E402
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

from . import APP_NAME, __version__
from .format import (
    error_label,
    format_full_datetime,
    humanize_ago,
    humanize_until,
    status_class,
)
from .icon import render_indicator
from .providers import PROVIDERS, ProviderResult


POLL_INTERVAL_SECONDS = 180

ICON_PATH = str(Path(__file__).parent.parent / "data" / "io.github.aiusage.AIUsage.svg")
CSS_PATH = Path(__file__).parent / "style.css"

INDICATOR_ID = "io.github.aiusage.AIUsage"

SERVICE_BRANDS = {
    "claude": ("Claude", "C", "brand-claude"),
    "codex": ("Codex", "X", "brand-codex"),
}


# ---------------------------------------------------------------------------
# Detail window
# ---------------------------------------------------------------------------

class WindowRow(Gtk.Box):
    """Row inside a card for a single window (Session or Weekly)."""

    def __init__(self, label_text: str):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.set_hexpand(True)

        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.label = Gtk.Label(label=label_text, xalign=0)
        self.label.get_style_context().add_class("window-label")
        self.label.set_hexpand(True)
        header.pack_start(self.label, True, True, 0)

        self.pct_label = Gtk.Label(label="—")
        self.pct_label.get_style_context().add_class("window-pct")
        header.pack_end(self.pct_label, False, False, 0)
        self.pack_start(header, False, False, 0)

        self.bar = Gtk.ProgressBar()
        self.bar.get_style_context().add_class("usage-bar")
        self.bar.set_fraction(0.0)
        self.pack_start(self.bar, False, False, 0)

        footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.usage_text = Gtk.Label(label="— used", xalign=0)
        self.usage_text.get_style_context().add_class("window-reset")
        self.usage_text.set_hexpand(True)
        footer.pack_start(self.usage_text, True, True, 0)

        self.reset_text = Gtk.Label(label="—", xalign=1)
        self.reset_text.get_style_context().add_class("window-reset")
        footer.pack_end(self.reset_text, False, False, 0)
        self.pack_start(footer, False, False, 0)

        self.full_date = Gtk.Label(label="", xalign=0)
        self.full_date.get_style_context().add_class("window-fulldate")
        self.full_date.set_no_show_all(True)
        self.pack_start(self.full_date, False, False, 0)

    def update(self, used_pct: float, resets_at_iso: str | None) -> None:
        ctx = self.bar.get_style_context()
        for c in ("ok", "warn", "crit"):
            ctx.remove_class(c)
        ctx.add_class(status_class(used_pct))
        self.bar.set_fraction(max(0.0, min(1.0, used_pct / 100.0)))
        self.pct_label.set_text(f"{used_pct:.0f}%")
        self.usage_text.set_text(f"{used_pct:.0f}% used")
        if resets_at_iso:
            self.reset_text.set_text(f"in {humanize_until(resets_at_iso)}")
            self.full_date.set_text(f"Limit refreshes: {format_full_datetime(resets_at_iso)}")
            self.full_date.show()
        else:
            self.reset_text.set_text("—")
            self.full_date.set_text("")
            self.full_date.hide()

    def set_error(self) -> None:
        self.bar.set_fraction(0.0)
        ctx = self.bar.get_style_context()
        for c in ("ok", "warn", "crit"):
            ctx.remove_class(c)
        self.pct_label.set_text("—")
        self.usage_text.set_text("—")
        self.reset_text.set_text("")
        self.full_date.set_text("")
        self.full_date.hide()


class ServiceCard(Gtk.Box):
    def __init__(self, key: str):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.get_style_context().add_class("service-card")
        self.key = key
        name, glyph, brand_class = SERVICE_BRANDS.get(key, (key.title(), "?", ""))

        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        icon = Gtk.Label(label=glyph)
        icon.get_style_context().add_class("service-icon")
        if brand_class:
            icon.get_style_context().add_class(brand_class)
        header.pack_start(icon, False, False, 0)

        title = Gtk.Label(label=name, xalign=0)
        title.get_style_context().add_class("service-title")
        title.set_hexpand(True)
        header.pack_start(title, True, True, 0)

        self.status_pill = Gtk.Label(label="—")
        self.status_pill.get_style_context().add_class("status-pill")
        header.pack_end(self.status_pill, False, False, 0)
        self.pack_start(header, False, False, 0)

        self.session_row = WindowRow("Session · 5h")
        self.weekly_row = WindowRow("Weekly · 7d")
        self.pack_start(self.session_row, False, False, 0)
        self.pack_start(self.weekly_row, False, False, 0)

        self.error_banner = Gtk.Label(label="", xalign=0)
        self.error_banner.get_style_context().add_class("error-banner")
        self.error_banner.set_line_wrap(True)
        self.error_banner.set_no_show_all(True)
        self.pack_start(self.error_banner, False, False, 0)

    def _set_pill(self, text: str, cls: str) -> None:
        ctx = self.status_pill.get_style_context()
        for c in ("ok", "warn", "crit", "error"):
            ctx.remove_class(c)
        ctx.add_class(cls)
        self.status_pill.set_text(text)

    def update(self, data: dict) -> None:
        self.error_banner.hide()
        session = float(data.get("session_used_pct", 0.0))
        weekly = float(data.get("weekly_used_pct", 0.0))
        self.session_row.update(session, data.get("session_resets_at_iso"))
        self.weekly_row.update(weekly, data.get("weekly_resets_at_iso"))
        worst = max(session, weekly)
        cls = status_class(worst)
        label = {"ok": "Healthy", "warn": "High", "crit": "Critical"}[cls]
        self._set_pill(label, cls)

    def update_partial(self, data: dict, message: str) -> None:
        self.update(data)
        self.error_banner.set_text(message)
        self.error_banner.show()
        self._set_pill("Partial", "warn")

    def set_error(self, code: str | None, message: str) -> None:
        self._set_pill(error_label(code), "error")
        self.session_row.set_error()
        self.weekly_row.set_error()
        self.error_banner.set_text(message)
        self.error_banner.show()


class DetailsWindow(Gtk.Window):
    def __init__(self, on_refresh):
        super().__init__()
        self.set_title(APP_NAME)
        self.set_default_size(520, 640)
        self.set_icon_from_file(ICON_PATH)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.set_skip_taskbar_hint(False)
        self.get_style_context().add_class("app-window")

        self._on_refresh = on_refresh
        self._last_update: datetime | None = None
        self._next_refresh_at: datetime | None = None
        self._refreshing = False

        # Header bar
        header = Gtk.HeaderBar()
        header.set_show_close_button(True)
        header.props.title = APP_NAME
        header.props.subtitle = f"v{__version__}"
        self.set_titlebar(header)

        self.refresh_button = Gtk.Button.new_from_icon_name(
            "view-refresh-symbolic", Gtk.IconSize.BUTTON
        )
        self.refresh_button.set_tooltip_text("Refresh now")
        self.refresh_button.connect("clicked", lambda *_: self._on_refresh())
        header.pack_start(self.refresh_button)

        self.spinner = Gtk.Spinner()
        header.pack_start(self.spinner)

        # Content
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)

        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scrolled.set_vexpand(True)

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        content.set_margin_top(20)
        content.set_margin_bottom(20)
        content.set_margin_start(20)
        content.set_margin_end(20)

        self.cards: dict[str, ServiceCard] = {}
        for key in PROVIDERS:
            card = ServiceCard(key)
            self.cards[key] = card
            content.pack_start(card, False, False, 0)

        scrolled.add(content)
        outer.pack_start(scrolled, True, True, 0)

        footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        footer.get_style_context().add_class("footer-bar")
        footer.set_margin_top(8)
        footer.set_margin_bottom(12)
        footer.set_margin_start(20)
        footer.set_margin_end(20)

        self.last_update_label = Gtk.Label(label="Last update: never", xalign=0)
        self.last_update_label.set_hexpand(True)
        footer.pack_start(self.last_update_label, True, True, 0)

        self.countdown_label = Gtk.Label(label="Next: —", xalign=1)
        self.countdown_label.get_style_context().add_class("countdown")
        footer.pack_end(self.countdown_label, False, False, 0)

        outer.pack_start(footer, False, False, 0)

        self.add(outer)

        self.connect("delete-event", lambda w, _e: (w.hide() or True))

        GLib.timeout_add_seconds(1, self._tick)

    def set_refreshing(self, value: bool) -> None:
        self._refreshing = value
        if value:
            self.spinner.start()
        else:
            self.spinner.stop()
        self.refresh_button.set_sensitive(not value)

    def apply_results(self, results: dict[str, ProviderResult]) -> None:
        from datetime import timedelta
        for key, card in self.cards.items():
            result = results.get(key)
            if result is None:
                card.set_error("network_error", "No response")
                continue
            if result.ok:
                card.update(result.data or {})
            elif result.error_code == "partial_data" and result.data:
                card.update_partial(result.data, result.error_message or "")
            else:
                card.set_error(result.error_code, result.error_message or "")
        self._last_update = datetime.now(timezone.utc)
        self._next_refresh_at = self._last_update + timedelta(seconds=POLL_INTERVAL_SECONDS)

    def _tick(self) -> bool:
        self.last_update_label.set_text(f"Last update: {humanize_ago(self._last_update)}")
        if self._refreshing:
            self.countdown_label.set_text("Refreshing…")
        elif self._next_refresh_at:
            self.countdown_label.set_text(
                f"Next: {humanize_until(self._next_refresh_at.isoformat())}"
            )
        else:
            self.countdown_label.set_text("Next: —")
        return True


# ---------------------------------------------------------------------------
# Main app: tray indicator + window
# ---------------------------------------------------------------------------

class AIUsageApp:
    def __init__(self) -> None:
        self._results: dict[str, ProviderResult] = {}
        self._refreshing = False
        self._notified_high: dict[tuple[str, str], bool] = {}

        self._install_css()

        self.window = DetailsWindow(on_refresh=self._trigger_refresh)
        self.window.connect("delete-event", lambda w, _e: (w.hide() or True))

        self.indicator = AppIndicator.Indicator.new(
            INDICATOR_ID,
            ICON_PATH,
            AppIndicator.IndicatorCategory.APPLICATION_STATUS,
        )
        self.indicator.set_status(AppIndicator.IndicatorStatus.ACTIVE)
        self.indicator.set_attention_icon_full(ICON_PATH, "AI Usage critical")
        self.indicator.set_title(APP_NAME)
        self.indicator.set_label("…", "Claude: 100% · Codex: 100%")

        self.menu = Gtk.Menu()
        self._build_menu()
        self.indicator.set_menu(self.menu)
        self.indicator.set_secondary_activate_target(self._show_item)

        # Initial refresh + recurring poll
        GLib.idle_add(self._trigger_refresh)
        GLib.timeout_add_seconds(POLL_INTERVAL_SECONDS, self._tick_refresh)
        GLib.timeout_add_seconds(60, self._update_menu_labels)

    # ---------------- styling ----------------

    def _install_css(self) -> None:
        provider = Gtk.CssProvider()
        provider.load_from_path(str(CSS_PATH))
        screen = Gdk.Screen.get_default()
        if screen is not None:
            Gtk.StyleContext.add_provider_for_screen(
                screen,
                provider,
                Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
            )

    # ---------------- menu ----------------

    def _build_menu(self) -> None:
        self._show_item = Gtk.MenuItem(label="Show details")
        self._show_item.connect("activate", self._on_show)
        self.menu.append(self._show_item)

        self.menu.append(Gtk.SeparatorMenuItem())

        self._claude_session_item = Gtk.MenuItem(label="Claude 5h: …")
        self._claude_session_item.set_sensitive(False)
        self.menu.append(self._claude_session_item)

        self._claude_weekly_item = Gtk.MenuItem(label="Claude weekly: …")
        self._claude_weekly_item.set_sensitive(False)
        self.menu.append(self._claude_weekly_item)

        self._codex_session_item = Gtk.MenuItem(label="Codex 5h: …")
        self._codex_session_item.set_sensitive(False)
        self.menu.append(self._codex_session_item)

        self._codex_weekly_item = Gtk.MenuItem(label="Codex weekly: …")
        self._codex_weekly_item.set_sensitive(False)
        self.menu.append(self._codex_weekly_item)

        self.menu.append(Gtk.SeparatorMenuItem())

        refresh = Gtk.MenuItem(label="Refresh now")
        refresh.connect("activate", lambda *_: self._trigger_refresh())
        self.menu.append(refresh)

        about = Gtk.MenuItem(label=f"About {APP_NAME}")
        about.connect("activate", self._on_about)
        self.menu.append(about)

        self.menu.append(Gtk.SeparatorMenuItem())

        quit_item = Gtk.MenuItem(label="Quit")
        quit_item.connect("activate", lambda *_: Gtk.main_quit())
        self.menu.append(quit_item)

        self.menu.show_all()

    # ---------------- actions ----------------

    def _on_show(self, *_) -> None:
        self.window.show_all()
        self.window.present()

    def _on_about(self, *_) -> None:
        dlg = Gtk.AboutDialog(transient_for=self.window)
        dlg.set_program_name(APP_NAME)
        dlg.set_version(__version__)
        dlg.set_comments("Track Claude and Codex usage limits in style.")
        dlg.set_license_type(Gtk.License.MIT_X11)
        try:
            from gi.repository import GdkPixbuf
            dlg.set_logo(GdkPixbuf.Pixbuf.new_from_file_at_size(ICON_PATH, 96, 96))
        except Exception:  # noqa: BLE001
            pass
        dlg.run()
        dlg.destroy()

    # ---------------- refresh loop ----------------

    def _tick_refresh(self) -> bool:
        self._trigger_refresh()
        return True

    def _trigger_refresh(self) -> bool:
        if self._refreshing:
            return False
        self._refreshing = True
        self.window.set_refreshing(True)

        def worker() -> None:
            results: dict[str, ProviderResult] = {}
            for key, (_, fetch) in PROVIDERS.items():
                try:
                    results[key] = fetch()
                except Exception as err:  # noqa: BLE001
                    results[key] = ProviderResult(
                        ok=False,
                        error_code="network_error",
                        error_message=str(err),
                    )
            GLib.idle_add(self._apply_results, results)

        threading.Thread(target=worker, daemon=True).start()
        return False

    def _apply_results(self, results: dict[str, ProviderResult]) -> bool:
        self._results = results
        self._refreshing = False
        self.window.set_refreshing(False)
        self.window.apply_results(results)
        self._update_indicator()
        self._update_menu_labels()
        self._maybe_notify(results)
        return False

    # ---------------- indicator label / menu ----------------

    def _update_indicator(self) -> None:
        c_used = self._used_for("claude", "session_used_pct")
        x_used = self._used_for("codex", "session_used_pct")
        c_ok = self._provider_ok("claude")
        x_ok = self._provider_ok("codex")

        # Compact, monospace-friendly label: " C 7%   X 0%"
        c_part = f"C {c_used:>2.0f}%" if c_ok else "C —"
        x_part = f"X {x_used:>2.0f}%" if x_ok else "X —"
        label = f"{c_part}  {x_part}"
        guide = "C 99%  X 99%"
        self.indicator.set_label(label, guide)

        # Tooltip (visible on hover where the panel supports it)
        tooltip = self._build_tooltip()
        self.indicator.set_title(tooltip)

        # Dynamic ring icon: color & fill represent worst session usage.
        icon_path = render_indicator(
            c_used if c_ok else None,
            x_used if x_ok else None,
        )
        self.indicator.set_icon_full(icon_path, APP_NAME)

        worst = max(c_used, x_used,
                    self._used_for("claude", "weekly_used_pct"),
                    self._used_for("codex", "weekly_used_pct"))
        self.indicator.set_status(
            AppIndicator.IndicatorStatus.ATTENTION
            if worst >= 80
            else AppIndicator.IndicatorStatus.ACTIVE
        )

    def _provider_ok(self, key: str) -> bool:
        result = self._results.get(key)
        return bool(result and result.ok)

    def _build_tooltip(self) -> str:
        lines: list[str] = []
        for key, (name, _) in PROVIDERS.items():
            result = self._results.get(key)
            if not result:
                lines.append(f"{name}: …")
                continue
            if not result.ok:
                lines.append(f"{name}: {error_label(result.error_code)}")
                continue
            data = result.data or {}
            session = float(data.get("session_used_pct", 0.0))
            weekly = float(data.get("weekly_used_pct", 0.0))
            lines.append(f"{name}  5h {session:.0f}%  ·  7d {weekly:.0f}%")
        return "\n".join(lines) or APP_NAME

    def _update_menu_labels(self) -> bool:
        self._set_menu_item(self._claude_session_item, "Claude 5h", self._results.get("claude"), "session")
        self._set_menu_item(self._claude_weekly_item, "Claude weekly", self._results.get("claude"), "weekly")
        self._set_menu_item(self._codex_session_item, "Codex 5h", self._results.get("codex"), "session")
        self._set_menu_item(self._codex_weekly_item, "Codex weekly", self._results.get("codex"), "weekly")
        return True

    @staticmethod
    def _set_menu_item(item: Gtk.MenuItem, prefix: str, result: ProviderResult | None, kind: str) -> None:
        if result is None:
            item.set_label(f"{prefix}: …")
            return
        if not result.ok:
            item.set_label(f"{prefix}: {error_label(result.error_code)}")
            return
        data = result.data or {}
        used_key = "session_used_pct" if kind == "session" else "weekly_used_pct"
        reset_key = "session_resets_at_iso" if kind == "session" else "weekly_resets_at_iso"
        used = float(data.get(used_key, 0.0))
        reset = humanize_until(data.get(reset_key))
        item.set_label(f"{prefix}: {used:.0f}% used · resets in {reset}")

    def _used_for(self, provider_key: str, field: str) -> float:
        result = self._results.get(provider_key)
        if not result or not result.ok or not result.data:
            return 0.0
        try:
            return float(result.data.get(field, 0.0))
        except (TypeError, ValueError):
            return 0.0

    # ---------------- notifications ----------------

    def _maybe_notify(self, results: dict[str, ProviderResult]) -> None:
        for key, result in results.items():
            if not result.ok or not result.data:
                continue
            for window_key, label in (("session_used_pct", "5h"), ("weekly_used_pct", "weekly")):
                pct = float(result.data.get(window_key, 0.0))
                provider_name = PROVIDERS[key][0]
                notify_key = (key, window_key)
                if pct >= 80:
                    if not self._notified_high.get(notify_key):
                        self._send_notification(
                            f"{provider_name} {label} usage high",
                            f"{pct:.0f}% used.",
                        )
                        self._notified_high[notify_key] = True
                else:
                    self._notified_high[notify_key] = False

    def _send_notification(self, title: str, body: str) -> None:
        # Use gio Notification via Gtk.Application — but in plain Gtk we use
        # a transient dialog or D-Bus. Cheapest: shell out to notify-send.
        try:
            os.spawnvp(os.P_NOWAIT, "notify-send", ["notify-send", "-i", ICON_PATH, title, body])
        except OSError:
            pass


PID_FILE = Path(os.environ.get("XDG_RUNTIME_DIR") or Path.home() / ".cache") / "ai-usage.pid"


def _existing_instance_pid() -> int | None:
    if not PID_FILE.exists():
        return None
    try:
        pid = int(PID_FILE.read_text().strip())
    except (OSError, ValueError):
        return None
    if pid <= 0:
        return None
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return None
    except PermissionError:
        # Process exists but is owned by someone else — treat as running.
        return pid
    return pid


def main() -> int:
    signal.signal(signal.SIGINT, signal.SIG_DFL)

    args = set(sys.argv[1:])
    show_window = "--window" in args

    # If another instance is already running, hand the request off to it.
    existing = _existing_instance_pid()
    if existing is not None:
        if show_window:
            try:
                os.kill(existing, signal.SIGUSR1)
            except OSError:
                pass
        return 0

    PID_FILE.parent.mkdir(parents=True, exist_ok=True)
    try:
        PID_FILE.write_text(str(os.getpid()))
    except OSError:
        pass

    app = AIUsageApp()

    def _show_handler(*_):
        GLib.idle_add(app._on_show)

    signal.signal(signal.SIGUSR1, _show_handler)

    if show_window:
        GLib.idle_add(app._on_show)

    try:
        Gtk.main()
    finally:
        try:
            if PID_FILE.exists() and PID_FILE.read_text().strip() == str(os.getpid()):
                PID_FILE.unlink()
        except OSError:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
