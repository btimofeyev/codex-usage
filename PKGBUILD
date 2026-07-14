pkgname=codex-usage
pkgver=0.1.11
pkgrel=1
pkgdesc='Compact native Codex local usage and allowance widget for GTK4'
arch=('x86_64')
url='https://chatgpt.com/codex/cloud/settings/analytics#usage'
license=('MIT')
depends=('python-gobject' 'gtk4' 'jq')
optdepends=('hyprland: toggle the overlay from Waybar'
            'uwsm: launch the overlay in a Wayland session')
source=()
sha256sums=()

package() {
  install -Dm755 "$srcdir/bin/codex-usage" "$pkgdir/usr/bin/codex-usage"
  install -Dm755 "$srcdir/bin/codex-usage-refresh" "$pkgdir/usr/bin/codex-usage-refresh"
  install -Dm755 "$srcdir/bin/codex-usage-toggle" "$pkgdir/usr/bin/codex-usage-toggle"
  install -Dm755 "$srcdir/bin/codex-usage-waybar" "$pkgdir/usr/bin/codex-usage-waybar"
  install -Dm755 "$srcdir/codex-usage/codex_usage.py" "$pkgdir/usr/share/codex-usage/codex_usage.py"
  install -Dm755 "$srcdir/codex-usage/bin/ccusage" "$pkgdir/usr/share/codex-usage/bin/ccusage"
  install -Dm644 "$srcdir/share/applications/codex-usage.desktop" "$pkgdir/usr/share/applications/codex-usage.desktop"
  install -Dm644 "$srcdir/share/icons/hicolor/scalable/apps/codex-usage.svg" "$pkgdir/usr/share/icons/hicolor/scalable/apps/codex-usage.svg"
  install -Dm644 "$srcdir/share/doc/codex-usage/README.md" "$pkgdir/usr/share/doc/codex-usage/README.md"
  install -Dm644 "$srcdir/share/doc/codex-usage/waybar-module.jsonc" "$pkgdir/usr/share/doc/codex-usage/waybar-module.jsonc"
  install -Dm644 "$srcdir/share/doc/codex-usage/waybar.css" "$pkgdir/usr/share/doc/codex-usage/waybar.css"
  install -Dm644 "$srcdir/share/doc/codex-usage/hyprland-window-rules.conf" "$pkgdir/usr/share/doc/codex-usage/hyprland-window-rules.conf"
  install -Dm644 "$srcdir/../LICENSE" "$pkgdir/usr/share/licenses/$pkgname/LICENSE"
  install -Dm644 "$srcdir/../THIRD_PARTY_LICENSES/ccusage-MIT.txt" "$pkgdir/usr/share/licenses/$pkgname/ccusage-MIT.txt"
}
