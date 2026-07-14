#!/usr/bin/env python3
"""A small native Codex usage window and Waybar data source.

The app reads local Codex session records through ccusage.  Estimated dollars are
public API-price equivalents, while the allowance comes from the local rate-limit
snapshot.  The official account analytics page is always opened in the user's
logged-in browser rather than scraping browser credentials.
"""

from __future__ import annotations

import json
import math
import os
import subprocess
import sys
import threading
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gio, GLib, Gtk


HOME = Path.home()
APP_DIR = Path(__file__).resolve().parent
CACHE_DIR = HOME / ".cache" / "codex-usage"
SUMMARY_PATH = CACHE_DIR / "summary.json"
ANALYTICS_URL = "https://chatgpt.com/codex/cloud/settings/analytics#usage"
TIMEZONE = os.environ.get("TZ", "America/New_York")


def find_ccusage() -> str | None:
    """Find the bundled or cached executable ccusage binary without a network install."""
    bundled = APP_DIR / "bin" / "ccusage"
    if bundled.is_file() and os.access(bundled, os.X_OK):
        return str(bundled)
    candidates = list(
        (HOME / ".npm" / "_npx").glob(
            "*/node_modules/@ccusage/ccusage-linux-x64/bin/ccusage"
        )
    )
    candidates.extend(
        (HOME / ".cache" / ".bun" / "install" / "cache").glob(
            "@ccusage/ccusage-linux-x64@*/bin/ccusage"
        )
    )
    for candidate in sorted(candidates, key=lambda item: item.stat().st_mtime, reverse=True):
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    return None


def latest_rate_limit() -> dict[str, Any] | None:
    sessions = HOME / ".codex" / "sessions"
    if not sessions.exists():
        return None
    records = sorted(sessions.rglob("*.jsonl"), key=lambda item: item.stat().st_mtime, reverse=True)
    candidates: list[tuple[int, str, dict[str, Any]]] = []
    for record in records[:20]:
        try:
            with record.open("rb") as handle:
                head = handle.read(64_000).decode("utf-8", errors="ignore").splitlines()
                handle.seek(max(0, record.stat().st_size - 256_000))
                lines = handle.read().decode("utf-8", errors="ignore").splitlines()
            originator = ""
            for line in head:
                item = json.loads(line)
                if item.get("type") == "session_meta":
                    originator = str(item.get("payload", {}).get("originator", "")).lower()
                    break
            first_party = int(originator.startswith(("codex", "chatgpt")))
            for line in reversed(lines):
                item = json.loads(line)
                payload = item.get("payload", {})
                if payload.get("type") == "token_count":
                    limit = payload.get("rate_limits")
                    if (
                        limit
                        and limit.get("primary")
                        and limit.get("limit_id") == "codex"
                    ):
                        candidates.append((first_party, str(item.get("timestamp", "")), limit))
                        break
        except (OSError, ValueError, json.JSONDecodeError):
            continue
    if not candidates:
        return None
    first_party = [candidate for candidate in candidates if candidate[0]]
    if first_party:
        anchor = max(first_party, key=lambda candidate: candidate[1])[2]
        anchor_reset = anchor.get("primary", {}).get("resets_at")
        same_window = [
            candidate
            for candidate in candidates
            if candidate[2].get("primary", {}).get("resets_at") == anchor_reset
        ]
        if same_window:
            return max(same_window, key=lambda candidate: candidate[1])[2]
    return max(candidates, key=lambda candidate: candidate[1])[2]


def run_report(days: int = 7) -> dict[str, Any]:
    binary = find_ccusage()
    if binary is None:
        raise RuntimeError("ccusage is not cached yet. Run: npx ccusage@latest")
    since = (date.today() - timedelta(days=days - 1)).isoformat()
    result = subprocess.run(
        [binary, "daily", "--json", "--offline", "--since", since, "--timezone", TIMEZONE],
        check=False,
        capture_output=True,
        text=True,
        timeout=45,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "ccusage could not read the local sessions")
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as error:
        raise RuntimeError("ccusage returned an unreadable report") from error


