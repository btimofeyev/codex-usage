# Codex Usage

A compact native GTK4 overlay for Codex local usage, rolling allowance, weekly
spend, and model mix on Arch Linux / Omarchy.

The app is designed for a Waybar toggle: left-click opens a compact frosted
widget below the bar, and right-click can open the official logged-in Codex
Account Analytics page. It never reads browser credentials or scrapes account
pages; it reads local Codex session data and its own cache only.

## Features

- Current rolling Codex allowance from local session rate-limit records.
- Today and seven-day local activity, cache reads, weekly spend trend, and
  model mix from `ccusage`.
- Manual **Refresh** control that updates the local report in the background.
- Optional Waybar and Hyprland configuration templates.
- Native GTK4 implementation with no Electron runtime.

## Build and install

```sh
makepkg -si
```

After installation, start **Codex Usage** from the application launcher. For a
first local activity report, use the Refresh control or run:

```sh
codex-usage-refresh
```

The full local scan is deliberate rather than automatic because it can be
resource-intensive on a long-lived Codex installation.

## Waybar integration

The package deliberately does not alter user configuration. Copy the templates
under `src/share/doc/codex-usage/` into your Waybar and Hyprland setup, then
restart Waybar and reload Hyprland. The widget can be toggled with
`codex-usage-toggle`.

## Data and pricing

Dollar figures are public API-price estimates, not subscription charges. The
official browser analytics page remains the source of truth for account-level
usage.

## License

This project is MIT licensed. The bundled `ccusage` Linux x64 binary is also
MIT licensed; its notice is in `THIRD_PARTY_LICENSES/ccusage-MIT.txt`.
