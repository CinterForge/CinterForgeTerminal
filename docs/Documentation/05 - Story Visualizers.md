# 05 - Story Visualizers


## Story visualizers

Select an entry in the semantic workspace or use the existing Preview File command for an actual source or asset file. The visualizer and editable source refer to the same authored data. Most visualizers are read-only; use the source editor for changes unless a visual editor exposes explicit edit controls.

### Story / Inform

`.ni`: People, Places, Things, Actions, Rules, Scenes, Scoring, Walkthrough, World.


![Screenshot placeholder: Story / Inform](Images/05-inform.png)

*Figure 05.01 — Story / Inform. Show the nine-tab inspector and source-linked selection. Screenshot pending.*

### World / Website Home

`world.json` and `Site/index.html`: same Home renderer; Source edits world JSON.


![Screenshot placeholder: World / Website Home](Images/05-world.png)

*Figure 05.02 — World / Website Home. Show Home with authored currency and world information. Screenshot pending.*

### Layout

`layout.json`: pan, zoom, fit, selection; visual editing where supported.


![Screenshot placeholder: Layout](Images/05-layout.png)

*Figure 05.03 — Layout. Show plan, isolated elevation, anchors and hover coordinates. Screenshot pending.*

### People

`people.json`, `People/<id>/entity.json`: Website gallery/profile and resource access.


![Screenshot placeholder: People](Images/05-people.png)

*Figure 05.04 — People. Show gallery and a Cinter entity profile. Screenshot pending.*

### Places

`places.json`, `Places/<id>/entity.json`: shared Website renderers.


![Screenshot placeholder: Places](Images/05-places.png)

*Figure 05.05 — Places. Show a Place gallery and profile. Screenshot pending.*

### Things

`things.json`, `Things/<id>/entity.json`: shared Website renderers.


![Screenshot placeholder: Things](Images/05-things.png)

*Figure 05.06 — Things. Show item artwork and resource files. Screenshot pending.*

### Walkthrough

`walkthrough.json`: Story interaction path on Layout, available offline.


![Screenshot placeholder: Walkthrough](Images/05-walkthrough.png)

*Figure 05.07 — Walkthrough. Show numbered anchors, command list and selected step. Screenshot pending.*

### Validation

`validation.json`: same Layout path representation, expected outcomes; not a CSV.


![Screenshot placeholder: Validation](Images/05-validation.png)

*Figure 05.08 — Validation. Show the validation sequence and expected score. Screenshot pending.*

### Website

`Site/`: actual HTML files and media; edit authored Website inputs for persistent changes.


![Screenshot placeholder: Website](Images/05-website.png)

*Figure 05.09 — Website. Show Site file browser with index.html selected. Screenshot pending.*

### Schematics

`.schem`, `.schematic`: projections, fit and selected geometry.


![Screenshot placeholder: Schematics](Images/05-schematic.png)

*Figure 05.10 — Schematics. Show top, front, right and 3D views with material list. Screenshot pending.*

### 3D models

`.gltf`, `.glb`: orbit, zoom and inspect.


![Screenshot placeholder: 3D models](Images/05-model.png)

*Figure 05.11 — 3D models. Show Babylon viewport with a real glTF asset. Screenshot pending.*

### Images and SVG

`.png`, `.jpeg`, `.jpg`, `.webp`, `.gif`, `.svg`: image preview.


![Screenshot placeholder: Images and SVG](Images/05-image.png)

*Figure 05.12 — Images and SVG. Show raster artwork and an SVG. Screenshot pending.*

### PDF

`.pdf`: PDF preview; multimedia novel reader remains future work.


![Screenshot placeholder: PDF](Images/05-pdf.png)

*Figure 05.13 — PDF. Show actual page controls and readable page content. Screenshot pending.*

### Audio

`.mp3`, `.ogg`: local audio playback.


![Screenshot placeholder: Audio](Images/05-audio.png)

*Figure 05.14 — Audio. Show the player controls and current audio asset. Screenshot pending.*

### Conversation