def number(value: int | float) -> str:
    value = int(value or 0)
    if value >= 1_000_000_000:
        return f"{value / 1_000_000_000:.2f}B"
    if value >= 1_000_000:
        return f"{value / 1_000_000:.1f}M"
    if value >= 1_000:
        return f"{value / 1_000:.1f}K"
    return str(value)


def money(value: int | float) -> str:
    return f"${float(value or 0):,.2f}"


def duration_label(resets_at: int | None) -> str:
    if not resets_at:
        return "refreshing"
    remaining = max(0, resets_at - int(datetime.now().timestamp()))
    hours, remainder = divmod(remaining, 3600)
    minutes = remainder // 60
    if hours >= 24:
        return f"resets in {hours // 24}d {hours % 24}h"
    return f"resets in {hours}h {minutes}m"


def build_summary(report: dict[str, Any], limit: dict[str, Any] | None) -> dict[str, Any]:
    days = report.get("daily", [])
    totals = report.get("totals", {})
    today_key = date.today().isoformat()
    today = next((row for row in days if row.get("period") == today_key), None)
    models: dict[str, dict[str, float]] = defaultdict(lambda: {"cost": 0, "tokens": 0})
    for day in days:
        for model in day.get("modelBreakdowns", []):
            row = models[model.get("modelName", "Unknown")]
            row["cost"] += float(model.get("cost", 0))
            row["tokens"] += int(model.get("inputTokens", 0)) + int(model.get("outputTokens", 0)) + int(model.get("cacheReadTokens", 0))
    primary = (limit or {}).get("primary", {})
    return {
        "generatedAt": datetime.now().isoformat(timespec="seconds"),
        "daily": days,
        "totals": totals,
        "today": today or {"totalCost": 0, "totalTokens": 0},
        "models": [
            {"name": name, **values}
            for name, values in sorted(models.items(), key=lambda item: item[1]["cost"], reverse=True)
        ],
        "limit": {
            "usedPercent": primary.get("used_percent"),
            "resetsAt": primary.get("resets_at"),
            "plan": (limit or {}).get("plan_type"),
            "windowMinutes": primary.get("window_minutes"),
        },
    }


def read_summary() -> dict[str, Any]:
    try:
        return json.loads(SUMMARY_PATH.read_text())
    except (OSError, ValueError, json.JSONDecodeError):
        return {}


def save_summary(summary: dict[str, Any]) -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    temporary = SUMMARY_PATH.with_suffix(".tmp")
    temporary.write_text(json.dumps(summary))
    temporary.replace(SUMMARY_PATH)


def waybar() -> None:
    cached = read_summary()
    current = latest_rate_limit() or {}
    primary = current.get("primary", {})
    used = primary.get("used_percent", cached.get("limit", {}).get("usedPercent"))
    plan = current.get("plan_type") or cached.get("limit", {}).get("plan") or "Codex"
    today = cached.get("today", {})
    cost = today.get("totalCost", 0)
    label = f"󰚩 {used:.0f}%" if isinstance(used, (int, float)) else "󰚩 Usage"
    tooltip = f"Codex · {plan}\n"
    if isinstance(used, (int, float)):
        tooltip += f"Rolling allowance: {used:.0f}% used · {duration_label(primary.get('resets_at') or cached.get('limit', {}).get('resetsAt'))}\n"
    tooltip += f"Today: {number(today.get('totalTokens', 0))} tokens · {money(cost)} estimate\n\nClick: open Usage\nRight-click: official account analytics"
    css_class = "critical" if isinstance(used, (int, float)) and used >= 90 else "attention" if isinstance(used, (int, float)) and used >= 70 else "normal"
    print(json.dumps({"text": label, "tooltip": tooltip, "class": css_class}))


def refresh_report() -> None:
    """Explicitly update the cached local-activity report for command-line use."""
    report = run_report()
    summary = build_summary(report, latest_rate_limit())
    save_summary(summary)
    print(f"Saved local usage through {date.today().isoformat()} to {SUMMARY_PATH}")


