# 06 - Menus and Commands

### Product ownership and packaging (current plan)

Free CinterForge Terminal includes IF/retro games, Computer Museum, Collection, Cinter (built-in Pleias) and baseline Forge. Permanent Desktop workspaces: Terminal (default), Collection, Forge, Cinter and Registry where configured; dynamic native sessions remain. Registry discovery is distinct from Identifire recognition. Paid workspaces require installation and entitlement; paid unentitled commands hidden, entitled uninstalled and free uninstalled commands visible disabled, installed authorized commands enabled. Catalog lists every product, including Coming Soon. No fabricated purchases or entitlements. Commercial Installer Cards enable bundled software without a second payload Card.

| SKU ID | Scope |
|---|---|
| `CinterForgeCode` | IDE with embedded Terminal |
| `CinterForgeConverter` | Conversion Queue (landing), Asset Search, shared native conversion engine |
| `CinterForgePublisher` | CraftMaster and CraftMaster commands |
| `CinterForgeVoxel` | Assets Report (landing), Voxel editor, Blockify, all Assets commands, Terrain Atelier |
| `CinterForgeDesignerBundle` | Named bundle; exact grants pending approval |
| `CinterForgeDeveloperBundle` | Named bundle; exact grants pending approval |
| `CinterForgeUltimate` | Named bundle; exact grants pending approval |

Prices, bundle membership and release dates are not approved; the earlier $10 assumptions are financial-model placeholders only. Content Packs and paid Companion are separate. Stable CinterForge IDs, not Steam App IDs, determine product identity. Account/commerce comes after free Terminal acceptance. General-purpose conversion expansion follows Terminal and Companion.

### Integrated WebApp and Converter (target and current gap)

`cinterforge_website` owns the combined Hugo lifecycle (`./Cinter setup/build/stage/test/all web` as separate commands), consuming CinterForgeWebApp. Converter owns Conversion Queue and Asset Search; the current frontend producer is `./CC build web` from Converter. The standard `./Cinter` Converter lifecycle and automatic WebApp consumption are planned, not delivered: current tests explicitly exclude the Converter vendor artifact and sibling build. Plugins invokes only Converter `setup-databases`, `databases`, `test-databases`; it does not build the frontend or native engine. Restore integration and acceptance before exposing the workspace. Target loopback Converter service: 20340, shared RuntimeEnv, native job/progress/cancel/error plumbing. Voxel owns Assets Report, Blockify, Assets commands and Terrain Atelier. Reuse local pinned Babylon, not CDN copies. Converter must consume independently installed provider indexes rather than bundle a unified search DB. Legacy CreativeSuite output paths and native packaging still need migration. No installed app writes into developer Builds.

[Back to the User Manual](01%20-%20User%20Manual.md)

This reference covers application menus, generated museum entries, LAN and recent-project entries, Code-OSS commands and the separate classic 68K application.

— indicates no Terminal shortcut. Some commands depend on platform, configuration, media or service availability; disabled informational placeholders are not commands. Code-OSS may provide its own keybindings.

## Menu architecture

The nine fixed application menus share `webapp/data/application_menus.json`. The HTML renderer and native macOS mirror receive the same recursive model; `CinterForgeMenus.js` updates availability and dispatches the actions. macOS also has its separate native application menu. Code-OSS retains its own upstream contextual workbench menus; the outer bar does not replace them.


## macOS application menu

Native macOS only; not part of application_menus.json.

| **Menu item / path** | **Shortcut** | **Behavior** |
| --- | --- | --- |
| **About CinterForge Terminal** | **—** | **Open the standard macOS About panel.** |
| **Hide CinterForge Terminal** | **Cmd+H** | **Hide the app.** |
| **Hide Others** | **Cmd+Option+H** | **Hide other applications.** |
| **Show All** | **—** | **Unhide other applications.** |
| **Quit CinterForge Terminal** | **Cmd+Q** | **Exit through the native shutdown owner.** |

## File

Code commands open/focus Code and wait for its ready bridge; no default workbench accelerators are implied by this outer menu.

