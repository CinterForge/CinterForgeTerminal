# 01 - User Manual

**Plan checkpoint: December 16, 2026 (Drop 83 delivered; Drop 84 unfinished).** The target contracts below supersede conflicting older design text. They are not release certification. Current native evidence: Terminal compiled on macOS; Stories published; Plugins built, staged and tested before R2 publication failed; Assets sync conflict, UCReg separation, end-to-end Plugins publication and installed Terminal launch remain open. Do not publish or expose unfinished features as available.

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

### Identity and installed storage (target)

Native CinterForge root owns Projects, Assets, Cards, Catalog, PlugIns, Settings, Toolchains, Intermediates and Logs; the personal CinterForge Card is beside Projects. Immutable six-character CinterForge ID is the account key; Publisher Code is the active six-character code for new UCIs, initially equal to the ID. CinterForge Card profile editing is free. First custom Publisher Code free, subsequent new codes paid; switching owned codes free and historical attribution preserved. Progressive federated sign-in (Microsoft, Steam, Apple, Google, Discord); offline local startup permitted. Collection authority is user-selected local, personal CraftMaster server or personal R2. UCReg global discovery is separate from personal Collection and entitlements. Hosted account/Stripe fulfillment, signed webhooks, real SKU grants and linked identity acceptance remain unfinished; do not require them for free startup.

**One story. Two games. One interactive website.**

CinterForge Code lets you build games that can be played inside CinterForge Terminal and Minecraft. Your story also generates an interactive website where visitors can explore the world and interact with its characters. Author your own story, build it, customize its presentation, and publish all three connected experiences live.

CinterForge is designed to publish to generic Linux container hosting providers, with options starting at approximately **$6/month**, which can cost less than traditional managed Minecraft hosting. Actual hosting charges vary by provider, plan, capacity and region. Our Game IDE, administration tools, content pipeline, content marketplace access, and CinterForge Companion integration are included free of additional software charges. Hosting and separately purchased marketplace content are not included.

CinterForge Terminal is the native macOS, Windows and Linux application for playing games, opening Code, exploring classic computers and administering worlds. Code is the integrated game IDE. The three outputs share the same story identities and game meaning; their interfaces and visuals can differ.

## Start here

This manual is the primary guide. Use the supporting references for more detail rather than treating them as alternative manuals.

| Read in order | What you will find |
|---|---|
| [02 – Tutorial](02%20-%20Tutorial.md) | Play, inspect, build and publish the Lobby. |
| [03 – Story Projects](03%20-%20Story%20Projects.md) | Semantic workspace, Inform, portable entities and project structure. |
| [04 – Story Assets](04%20-%20Story%20Assets.md) | Artwork, models, structures, dialogue, media and packs. |
| [05 – Story Visualizers](05%20-%20Story%20Visualizers.md) | Complete illustrated preview and visual editing catalog. |
| [06 – Menus and Commands](06%20-%20Menus%20and%20Commands.md) | Complete menu and command reference. |
| [07 – Semantic Extraction](Developer/07%20-%20Semantic%20Extraction.md) | Developer reference: compiler-vetted semantics. |
| [08 – Developer Tooling](Developer/08%20-%20Developer%20Tooling.md) | Developer reference: lifecycle and tools. |
| [09 – Terminal Client](Developer/09%20-%20Terminal%20Client.md) | Developer reference: browser and native client. |
| [10 – Terminal Server](Developer/10%20-%20Terminal%20Server.md) | Developer reference: Python, HTTP and runtime. |
| [Runtime SDK](Developer/CraftMaster%20Runtime%20SDK.md) / [Minecraft Events](Developer/Minecraft%20Events.md) | Supplemental developer references. |
| [Acknowledgments](Acknowledgments.md) | Third-party software and notices. |

## 1. Getting started


![Screenshot placeholder: First launch — CinterForge Terminal](Images/01-first-launch.png)

*Figure 01.01 — First launch — CinterForge Terminal. Capture the real startup Session, menu bar and application tabs. Screenshot pending.*


1. Download the **macOS Apple-silicon DMG**, **Windows x64 ZIP**, or **Linux x64 ZIP** from your CinterForge distribution channel.
2. On Windows, extract the ZIP and run `CinterForgeTerminal-win.msi` to install the app. On macOS, open the DMG; on Linux, extract the ZIP and launch its native executable. The Terminal launches into its main Session view.
3. The startup Session asks “Shall we play a game?”. Type `yes` to display the same catalog as `games`, or continue using the shell. Type `help` for the short command list, `games` for the catalog, or `bedrock` for Minecraft server commands. `code` opens the workbench; `code install` installs its independent native RuntimeEnv when needed. `debugger` requires installed DevTools.
4. Navigate between Sessions using the application tabs. Games and consoles open in their own tabs rather than replacing your original terminal.

### Finding your way around the Terminal


![Screenshot placeholder: Terminal workspace](Images/01-terminal.png)

*Figure 01.02 — Terminal workspace. Show the active Session, tabs and menus at a readable size. Screenshot pending.*


The central area is the selected Terminal Session, emulator or Code workbench. Application menus have fixed names and positions from startup: File, Edit, Selection, View, Terminal, Story, Services, Machines and Help. Go and Run remain Code-OSS workbench menus. Commands may be enabled or disabled according to configuration and availability; opening a workbench does not replace the menu bar. On macOS, the same application menus appear in both the native system menu bar and the HTML interface. Machines contains Terminals, Macintosh, BeOS, NeXTSTEP and LAN submenus in both menu bars. The HTML menu bar uses flat desktop-style labels and cascading flyouts. The native application remembers the active tab, and Code remembers the selected Story and its recent projects. On a fresh launch, the Terminal session is selected.

The three lightweight native applications are separate downloads. Code uses the separately managed native RuntimeEnv for Server tooling. Optional DevTools provide debugger and cross-platform guest tooling; they are not required to install RuntimeEnv. Follow the in-app installation prompt when required.

### Connect to a Terminal on your LAN

CinterForge Terminal runs its **existing** Python HTTP service on port **20300**
for browsers on the same private LAN. On the host, enter:

```text
setpass <username> <password>
```

This sets **both** LAN login fields using the host's Terminal shell; nothing is
generated by the app. The password is never displayed in the LAN popup, returned
by the LAN information API, or printed by the command's success response. The
login credential record contains only a salted verifier in writable developer
`Builds` or the installed app's `steamapps` state, and survives restarts. Existing remote
logins are invalidated when credentials change. Because this is a real Bash
terminal, the command line you type is visible in the shell and may appear in
the Terminal transcript/session log. The standard Bash shell is configured
not to save `setpass` commands in its history.

Open `http://<host-LAN-IP>:20300/` in another browser. Before `setpass` is
run the HTTP Terminal is open; afterward every ordinary browser (including
`localhost:20300`) must log in with the configured username and password.
The native application itself opens without a browser login.

The **Machines → LAN** submenu lists other discovered CinterForge Terminal instances and
also accepts a private IP address. In the native application, selecting a
listed host opens a **new independent native window** with its WebView pointed
at that host. The native and HTML bars both show **Machines → LAN → Connect… / Refresh**. The original local
Terminal remains open.

