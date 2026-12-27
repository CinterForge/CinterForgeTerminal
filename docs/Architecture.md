# Architecture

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

### Integrated WebApp and Converter (target and current gap)

`cinterforge_website` owns the combined Hugo lifecycle (`./Cinter setup/build/stage/test/all web` as separate commands), consuming CinterForgeWebApp. Converter owns Conversion Queue and Asset Search; the current frontend producer is `./CC build web` from Converter. The standard `./Cinter` Converter lifecycle and automatic WebApp consumption are planned, not delivered: current tests explicitly exclude the Converter vendor artifact and sibling build. Plugins invokes only Converter `setup-databases`, `databases`, `test-databases`; it does not build the frontend or native engine. Restore integration and acceptance before exposing the workspace. Target loopback Converter service: 20340, shared RuntimeEnv, native job/progress/cancel/error plumbing. Voxel owns Assets Report, Blockify, Assets commands and Terrain Atelier. Reuse local pinned Babylon, not CDN copies. Converter must consume independently installed provider indexes rather than bundle a unified search DB. Legacy CreativeSuite output paths and native packaging still need migration. No installed app writes into developer Builds.

Current assigned ports: Terminal 20300, Linux desktop HTTP 20301, Windows desktop HTTP 20302, Terminal WS 20303, CraftMaster 20330, Converter target 20340, WebApp 20380. Older port lists are historical.

CinterForge Terminal is **one native product with existing Session tabs**, typed game commands, a Code-OSS workbench, and a reusable cross-platform native Host. A game is launched from a normal shell Session by its registered name, without a separate Game-mode menu. Platform Bash and development work also have Code-OSS integrated terminals.

```mermaid
flowchart TB
    Native[Native CinterForge Terminal — WKWebView / WebView2 / WebKitGTK]
    Menu[Native system menus — installed terminal capabilities]
    Game[WarGames/JOSHUA — typed game #1]
    Mine[Minecraft Terminal — live Bedrock console]
    Code[Code-OSS — local folders and persistent workspaces]
    Mac[Mac PTY shell]
    Win[Windows shell / MSYS2 Bash]
    Lin[Linux PTY shell]
    Play[Infinite Mac, Z-machine, Lagomorph, other games]
    Server[LinuxKit / Bedrock LAN relay]
    Host[CinterForgePythonHost / cph_* / ./Cinter host]
    Native --> Menu
    Native --> Mac
    Mac -->|wargames| Game
    Menu --> Mine
    Menu --> Code
    Game --> Play
    Game -->|code| Code
    Game -->|minecraft| Mine
    Game -->|bedrock controls| Server
    Mine -->|attach, do not duplicate| Server
    Code --> Mac
    Code --> Win
    Code --> Lin
    Native --> Host
    Host --> Server
    Host --> Code
```

## Minecraft ownership

- **CraftMaster** owns conversion, world management and portable report resources, server acquisition, Java hosting and the standalone Minecraft service.
- **CinterForgeServer** owns shared hosted runtime and portable execution environments.
- **Terminal** owns desktop commands, native console sessions, UI integration and the existing platform launch infrastructure. It packages the verified CraftMaster Stage rather than maintaining another copy of the report or lifecycle controller. Its desktop report uses the same world cards and per-world pack data, with independent Java and Bedrock console controls. Conversion refuses a source currently being served by its own Java console. The separate standalone CraftMaster service is not started merely to open the desktop report.

## Terminal Session backends and typed games

| Mode | Entry point | Responsibility |
|---|---|---|
| **WarGames / JOSHUA** | Type `wargames` in a shell Session | The original JOSHUA application is game #1 of the 68-game list and opens in a new Session tab; there is no Game-mode menu option. |
| **Minecraft** | `minecraft`; native **New Minecraft Terminal** | A live, reconnectable, interactive console attached to the **existing running** managed Bedrock server. Does not silently create another server. |
| **Mac** | Native **New Mac Bash** Session (unlimited); Code-OSS Mac shell | Real macOS POSIX PTY. Mac shells do not require DevTools. |
| **Win** | Code-OSS **Open Windows Bash** only (one integrated terminal) | Real guest MSYS2 Bash under Wine, never a Session Bash tab. |
| **Linux** | Code-OSS **Open Linux Bash** only (one integrated terminal) | Real managed Linux Bash, never a Session Bash tab. |