CSS = """
window { background: transparent; color: #f5f5f5; }
* { font-family: "Noto Sans", sans-serif; }
label { min-height: 15px; padding: 1px 0; }
.page { padding: 13px; background: rgba(12, 14, 18, .76); border: 1px solid rgba(235, 240, 250, .24); border-radius: 14px; box-shadow: 0 18px 52px rgba(0, 0, 0, .62); }
.hero { padding: 12px 13px 10px; background: rgba(24, 28, 35, .50); border: 1px solid rgba(235, 240, 250, .15); border-radius: 12px; }
.limit-used { color: #f5f5f5; font-size: 28px; font-weight: 760; letter-spacing: -1px; }
.refresh-button { min-width: 66px; min-height: 26px; padding: 0 8px; margin-left: 6px; border-radius: 8px; color: #b9f6d2; background: rgba(55, 215, 130, .13); border: 1px solid rgba(55, 215, 130, .30); font-size: 10px; font-weight: 700; }
.refresh-button:hover { background: rgba(55, 215, 130, .22); }
.refresh-button:disabled { color: #829087; background: rgba(255, 255, 255, .04); border-color: rgba(255, 255, 255, .10); }
.remaining { color: #39d97b; font-size: 25px; font-weight: 760; letter-spacing: -1px; }
.remaining-copy { color: #b0b3b9; font-size: 11px; }
.eyebrow { color: #b1b4bb; font-size: 11px; font-weight: 700; letter-spacing: .2px; }
.allowance-copy { color: #a5a8b0; font-size: 11px; min-height: 16px; }
.metrics { padding: 10px 11px; background: rgba(24, 28, 35, .46); border: 1px solid rgba(235, 240, 250, .13); border-radius: 12px; }
.metric { min-width: 0; }
.metric-label { color: #b1b4bb; font-size: 11px; font-weight: 600; }
.metric-value { font-size: 17px; font-weight: 740; letter-spacing: -.4px; }
.metric-detail { color: #979ba4; font-size: 10px; min-height: 15px; }
.divider { background: rgba(235, 240, 250, .15); min-width: 1px; min-height: 34px; }
.section { padding: 10px 11px; background: rgba(24, 28, 35, .46); border: 1px solid rgba(235, 240, 250, .13); border-radius: 12px; }
.section-title { font-size: 12px; font-weight: 750; }
.section-note { color: #969aa3; font-size: 10px; min-height: 14px; }
.model-row { padding: 3px 0; }
.model-name { font-size: 11px; font-weight: 670; }
.model-meta { color: #92969e; font-size: 10px; min-height: 14px; }
.model-cost { font-size: 11px; font-weight: 680; }
progressbar, progressbar trough { min-height: 6px; border-radius: 99px; background: rgba(0, 0, 0, .30); }
progressbar progress { min-height: 6px; border-radius: 99px; background: #37d782; }
.footer { color: #8d929a; font-size: 10px; min-height: 15px; }
.error { color: #ffaaa6; font-size: 11px; }
"""


def label(text: str, classes: str = "", xalign: float = 0.0) -> Gtk.Label:
    widget = Gtk.Label(label=text, xalign=xalign)
    widget.set_wrap(True)
    for css_class in classes.split():
        widget.add_css_class(css_class)
    return widget


class RingGauge(Gtk.DrawingArea):
    def __init__(self, used: float):
        super().__init__()
        self.used = max(0.0, min(100.0, used))
        self.set_content_width(164)
        self.set_content_height(164)
        self.set_draw_func(self.draw_ring)

    def draw_ring(self, _area: Gtk.DrawingArea, context: Any, width: int, height: int) -> None:
        radius = min(width, height) / 2 - 16
        center_x, center_y = width / 2, height / 2
        context.set_line_width(15)
        context.set_line_cap(1)
        context.set_source_rgba(0.18, 0.22, 0.28, 1)
        context.arc(center_x, center_y, radius, 0, math.tau)
        context.stroke()
        context.set_source_rgba(0.16, 0.86, 0.45, 1)
        context.arc(center_x, center_y, radius, -math.pi / 2, -math.pi / 2 + math.tau * self.used / 100)
        context.stroke()