| **Menu item / path** | **Shortcut** | **Behavior** |
| --- | --- | --- |
| **Open Folder…** | **—** | **Open an existing local folder as the Code-OSS workspace.** |
| **Open Workspace…** | **—** | **Open a local workspace file and its authorized roots.** |
| **Save** | **—** | **Save the active Code editor. Grid Save is separate.** |
| **Save All** | **—** | **Save dirty standard Code editors; custom spreadsheet dirty-state is not integrated.** |
| **Close Editor** | **—** | **Close the active Code editor, subject to normal dirty-file prompts.** |
| **Relaunch CinterForge Terminal** | **—** | **Save tab layout and ask the native window to relaunch. Browser-only mode reports native-only.** |
| **Quit CinterForge Terminal** | **—** | **Save tab layout and request native app shutdown. No browser-only close operation.** |

## Edit

Code commands open/focus Code and wait for its ready bridge; no default workbench accelerators are implied by this outer menu.

| **Menu item / path** | **Shortcut** | **Behavior** |
| --- | --- | --- |
| **Undo** | **—** | **Undo an edit in the active Code editor.** |
| **Redo** | **—** | **Redo the previously undone edit in Code.** |
| **Cut** | **—** | **Cut selected editor text to the clipboard.** |
| **Copy** | **Cmd+C (Mac); Ctrl+Shift+C (Win shell)** | **Copy Terminal transcript/selection; embedded macOS workbench/emulator uses Cocoa responder chain.** |
| **Paste** | **Cmd+V (Mac); Ctrl+V (Win)** | **Paste into active input or embedded browser using the native clipboard where available.** |
| **Select All** | **—** | **Select all text in the active Code editor.** |
| **Find** | **—** | **Open editor Find.** |
| **Replace** | **—** | **Open editor Find/Replace.** |

## Selection

Code commands open/focus Code and wait for its ready bridge; no default workbench accelerators are implied by this outer menu.

| **Menu item / path** | **Shortcut** | **Behavior** |
| --- | --- | --- |
| **Select All** | **—** | **Select all text in the active Code editor.** |
| **Expand Selection** | **—** | **Expand editor selection to enclosing syntax/region.** |
| **Shrink Selection** | **—** | **Shrink the expanded editor selection.** |
| **Add Cursor Above** | **—** | **Add an editor cursor on the line above.** |
| **Add Cursor Below** | **—** | **Add an editor cursor on the line below.** |

## View

Code commands open/focus Code and wait for its ready bridge; no default workbench accelerators are implied by this outer menu.

| **Menu item / path** | **Shortcut** | **Behavior** |
| --- | --- | --- |
| **Explorer** | **—** | **Open Code Explorer.** |
| **Search** | **—** | **Open Code workspace Search.** |
| **Extensions** | **—** | **Open Code Extensions view. Availability depends on the packaged workbench.** |
| **Command Palette…** | **—** | **Open Code Command Palette.** |
| **Toggle Panel** | **—** | **Show or hide Code bottom panel.** |
| **Toggle Sidebar** | **—** | **Show or hide Code sidebar.** |
| **Toggle Color Theme** | **—** | **Toggle remembered light/dark workbench theme.** |

## Terminal

| **Menu item / path** | **Shortcut** | **Behavior** |
| --- | --- | --- |
| **New CinterForge Code Terminal** | **—** | **Open or focus Code-OSS; prompt for project and asset roots on first use. Does not create an additional Code tab.** |
| **New Mac Bash** | **—** | **Create a real Mac Bash session, or an integrated shell when Code is active; Mac only.** |
| **Open Linux Bash in Code-OSS** | **—** | **Open/focus Code and use its real Linux Bash; on Mac requires verified guest Bash, may offer DevTools installation.** |
| **Open Windows Bash in Code-OSS** | **—** | **Open/focus Code and use its real Windows Bash; on Mac requires verified guest Bash, may offer DevTools installation.** |
| **Mac Launcher** | **—** | **Open the Mac application launcher; Mac host only.** |
| **Windows Launcher** | **—** | **Open Windows guest launcher; Mac plus DevTools and verified Windows VNC.** |
| **Linux Launcher** | **—** | **Open Linux guest launcher; Mac plus DevTools and verified Linux VNC.** |
| **New Server Log Terminal** | **—** | **Open read-only runtime Server Log (integrated in Code when active); not a second server.** |
| **New Z-Machine Terminal** | **—** | **Open legacy Z-machine interpreter inside Code; outside Code the dispatcher falls through to Unknown Terminal mode. For legacy Z-machine games.** |
| **New Minecraft Terminal** | **—** | **Attach to an available Minecraft console, integrated in Code or outer session. Requires live Minecraft menu state.** |
| **Open Logs Folder** | **—** | **Reveal host log directory** |