`.rive`: actual RuntimeEnv conversation preview.


![Screenshot placeholder: Conversation](Images/05-rive.png)

*Figure 05.15 — Conversation. Show RiveScript chat and source. Screenshot pending.*

### Markdown

`.md`: formatted Markdown preview and source editor.


![Screenshot placeholder: Markdown](Images/05-markdown.png)

*Figure 05.16 — Markdown. Show formatted headings, images and scrolling. Screenshot pending.*

### HTML

`.html`, `.htm`: isolated browser preview.


![Screenshot placeholder: HTML](Images/05-html.png)

*Figure 05.17 — HTML. Show a local HTML page and navigation controls. Screenshot pending.*

### Word documents

`.docx`: document preview.


![Screenshot placeholder: Word documents](Images/05-docx.png)

*Figure 05.18 — Word documents. Show a formatted DOCX document. Screenshot pending.*

### JSON

`.json`: generic tree preview; specialized Story routing when applicable.


![Screenshot placeholder: JSON](Images/05-json.png)

*Figure 05.19 — JSON. Show the hierarchical JSON tree and text source. Screenshot pending.*

### Spreadsheets

`.csv`, `.tsv`, `.tab`: spreadsheet presentation and editing.


![Screenshot placeholder: Spreadsheets](Images/05-csv.png)

*Figure 05.20 — Spreadsheets. Show Jspreadsheet CE rows and columns. Screenshot pending.*

### Zoomify / Atlas

PFF/ZFY and Zoomify ImageProperties.xml: existing tile viewer. Complete Atlas is separate via View Atlas.


![Screenshot placeholder: Zoomify / Atlas](Images/05-zoomify.png)

*Figure 05.21 — Zoomify / Atlas. Show PFF imagery and the ZFY tile preview. Screenshot pending.*

### Terminal Game styles

Game/index.html: independently playable reference with selectable styles.


![Screenshot placeholder: Terminal Game styles](Images/05-terminal.png)

*Figure 05.22 — Terminal Game styles. Show dark, amber and paper styles. Screenshot pending.*

### Java and Bedrock

Physical manifestations: native adapters, not source-file visualizers.


![Screenshot placeholder: Java and Bedrock](Images/05-native.png)

*Figure 05.23 — Java and Bedrock. Show the same Story in both Minecraft editions. Screenshot pending.*

## Customization reference

The following sections describe the existing styling and implementation contracts. The semantic workspace and Layout path changes are implemented but still require installed UI acceptance. Screenshot slots are intentionally not evidence of feature acceptance.


[Back to the User Manual](01%20-%20User%20Manual.md)

The editor previews are workspaces, not reports. Visual content fills the pane; only contextual controls and a compact status bar remain. Code - OSS themes are the default for editor chrome. The website and Game retain their own authored presentation.

## Where to edit

| Surface | Source of truth | Generated output |
|---|---|---|
| Layout, schematic, Inform, conversation, HTML toolbar, JSON, DOCX, Zoomify | Terminal `webapp/css/12-code.css` (shared preview selectors) | Code - OSS `extensions/cinterforge-if/Preview.css` |
| Standalone Game | Server `cf/ifserver/resources/Code/IFPlayer/Style/TerminalPlay.css`; optional `Source/GameTheme/TerminalPlay.css` | Project `Game/Style/TerminalPlay.css` and embedded CSS in `Game/index.html` |
| Website | `Source/WebsiteTheme/` templates, CSS and media | `Site/` generated pages and assets |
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

Create `Source/GameTheme/TerminalPlay.css` in the authored Data folder. The existing Server producer appends this to the defaults and embeds the combined CSS into standalone Play during Build. The project override survives rebuilding because it is outside generated `Game/`.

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

Customize shared People, Places and Things templates and appearance through `Source/WebsiteTheme/`. Store images and other media in authored data or refer to the shared asset library. Portraits are resolved once for the website, Talk and Minecraft conversation/trading dialog. Build emits indented HTML, CSS, JavaScript and JSON in `Site/`; do not edit generated files as persistent customizations.