**Native launch / DevTools readiness.** Without verified DevTools the normal Mac Bash
Session appears immediately. With DevTools, a lightweight **Initializing DevTools...**
splash is the only initial WebView page while the app-owned supervisor starts
Colima and verifies both Linux and Windows Bash guests. It does not provision
or download anything and does not create guest Session tabs. Success opens the
normal Mac Bash Session; failure or an unresponsive supervisor also opens Mac
Bash with the error retained in the Server log. One failing guest does not
invalidate a verified other guest: the Linux Code-OSS Bash can stay operational
when Wine/MSYS2 Windows Bash fails. The splash is bounded and never blocks
local Mac Bash indefinitely. Completing an explicitly authorized DevTools
installation requests one native app relaunch to enter the same startup check;
the installer never spins up another VM in its own PTY. All Bash shells identify
the real interactive user, host and working directory in the prompt.

The default Code-OSS terminal layout on macOS is **Mac Bash + Server Log**, plus **one Linux and one Windows Bash only when verified DevTools is installed**; Windows and Linux app builds start with **one native terminal only**. A missing platform environment is reported and can be provisioned through the documented toolchain flow; it is never simulated or silently labeled "installed." Mac Bash and Launcher requests create or focus Sessions in the **existing app window**, not new application windows. Windows/Linux Bash exist only inside Code-OSS and each reopens/focuses its single integrated terminal. Typing a game name opens the relevant existing game/player in a new Session rather than a separate app window. **Mac Bash uses the native PTY directly and never requires DevTools.** Selecting Win/Linux Bash on macOS checks the separately installed unified DevTools receipt, offers explicit opt-in download with actual size, installation destination and progress only if absent, and connects a real guest shell from that SDK; it never uses a relabeled Mac Bash. The terminal-owned runtime VM is separate from the managed Setup VMs.

## LAN remote development and Discord

One Terminal-owned Python HTTP server serves the Terminal UI and APIs
on **20300**. The same runtime owner serves the Linux desktop webpage on
**20301** and the Windows desktop webpage on **20302**. The browser connects
using three dedicated WebSockets: **20303** for Terminal PTYs, **20304** for
Linux VNC, and **20305** for Windows VNC. HTTP pages and WebSocket listeners
bind to publicly accessible interfaces, retaining the existing optional
`setpass` login. Guest noVNC bridges retain the existing Docker-internal
6080/6081 and host-forwarded 20601/20602 paths, without adding any VMs or
containers. Staged Linux and Windows GUI app processes use distinct, dynamically
assigned guest-local HTTP ports, not the parent service's 20300.
Its local native WebView uses loopback and
the existing per-process token; remote browsers have an additional session
cookie and the same per-origin API token. There is no separate remote-only UI,
backend, proxy, or fake shell.

**Bonjour/DNS-SD** over multicast UDP 5353 advertises the existing Terminal
HTTP server on **20300**, as `_http._tcp.local.`. The shared Host implementation
`CinterZeroconf` publishes PTR, SRV, TXT and A records (actual LAN IP and port),
with TXT `suite=cinterforge`, `app=terminal`, `path=/`. Every CinterForge
consumer browses `_http._tcp.local.` and lists qualifying service records,
not just other Terminals. The common CinterForge HTTP port namespace is
**20300–20399**: Terminal **20300**, Converter **20310**, OS **20320**, and
WebApp **20380**. Other apps advertise their **actual listener** using the
same DNS-SD type and TXT keys; only services that publish these records can
appear. No custom 20301 discovery listener or central registry is needed.
Other products can use the exported Host `czc_publish_txt` C ABI or the existing
`cinter-zeroconf --publish --app converter --name "CinterForge Converter" --port 20310`
command, running for the lifetime of their actual HTTP listener.