## Story

| **Menu item / path** | **Shortcut** | **Behavior** |
| --- | --- | --- |
| **New Project…** | **—** | **Create an exclusive STORY-* folder with keyed Lobby, eight Inform volumes and seven JSON files; open it in Code. Requires both library roots.** |
| **Open…** | **—** | **Choose an existing local Story by name/path; open its workspace. Requires both roots.** |
| **Open Recent** | **—** | **Submenu of up to five remembered valid Stories; enabled when roots ready and history exists.** |
| **Open Recent > No Recent Stories** | **—** | **Disabled placeholder when recent list is empty.** |
| **Open Recent > <project name>** | **—** | **One row per valid recent project, maximum five, newest first. Open the selected Story.** |
| **Close** | **—** | **Close current Story and select default workspace; save before switching.** |
| **Bind World…** | **—** | **Select a local Java save and remember the project-local binding; does not construct or transfer the world.** |
| **Build** | **—** | **Start Server-owned story build, with output and result dialog. Requires .ni and canonical storage.** |
| **Projects Folder…** | **—** | **Choose an existing Projects library folder; must be separate from Assets.** |
| **Assets Folder…** | **—** | **Choose an existing Assets library folder; mount as a second Code root.** |

## Services

| **Menu item / path** | **Shortcut** | **Behavior** |
| --- | --- | --- |
| **Import Asset…** | **—** | **Import an asset into the authoring library.** |
| **Download All** | **Cmd/Ctrl+D** | **Download Assets, Stories and Worlds from selected source.** |
| **Upload All** | **Cmd/Ctrl+U** | **Upload Assets, Stories and Worlds to selected destinations.** |
| **Download** | **—** | **Download category submenu.** |
| **Download > Assets** | **—** | **Download the assets library.** |
| **Download > Stories** | **—** | **Download the stories library.** |
| **Download > Worlds** | **—** | **Download the worlds library.** |
| **Upload** | **—** | **Upload category submenu.** |
| **Upload > Assets** | **—** | **Upload the assets library.** |
| **Upload > Stories** | **—** | **Upload the stories library.** |
| **Upload > Worlds** | **—** | **Upload the worlds library.** |
| **Download Source** | **—** | **Choose remote download source** |
| **Download Source > Internal** | **—** | **Select internal as download source.** |
| **Download Source > Beta** | **—** | **Select beta as download source.** |
| **Download Source > Release** | **—** | **Select release as download source.** |
| **Download Source > No Servers Configured** | **—** | **Disabled placeholder; no servers configured.** |
| **Upload Destinations** | **—** | **Choose remote upload destinations** |
| **Upload Destinations > Internal** | **—** | **Select internal as upload destination.** |
| **Upload Destinations > Beta** | **—** | **Select beta as upload destination.** |
| **Upload Destinations > Release** | **—** | **Select release as upload destination.** |
| **Upload Destinations > No Servers Configured** | **—** | **Disabled placeholder; no servers configured.** |
| **Deploy** | **—** | **Deployment submenu for configured servers.** |
| **Deploy > All Selected Servers** | **—** | **Deploy to all selected servers.** |
| **Configure** | **—** | **Visible configuration submenu** |
| **Configure > Cloudflare…** | **—** | **Configure Cloudflare connection/credentials** |
| **Configure > Add Server…** | **—** | **Add a server configuration.** |
| **Configure > Edit Server…** | **—** | **Edit a server configuration.** |
| **Configure > Remove Server…** | **—** | **Remove a server configuration.** |

## Machines