After login, you get the **host's real terminal**: shell commands, PTY/ConPTY
sessions, Code-OSS, builds, logs and debugger requests execute on that host
under its running OS account. This is remote development access, not a
read-only screen share. Running `./Cinter` still requires the appropriate
source checkout and build prerequisites on the **remote host**. Closing the
connected window does not shut down the host's Terminal server.

**Network boundary:** Port 20300 serves HTTP on private LAN addresses, not an
encrypted SSH transport. Use it only on a trusted LAN or through a secure
tunnel; do not port-forward it to the public internet. Discovery uses
standard Bonjour/mDNS UDP 5353; Terminal advertises HTTP port 20300 and other
CinterForge apps advertise their own 203xx ports. After `setpass`, unauthenticated
browsers cannot use host shell operations.

### Discord tab

From any Terminal shell, type:

```text
discord "Hope AI Dev", "CinterForge Internal", "builds"
```

The command uses the existing **`discord_dev`** provider from the private
`cfdev/config.json` or `dev/config.json` (or `CINTERFORGE_CONFIG`). It must be
enabled and contain a valid bot token. The host resolves the named server and
text channel, then opens a new Discord tab in the same Terminal UI; existing
shells and games stay open. Enter sends a message; the tab displays messages
from the channel. The connector sends **as the configured Discord bot**, not
as an impersonated human account; the first argument is the requested
user/context label. Discord permissions and bot membership must allow reading
and posting in the named channel. Bot tokens never enter browser HTML/JS or
native output logs.

## 2. At a glance

| Feature | What it does | Start with |
|---|---|---|
| **Games** | WarGames/JOSHUA, the actual IF title commands, `infinitemac` and `bedrock`; classic Mac aliases remain callable directly | `games` |
| **16 interactive-fiction titles** | Story-driven text games with a bundled JavaScript Z-machine player | `stories` |
| **20 distinct public museum OS configurations** | Search and launch the existing Macintosh, NeXTSTEP and BeOS emulators | `infinitemac` / museum menus |
| **19 terminal styles** | Explore historical and modern screen aesthetics, distinct from real OS emulation | Museum / terminal styles |
| **Minecraft Bedrock** | Choose Java or Bedrock worlds, apply a world-specific CinterForge pack, inspect maps, and serve a selected world | `games` → `bedrock` → `bedrock report` |
| **Cross-platform shells** | Actual Mac, Windows and Linux sessions where supported environments are present | Native Terminal menu / Code-OSS |
| **Code-OSS (native RuntimeEnv for Server tools)** | Edit and save local projects, use integrated terminals and build tools | `code` / `code install` |
| **Application platform** | Native WebView shell plus a supervised Python/HTTP backend | Architecture |

The counts come from the checked-in catalog: the game commands, separate interactive-fiction titles, emulator configurations and visual profiles are **different lists**. A style is not a bootable emulator, and historical or third-party media may be separate from the app.

## 3. Commands and help hierarchy

The startup help and `help` use the same three permanent command groups:

```text
Commands:
  games
  play <title>

  craftmaster
  worlds
  discord
  java
  bedrock
  services
  deploy

  code
  debugger
  build <story>
  assets
  stories
  system
```

Assets and Discord remain subject to existing external capability grants; Debugger requires installed DevTools. Unavailable commands are labeled without disappearing. `stories help` describes the library and existing `story` project commands. `system <command>` invokes a native shell command, while `system devtools` exposes the existing developer tools. Ordinary native shell commands still work directly, and the older command names remain available for compatibility.

At the launch question, entering `yes` displays the **same list** as entering `games`. Entering `games` again at any time redisplays it. The catalog shows `joshua` (WarGames) first, each interactive-fiction title loaded from JSON, one `infinitemac` (searchable Macintosh, NeXTSTEP and BeOS emulator gallery), and `bedrock` (Minecraft) last. Every command shown in `games` works directly **or** after `play`: `joshua` / `play joshua`, `zork1` / `play zork1`, `infinitemac` / `play infinitemac`, and `bedrock` / `play bedrock`. Both forms use exactly the same action. Bedrock retains its own subcommands (`bedrock report` and `play bedrock report` are equivalent).

```text
help                         Main help and installed-capability commands
games                        Display the playable-games catalog
yes                          Display the same games catalog at launch
play <title>                 Optional prefix for any game command
bedrock                      Display Bedrock command help
bedrock report               Open the Minecraft worlds HTML report
bedrock packs                Open the Minecraft behavior pack gallery
devtools                     Manage or offer to install developer toolchains
code                         Open Code-OSS; code install/update manages native RuntimeEnv
debugger                     Open native WebView debugging (DevTools installation required)
```

Standalone `packs` is no longer a public Terminal command; pack browsing and selection are under `bedrock`. Native CraftMaster CLI internals are developer integration tools, not separate top-level gaming commands.

Type commands in a Terminal Session, not in a game, map or emulator text field. Sessions open in separate tabs rather than replacing the original shell.

## 4. Games and interactive fiction


![Screenshot placeholder: Game catalog and Terminal play](Images/01-games.png)

*Figure 01.03 — Game catalog and Terminal play. Capture the games list and a running Lobby text session. Screenshot pending.*


**Game #1: `joshua` (also `wargames`).** This opens the existing JOSHUA experience, including its interactive game modes and its fictional WarGames narrative. Type `joshua`, `play joshua`, or `wargames` to launch it; its interface remains separate from the shell.

**Infinite Mac and Terminal Styles gallery.** The `games` command lists the actual interactive-fiction titles individually, followed by one `infinitemac` entry, then `bedrock` last. Type `infinitemac` or `play infinitemac` to open a responsive, searchable gallery. The first section contains all 19 actual Terminal Styles with live palette thumbnails generated from their foreground, background and accent settings; clicking one opens a new Terminal session using that style. Below are distinct macOS, BeOS and NeXTSTEP sections containing the same 20 deduplicated public OS configurations used by the existing museum menus (the Lagomorph-only Quadra 650 remains separate). Search or filter by section, model, operating system or year. Click a thumbnail to launch the existing emulator in a new Session tab; returning to the gallery preserves its search state. Emulator thumbnails are lightweight representations of their operating-system families, **not** verified guest screenshots. No unverified Infinite Mac screenshot URLs are embedded. Classic Macintosh game commands such as `simcity`, `loom`, `marathon`, `princeofpersia` and `theoregontrail` remain available where the authored catalog and licensed media permit, but are not 67 separate entries in `games`.

**Interactive fiction.** Type `stories` or `games` to see the 16 short lowercase story commands. For example, `forest`, `library`, `fourofour`, `muffin`, and `muffin3` work directly or with `play` (such as `play fourofour`). The game title remains descriptive; the original story download filenames, installed data, saves, and legacy command aliases are unchanged. Depending on the title, you may need to install its authorized story content before launching it. The JavaScript Z-machine interpreter handles compatible stories and supports independently stored saved game state.

**Lagomorph.** Type `lagomorph` for the preserved special Quadra 650 experience. It uses its dedicated classic-Mac boot path, application and disk assets, Battles media and manual; it is not simply a generic terminal theme. Its guest boot and automation are separate from the normal game dispatch.