The Terminal native File menu and HTML LAN dropdown show the discovered
CinterForge services and open their advertised HTTP URLs in independent native
windows (or ordinary browser tabs), preserving the active local Terminal.
Connecting to a Terminal provides its existing remote development login and
host PTY/ConPTY sessions. The HTTP listener accepts LAN Host headers and mDNS
aliases; it does not use the Host header as authentication. The existing remote
login still applies to non-loopback requests. HTTP is **not** SSH/TLS; use on
a trusted development LAN or through a separately secured tunnel, not a
public Internet port forward.

The `discord` shell command asks the authenticated host backend to resolve the
configured `discord_dev` bot, guild and text channel through Discord's HTTPS
API. The browser receives only sanitized channel metadata and messages; token
and secret values stay server-side. A Discord tab is a distinct Session view
and cannot overwrite the command's shell or another IF/game interpreter.

## Native system menus, not HTML menus

The macOS system menu and Code-OSS menu show the same **File / Edit / Selection / View / Go / Run / Terminal / Help** headings and command labels in both modes. Code-OSS-only actions remain **visible but disabled** outside the workbench, never silently disappearing; valid Terminal commands stay active. The Terminal menu opens Mac Bash Sessions, one Code-OSS integrated Windows/Linux Bash per platform, and the singleton Mac/Windows/Linux Launcher Sessions. Only one Code-OSS Session can exist. Reopening it focuses the existing workbench without reloading or reallocating its PTYs.

On a Mac host, Mac Bash and Mac Launcher work without DevTools. Windows/Linux Bash
and graphical Launchers appear in the menus as disabled until the verified
optional DevTools receipt is installed. On native Windows/Linux installs, only
that host's own shell is enabled; off-platform Bash and all three graphical
Launcher entries remain visible but disabled. Native Windows/Linux applications
do not start macOS-managed Colima sessions or offer fake remote terminals.
The common Launcher tabs within a Mac host still have one staged product icon:
Mac opens the staged .app externally; Linux and Windows open their respective
staged applications inside their existing managed guest windows.

The web UI mirrors the same menu model for platforms without native menus; it is not a second independent command list. Game catalog and museum navigation remain content controls. Native copy, paste, focus, keyboard, selection, dialog, and debugger behaviors remain available when embedded emulators take focus.

## Game and museum runtime

The original, separately launched JOSHUA application retains the full greeting and built-in Tic-Tac-Toe, Hangman, Sudoku and fictional Global Thermonuclear War game modes, along with typing cadence, EN/IT presentation, browser speech, synthesized sounds, keyboard accessibility and reduced-motion behavior; no new speech subsystem or wholesale redesign is required. Commands resolve through the authoritative game and platform catalogs to real players, emulators or services. `help`, `games`, `wargames`, `stories`, `infinite-mac`, individual game aliases, `lagomorph`, `bedrock`, `minecraft`, and `code` have distinct, documented outcomes.

The Computer History Museum retains **VT100, Apple II, IBM PC/DOS/PowerShell, BeOS, NeXTSTEP, Macintosh models and Code-OSS** where their runtimes/profiles are supplied. Historical profiles stay in chronological release order and retain keyboard, mouse and return navigation. A historical skin and a real emulated machine are represented distinctly.

Interactive fiction runs in the staged JavaScript Z-machine with externally acquired story binaries and independently persistent CONV/Quetzal saves. Classic Mac experiences use Infinite Mac and their declared machine/media profiles. **Lagomorph** retains the working Quadra 650 experience: its special command, original application/resource forks, disk and Battles images, icon, manual, Finder arrangement, entry/exit controls, local serving and independent publishing paths. Generalized game dispatch must call this implementation, not replace it.