| **Menu item / path** | **Shortcut** | **Behavior** |
| --- | --- | --- |
| **Terminals** | **—** | **Live log, visual terminal profiles and Code-OSS.** |
| **Macintosh** | **—** | **Public Macintosh emulator configurations; duplicates and private profiles excluded.** |
| **BeOS** | **—** | **Public BeOS emulator configurations.** |
| **NeXTSTEP** | **—** | **Public NeXTSTEP emulator configurations.** |
| **LAN** | **—** | **Connection controls, host status and discovered services.** |

## Machines > Terminals

Generated from terminal_styles.json using the same unique-system and preference rules as CinterForgeEmulators.js. No Lagomorph-only or duplicate OS entries.

| **Menu item / path** | **Shortcut** | **Behavior** |
| --- | --- | --- |
| **Server · Live log** | **—** | **Open read-only runtime Server Log (integrated in Code when active); not a second server.** |
| **1977 Apple II** | **—** | **Open a Terminal session with the Apple II visual style (not OS emulation).** |
| **1977 Commodore PET** | **—** | **Open a Terminal session with the Commodore PET visual style (not OS emulation).** |
| **1977 TRS-80** | **—** | **Open a Terminal session with the TRS-80 visual style (not OS emulation).** |
| **1978 VT100** | **—** | **Open a Terminal session with the VT100 visual style (not OS emulation).** |
| **1979 Atari 400/800** | **—** | **Open a Terminal session with the Atari 400/800 visual style (not OS emulation).** |
| **1979 UNIX ANSI** | **—** | **Open a Terminal session with the UNIX ANSI visual style (not OS emulation).** |
| **1980 Commodore VIC-20** | **—** | **Open a Terminal session with the Commodore VIC-20 visual style (not OS emulation).** |
| **1981 BBC Micro** | **—** | **Open a Terminal session with the BBC Micro visual style (not OS emulation).** |
| **1981 IBM PC with CGA** | **—** | **Open a Terminal session with the IBM PC with CGA visual style (not OS emulation).** |
| **1982 Commodore 64** | **—** | **Open a Terminal session with the Commodore 64 visual style (not OS emulation).** |
| **1982 ZX Spectrum** | **—** | **Open a Terminal session with the ZX Spectrum visual style (not OS emulation).** |
| **1983 MSX1** | **—** | **Open a Terminal session with the MSX1 visual style (not OS emulation).** |
| **1984 Amstrad CPC** | **—** | **Open a Terminal session with the Amstrad CPC visual style (not OS emulation).** |
| **1984 IBM PC with EGA** | **—** | **Open a Terminal session with the IBM PC with EGA visual style (not OS emulation).** |
| **1984 Macintosh 128K** | **—** | **Open a Terminal session with the Macintosh 128K visual style (not OS emulation).** |
| **1985 Amiga** | **—** | **Open a Terminal session with the Amiga visual style (not OS emulation).** |
| **1985 Atari ST** | **—** | **Open a Terminal session with the Atari ST visual style (not OS emulation).** |
| **1987 IBM PC** | **—** | **Open a Terminal session with the IBM PC visual style (not OS emulation).** |
| **2015 VS Code / CinterForgeCode** | **—** | **Open or focus Code-OSS; requires configured libraries and runtime.** |
| **2026 Modern** | **—** | **Open a Terminal session with the Modern visual style (not OS emulation).** |

## Machines > Macintosh

Generated from terminal_styles.json using the same unique-system and preference rules as CinterForgeEmulators.js. No Lagomorph-only or duplicate OS entries.