Browse the complete Game Catalog for aliases and descriptions.

## 5. The Computer History Museum: emulators versus styles


![Screenshot placeholder: Computer History Museum](Images/01-museum.png)

*Figure 01.04 — Computer History Museum. Show a running classic Macintosh and the available Terminal presentation styles. Screenshot pending.*


The configuration data describes **49 authored historical emulator records** (including duplicate system variants and the Lagomorph-only Quadra 650). The public menu deduplicates by OS family and disk: 9 Macintosh, 10 BeOS and 1 NeXTSTEP configuration and **19 visual terminal profiles**. Museum entries span early microcomputers, historical terminal designs and classic Macintosh systems, including Apple II, VT100, IBM PC, Macintosh, BeOS and NeXTSTEP references.

A **terminal style** changes the visual presentation, for example color, character columns and a period-appropriate appearance. A **real emulated system** requires an underlying emulator and, where relevant, system software or boot media. The Museum distinguishes these so a period-inspired theme is not presented as a running historical operating system. The exact selectable experiences depend on installed runtimes and available media.

## 6. Minecraft Bedrock Dedicated Server and CraftMaster


![Screenshot placeholder: CraftMaster management console](Images/01-craftmaster.png)

*Figure 01.05 — CraftMaster management console. Show the real Worlds, Java and Bedrock controls without credentials or private logs. Screenshot pending.*


CinterForge Terminal manages the official **Minecraft Bedrock Dedicated Server** and its Java-to-Bedrock conversions. The server is not shipped inside Terminal; installation requires accepting the official Minecraft EULA. One world is the **Current World** across the app. Each individual world remembers its own **Current Pack**, so switching back to a world restores that world's chosen pack.

### Discover worlds and choose a pack

```text
bedrock                         Show Bedrock command help
bedrock report                  Open the worlds report tab
bedrock packs                   Open the Minecraft behavior-pack gallery
bedrock world "Candlewood"      Set Candlewood as Current World
bedrock pack "<name>"           Select a pack for the Current World
bedrock pack none               Clear only the Current World's pack
```

The **Bedrock Report** shows available Java and Bedrock worlds with their Minecraft thumbnails and readable, sanitized world names. Its header shows Current World, Current Pack and a Start/Stop control. Each world has **Set Current**; only the built-in **Candlewood** world offers **Download** for now. Its `.mcworld` download saves a usable Bedrock export. When a Java-derived export is stale, the report identifies that state instead of presenting its older conversion as up to date.

Java worlds also show **Last Played**, **Last Updated**, conversion readiness, **Update for Bedrock**, and **Map**. Update for Bedrock is enabled when the Java save is new or has changed since its latest valid Bedrock conversion. It starts CraftMaster in a separate Terminal tab and displays real progress. Map opens the latest existing live Zoomify conversion in a separate tab without needlessly rerunning conversion. The CraftMaster map view includes those same world readiness and selection controls along its top row.

Every discovered Java save receives a `CinterForge/` subfolder **inside that world's actual Minecraft save directory**. CraftMaster stores that world's conversion assets, intermediate data, 512×512 Zoomify tiles, final `.mcworld` and associated records there rather than the disposable shared Builds tree. Original Java game data is preserved. Terminal runs a prepared copy of the Bedrock world, not the Java source directory.

The `bedrock packs` gallery uses local generated MCAddons when a valid development configuration is present, otherwise published Cloudflare beta packs. Set as Current Pack completes and verifies the archive before changing this world's selection. **Download Pack** saves a verified `.mcaddon` to the host account's Downloads folder without changing the selection, and displays the exact output path or an error. The selected addon applies to the **current world only**, coexisting with the always-separate CinterForge server communications pack. Changing worlds restores each world's own selection. Removing a pack from one world does not affect any other world.

**Using installed CinterForge items in Minecraft.** After selecting a pack, stop and restart the Bedrock server so both its resource and behavior modules are registered. Accept Minecraft's resource download when joining; the server separately loads the behavior pack. With commands/operator privileges, type `/function cinter/makechests` in the in-game chat to create chests holding all `cinter:*` items from the selected pack (27 items per chest, positioned horizontally in front of the player regardless of looking up or down). This function is generated by Terminal's **Cinter Utility Commands** behavior pack, not embedded in the downloaded `.mcaddon`. For an individual item, use the actual identifier, for example `/give @s cinter:adam 1` in Everyday Heroes. If the `/function` command is missing, inspect the Bedrock server log for `CINTER_UTILITY_READY` and verify that the behavior pack—not just the downloaded resource pack—was registered. A small `.mcaddon` may expand to a much larger installed pack because its models and animations compress efficiently.

### Start and stop

```text
bedrock start                   Start Current World with its selected pack
bedrock run                     Start Current World, even if its conversion is stale
bedrock stop                    Stop the running server
bedrock op                      List operators
bedrock op <gamertag>           Remember an operator and allowlist the player
bedrock op remove <name>        Remove an operator
bedrock allowlist               List allowed players
bedrock allowlist <name>        Allow a player
bedrock allowlist remove <name> Remove a player
bedrock properties             Show configured server/world settings
bedrock properties list        Show descriptions, defaults and allowed values
bedrock <property> "<value>"    Set a property for future launches
```

`bedrock start` **does not take a world argument**. First choose a world with `bedrock world <name>` or Set Current in the report. The active pack is always the pack stored for that specific world, not a global default. `bedrock run` and Start from the report reuse an existing valid Bedrock world even if its Java conversion is stale. Update for Bedrock remains an explicit operation. A missing or invalid conversion must be prepared before the world can run.

The server opens in its owned interactive console tab. Type supported Minecraft server commands, such as `list`, into that tab. Closing the server tab or using `bedrock stop` stops the server; closing an independent Zoomify Map tab does not. Server operators and allowlist entries are server-wide and persist when you change worlds. If a second console attaches to the existing server, it must not launch a duplicate server.

### Server and world properties


![Screenshot placeholder: World properties and live console](Images/01-world-properties.png)

*Figure 01.06 — World properties and live console. Capture the property editor and the selected world controls. Screenshot pending.*


All documented Bedrock `server.properties` settings and additional properties found in the installed package (including optional commented settings) use the same command. The installed package supplies version-specific defaults; saved settings are shared across worlds in `ServerProperties.json` in the Bedrock installation root. Existing native configuration is retained. Start or restart the server to apply saved changes. `level-name` is the existing Current World selector, not an arbitrary replacement for its unique managed save directory. `level-seed` does not regenerate existing terrain.

```text
bedrock properties
bedrock properties list
bedrock allow-cheats "true"
bedrock allow-list "false"
bedrock gamemode "creative"
bedrock force-gamemode "true"
bedrock educationFeaturesEnabled "true"
bedrock keepinventory "true"
bedrock showcoordinates "true"
bedrock educationFeaturesEnabled "inherit"
```

The native `op` and `allowlist` commands continue to manage player identities in their JSON files. Adding a player no longer automatically enables allow-list enforcement, and cheats are no longer forced at launch. To enable enforcement use `bedrock allow-list true`. `content-log-console-output-enabled` can be changed; disabling it may hide CinterForge in-world status messages.