## Code-OSS, folders and the entire Cinter lifecycle

`code` opens the actual Code-OSS workbench. Users can select an ordinary local folder, open or save a multi-root workspace, browse nested directories, edit any permitted local file, and retain the selected workspace/folder when the workbench and Terminal close and reopen. Workspace persistence, file read/write, dialogs, trust and permissions are provided by explicit native/Host interfaces, not by exposing an unrestricted loopback filesystem API.

When **CinterForgeTerminal** is the loaded folder/workspace, Code-OSS recognizes that repository through its verified root/manifest and exposes the repository's **real `./Cinter` lifecycle** in its integrated terminals: inspect/status, Setup, Build, Stage, Test, `all all`, explicit Publish, and fetch as supported. On a macOS producer, the lifecycle can produce all **three native targets** and the unified DevTools release. `./Cinter all all` never implicitly publishes. The editor, workspace and installed Terminal use the same staged Host/CLI contracts; they do not fork a second implementation of build operations.

The `devtools install <path/to/source>` / `update|uninstall|version|help|report` command family is available in developer integrated terminals. The user-authorized install displays the determined workspace `Builds` folder, creates it if absent, and stages the unified SDK directly into canonical Builds toolchain paths. Runtime guest state remains disposable and separate from the SDK. It manages the optional verified **single unified three-platform** DevTools distribution. `report` produces a Markdown toolchain and version report under `CinterForge/Logs`, and can be opened in Code-OSS. General Bash/PowerShell, compilers, debuggers and `./Cinter` commands belong to the native Mac Bash Session or real Code-OSS integrated shells, not to JOSHUA's game input. Mac, Windows and Linux Launchers are closed by default and created on demand; one per platform, sharing a lightweight guest graphical session (Windows via Wine), not KDE. Each Launcher has one CinterForge Terminal icon and its own replaceable background PNG. The icon launches only the matching verified installed Stage: macOS `.app` outside the WebView, Linux `Terminal.sh` inside the Linux guest, Windows `Terminal.cmd` under Wine inside the Windows guest. No additional app catalog or launcher mode badge is shown. Graphical applications launched from Code-OSS Bash or Debug use their platform Launcher display.

## Native application shell and reusable Host