| **Menu item / path** | **Shortcut** | **Behavior** |
| --- | --- | --- |
| **System 1.0 · Mac 128K** | **—** | **Launch System 1.0 on Mac 128K in an emulator tab. Requires available runtime/media.** |
| **System 2.0 · Mac 512K (Snow)** | **—** | **Launch System 2.0 on Mac 512K (Snow) in an emulator tab. Requires available runtime/media.** |
| **System 3.0 · Mac 512Ke** | **—** | **Launch System 3.0 on Mac 512Ke in an emulator tab. Requires available runtime/media.** |
| **System 6.0.8 · Mac Plus** | **—** | **Launch System 6.0.8 on Mac Plus in an emulator tab. Requires available runtime/media.** |
| **System 7.1 · Mac II** | **—** | **Launch System 7.1 on Mac II in an emulator tab. Requires available runtime/media.** |
| **Mac OS 7.6 · Quadra 650** | **—** | **Launch Mac OS 7.6 on Quadra 650 in an emulator tab. Requires available runtime/media.** |
| **Mac OS 8.1 · Power Macintosh 7500** | **—** | **Launch Mac OS 8.1 on Power Macintosh 7500 in an emulator tab. Requires available runtime/media.** |
| **Mac OS 9.0.4 · Power Macintosh G3 (Blue & White)** | **—** | **Launch Mac OS 9.0.4 on Power Macintosh G3 (Blue & White) in an emulator tab. Requires available runtime/media.** |
| **Mac OS X 10.3 · Power Macintosh G4 (PCI Graphics)** | **—** | **Launch Mac OS X 10.3 on Power Macintosh G4 (PCI Graphics) in an emulator tab. Requires available runtime/media.** |

## Machines > BeOS

Generated from terminal_styles.json using the same unique-system and preference rules as CinterForgeEmulators.js. No Lagomorph-only or duplicate OS entries.

| **Menu item / path** | **Shortcut** | **Behavior** |
| --- | --- | --- |
| **BeOS DR8.2 · Power Macintosh 7300** | **—** | **Launch BeOS DR8.2 on Power Macintosh 7300 in an emulator tab. Requires available runtime/media.** |
| **BeOS DR8.3 · Power Macintosh 7300** | **—** | **Launch BeOS DR8.3 on Power Macintosh 7300 in an emulator tab. Requires available runtime/media.** |
| **BeOS Preview Release 1 · Power Macintosh 7300** | **—** | **Launch BeOS Preview Release 1 on Power Macintosh 7300 in an emulator tab. Requires available runtime/media.** |
| **BeOS Preview Release 2 · Power Macintosh 7300** | **—** | **Launch BeOS Preview Release 2 on Power Macintosh 7300 in an emulator tab. Requires available runtime/media.** |
| **BeOS Release 3 · Power Macintosh 7300** | **—** | **Launch BeOS Release 3 on Power Macintosh 7300 in an emulator tab. Requires available runtime/media.** |
| **BeOS Release 4 · Power Macintosh 7300** | **—** | **Launch BeOS Release 4 on Power Macintosh 7300 in an emulator tab. Requires available runtime/media.** |
| **BeOS Release 4.5 · Power Macintosh 7300** | **—** | **Launch BeOS Release 4.5 on Power Macintosh 7300 in an emulator tab. Requires available runtime/media.** |
| **BeOS 5 · Power Macintosh 7300** | **—** | **Launch BeOS 5 on Power Macintosh 7300 in an emulator tab. Requires available runtime/media.** |
| **BeOS 5.0.1 · Power Macintosh 7300** | **—** | **Launch BeOS 5.0.1 on Power Macintosh 7300 in an emulator tab. Requires available runtime/media.** |
| **BeOS 5.0.3 · Power Macintosh 7300** | **—** | **Launch BeOS 5.0.3 on Power Macintosh 7300 in an emulator tab. Requires available runtime/media.** |

## Machines > NeXTSTEP

Generated from terminal_styles.json using the same unique-system and preference rules as CinterForgeEmulators.js. No Lagomorph-only or duplicate OS entries.

| **Menu item / path** | **Shortcut** | **Behavior** |
| --- | --- | --- |
| **NeXTSTEP 3.3 · NeXT Computer** | **—** | **Launch NeXTSTEP 3.3 on NeXT Computer in an emulator tab. Requires available runtime/media.** |

## Machines > LAN

The JSON initially contains only Connect…; refreshLAN replaces that list with the live rows.