World properties are written to the managed server copy's little-endian `level.dat` before BDS starts, never the original Java or Bedrock source save. `inherit` stops applying that global override on future launches; it does not undo earlier changes saved to a managed world. `educationFeaturesEnabled` enables Bedrock's compatible Education features (including chemistry). Camera/portfolio availability and behavior depend on the client and game version. `eduOffer` is an Education world marker, not a separate camera/portfolio switch; use `0` for ordinary Bedrock compatibility. Setting `1` can make a world incompatible with ordinary Bedrock clients. The server keeps its selected world and its own pack.

The macOS VM's IPv4 relay and guest readiness probe follow the configured ports. This does not add native IPv6 guest connectivity; setting an IPv6 port does not guarantee IPv6 reachability through the macOS relay. Inbound script debugging, if explicitly enabled, exposes its configured port; use appropriate access controls. Native server behavior still depends on the installed BDS version.

### Conversions and world storage

CraftMaster uses its existing incremental conversion and fingerprints to decide whether regions or maps need regeneration. The same readiness state appears in `bedrock report`, the map header, and the terminal's out-of-date warning. A failed conversion keeps the previously validated Bedrock output and does not mark the new conversion ready. The map viewer reuses CraftMaster's existing Zoomify tiles and live refresh; it does not generate a giant world-sized PNG.

When exporting a world, the `.mcworld` includes valid Bedrock world content. Terminal-owned state, private selection records and intermediate conversion files remain outside the exported gameplay archive.

### Publishing and installing complete Java worlds

CraftMaster owns `data/PublishedWorlds.json` in its source repository, with each approved world's name, exact Java save folder and authorized publication channels. Candlewood is approved for internal, beta and release. Terminal delegates these commands to the native host CraftMaster lifecycle:

```text
./Cinter publish world
./Cinter publish world Candlewood all
./Cinter worlds release
./Cinter setup worlds release
./Cinter setup worlds beta
./Cinter setup worlds internal
```

A publication contains the complete Java save and whatever portable `CinterForge` conversion data already exists, not only the `.mcworld`. Publish never runs CraftMaster conversion or requires a current or completed conversion. Convert explicitly before publication if desired. Setup installs the save in the platform's standard Minecraft Java saves directory and never overwrites an independently authored or locally modified save. Ordinary product Setup also checks the release world catalog before its dependency-cache early return; `CINTER_CRAFTMASTER_WORLD_CHANNEL=internal` or `beta` selects another channel. Explicit `setup worlds` installs worlds only, without rebuilding Terminal. Internal requires the private R2 credentials. Quit Java and stop Bedrock before publication or Setup. Local private packs, diagnostics, machine-specific logs and writable serving caches are not distributed.

After Setup, select the world in Terminal and start Bedrock using its existing converted archive. A newer archive is imported when necessary; no freshness gate is introduced. The live server still uses its separate runtime save. The previous standalone public `.mcworld` download fallback is no longer used to install worlds.


## 7. Real terminals on three platforms


![Screenshot placeholder: Native and guest Sessions](Images/01-sessions.png)

*Figure 01.07 — Native and guest Sessions. Show the local, Linux and Windows shell tabs on a supported host. Screenshot pending.*


CinterForge Terminal supports native platform shells and integrated developer sessions; the available options depend on the host operating system and installed support runtimes.

| Environment | Session behavior |
|---|---|
| **macOS** | Real macOS Bash/PTY is available without optional DevTools |
| **Windows** | Native Windows terminal using the packaged runtime and MSYS2 Bash where available |
| **Linux** | Real Linux shell/PTY on the Linux host |
| **Windows or Linux on a Mac** | Requires the supported guest environment and optional unified DevTools package; it never substitutes a disguised Mac shell |

The shared **Terminal** menu routes supported shell/log/Minecraft actions into Code-OSS when active, or into outer Sessions otherwise. Linux and Windows Bash are exclusively Code-OSS paths; New CinterForge Code Terminal opens/focuses the workbench. New Z-Machine Terminal works through the Code extension only; outside Code it currently reports an unknown mode.
This also applies to the plus button. The native menu can create supported terminal,
Server log or Minecraft console sessions. **Server** is a read-only Terminal tab showing the live local Python/HTTP backend log, not a new shell or a second server process. Choose **Machines → Terminals → Server · Live log** or **Terminal → New Server Log Terminal**. Its footer displays the complete log path so you can retrieve it after a failure. It must not silently launch a second Bedrock server. Type `code` to open the **Code-OSS** workbench. Native RuntimeEnv supplies Server tools, and optional DevTools supply supported Mac-hosted guest shells. Ordinary commands such as `pwd`, `ls`, `cd`, Git or a compiler belong in a real shell, not in a game/emulator text field.

### Runtime files and diagnostic logs

**Terminal → Open Logs Folder** reveals the active log directory in your file manager. You can also use the Server Log footer or open a log path directly in Code.

A Steam-installed application stores its persistent player/session data and logs in its selected Steam library, including `CinterForge/Logs/CinterForgeTerminal/`. **The standalone download does not require Steam:** without an installed Steam library it keeps user state in `~/Library/Application Support/CinterForgeTerminal/` and logs in `~/Library/Logs/CinterForgeTerminal/` on macOS. **Temporary files do not belong in `steamapps`.** On macOS, the single Colima/Lima VM disk and Docker state live under the explicitly selected workspace `Builds/CFTVM/T/` when DevTools is installed; resumable DevTools ZIP downloads and disposable shell scratch still use the user OS cache under `~/Library/Caches/CinterForgeTerminal/`. Setup/build/test use sibling `<repo>/../Builds` for VM, intermediates, temporary files and lifecycle logs. The read-only app bundle can contain a folder named `Builds` as a packaged resource layout; that is **not** a writable developer Builds directory. An installed app must not create `Builds` on ordinary launch. After explicit consent to `devtools install`, it shows and creates the selected workspace `Builds` folder, installs the unified SDK at `Builds/Toolchains/`, and remembers the destination. The installed application reuses the shared workspace VM and does not create a second copy; runtime logs use Steam when installed through Steam, otherwise the OS user log directory.

In repository development mode—when using `./Cinter` or an explicit repository/VS Code development launch—the **sibling `Builds`** holds development logs, caches and toolchains. The live Server tab reports the log path chosen for its own launch context. This distinction is based on how Terminal was launched, not whether VS Code happens to be open elsewhere.

## 8. Code-OSS: edit, save and build projects


![Screenshot placeholder: CinterForge Code workbench](Images/01-code.png)

*Figure 01.08 — CinterForge Code workbench. Show semantic Story Explorer, visualizer and source tab. Screenshot pending.*


