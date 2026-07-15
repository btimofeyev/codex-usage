# Codex Usage

Codex Usage is a small native GTK4 overlay for local Codex activity and the
current rolling plan allowance. It reads data only from `~/.codex` and its own
cache. Estimated dollar values are public API-price equivalents, not charges.

## Install

On Arch/Omarchy, download the `codex-usage-0.1.11-1-x86_64.pkg.tar.zst` release
and install it with:

```sh
sudo pacman -U codex-usage-0.1.11-1-x86_64.pkg.tar.zst
```

Launch **Codex Usage** from the application launcher. Run the following once
to calculate the initial local-activity snapshot:

```sh
codex-usage-refresh
```

The command is intentionally explicit: a full local session scan can be
resource-intensive on machines with a long Codex history. The same refresh is
available from the small circular-arrow button beside the allowance percentage.
The widget itself is instant and only updates the small live rate-limit record.

## Optional Waybar toggle

Merge `waybar-module.jsonc` into the top-level object in your Waybar config,
append `waybar.css` to its stylesheet, and include
`hyprland-window-rules.conf` from your Hyprland configuration. Restart Waybar
and reload Hyprland. Clicking the module toggles the top-right overlay;
right-clicking opens your logged-in official Account Analytics page.

The package does not alter any user configuration automatically.