| **Menu item / path** | **Shortcut** | **Behavior** |
| --- | --- | --- |
| **Connect…** | **—** | **Prompt for private IPv4 and optional HTTP port 20300–20399; open independent window/tab.** |
| **Refresh** | **—** | **Refresh discovery and host login status.** |
| **<host name> · port <port> / LAN server unavailable** | **—** | **Disabled informational host status.** |
| **Login: <username> / Login not configured — run setpass in a Terminal shell** | **—** | **Disabled authentication status; never reveals password.** |
| **No other CinterForge web services discovered** | **—** | **Disabled empty-discovery message.** |
| **<peer name> (<app>) · <url>** | **—** | **One row per discovered service; opens independent native window or browser tab.** |

## Help

Code commands open/focus Code and wait for its ready bridge; no default workbench accelerators are implied by this outer menu.

| **Menu item / path** | **Shortcut** | **Behavior** |
| --- | --- | --- |
| **Show All Commands** | **—** | **Open Code Command Palette.** |
| **Terminal Help** | **—** | **Show dialog telling the user to type help in a Terminal shell.** |

## Code-OSS > CinterForge commands

All 22 authored extension commands; contextual visibility follows package.json when clauses. No extension-defined keybindings. Upstream Code-OSS standard menus (including Go and Run) are context-sensitive and not part of the fixed outer Terminal catalog.

| **Menu item / path** | **Shortcut** | **Behavior** |
| --- | --- | --- |
| **CinterForge: Compile Inform** | **—** | **Compile Inform through existing workbench command. Distinct from the native Story Build adapter; verify actual selected backend. Surfaces: Command Palette.** |
| **CinterForge: Open IF Terminal** | **—** | **Open the legacy Z-machine interpreter in Code. Surfaces: Command Palette.** |
| **CinterForge: Toggle Light/Dark Mode** | **—** | **Toggle remembered light/dark workbench theme. Surfaces: Command Palette.** |
| **CinterForge: Build Story Package** | **—** | **Start Server-owned story build, with output and result dialog. Requires .ni and canonical storage. Surfaces: Command Palette / editor/context, editor/title.** |
| **CinterForge: New Terminal** | **—** | **Open a real integrated native shell. Surfaces: Command Palette.** |
| **CinterForge: New Mac Terminal** | **—** | **Create a real Mac Bash session, or an integrated shell when Code is active; Mac only. Surfaces: Command Palette.** |
| **CinterForge: New Linux Terminal** | **—** | **Open/focus Code and use its real Linux Bash; on Mac requires verified guest Bash, may offer DevTools installation. Surfaces: Command Palette.** |
| **CinterForge: New Windows Terminal** | **—** | **Open/focus Code and use its real Windows Bash; on Mac requires verified guest Bash, may offer DevTools installation. Surfaces: Command Palette.** |
| **CinterForge: New Server Log Terminal** | **—** | **Open read-only runtime Server Log (integrated in Code when active); not a second server. Surfaces: Command Palette.** |
| **New Project…** | **—** | **Save standard dirty editors, create a project using Terminal’s project library; standalone IFPlayer uses its existing /host/new-story route. Surfaces: Command Palette.** |
| **Import Story…** | **—** | **Import an existing Story into the Projects library. Surfaces: Command Palette.** |
| **Open Story…** | **—** | **Broadcast open-local-world to the outer IFPlayer browser; requires compatible recipient, not the same as Story > Open. Surfaces: Command Palette.** |
| **CinterForge: Open Local Folder…** | **—** | **Open an existing local folder as the Code-OSS workspace. Surfaces: Command Palette.** |
| **CinterForge: Open Local Workspace…** | **—** | **Open a local workspace file and its authorized roots. Surfaces: Command Palette.** |
| **CinterForge: Open Host Log or File…** | **—** | **Open authorized workspace or Logs absolute path in an editor; external host logs read-only. Surfaces: Command Palette.** |
| **CinterForge: Reveal in Host File Manager** | **—** | **Reveal authorized host path in native file manager. Surfaces: Command Palette / explorer/context, editor/title/context, editor/context, openEditors/context.** |
| **Mac Launcher** | **—** | **Open the Mac application launcher; Mac host only. Surfaces: Command Palette.** |
| **Windows Launcher** | **—** | **Open Windows guest launcher; Mac plus DevTools and verified Windows VNC. Surfaces: Command Palette.** |
| **Linux Launcher** | **—** | **Open Linux guest launcher; Mac plus DevTools and verified Linux VNC. Surfaces: Command Palette.** |
| **CinterForge: Preview HTML to Side** | **—** | **Open the shared read-only preview side editor. Surfaces: Command Palette.** |
| **CinterForge: Build and Play Story** | **—** | **Build then play the story via existing workbench flow. Surfaces: Command Palette / editor/context, editor/title.** |
| **CinterForge: Preview File** | **—** | **Open format-aware preview for layout, Inform source, maps, models, media, images, documents and compatible tables. Surfaces: Command Palette / explorer/context, editor/context, openEditors/context, editor/title.** |