The native shell uses the pinned [`webview/webview`](https://github.com/webview/webview) abstraction with platform implementations:

| Target | Native WebView | Platform shell/process |
|---|---|---|
| macOS | Cocoa / `WKWebView` | macOS PTY and signed `.app` |
| Windows | Win32 / WebView2 | Windows ConPTY and staged MSYS2 Bash |
| Linux | GTK / WebKitGTK | POSIX PTY and Linux process services |

`app/src/CinterForgeTerminal.cpp` owns the native shell and menu adaptation. The Host retains its **`CinterForgePythonHost`** C++ library, **`cph_*`** C ABI and **`./Cinter host ...`** lifecycle interface. It supplies native WebViews, PTY/ConPTY session management, HTTP/client transport (`cinter-curl`), supervised Python services, authenticated JS/native bridge, readiness, events, timeouts, cancellation, process lifetime, optional discovery and an optional Steam HTML-surface adapter. The core does not require Steam and does not grant arbitrary LAN access or filesystem execution.

Native WebView inspectors use the real browser-engine debugging support, with native menu access and the `debugger` developer command in Code-OSS. Merely evaluating a JS `debugger;` statement is not equivalent to opening an inspector.

## Bedrock and managed virtual machines

Bedrock is a normal user-requested game service: the official Bedrock Dedicated Server is installed only after explicit EULA acceptance. On macOS, it runs in the existing signed LinuxKit/Rosetta runtime with an unprivileged host LAN relay forwarding supported game and discovery ports. This does not provide a bridged guest IP and does not require the restricted `com.apple.vm.networking` entitlement. `bedrock` inventories installed Bedrock saves and Java Minecraft saves through the bundled native CraftMaster CLI; a selected Java world is converted and installed only when necessary, and `bedrock <world>` opens a dedicated **Bedrock** Session tab that owns the server process and two-way PTY, leaving the requesting Session unchanged. The existing Bedrock manager still owns world selection, publication downloads, and server lifecycle; repeated run requests reselect the live Bedrock Session rather than starting a second VM. `minecraft` opens a separate client console for the same running server. Closing a Minecraft client console detaches; closing the server-owning Bedrock tab stops the server; closing the owning Terminal stops its managed Bedrock guest and helpers. User worlds and unrelated VMs are preserved.

A macOS **producer Setup** uses **`c`** only for the LinuxKit ARM64 kernel and guest inputs (glibc/NetherNet); after preparing the Bedrock inputs it releases `c` and starts **`t`**, the dedicated QEMU x86-64 guest for the single shared Debian Linux/Windows build/runtime image, Bash sessions and both VNC desktops. The AMD64 Docker image must never be installed through `c` or ARM64 user-space translation. Mac Bootstrap provisions the tools, including a pinned prebuilt native macOS ARM64 QEMU `qemu-system-x86_64` and `qemu-img` closure, without starting a VM; LinuxKit Setup starts `c` only when needed. The managed VM-hosting Lima binary has an appropriately verified Apple Virtualization entitlement, and all VM disks, caches and logs stay in sibling `CinterForge/CFTVM`. Setup starts and stops only its owned VMs; it does not adopt CFOS's unrelated VM or require a consumer app to run developer Setup. The installed application's normal game VMs belong to its own runtime lifetime, not the producer lifecycle.

With a verified optional DevTools receipt, native Mac launch holds exactly one
runtime `t` Colima VM, one Linux and one Windows/Wine guest container, **one
persistent interactive Bash PTY inside each**, and one monitored X11/VNC/noVNC server
inside each guest. Code-OSS terminal tabs **attach/detach** from those PTYs;
they cannot create additional guest Bash processes. The Linux/Windows Launcher
Sessions use VNC only, not guest Bash. Linux/Windows Code-OSS access remains
unavailable when DevTools is absent; host-native Mac functionality is unaffected.
An independent native-PID watchdog owns runtime crash cleanup, stopping the
verified owned guest containers and VM after normal Quit or unexpected native
termination. Test proves these same startup paths and their shutdown against staged inputs,
without leaving the owned `t` or `c` VM running. Setup provisions the inputs only.

The custom LinuxKit VirtioFS kernel, guest image, signed virtualization launcher and host LAN relay and Bedrock probe are produced/verified by Terminal Setup. The Test phase runs **real, isolated, explicitly licensed official Bedrock acceptance** using disposable state and stops it. A user-facing application never implicitly downloads or starts Bedrock on startup.

## Repository boundaries, release and security

Authoritative Terminal source is in `CinterForgeTerminal`; other repositories retain their own products. The shared artifact boundary is sibling `<repo>/../Builds` with exact versions/hashes/target ABIs; installed assets and player data belong to the declared `steamapps` tree. No cross-repository source imports, hidden generated caches in authored repositories, or dependency on a previously warm machine are allowed.

Build records **four unpacked outputs** under sibling `Builds`: Mac, Windows, Linux and unified DevTools. Stage copies and verifies the three native applications into Steam with no ZIP/UnZIP. The verified DevTools closure stays in the single shared `CinterForge/Toolchains`, never in a second Steam copy. Publish alone creates the Mac DMG, the Windows MSI-only ZIP, and the Linux/DevTools ZIPs; Setup alone downloads, verifies and unpacks published packages into their canonical `Builds` paths when required. Test validates staged products offline, and atomic reboot operations never recompile or package. See [Build and Release](Build%20and%20Release.md).

An optional Steam adapter and permissioned Creative Mesh can consume the Host interfaces without making Steamworks or untrusted inter-app commands core requirements. See [Integrating the Host](Integrating%20the%20Host.md).

## Lifecycle and runtime independence (Phase 4)

The application runtime is maintained in `webapp/` and owns its HTTP service,
native app VM lifetime and live terminal sessions. Setup, Build, Stage, Test
and Publish are maintained by `host/` and do **not** import the application
service. In particular, `CinterForgeLifecycleVM` and
`CinterForgeLifecycleGuests` deliberately implement the same verified x86-64
Colima and Bash/VNC behavior independently of `CinterForgeVM`; their state
paths intentionally remain the existing developer `CinterForge/CFTVM/T` location.
Code-OSS source acquisition/staging lives in `host/codeoss` while its authored
browser extension remains in `CinterForgeServer/cf/ifserver/resources/Code/IFPlayer/Authoring/codeoss_extension`. Future changes to
VM locations can be made in either layer without runtime/lifecycle imports.

## Classic Macintosh 68K companion

`app/68k/` owns a separate native **classic Mac OS** application named
`CinterForgeTerminal`, built in the established Setup-provisioned Retro68
DevTools OCI by the regular `Cinter build 68k/all` lifecycle. Its File Manager
scans the actual `Infinite HD` HFS catalog for `APPL` files, the Resource and
Icon Managers render their real classic Finder icon resources over an authored
Game Card image, and the Process Manager opens a chosen application. It owns
an authentic classic-Mac Terminal window and an independently closable
Games Report window. It never replaces the modern three-platform Terminal UI.

`host/infinitemac/launcher_setup.py` owns the HFS image builder and Build/Stage
integrity receipt; Build writes the raw `CinterForgeTerminal.68k.img` to
`Builds/Applications/CinterForgeTerminal/Build/68k/`, and Stage puts the verified disk next
to other apps in `Builds/Applications/CinterForgeTerminal/Distribution/`. The existing
application publisher uploads this raw disk (never an Assets pack or ZIP) to
public beta, and the authorized
Terminal runtime endpoint `/api/infinitemac/media` checks its HFS signature,
HTTPS range response and Infinite Mac CORS before `CinterForgeEmulators.js`
adds the `disk_url` query parameter **only for System 7.1 and Mac OS 7.6** (excluding the dedicated Lagomorph launcher). Both 68K
views use the same OS-scoped allowlist over the real Infinite HD APPL scan,
including copy/export and launch resolution; other OSes never mount the app
disk. Existing classic-Mac profiles continue to request Infinite HD. The provider owns actual
machine compatibility and disposable guest-side disk writes. Lagomorph's
hard-coded two-floppy boot path remains unchanged.

### Integrated workspace site — Build ownership (December 14)

Terminal application Build consumes the existing Website/WebApp owner bundle
`Builds/WebApps/CinterForgeWebApp/2026`. Its manifest must use
`cinterforge.webapp.bundle.v1`, version `2026`, and cover every file under
`websites/dev`. The owner lifecycle is `./Cinter build web` in
`cinterforge_website`, after Server, CraftMaster and Plugins inputs are built
and staged. Terminal does not run Hugo, produce Packs, copy the corporate
website, or substitute the restricted Runtime Preview.

All native application builds embed the verified integrated site at the same
Builds-relative path, outside the privileged Terminal HTTP static root. Mac
assembles it before signing; Windows/Linux include its files in the existing
application Build inventory. Test checks the installed site against the owner
artifact. Build fails on a missing, stale, incomplete or unsafe owner site.
This is a packaging boundary, not a runtime launch checksum gate.

The installed site is not yet the active native shell. The current Terminal
session UI remains active until the real desktop CinterCore service (20380)
and authorized native session integration are completed. The public preview
(20383) is not the desktop service. Existing native editor assets remain in
place during this intermediate integration; editor routing and duplicate
browser payload review are still required before release.

### Desktop CinterCore listener boundary

Server owns the loopback-only desktop listener (20380) and its bind readiness
and shutdown. The installed WebApp must use the same-origin desktop API; do
not restore wildcard CORS to connect the Terminal session UI on 20300. The Server entrypoint now supports explicit `--native-session` mode with a
private launch-pipe credential and the existing `X-CPH-Token` HTTP header
contract. Managed mode rejects every unauthenticated route before dispatch.
The Server strips the transport credential before dispatch to legacy handlers.
The credential is separate from the browser-visible Terminal API token and
must remain in the native owner/server-side forwarding boundary. The native
launcher does not yet start or forward to this managed service; standalone
CinterCore retains its local-only development behavior. Trusted workspace
session routing, account authorization and Collection ownership remain
required before exposing account, Collection or commerce operations. Runtime
Preview 20383 remains independent.

The managed CinterCore child now retains its stdin as an owner-lifetime pipe.
The native owner must keep the write end open after the token line and close
it for orderly child shutdown. On successful bind the child emits
`CINTER_NATIVE_READY http://127.0.0.1:20380/` on private stdout (configured port).
This is socket readiness, not account or workspace readiness. The Terminal
launcher/forwarder and packaged Server environment are not yet connected.
Discord remains an account federation and communications requirement.

### Terminal-owned CinterCore child process

The private PythonHost RPC `start_card_service` accepts `interpreter` and
`entrypoint` as explicit Builds-relative artifact paths. Terminal owns one
CinterCore process on port 20380, sends a new private credential through its
stdin pipe, waits for the exact loopback readiness line, and closes that pipe
on shutdown. No credential is returned by RPC or exposed to browser code.
The managed child participates in existing service health and shutdown.
Its private HTTP transport injects the child credential only on its fixed
loopback connection and never follows redirects. Browser routes must still
authorize and constrain the operation before invoking this transport.
Startup does not install dependencies or substitute Terminal's interpreter.
The Server environment and application must be staged by their owners; the
native composition caller and browser-facing authorized request routing are
not yet wired. The process contract tests exercise Server's real HTTP and
owner-pipe helpers, not a full installed CinterCore.

The focused cross-owner transport test in Server `test_local_http.py` explicitly
reads Terminal’s sibling launcher source in this shared development workspace.
It is not an installed runtime dependency or a full native release test.

### Desktop workspace composition (drop 09)

The authenticated native document uses the owner-built WebApp as its sole application shell. Its existing `Desktop` application mode starts in `Terminal`; the native session DOM stays mounted as a sibling of the replaceable workspace content. `CinterForgeDesktop.js` projects the existing session registry into the WebApp WorkspaceSwitcher; it does not own PTYs, emulators or IF sessions. Collection, Cinter, Forge and Universe are the existing WebApp workspaces. Identifire is excluded from Desktop. Code, Voxel, Converter and Publisher are registered with entitlement requirements, but grants are deliberately empty until the account authority is wired. Code uses its existing session entry; other paid workspace actions are not yet connected.

All three packaging paths consume the real Server Stage CinterEnv archive and current Server application sources. The private native initialization route starts the existing managed CinterCore child and uses its authenticated same-origin proxy. The installed site and Server resources are read-only; existing Steam content roots are preserved, standalone data uses Terminal's established mutable state root. No runtime dependency installation, public/LAN Card proxy or duplicate session owner. The remaining AI worker is not started in native Desktop. Discord federation remains required and is not implemented by this change.

Production WebApp and CinterEnv artifacts and actual installed client acceptance are required before declaring this integrated application ready. The owner build must supply real Cards/Plugins; no sample fixture is installed.


**Native host storage (December 15, 2026):** `Toolchains`, `CFTVM` (U and T), and all first-party `Logs` live directly under the native `CINTERFORGE_ROOT`, never under developer Builds. Builds remains the owner of produced application artifacts and disposable build intermediates. The pinned Endstone wheel cache is `Builds/Applications/CinterForgeCraftMaster/Endstone`; the public CDN object prefix is unchanged. CinterForgeOS remains out of scope.