class DailyChart(Gtk.DrawingArea):
    def __init__(self, rows: list[dict[str, Any]]):
        super().__init__()
        self.rows = rows
        self.set_content_height(92)
        self.set_draw_func(self.draw_chart)

    def draw_chart(self, _area: Gtk.DrawingArea, context: Any, width: int, height: int) -> None:
        maximum = max([float(row.get("totalCost", 0)) for row in self.rows] or [1])
        top, bottom, side = 20, 18, 6
        baseline = height - bottom
        usable_height = max(1, baseline - top)
        slot = (width - side * 2) / max(1, len(self.rows))
        bar_width = min(16, slot * 0.52)
        context.set_source_rgba(0.24, 0.31, 0.39, 0.9)
        context.set_line_width(1)
        context.move_to(side, baseline + 0.5)
        context.line_to(width - side, baseline + 0.5)
        context.stroke()
        context.select_font_face("Sans", 0, 0)
        for index, row in enumerate(self.rows):
            cost = float(row.get("totalCost", 0))
            bar_height = max(3, usable_height * cost / maximum) if cost else 0
            x = side + index * slot + (slot - bar_width) / 2
            y = baseline - bar_height
            context.set_source_rgba(0.16, 0.82, 0.48, 0.98)
            context.rectangle(x, y, bar_width, bar_height)
            context.fill()
            price_text = money(cost)
            context.set_source_rgba(0.86, 0.96, 0.90, 0.92)
            context.set_font_size(7)
            context.move_to(x + bar_width / 2 - len(price_text) * 1.9, max(10, y - 4))
            context.show_text(price_text)
            try:
                day_text = datetime.strptime(row.get("period", ""), "%Y-%m-%d").strftime("%a")
            except ValueError:
                day_text = ""
            context.set_source_rgba(0.60, 0.67, 0.77, 1)
            context.set_font_size(9)
            context.move_to(x + bar_width / 2 - len(day_text) * 2.55, height - 5)
            context.show_text(day_text)