## Code-OSS > Terminal menu contributions

These seven labels are injected into the actual pinned Code-OSS terminalMenus.ts by host/codeoss/producer.py. Context preconditions are not proof of guest readiness; extension checks live connection.

| **Menu item / path** | **Shortcut** | **Behavior** |
| --- | --- | --- |
| **New Mac Bash** | **—** | **Create a real Mac Bash session, or an integrated shell when Code is active; Mac only.** |
| **Open Linux Bash in Code-OSS** | **—** | **Open/focus Code and use its real Linux Bash; on Mac requires verified guest Bash, may offer DevTools installation.** |
| **Open Windows Bash in Code-OSS** | **—** | **Open/focus Code and use its real Windows Bash; on Mac requires verified guest Bash, may offer DevTools installation.** |
| **New Server Log Terminal** | **—** | **Open read-only runtime Server Log (integrated in Code when active); not a second server.** |
| **Mac Launcher** | **—** | **Open the Mac application launcher; Mac host only.** |
| **Windows Launcher** | **—** | **Open Windows guest launcher; Mac plus DevTools and verified Windows VNC.** |
| **Linux Launcher** | **—** | **Open Linux guest launcher; Mac plus DevTools and verified Linux VNC.** |

## Classic 68K Terminal > File

Separate guest app, System 7.1 and Mac OS 7.6 only; not modern host menu.

| **Menu item / path** | **Shortcut** | **Behavior** |
| --- | --- | --- |
| **Close** | **Cmd+W** | **Hide foreground Games Report/Launcher, returning to Terminal; otherwise exit app.** |
| **Quit** | **Cmd+Q** | **Exit classic Macintosh app.** |

## Classic 68K Terminal > Edit

| **Menu item / path** | **Shortcut** | **Behavior** |
| --- | --- | --- |
| **Copy Game List** | **Cmd+C** | **Copy scanned approved game list to classic Mac clipboard.** |
| **Paste** | **Cmd+V** | **Paste into classic Terminal when its window is foreground.** |
| **Export Game List...** | **—** | **Export scanned game list through existing guest-to-host mechanism.** |

## Classic 68K Terminal > Games

| **Menu item / path** | **Shortcut** | **Behavior** |
| --- | --- | --- |
| **Games Report** | **Cmd+O** | **Open Game Card browser.** |
| **Games Launcher** | **Cmd+L** | **Open Finder-style game icon grid.** |
| **Rescan** | **Cmd+R** | **Rescan Infinite HD approved APPL catalog.** |
| **Run Game.txt** | **Cmd+G** | **Read saved Finder name from Game.txt and launch exact available match.** |

## Source references

- `webapp/data/application_menus.json`, `terminal_styles.json`; `webapp/client/CinterForgeMenus.js`, `CinterForgeLAN.js`, `CinterForgeEmulators.js`, `CinterForgeInput.js`.

- `app/src/CinterForgePlatformMenus.cpp`, `app/src/CinterForgeTerminal.cpp`; `app/68k/CinterForgeTerminal.c`.

- `webapp/runtime/CinterForgeCode.py`, `CinterForgeCommands.py`; `CinterForgeServer/cf/ifserver/resources/Code/IFPlayer/Authoring/codeoss_extension/package.json`, `extension.js`, `workbench_ui.js`; `host/codeoss/producer.py`.

- Server production integration drop (source-backed Glulx Story/Play; Terminal consumer work remains).
