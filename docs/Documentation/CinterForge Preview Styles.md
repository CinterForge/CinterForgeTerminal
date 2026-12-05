# Preview design and customization

[Back to the User Manual](CinterForge%20Terminal%20User%20Manual.md)

The editor previews are workspaces, not reports. Visual content fills the pane; only contextual controls and a compact status bar remain. Code - OSS themes are the default for editor chrome. The website and Game retain their own authored presentation.

## Where to edit

| Surface | Source of truth | Generated output |
|---|---|---|
| Layout, schematic, Inform, conversation, HTML toolbar, JSON, DOCX, Zoomify | Terminal `webapp/css/12-code.css` (shared preview selectors) | Code - OSS `extensions/cinterforge-if/Preview.css` |
| Standalone Game | Server `cf/ifserver/resources/Code/IFPlayer/Style/TerminalPlay.css`; optional `Data/GameTheme/TerminalPlay.css` | Project `Game/Style/TerminalPlay.css` and embedded CSS in `Game/index.html` |
| Website | `Data/WebsiteTheme/` templates, CSS and media | `Site/` generated pages and assets |
| Markdown | Built-in Code - OSS renderer + Terminal shared preview CSS | Inert formatted editor pane |

Do not edit generated Code - OSS or Game files as the source of a customization. Build replaces them. Edit the source stylesheet and run the owning Build/Stage workflow. Terminal chrome changes belong in the Terminal source; project Game/Site changes belong in the project. No new theme engine or runtime service is needed.

## Shared editor variables

All shared variables are under `.cinterforge-layout-preview` in `12-code.css`.

| Variables | Meaning |
|---|---|
| `--cf-preview-bg`, `--cf-preview-ink`, `--cf-preview-muted` | Canvas background, foreground, secondary information |
| `--cf-preview-border`, `--cf-preview-control`, `--cf-preview-accent` | Dividers, controls, focus/selection |
| `--cf-preview-font`, `--cf-preview-size` | Typography |
| `--cf-preview-gap`, `--cf-preview-bar`, `--cf-preview-radius` | Compact spacing, toolbar minimum height, corners |
| `--cf-layout-places`, `--cf-layout-people`, `--cf-layout-things`, `--cf-layout-fills`, `--cf-layout-regions`, `--cf-layout-grids` | Physical map semantic palette |
| `--cf-layout-water`, `--cf-layout-path`, `--cf-layout-wall`, `--cf-layout-selected`, `--cf-layout-missing` | Map features and selection |
| `--cf-block-water`, `--cf-block-plant`, `--cf-block-sand`, `--cf-block-stone`, `--cf-block-glass`, `--cf-block-wood`, `--cf-block-earth`, `--cf-block-light` | Schematic material-category fallback colors, not a texture pack |
| `--cf-chat-player-bg`, `--cf-chat-player-ink`, `--cf-chat-reply-bg`, `--cf-chat-width`, `--cf-chat-radius` | Conversation bubbles |

Example: change `--cf-preview-gap: 4px` for tighter editor controls. Preserve the `--vscode-*` defaults where possible for light/dark themes. JSON uses its shipped dark theme with the shared accent; Word documents retain their own document formatting.

## Project Game style

Create `Data/GameTheme/TerminalPlay.css` in the authored Data folder. The existing Server producer appends this to the defaults and embeds the combined CSS into standalone Play during Build. The project override survives rebuilding because it is outside generated `Game/`.

```css
:root {
    --terminal-font: ui-monospace, Menlo, Consolas, monospace;
    --terminal-size: 16px;
    --terminal-leading: 1.6;
    --measure: 90ch;
    --gutter: 16px;
    --control-radius: 4px;
}
:root[data-style=paper] {
    --surface: #fffaf0;
    --ink: #29251e;
    --accent: #47614e;
}
```

Supported palette variables: `--surface`, `--ink`, `--line`, `--control`, `--muted`, `--accent`. Default dark, amber and paper selections remain. Avoid external resources; standalone Play is offline. Rebuild the Story after editing. Do not add HTML or closing style tags to CSS.

## Preview routing and interaction

- `layout.json`: physical world plan (XZ) at left and isolated selected-object elevation at right; drag, wheel, double-click fit, hover coordinates. Selected source record is highlighted in both with anchor/orientation. Binding reconciliation is in the Story inspector.
- Schematics: top/front/right projections, interactive Babylon surface geometry, right scrolling material legend. Double-click viewport to maximize/restore. Large models are bounded for preview memory; fallback colors are not a promise of native Minecraft rendering.
- Inform: nine tabs for physical bindings and executable semantic projections; not compiler certification. RiveScript: actual RuntimeEnv conversation session and grammar.
- HTML/Website/Play: local read-only document capabilities, isolated iframe with scripts and WebAssembly, navigation history and external open. Preview scripts cannot access privileged Code or Terminal APIs. Live-world API interactions are not part of offline preview; use the hosted website for those. Preview does not grant external network access.
- Zoomify: uses the verified CraftMaster renderer and workspace-scoped PFF byte ranges/ZFY tiles; no world mutation.
- Markdown: reuses `markdown.api.render` and displays sanitized output in the local preview pane. No scripts or remote content; local document links are workspace-scoped. Supported local workspace images use the existing bounded resource reader; unavailable or remote images show their labels.
- JSON: read-only vanilla-jsoneditor tree, selected instead of the generic spreadsheet route; layout keeps its specialized renderer.
- DOCX: sandboxed docx-preview render; fidelity depends on document complexity. CSV/TSV/TAB continue using Jspreadsheet CE.

## Dependencies and verification

Setup acquires pinned npm archives and verifies archive integrity and installed files. Build stages their browser-ready distributions and licenses. No source compilation or external CDN at runtime. Added: JSZip 3.10.1 (MIT), docx-preview 0.3.6 (Apache-2.0), vanilla-jsoneditor 3.9.0 (ISC). JSON Crack, YAML/XML adapters and JSON Hero are intentionally absent.

Use these viewers to verify the authored work before publishing: layout selection/coordinates, schematic projections, source/JSON binding links, conversations, Markdown, DOCX, JSON, spreadsheets, Zoomify, Game input and Site links. In both light and dark themes, ensure controls and content remain legible.

## Site templates and portraits

Customize shared People, Places and Things templates and appearance through `Data/WebsiteTheme/`. Store images and other media in authored data or refer to the shared asset library. Portraits are resolved once for the website, Talk and Minecraft conversation/trading dialog. Build emits indented HTML, CSS, JavaScript and JSON in `Site/`; do not edit generated files as persistent customizations.