1. Type `code` in a Terminal Session. Use `code install` or `code update` for the verified native RuntimeEnv required by Server tooling. Optional DevTools are a separate installation for guest shells and debugging. Configure both Story folders first; see the authoring guide below. Code cannot open until both folders are selected and the starter initialization succeeds.
2. For Story projects, use **Story → Open…**, **Open Recent**, or **New Project…**. For general development, use **CinterForge: Open Local Folder…** or **CinterForge: Open Local Workspace…** in the Command Palette.
3. Browse, edit and save files with the host account's normal filesystem permissions. Use the Code-OSS status-bar theme control to switch **Dark** (default) / **Light**; your choice is remembered.
4. The workbench starts its integrated terminal tabs: on macOS **Mac, Server Log, Linux, Windows**; on Windows/Linux **Current Platform, Server Log**. All real shells start in the selected workspace directory. Server Log is read-only; Mac-hosted guest shells require the optional DevTools runtime.
5. Click the **CinterForge logo** in the Code-OSS activity bar to toggle full-workbench mode. Full mode explicitly hides the surrounding Terminal tabs, bottom status/footer and HTML menu row on all platforms; clicking the same logo restores them without stopping any shell or reloading Code-OSS. In normal mode, both native and HTML application menus are visible on macOS. The optional `htmlmenus show|hide|toggle` development command controls the HTML application menu row.

Log paths printed in the **Server Log** or other integrated terminals can be opened directly in a Code-OSS editor by clicking their absolute-path links. This is a read-only view for files outside the selected workspace. In Explorer, an editor tab, or the editor context menu, choose **CinterForge: Reveal in Host File Manager** to open the actual containing folder in Finder (macOS), Explorer (Windows), or the Linux file manager. **CinterForge: Open Host Log or File…** also accepts an absolute host path. Paths must belong to the selected workspace or the existing developer/installed Logs directory. On a remote connection, file-manager reveal occurs on the **host** machine, not the browsing client.

When your open folder is the `CinterForgeTerminal` source repository, its own **`Cinter`** lifecycle is available from the real developer shell. On macOS, the supported producer can build macOS, Windows and Linux releases; target-native GUI acceptance is a separate target-platform concern, not proof supplied by cross-compiling.

### Story authoring: first launch and daily workflow



**Current Story workspace.** Select Story for Inform; World for the Website Home (currency and world properties); Layout for the spatial visualizer; People, Places and Things for the shared Website galleries and entity profiles; Walkthrough and Validation for Layout path overlays. Website is a browser rooted at `Site/`. `World` and `Website/index.html` show the same page after the Website is built. Use Source or the ordinary file explorer to edit underlying files. Atlas remains available from **View Atlas**, independent of World. The path overlays do not require a generated map or bound world.

The portable Lobby and semantic workspace implementation await installed UI and live post-migration acceptance. Earlier Java and Bedrock gameplay was accepted; the new packaging and UI are not yet certified.

#### 1. Choose your local libraries


![Screenshot placeholder: Choose Projects and Assets](Images/01-folders.png)

*Figure 01.09 — Choose Projects and Assets. Capture first-run folder selection using example paths. Screenshot pending.*


Open **Story → Projects Folder…** and **Story → Assets Folder…**. Select two existing, separate, non-nested directories. For example, create two empty folders in your Documents folder using Finder or Explorer, or select the existing CinterForge library folders if you already have them. You can also use the corresponding commands:

```text
story folders projects
story folders assets
```

Pass an absolute path in quotes to set it directly. All other Story menu items are disabled until both folders are accessible. If you enter `code` first, Terminal requests whichever folders are missing. Canceling a picker prevents entry to Code. No remote account is needed for this local setup.

The bundled example is **CraftMaster University (CraftU)**. At first Code entry, each folder is checked independently. An empty Projects folder receives the bundled CraftU project. An empty Assets folder receives only the packaged CraftU dependencies. A nonempty folder is left untouched, even if it has no usable Story or is missing a required asset. Finder/archive metadata is ignored for the emptiness check. Do not empty an established library merely to reinstall the example. If the starter archive is missing, an empty library cannot be initialized; obtain an application package with the complete starter.

Code selects the last remembered valid Story; otherwise CraftU if available; otherwise the first available Story alphabetically. If none exists, use New or select a different Projects folder. Open Recent remembers up to five distinct projects, newest first. A new launch restores the active session and last selected Story. The first-ever launch starts in Terminal.

#### 2. Create or open a Story


![Screenshot placeholder: Open an existing Story](Images/01-open-story.png)

*Figure 01.10 — Open an existing Story. Show the configured Projects root and the Lobby selected. Screenshot pending.*


Choose **Story → New Project…**, then enter a name such as `My Adventure`. The app creates `STORY-My-Adventure` in Projects and opens it in Code. Names support letters A–Z, digits, spaces, hyphens and underscores; use a maximum of 80 characters and begin with a letter or number. Spaces become hyphens in the directory name. Existing names are never overwritten, including case-only variants.

| Story menu | Terminal equivalent | Behavior |
|---|---|---|
| New Project… | `story new "My Adventure"` | Creates and opens project |
| Open… | `story open "My Adventure"` | Opens existing project |
| Open Recent | `story recent` / `story recent 1` | Lists / opens the five most recent |
| Close | `story close` | Closes current Story |
| Bind World… | `story bind [world]` | Select and remember a local Java save |
| Build | `story build` | Enabled when the project contains an Inform 7 `.ni` file; select the maintained Inform source |
| Publish | `story publish beta` (or `internal` / `release`) | Publish the complete generated Site with its embedded Game |
| Projects Folder… | `story folders projects` | Folder selection |
| Assets Folder… | `story folders assets` | Folder selection |

`story open` prompts for a name or absolute project path. `story new` without a name prompts for one. Save edits before switching projects, particularly when operating from a separate Terminal shell.

To associate the current Story with an existing Minecraft Java save, choose **Story → Bind World…** or type `story bind`. Select a listed name or supply the absolute save folder path. You can also type `story bind "My Java World"`. Terminal uses the packaged CraftMaster Java inventory, and remembers the binding separately for each local Story. Reopening the dialog shows the current binding. Binding does not change the save or the project, start Minecraft, construct anything, or publish the association to a server.

#### 3. Edit the project files

A Story project is its entire folder. The semantic Story Explorer is the primary authoring interface; the conventional file browser and Source tabs provide access to the underlying files. The Inform inspector is a read-only view of source semantics. In the organized format, Source contains five authoring folders. Generated outputs are its siblings:

```text
STORY-My-Adventure/
    Source/
        Code/          # Inform project, JavaScript, Dialogue
        Media/         # People, Places, Things, original media
        Minecraft/     # Java Data, Java Resources, Bedrock Data, Bedrock Resources
        Story/         # world.json and other Story catalogs
        UI/            # Dialogs, GameTheme, WebsiteTheme
    Intermediates/     # generated compiler/model/validation data
    Game/              # generated playable game
    Site/              # generated interactive website
```

Only authored files in `Source/` are necessary to regenerate an organized project. Earlier flat `Source/` and legacy `Data/` projects remain readable; do not mix organized and flat catalogs. In an organized project, `world.source` and `validation.source` are project-relative, while catalog media references are relative to `Source/` (for example `Media/People/cinter/entity.json`). Entity-local assets remain relative to the entity definition. `Intermediates/`, `Game/` and `Site/` are generated outputs. The planned loaded Card exporter is a later feature, not part of this layout change.

