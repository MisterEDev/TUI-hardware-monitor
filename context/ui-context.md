# UI Context

## Theme

Dark-only terminal workspace with no light mode. Inspired by classic system monitors (`htop`, `btop`) and Textual's CSS-like styling (`TCSS`): deep near-black backgrounds, subtle box/panel separation, high-contrast tabular numbers, and semantic accents for load and thermal states.

## Colors

Defined as semantic tokens for `styles.tcss` (and mapped to matching hex values where Textual themes/exporters require them—avoid scattering raw hex literals across Python code).

| Role            | Token / Variable   | Value     |
| --------------- | ------------------ | --------- |
| Page background | `--bg-base`        | `#0b0f14` |
| Surface         | `--bg-surface`     | `#121821` |
| Primary text    | `--text-primary`   | `#e6edf3` |
| Muted text      | `--text-muted`     | `#7d8590` |
| Primary accent  | `--accent-primary` | `#38bdf8` |
| Border          | `--border-default` | `#263241` |
| Error           | `--state-error`    | `#f87171` |
| Success         | `--state-success`  | `#34d399` |

## Typography

| Role      | Font                                        | Variable      |
| --------- | ------------------------------------------- | ------------- |
| UI text   | Terminal monospace (inherits Windows Term.) | `--font-sans` |
| Code/mono | Cascadia Mono / JetBrains Mono / Consolas   | `--font-mono` |

## Border Radius

Terminal rendering uses box-drawing borders rather than CSS border radii; keep corner styling consistent via Textual `border` styles:

| Context           | TCSS Style / Convention               |
| ----------------- | ------------------------------------- |
| Inline / small UI | Flush text / compact badges (`none`)  |
| Cards / panels    | `round` or `ascii` box borders        |
| Modals / overlays | `heavy` or `double` border for alerts |

## Component Library

Textual built-in widgets (`Header`, `Footer`, `DataTable`, `Static`, containers) styled via `styles.tcss`. Reuse core widgets and small presentation helpers in `src/hw_tui/` rather than building custom ANSI escape sequences by hand.

## Layout Patterns

- **Dashboard split:** Full-terminal viewport with a docked `Header` (with clock), a two-column or responsive `Horizontal` body (CPU core table/grid on the left, GPU telemetry panel on the right), and a docked `Footer` for keybindings (`q`, `p`, refresh controls).
- **Panels:** Bordered containers with subtle title/status headers and 1-cell padding so dense core counts stay readable.
- **Overlays / notices:** Inline status banners or modal screens only for errors, export confirmations, or pause/help states.
- **Navbar / status:** Top bar for app title + environment tag (`Windows`), bottom bar for active shortcuts.

## Icons

Unicode / ASCII glyphs only (no external icon font or SVG assets). Keep indicators minimal and terminal-safe: `▲`/`▼` or block bars (`█`, `░`) for utilization, `●` for status, and fixed-width `N/A` text when sensors are unavailable.