class UsageWindow(Gtk.ApplicationWindow):
    def __init__(self, application: Gtk.Application):
        super().__init__(application=application, title="Codex Usage")
        self.set_default_size(470, 350)
        self.set_size_request(430, 320)
        self.set_resizable(False)
        self.set_decorated(False)
        self.summary: dict[str, Any] = read_summary()
        self.reporting = False

        controller = Gtk.EventControllerKey()
        controller.connect("key-pressed", self.on_key)
        self.add_controller(controller)

        self.page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.page.add_css_class("page")
        self.set_child(self.page)
        self.render()
        # ccusage needs to scan the complete local archive and can be very memory
        # intensive on a long-lived machine. Keep the overlay instant; the cached
        # local report is refreshed separately, while the allowance is live.
        self.refresh()
        GLib.timeout_add_seconds(30, self.refresh)

    def on_key(self, _controller: Gtk.EventControllerKey, keyval: int, _keycode: int, state: Gdk.ModifierType) -> bool:
        if state & Gdk.ModifierType.CONTROL_MASK and keyval in (Gdk.KEY_r, Gdk.KEY_R):
            self.refresh_usage()
            return True
        if state & Gdk.ModifierType.CONTROL_MASK and keyval in (Gdk.KEY_o, Gdk.KEY_O):
            self.open_analytics()
            return True
        if keyval == Gdk.KEY_Escape:
            self.close()
            return True
        return False

    def clear_page(self) -> None:
        while child := self.page.get_first_child():
            self.page.remove(child)

    def allowance_section(self) -> None:
        limit = self.summary.get("limit", {})
        used = limit.get("usedPercent")
        plan = (limit.get("plan") or "Codex").replace("prolite", "Pro Lite").replace("pro", "Pro")
        frame = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7)
        frame.add_css_class("hero")
        if isinstance(used, (float, int)):
            row = Gtk.Box(spacing=15)
            used_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            used_box.set_hexpand(True)
            used_box.append(label("CODEX ALLOWANCE", "eyebrow"))
            usage_line = Gtk.Box(spacing=4)
            usage_line.append(label(f"{used:.0f}% used", "limit-used"))
            refresh_button = Gtk.Button(label="Working…" if self.reporting else "Refresh")
            refresh_button.add_css_class("refresh-button")
            refresh_button.set_tooltip_text("Refreshing local spend…" if self.reporting else "Refresh today, week, chart, and model mix")
            refresh_button.set_sensitive(not self.reporting)
            refresh_button.connect("clicked", lambda _button: self.refresh_usage())
            usage_line.append(refresh_button)
            used_box.append(usage_line)
            row.append(used_box)
            remaining_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            remaining_box.set_halign(Gtk.Align.END)
            remaining_box.append(label(f"{100 - used:.0f}%", "remaining", 1.0))
            remaining_box.append(label("remaining", "remaining-copy", 1.0))
            row.append(remaining_box)
            frame.append(row)
            bar = Gtk.ProgressBar()
            bar.set_fraction(min(1.0, max(0.0, used / 100)))
            bar.set_show_text(False)
            frame.append(bar)
            frame.append(label(f"{plan} · {duration_label(limit.get('resetsAt'))}", "allowance-copy"))
        else:
            frame.append(label("Allowance unavailable", "remaining"))
            frame.append(label("Start or resume a Codex session to refresh this locally.", "allowance-copy"))
        self.page.append(frame)

    def metric(self, title: str, value: str, detail: str) -> Gtk.Box:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        box.set_hexpand(True)
        box.append(label(title, "metric-label"))
        box.append(label(value, "metric-value"))
        box.append(label(detail, "metric-detail"))
        return box

    def metrics_section(self) -> None:
        totals = self.summary.get("totals", {})
        today = self.summary.get("today", {})
        section = Gtk.Box(spacing=10)
        section.add_css_class("metrics")
        section.append(self.metric("Today", money(today.get("totalCost", 0)), f"{number(today.get('totalTokens', 0))} tokens"))
        divider = Gtk.Box(); divider.add_css_class("divider"); section.append(divider)
        section.append(self.metric("Last 7 days", money(totals.get("totalCost", 0)), f"{number(totals.get('totalTokens', 0))} tokens"))
        divider = Gtk.Box(); divider.add_css_class("divider"); section.append(divider)
        section.append(self.metric("Cache read", number(totals.get("cacheReadTokens", 0)), "Tokens reused locally"))
        self.page.append(section)

    def activity_section(self) -> None:
        frame = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        frame.add_css_class("section")
        frame.set_hexpand(True)
        heading = Gtk.Box()
        heading.append(label("WEEKLY SPEND", "section-title"))
        note = label("7 days · API estimate", "section-note", 1.0)
        note.set_hexpand(True)
        heading.append(note)
        frame.append(heading)
        rows = self.summary.get("daily", [])[-7:]
        if not rows:
            frame.append(label("No local Codex usage was found for this week.", "section-note"))
        if rows:
            chart = DailyChart(rows)
            frame.append(chart)
        return frame

    def models_section(self) -> None:
        models = self.summary.get("models", [])[:2]
        if not models:
            return
        frame = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        frame.add_css_class("section")
        frame.set_hexpand(True)
        frame.append(label("MODEL MIX", "section-title"))
        maximum = max([float(item["cost"]) for item in models] or [1])
        for model in models:
            row = Gtk.Box(spacing=10)
            row.add_css_class("model-row")
            name = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
            name.set_hexpand(True)
            name.append(label(model["name"], "model-name"))
            name.append(label(f"{number(model['tokens'])} tokens", "model-meta"))
            row.append(name)
            bar = Gtk.ProgressBar(); bar.set_hexpand(True); bar.set_valign(Gtk.Align.CENTER)
            bar.set_fraction(float(model["cost"]) / maximum if maximum else 0)
            bar.set_tooltip_text(f"{number(model['tokens'])} tokens")
            row.append(bar)
            row.append(label(money(model["cost"]), "model-cost", 1.0))
            frame.append(row)
        return frame

    def footer(self) -> None:
        generated = self.summary.get("generatedAt")
        freshness = "Not yet refreshed"
        if generated:
            try:
                freshness = f"Updated {datetime.fromisoformat(generated).strftime('%-I:%M %p')}"
            except ValueError:
                pass
        footer = Gtk.Box(spacing=8)
        footer.append(label("◷", "footer"))
        footer.append(label(f"Updated {freshness.replace('Updated ', '')}  ·  Costs are estimates, not subscription charges.", "footer"))
        self.page.append(footer)

    def render(self, error: str | None = None) -> None:
        self.clear_page()
        self.allowance_section()
        self.metrics_section()
        lower = Gtk.Box(spacing=8)
        activity = self.activity_section()
        activity.set_hexpand(True)
        activity.set_size_request(270, -1)
        lower.append(activity)
        models = self.models_section()
        if models:
            models.set_hexpand(True)
            models.set_size_request(165, -1)
            lower.append(models)
        self.page.append(lower)
        if error:
            self.page.append(label(error, "error"))
        self.footer()

    def refresh(self) -> bool:
        threading.Thread(target=self.fetch, daemon=True).start()
        return True

    def refresh_usage(self) -> None:
        """Refresh the heavier local activity report only on explicit request."""
        self.refresh()
        if self.reporting:
            return
        self.reporting = True
        self.render()
        threading.Thread(target=self.fetch_usage_report, daemon=True).start()

    def fetch_usage_report(self) -> None:
        try:
            summary = build_summary(run_report(), latest_rate_limit())
            save_summary(summary)
            GLib.idle_add(self.finish_usage_report, summary, None)
        except Exception as error:
            GLib.idle_add(self.finish_usage_report, self.summary, str(error))

    def finish_usage_report(self, summary: dict[str, Any], error: str | None) -> bool:
        self.reporting = False
        if summary:
            self.summary = summary
        self.render(error)
        return False

    def fetch(self) -> None:
        try:
            summary = dict(self.summary)
            limit = latest_rate_limit() or {}
            primary = limit.get("primary", {})
            summary["limit"] = {
                "usedPercent": primary.get("used_percent"),
                "resetsAt": primary.get("resets_at"),
                "plan": limit.get("plan_type"),
                "windowMinutes": primary.get("window_minutes"),
            }
            summary["limitUpdatedAt"] = datetime.now().isoformat(timespec="seconds")
            save_summary(summary)
            GLib.idle_add(self.finish_refresh, summary, None)
        except Exception as error:  # Keep previously cached data visible if refresh fails.
            GLib.idle_add(self.finish_refresh, self.summary, str(error))

    def finish_refresh(self, summary: dict[str, Any], error: str | None) -> bool:
        if summary:
            self.summary = summary
        self.render(error)
        return False

    def open_analytics(self) -> None:
        try:
            Gio.AppInfo.launch_default_for_uri(ANALYTICS_URL, None)
        except GLib.Error:
            pass


class UsageApp(Gtk.Application):
    def __init__(self) -> None:
        super().__init__(application_id="com.openai.codexusage")
        self.window: UsageWindow | None = None
        self.hold()

    def do_activate(self) -> None:
        if self.window is not None:
            self.window.present()
            return
        self.window = UsageWindow(self)
        self.window.connect("close-request", self.on_window_close)
        self.window.present()

    def on_window_close(self, _window: UsageWindow) -> bool:
        self.window = None
        self.release()
        self.quit()
        return False


def main() -> None:
    if "--refresh" in sys.argv:
        try:
            refresh_report()
        except Exception as error:
            print(f"Codex Usage refresh failed: {error}", file=sys.stderr)
            raise SystemExit(1)
        return
    if "--waybar" in sys.argv:
        waybar()
        return
    display = Gdk.Display.get_default()
    if display is None:
        print("Codex Usage needs to run from your graphical desktop session.", file=sys.stderr)
        raise SystemExit(1)
    provider = Gtk.CssProvider()
    provider.load_from_data(CSS.encode())
    Gtk.StyleContext.add_provider_for_display(
        display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
    )
    raise SystemExit(UsageApp().run(sys.argv))


if __name__ == "__main__":
    main()