| File | Purpose |
|---|---|
| `Source/Code/<project>.inform/Source/story.ni` | Inform narrative, rooms, objects and rules |
| `Source/Code/<project>.inform/Settings.plist`, `uuid.txt` | Desktop Inform settings and persistent project identity |
| `Source/Story/world.json` | Story identity and logical starting location |
| `Source/Story/places.json` | Authored place metadata overlay, linked to Inform by stable location IDs |
| `Source/Story/people.json` | Authored character metadata/asset overlay, linked by stable character IDs |
| `Source/Story/things.json` | Authored item/asset metadata overlay, linked by stable thing IDs |
| `Source/Story/layout.json` | Physical Minecraft coordinates, fills, grids and asset references |
| `Source/Story/walkthrough.json` | Interactive fiction command sequence |
| `Source/Story/map.json` | IF map overrides, not physical construction |
| `Source/Story/validation.json` | Authored validation cases and expected outcomes |
| `Source/UI/WebsiteTheme/`, `Source/UI/GameTheme/` | Authored presentation and media |
| `Source/Story/website.json` | Site title, labels, artwork and optional audio reference |
| `Source/Code/Dialogue/` | Shared and character-specific authored RiveScript and knowledge data |
| `Source/Media/Sounds/Welcome.mp3` | Optional world soundtrack for Site and Atlas |

The shipped **Let’s All Go to the Lobby** project demonstrates six achievement entities, two one-coin purchases, one initial point and a six-point win. Open that supplied project for the tutorial. New Project creates a separate starter; older generated starters can differ. The Lobby includes its flatland layout, Site artwork, walkthrough and soundtrack. Native gameplay and the future personal Collection access are distinct features.

#### 4. Preview your work


![Screenshot placeholder: Preview and Source](Images/01-preview.png)

*Figure 01.11 — Preview and Source. Show a Person profile and its editable entity.json. Screenshot pending.*


**Story binding inspector:** Open `story.ni` and select **CinterForge: Preview File**. Nine tabs show the relationships between story and authored data, plus generated behavior:

| Tab | JSON authority / output | Inspect |
|---|---|---|
| People | `Source/Story/people.json` | Stable identity, placement and asset reference. |
| Places | `Source/Story/places.json` | Stable room, exits, `map.json`, `layout.json`, structure reference. |
| Things | `Source/Story/things.json` | Stable object, containment, physical placement and item asset. |
| Actions | `Intermediates/actions.json` | Grammar and bounded native action representation. |
| Rules | `Intermediates/rules.json` | Source-linked rule phases, conditions and effects. |
| Scenes | `Intermediates/scenes.json` | Scene begin/end predicates and transitions. |
| Scoring | `Intermediates/scoring.json` | Maximum score, score-changing and ending rules. |
| Walkthrough | `Source/Story/walkthrough.json` | Inform tests, authored command sequence and static command recognition. |
| World | `Source/Story/world.json` | Source, start, score, optional currency and Build evidence. |

Filter by name, ID or status. Select a declaration to jump to Inform; select a file-linked status to open the corresponding JSON. Unsaved source and overlay changes refresh the inspector. Linked means a checked source/catalog or file relationship, not proof that gameplay works. Unverified, missing, conflicting, unspecified, JSON-only and not-required entries remain distinct. A project may legitimately contain nonphysical or external-only entities. Do not invent bindings based on display names or compiled object numbers. Older catalog names (`characters`, `rooms`, `objects`) are inspected but not silently migrated. The four generated files are read-only projections of `native_game.json` and are sealed during Build. They are not additional authored rules.

**Layout:** Open `layout.json` using Preview File. The left pane shows the entire world plan (XZ); the right pane displays an isolated elevation of only the selected placement. Select a record to highlight its bounds, anchor and orientation. Drag and zoom to inspect physical geometry, and edit coordinates in the JSON. Binding reconciliation belongs in the Story inspector.

The configured Assets folder is mounted as a workspace root alongside the current Story. The **Documentation** root displays the packaged Markdown manuals read-only. On first entry to Code, the User Manual opens in rendered Markdown preview; subsequent launches restore the saved session. Documentation is accessible offline and its relative links open other guides. The combined CinterForge Documentation.pdf in your Projects root is replaced when the packaged handbook changes. Edit the authored Markdown in the Terminal repository, not the generated PDF.

Use **CinterForge: Preview File** from Explorer or the editor title for a separate, format-aware editor pane. SVG/PNG/JPEG/WebP/GIF use the image viewer; glTF/GLB use Babylon; `.schem` has Top, Front, Right and interactive 3D with a scrolling material legend; DOCX uses local docx-preview/JSZip; JSON uses read-only vanilla-jsoneditor tree/table/search (except the specialized layout viewer); CSV/TSV/TAB use Jspreadsheet CE. Markdown uses the built-in Code-OSS renderer with a local formatted pane; use the CinterForge preview command instead of the upstream webview. The pane supports headings, lists, code, tables, workspace document links and supported local images. Remote images and active HTML are restricted. `.rive` files have syntax coloring and an actual conversation preview with reset and memory. HTML, Website and Play use the isolated local browser with Back, Forward, Refresh and Open externally, including script/WASM execution within the preview scope. Public/live API operations remain outside that offline scope. To explore the generated website, open `Site/index.html`; the generic People, Places and Things directories link to individual profiles, the world map, model viewer and portfolio. Select Talk on a person profile to converse with the character. PDF uses local PDF.js; MP3/OGG use native WebView codecs; PFF and ZFY use the existing Zoomify renderer. Binary reads are bounded and larger files are chunked. Text files remain editable. See [Story Visualizers](05%20-%20Story%20Visualizers.md) for styling and dependencies.

CSV, TSV and TAB files open in a Jspreadsheet Community Edition spreadsheet tab. Use **Save** in the grid (or Ctrl/Cmd+S while focused in it) to write UTF-8 data to the original file; **Reload** discards pending edits after confirmation. Use Open With to choose the ordinary text editor. Row 1 remains editable as data; the grid does not evaluate formulas in asset inventories. Generic JSON uses the dedicated read-only tree/table viewer; edit original JSON in the text editor. The layout file keeps its specialized preview. No Excel/ODS editing is claimed: binary workbook import and lossless write-back need additional libraries. The grid preserves unchanged file bytes; edited CSV/TSV quoting may be normalized. Save before quitting, switching projects, building or uploading: use the grid’s Save command for spreadsheet changes. Jspreadsheet CE, jSuites and Formula Basic are pinned and acquired in Setup, staged with their notices, and used offline.

#### 5. Build and play


![Screenshot placeholder: Build and Play](Images/01-build-play.png)

*Figure 01.12 — Build and Play. Show the actual build output and the completed game. Screenshot pending.*


Build is enabled when a Story has an Inform 7 `.ni` source and both libraries are configured. Save edits first, choose **Story → Build**, and follow the streamed compiler output. Build validates Inform, extracts the native model and generates `Intermediates/`, `Game/` and `Site/`. The playable Glulx reference uses Glulxe, independently of the native CinterForge game engine. Legacy compiled-only games use their existing interpreter.

Select **Build and Play** to run the generated game in Terminal. The same source defines gameplay in Minecraft. Construction and deployment of a world are explicit operations; compiling a story alone does not alter an existing world.

Open `Site/index.html` to inspect the generic website. Select **Play Game** to play the standalone game within the Site, and use the world music player when the project supplies audio. Every person, place and thing has a detail page. Use `Source/UI/WebsiteTheme/` to customize the shared templates, styles and media. Each person has one portrait binding shared by the website, Talk, Minecraft conversation/trading dialog and Companion. The portrait may refer to an existing asset or a project-owned image. Site output includes readable HTML, CSS, JavaScript and JSON; edit the authored theme rather than the generated files.

#### 6. Services and publishing


![Screenshot placeholder: Services and publishing](Images/01-publish.png)

*Figure 01.13 — Services and publishing. Show provider selection and publication controls without credentials. Screenshot pending.*


To publish a Story website, build and test the Story, then choose **Story → Publish → Beta** (or Internal / Release) or enter `story publish beta` (or `internal` / `release`) with that Story open. Terminal uses the Server-owned publication service in RuntimeEnv and the existing Cloudflare credentials. The complete generated `Site/` replaces the public story at the channel’s Site URL (`interactive-fiction/sites/beta/<STORY-id>/index.html` for Beta), including its embedded `Game/`, music and public media. The operation reports its final URL. Authored `Source/` and `Intermediates/` are not uploaded; no separate Game is published. A changed Inform source requires another Build. Native Minecraft coverage is independent of reference Game publication. Hosted Talk requires a connected conversation service; publishing static files alone does not deploy one. CraftMaster world publication and the application lifecycle are separate operations.

Each channel has a separate Content Catalog: Internal at `https://cdn-dev.ucreg.io/index.html`, Beta at `https://cinterforge.ucreg.io/beta/index.html`, and Release at `https://cinterforge.ucreg.io/index.html`. Games register only after Site publication; Assets and Packs open the galleries in the channel's published Assets index, and Worlds reads the channel's CraftMaster world catalog. **Story → Unpublish → Beta** (or Internal / Release), or `story unpublish beta`, removes only that channel's public Site and Games entry, not authored inputs or Minecraft world data.

Configure Cloudflare and a Linux hosting provider through **Services → Configure**. Choose the download source and upload destinations, then transfer Assets, Stories or Worlds, or select the aggregate transfer. Deploy to the selected servers to publish your content. Upload makes the local content authoritative; download uses the selected remote revision. Check the transfer result and open the live Site and game to verify the published revision.

| Services operation | Purpose |
|---|---|
| Import Asset | Add a source asset to the shared library. |
| Download / Upload | Synchronize selected libraries or all libraries. |
| Download Source / Upload Destinations | Select configured channels or servers. |
| Configure | Manage provider credentials and servers. |
| Deploy | Deploy the selected accepted world and website. |

Use CraftMaster and Atlas to inspect and administer Java and Bedrock worlds. Construct the selected world explicitly using its Minecraft commands (for example, `cinter:construct_craftu` with an origin for CraftU). Publishing replaces the selected content revision, not unrelated projects or authored sources.

#### 7. Troubleshooting authoring

- Story menu disabled: verify both chosen folders exist and are writable.
- Code will not open: finish both folder pickers; verify the starter archive if either library is empty; verify native RuntimeEnv with `code status` and install/update it if needed; install optional DevTools only for guest/debugger features.
- CraftU not listed: a nonempty Projects folder is intentionally not seeded. Open another project or choose a genuinely empty folder for the starter.
- Missing structures: verify the exact `Assets/...` relative reference and asset file. A partial starter is not a valid release. Do not change your existing folder to force an install.
- Build fails: check the selected Inform source, compiler diagnostics, library permissions and validation expectations. Fix the authored input and rebuild.

### Relaunch after a build

The shared **File → Relaunch CinterForge Terminal** action ends the current
native application and managed HTTP server, then launches the installed
executable again, after port 20300 has been released. The application restores
the selected outer CinterForge session and its non-game terminal/computer tabs.
Code-OSS retains its saved theme and local folder/workspace; integrated shells
are opened again in that workspace, rather than attempting to resurrect
terminated shell processes or Bedrock VMs. Use the existing explicit
`./Cinter` lifecycle inside an integrated shell to build, test, stage or publish;
relaunch itself does not perform any lifecycle phase.

### Building the Terminal itself

```sh
./Cinter status all
./Cinter setup all
./Cinter build all
./Cinter stage all
./Cinter test mac
./Cinter all all
```

`./Cinter all all` runs **Setup → Build → Stage → Test** and **never publishes**. On Windows, the source repository provides a `Cinter.cmd` entry point. Setup handles prerequisites and preflight checks; Test invokes automated regressions and release integrity checks without launching the native GUI; interactive launch acceptance belongs to the later DevTools phase. Persistent results are saved to sibling `Builds/Logs/CinterForgeTerminal/Lifecycle/`. You should not need to perform a collection of manual preflight commands in addition to the lifecycle.

## 9. Optional DevTools

The three applications are lightweight compared with the **one optional unified DevTools package** containing managed development tools across macOS, Windows and Linux. Where an additional guest/development environment needs it, Terminal presents the advertised download size, installation path and explicit confirmation. It verifies content and tool versions rather than treating extraction alone as success.

In an authorized developer shell, the documented command family is:

| Command | What happens |
|---|---|
| `devtools list` | Inspect tools and their availability by platform |
| `devtools install <path/to/source>` | Select the Source folder, create/update shared `Builds/Toolchains` (or adopt Setup-verified tools) |
| `devtools update` | Update the selected toolchains from the Cloudflare manifest, reusing unchanged files |
| `devtools uninstall` | Remove only manifest-owned toolchain files |
| `devtools version` / `devtools report` / `devtools help` | Inspect the shared installation and command syntax |
| `devtools uninstall` | Remove only the confirmed managed optional toolchain |
| `devtools report` | Produce a detailed tool/version report under `Builds/Logs/CinterForgeTerminal/` |

The package is not required merely to browse or play games, inspect worlds, select packs, or run the Bedrock report. `code` is listed independently; `debugger` is conditional on verified DevTools. For details, see [Developer Tooling](Developer/08%20-%20Developer%20Tooling.md).

## 10. Cloudflare downloads and updates

The README download section has a platform-specific ZIP link for macOS, Windows and Linux, plus a link to a **release manifest** with checksums and the optional DevTools archive. It is managed by the repository's publishing code. When a verified public release finishes uploading and the public URLs check successfully, the README's managed download links are refreshed. The publisher does not automatically push commits to GitHub.

For maintainers, release publishing is explicit:

```sh
./Cinter publish cfterminal release
./Cinter verify public
```

Cloudflare R2/CDN distributes the public release archives. Separately authorized private development and original-source material stays in its configured private bucket; public download URLs do not expose publisher credentials.

## 11. Build your own applications on this foundation

For contributors and integrators, Terminal is more than a UI. Its reusable architecture includes:

- A **native WebView app shell** across macOS (WKWebView), Windows (WebView2) and Linux (WebKitGTK).
- An **authenticated loopback HTTP service** exposing purpose-specific APIs to the UI.
- A **customizable Python service/backend** that supervises supported operations and sessions.
- Native **C++ Host** services, process/PTY management and a JavaScript-native bridge.
- A supported public `./Cinter` lifecycle and a linkable `CinterForgePythonHost` library with stable `cph_*` C ABI.
- Cloudflare release publication, versioned manifests and verified downloads.

Use the Architecture, Integrating the Host, and Build and Release guides when developing an application on the foundation. Native capabilities are explicitly authorized; an arbitrary remote web page does not acquire workstation-wide file or process control.

## 12. Tips and troubleshooting

**A game isn't starting:** Check the game name in `games`, or search for the emulator profile in `infinitemac`; verify permitted game media is available, and look for in-app error messages. A style preview is not equivalent to an installed emulator.

**`minecraft` reports no server:** Select a world with `bedrock world "<name>"`, then use `bedrock start`. A second console cannot attach to a server that is stopped.

**A Windows/Linux shell is unavailable on macOS:** The real guest environment or optional DevTools may be missing. Follow the in-app install flow if offered; Terminal will not fake the platform shell.

**A build fails:** Rerun the appropriate `./Cinter` lifecycle command. Prerequisite checks occur during Setup; detailed PASS/FAIL transcripts and structured summaries remain under sibling `Builds/Logs/CinterForgeTerminal/Lifecycle/`. For an installed application failure, open the read-only Server tab; logs are in the selected Steam library for Steam installs or `~/Library/Logs/CinterForgeTerminal/` for standalone macOS downloads.

**Security or content:** The official Bedrock server and third-party games, operating systems and images have their own licenses and access requirements. Control routes require the Terminal authorization policy; before `setpass`, the LAN interface is open on the private LAN. Do not expose it to the public Internet.

## LAN Web Services (Bonjour)

CinterForge Terminal serves its normal interactive Web UI at `http://<host-IP>:20300/`
while the app is running. Open **Machines → LAN** in the HTML or native macOS menu to browse the suite's available web servers.
Each discovered service advertises its own IP and port using HTTP/DNS-SD
(`_http._tcp.local.`), so other products appear alongside Terminal: Converter
20310, OS 20320, WebApp 20380 and additional CinterForge services on ports
20300–20399. You can also enter a private LAN IP with an optional port.
Selecting any service opens a new native window (or a new browser tab) without
disturbing the current Terminal. Other Terminals require the host's configured LAN username and password; after login, shell and build commands execute on the **remote host**.
Bonjour uses multicast UDP 5353, not port 20301. On macOS, allow Local Network
access when asked. HTTP is unencrypted; do not expose these development ports to
the public Internet.

## More information

Games and Experiences · Architecture · [Developer Tooling](Developer/08%20-%20Developer%20Tooling.md) · Build and Release · Contributing

## CinterForgeTerminal inside classic Macintosh emulators

After `./Cinter all 68k publish beta` uploads the staged
`CinterForgeTerminal.68k.img` application disk, **only System 7.1 and Mac OS
7.6** ordinary Infinite Mac Sessions mount that disposable
volume beside the guest system disk and supported **Infinite HD**. The
Lagomorph-specific Quadra 650 session retains its separate disk and is not
changed; normal Mac OS 7.6 game sessions still mount the CinterForge Terminal disk. The
original macOS, Windows and Linux Terminal Session UI, startup words and
commands are unchanged. This additional interface exists **inside the
emulated classic Mac** only, and uses classic Macintosh windows, menus,
scrollbars and monochrome controls rather than a modern black terminal skin.

In Finder, open **CinterForge Terminal** and double-click **CinterForge Terminal**.
`games` lists applications actually detected on Infinite HD; `games report`
opens its Game Card browser in an independent Macintosh window. Cards contain
real Finder application icons and names, not alphabetical placeholders.
`play "name"` or `"name"` launches an exact application name. The Games Report
window can be closed without closing the terminal window.

The Games Report displays exactly five Game Cards per row. Cards stretch
horizontally to fill the window's content width as you resize it; their icons,
labels and Open regions stay aligned with their clickable bounds.

**Games Launcher** is a separate, screenshot-friendly Finder-style icon view.
Choose **Games → Games Launcher**, press Command-L, or type `games launcher`
inside the 68K Terminal. On System 7.1 it uses exactly 8 columns by 8 rows
(50 available game entries, remaining cells blank); on Mac OS 7.6 it uses
6 columns by 6 rows (32 entries, remaining cells blank). Each cell contains
an actual application icon from the mounted Infinite HD and its Finder name
beneath it. Click a populated cell once to launch that application's real
FSSpec with the existing Process Manager launcher. It does not replace
Games Report, open during startup, export images, or change the host emulator.

The discovered native list contains only `APPL` executables that match the
curated, OS-specific game assignments in Game Catalog.
This currently means up to 50 scanned entries on System 7.1 and 32 on Mac OS
7.6, counting duplicates/versions. Loom PPC is excluded. Editors, helpers,
installers, documentation, unknown APPLs and games assigned to **another OS**
are excluded from both the Terminal list and Games Report. Copy/export and
`play`/`Game.txt` launch resolution use that same per-OS catalog. These OS
assignments are recommendations. The Mac OS
of this already-running Macintosh does not change when you type `play`; it
launches the game in this guest. For the separately exposed host Terminal
classic-Mac game commands, the authored game catalog chooses an existing
historical Macintosh emulator profile (System 7.1, Mac OS 7.6,
or Mac OS X 10.3, as applicable) before boot. These choices can be changed,
not evidence the game has been successfully launched.

For manual discovery, open `Game.txt` in SimpleText, enter an application's
Finder name on one line, and Save. Choose **Games → Run Game.txt** to try it
without rebooting the machine. The Terminal stays resident after an explicit game launch; no game
automatically launches when the emulator boots. If a match
is missing or ambiguous, the Terminal reports the issue. These changes are
writable only within that emulator session; the Cloudflare master is immutable.
If the CinterForge volume is absent, use
`./Cinter publish cfterminal 68k beta` after Build/Stage and confirm the
application CDN permits ranged requests and Infinite Mac CORS.


### World map web service

Terminal serves its available Java world maps on port 20331 independently of the active Bedrock server. CraftMaster owns the Admin Console on port 20330. Open `http://server:20331/` for the inventory or `http://server:20331/Candlewood` for a world. Use **Update map** to request an incremental conversion; this does not restart the running Bedrock server. The map follows Terminal’s LAN access and `setpass` login policy. On trusted networks configure `CINTER_MAP_TLS_CERT` and `CINTER_MAP_TLS_KEY` before starting Terminal to enable HTTPS with a certificate trusted for the server hostname. Do not expose the service to the Internet without authentication.

The People and Places panels use the saved Java player and village POIs. Unnamed villages use a nearby matching welcome/town/village sign within their bounds or a stable generated name. Selecting a marker animates to its location; the clickable PiP overview shows the viewport. Escape fits the map. Edit a village name or a marker color to save the annotation with the world. Java players are numbered persistently; unknown names and unavailable skins are not invented. Bedrock-only player tracking is not yet supported. Hover to inspect X/Y/Z and double-click to copy `tp @s X Y Z` with Y one block above the signed terrain depth (current dimension; not a safe-landing check). Missing elevation requires a map update.
