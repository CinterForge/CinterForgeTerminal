# CinterForge Terminal

![CinterForge Terminal — games, classic computers, real terminals, Code-OSS, Minecraft Bedrock and development tools](docs/CinterForgeTerminal.png)

<!-- CINTERFORGE:DOWNLOADS:START -->
## Download CinterForge Terminal

#### Current Release Status: Public Alpha
Builds Working, Missing Features, Known Blockers

- [macOS — Apple silicon](https://cinterforge.ucreg.io/CinterForgeTerminal/Distribution/beta/CinterForgeTerminal-mac.dmg)
- [Windows — x64](https://cinterforge.ucreg.io/CinterForgeTerminal/Distribution/beta/CinterForgeTerminal-win-msi.zip)
- [Linux — x64](https://cinterforge.ucreg.io/CinterForgeTerminal/Distribution/beta/CinterForgeTerminal-linux.zip)

The [release manifest](https://cinterforge.ucreg.io/CinterForgeTerminal/Distribution/2026.11.23/four-artifacts.json) contains checksums for the historical application release. New application publications exclude DevTools; the independent SDK components have their own `devtools-<component>-artifacts.json` manifests. `./Cinter publish public` updates these links after public download verification; if CDN propagation is delayed, `./Cinter verify public` completes the update once verification succeeds.

Build Status Details can be found here:
[CinterForgeTerminal Beta Checklist](docs/CinterForgeTerminal%20Beta%20Checklist.md)

[Java / Minecraft Terminal integration — project plan and acceptance status](docs/ServerProject.md)

<!-- CINTERFORGE:DOWNLOADS:END -->

**Play the classics. Explore computer history. Run real terminals. Build something new.**

CinterForge Terminal brings games, historical computers, Minecraft server management, development tools and a reusable native application platform into one tabbed desktop experience. The app runs on **macOS, Windows and Linux**. It offers simple typed commands for play and exploration, with **Code-OSS** and platform shells when you're ready to create.

| Explore | Play | Create | Run | Deliver |
|---|---|---|---|---|
| **48** classic-Mac emulator configurations + **19** terminal styles | **68** game commands + **16** interactive-fiction titles | Code-OSS, local files and real shells | Minecraft Bedrock Dedicated Server with a live command console | Cross-platform builds and Cloudflare publishing |

*Catalog counts describe configured entries, not a promise that every third-party operating-system image or game is bundled or licensed for redistribution. Some experiences require external media, a network connection, or optional tooling.*

Development uses the existing `./Cinter all dev` lifecycle. Detached stage cleanup uses the ServerSDK generated-filesystem owner; bounded recovery stays within the ordinary invocation. `host/codeoss` and `host/lifecycle` are the authored owners, not duplicated under `webapp`. The December 28 recovery change requires real Mac acceptance; a successful rerun of the previous build is not acceptance.

Native release Build also consumes the current authored WebApp through its existing integrated producer, not a previously self-verified site. The release catalog uses the Plugins publication. Complete candidate WebApp and macOS application trees are verified before promotion; Mac Test compares the installed WebApp with the owner product. Startup logs identify the exact site in use. The existing `./Cinter all all publish beta` command is unchanged; real native/UI release acceptance is still required.

## What can you do with it?

### Play 68 games

Type `games` to explore the catalog. `wargames` opens **JOSHUA**, the WarGames-inspired experience; the other 67 game entries point to classic Macintosh titles such as **SimCity**, **Loom**, **Marathon** and **Prince of Persia**, using their appropriate player or emulator. Type `stories` to discover **16** separate interactive-fiction titles. 

### Explore classic Mac games from inside the emulator

On supported System 7.1 and Mac OS 7.6 Infinite Mac profiles, the separately published
**CinterForge HD** volume contains a genuine 68K `CinterForgeTerminal`
application. The native old-school Macintosh Terminal lists real programs on
Infinite HD; `games report` opens a separate Games Report window using our
Game Card design and real Finder icons. The Retro68 compiler is in optional
DevTools; the browser emulator only needs the published HFS image. See
[Game Catalog](docs/Game%20Catalog.md) and [Build and Release](docs/Build%20and%20Release.md).

### Explore classic computers

Browse **48 classic Macintosh emulator configurations** and **19 visual terminal styles** in the configured history collection. Discover the look and feel of systems such as **Apple II**, **VT100**, **IBM PC**, **BeOS**, **NeXTSTEP** and classic Macintosh models. Terminal styles recreate a visual experience; a bootable emulator uses its actual machine runtime and available media. They are not interchangeable.

### Run Minecraft Java and Bedrock servers—and control them live

Type `craftmaster` (or `craftmaster report`) to open the CraftMaster-owned illustrated world report, with a separate Java and Bedrock start/stop control using Terminal’s real console sessions. CraftMaster supplies conversion, report assets, world and pack data, and the Java and Bedrock hosting dependencies; Server owns the shared hosted runtime. Terminal retains its desktop UI and session integration. Manage the official **Minecraft Bedrock Dedicated Server**, including world selection, start/stop and server status. The interactive Bedrock Session streams actual server output and accepts console commands. Run `minecraft` to attach an additional console to a server that is **already running**. On macOS, the managed LinuxKit/Rosetta environment hosts the server and the LAN relay exposes supported game traffic; other platforms use their supported runtime paths. The official server is obtained separately after license acceptance.

### Open Code-OSS and work on local projects

Type `code` to open the Code-OSS development workbench without DevTools or a guest VM. Use `code status`, `code install`, `code update` and `code uninstall` to manage the optional native RuntimeEnv separately from the cross-platform SDK. The current RuntimeEnv publication does not yet include the headless Inform compiler toolchain. Work with local folders and workspaces, edit and save source files, and use integrated **real** Mac, Windows or Linux shells when their execution environments are available. The editor and game experiences share one native application, without turning a terminal theme into a simulated operating system.

### Build and distribute across platforms

For developers, `./Cinter` manages **Setup → Build → Stage → Test** for the macOS, Windows and Linux applications and the separate optional DevTools component packages. For application Setup, reuse compatible `CinterForge/Toolchains` or download the independently published DevTools components. Publish the SDK separately with `./Cinter all devtools publish <channel>`; application publication does not build or upload it. Setup provisions application-specific inputs and performs preflight checks; lifecycle results are written to persistent logs. Publishing is a **separate explicit command** and can use Cloudflare R2/CDN to distribute versioned application releases and selected content.

Successful Cloudflare publication purges the entire CDN hostname for the destination bucket. In the existing external `cfdev/config.json` R2 provider, set `cache_zone_id` and `cache_api_token` (a Cloudflare API token with **Cache Purge** permission for that zone), or supply `CLOUDFLARE_ZONE_ID` and `CLOUDFLARE_API_TOKEN` in the environment. The existing public `cinterforge` and internal `cdn-assets-dev` buckets map to `cinterforge.ucreg.io` and `cdn-dev.ucreg.io` respectively. Other buckets must explicitly configure `cache_hostnames` (comma-separated CDN hostnames in the selected zone). Publish refuses missing purge configuration before upload and reports failed purges; dry runs and downloads do not purge. Never commit tokens.

### Synchronize private authored Projects, Assets and Builds content

Run from the Terminal checkout (no CraftMaster checkout, Build or Stage required):

```sh
./Cinter publish assets internal
./Cinter publish stories internal
./Cinter setup assets internal
./Cinter setup stories internal
./Cinter publish content internal
./Cinter setup content internal
```

`content internal` synchronizes only sibling Builds `Templates`, `SharedCode`, `Lagomorph`, `Research`, `Registry` and `RAG` (including file permissions and empty directories), never SDKs or generated applications. All six source folders must exist when publishing. The entire Registry and RAG trees are included, including Registry UCReg, Input, RawData and Output. Operational logs (Logs subdirectories and .log files, including rotated .log files) are excluded from these two trees; native logs belong under the application root Logs. `Builds/Intermediates/RAG` is excluded; `Templates/RAG` is included via Templates. Publish the expanded private content manifest before running consumer Setup.

Publish uploads local changes; Setup downloads remote changes. Assets and Stories use the native
`CinterForge/Assets` and `CinterForge/Projects` directories (or the explicit
`CINTERFORGE_PROJECTS_ROOT`), the existing private `cdn-assets-dev` R2 bucket and
CraftMaster-compatible file manifests and sync receipts. The existing external
`cfdev/config.json` must grant appropriate private R2 access. Neither command
implicitly publishes to a public channel. Use `./Cinter report assets internal`
or `./Cinter report stories internal` to inspect changes and conflicts; the
commands preserve both versions when they conflict. `--select RESOURCE` narrows
the operation; `--replace` explicitly mirrors the selected source and should only
be used when intentional. Switching between the Terminal and CraftMaster CLI on
the same author machine uses the same existing Builds-owned sync receipts.

### Reuse the application foundation

The same foundation can host other interactive applications: a **native cross-platform WebView shell**, an **authenticated local HTTP service**, a **customizable Python backend**, native menus and process/terminal services, and a JavaScript-to-native bridge. The C++ Host library and stable `cph_*` ABI are available to integrators; `./Cinter` is the public lifecycle CLI. This is infrastructure for builders, not a claim that arbitrary web pages receive unrestricted local-machine access.

## Get started

Download the application for your platform above and extract it. Open the native launcher appropriate to your operating system. The core Terminal and its game/history interface do not require the separate full DevTools package.

Try these commands inside a regular Terminal Session:

```text
help             Show supported commands
games            List the 68 game commands
wargames         Open JOSHUA
stories          Explore interactive fiction
infinite-mac     List classic Macintosh game commands
bedrock          List Bedrock and Java Minecraft worlds
code             Open Code-OSS
```

Type `bedrock "<world name>"` to start a verified Bedrock world or convert a local Java world using the bundled CraftMaster CLI and start the server. The official server requires one-time EULA consent. `minecraft` **attaches to the running server**; it does not start one.

See the **[User Manual](docs/Documentation/01%20-%20User%20Manual.md)** for installing, finding games, using the museum, working in Code-OSS, managing worlds and understanding optional development tooling.

## How it works

| Component | What it provides |
|---|---|
| **Native Terminal app** | One tabbed window using WKWebView (macOS), WebView2 (Windows) or WebKitGTK (Linux) |
| **Web application** | Shared HTML, CSS and JavaScript interface, game catalog, historical profiles and guest controls |
| **Python service** | Authenticated loopback HTTP APIs for sessions, services, worlds and supported app actions |
| **Native Host** | Process and terminal I/O, platform menus, WebView bridge, supervision and reusable C/C++ integration |
| **Code-OSS** | Source editing, local workspaces and development-oriented terminal integration |
| **Cinter lifecycle** | Repeatable Setup, Build, Stage, Test and separately authorized Publish / Verify |
| **Cloudflare** | Versioned public distribution through R2/CDN; private development content stays separate |

## Build from source

On the supported macOS producer, with Xcode installed:

```sh
./Cinter all all
```

This runs **Setup → Build → Stage → Test**. It does **not** publish. Setup owns preflight and dependency provisioning; Test owns concise staged-product acceptance: actual Mac UI and native Java/Bedrock hosting, one shared Linux/Windows Bash/VNC guest session check and clean shutdown, verified MSI compiler evidence, installed owner payloads and native launcher/68K disk integrity. Foreign Windows/Linux Java hosting is not repeated under Wine/QEMU; their native GUI and hosting acceptance is separate. Media toolchain execution belongs to the existing independent DevTools Test. Detailed source checks remain directly callable in `host/lifecycle/test.py`. Full logs and PASS/FAIL summaries are saved beneath sibling `Builds/Logs/CinterForgeTerminal/Lifecycle/` instead of disappearing from the console. Target-native Windows and Linux GUI acceptance require the actual target environments.

## Documentation

- [User Manual](docs/Documentation/01%20-%20User%20Manual.md) — product features, first steps and complete command workflows
- [Games and Experiences](docs/Game%20Catalog.md) — all game commands, including 16 stories
- [Architecture](docs/Architecture.md) — native Host, WebViews, Python, services and platform boundaries
- [Assets Integration Handoff](docs/Assets%20Integration%20-%20Full%20Repository%20Handoff.md) — asset import/report/view, Cloudflare backups, shared Converter/Server modules and test steps
- [Build and Release](docs/Build%20and%20Release.md) — lifecycle phases, four release archives and publication
- [Developer Tooling](docs/Developer%20Tooling.md) — optional toolchain installation and real platform terminals
- [Integrating the Host](docs/Integrating%20the%20Host.md) — reusable Host library, authenticated bridge and C API
- [Contributing](docs/Contributing.md) — working on the open-source source tree

## Licenses, content and security

CinterForge Terminal source, external game media, historical operating-system images, JOSHUA and the official Minecraft Bedrock server may have **different licenses and redistribution terms**. Availability of an interface or catalog item does not imply that third-party content is bundled. The local service binds to loopback and authenticates its control API; do not expose it as an unrestricted public service. Setup/build artifacts, VM disks, caches, temporary files and lifecycle logs belong in sibling `Builds`; Steam-installed apps keep persistent data and runtime logs in their selected `steamapps` library. The standalone DMG does not require Steam: on macOS its state is under `~/Library/Application Support/CinterForgeTerminal/` and its logs under `~/Library/Logs/CinterForgeTerminal/`. Installed-app disposable VM/session scratch and incomplete DevTools downloads use the per-user OS cache, not `steamapps`.

### CraftMaster Atlas editing boundary

At runtime Terminal serves the same manifest-verified CraftMaster 0.2.0 Atlas/renderer/vocabulary resources from its staged dependency, and uses the existing map provider for annotations and player operations. `GET MapCapabilities.json` checks the server-issued map's actual source against the platform's Java save root and canonical world ID. `POST MapPlayers.json` uses the existing map token/origin and login checks, requires login for non-loopback player writes, serializes against the Bedrock/CraftMaster operation lock, and delegates to the verified native provider. Missing/incompatible provider resources, nonlocal worlds or busy world operations fail explicitly; no alternate NBT implementation or server is introduced.

### Native RuntimeEnv iteration

Server owns the independent RuntimeEnv lifecycle (`./Cinter setup runtimeenv mac`, `./Cinter build runtimeenv mac`, `./Cinter stage runtimeenv mac`). Terminal uses its ordinary `./Cinter setup mac`, `./Cinter build mac`, `./Cinter stage mac` commands. Setup uses the verified local Server RuntimeEnv at `../Builds/Applications/CinterForgeServer/Environments/mac/arm64/RuntimeEnv.zip`; if its local Build/Stage/Test closure is incomplete or mismatched, Setup asks Server to reconcile only that dependency. Without a local owner checkout, Setup uses the existing published RuntimeEnv acquisition. Full developer Build keeps its existing Build/Stage-only materialization without running release acceptance. Build reads the latest owner archive offline, whether built locally or downloaded, and Stage copies the verified unpacked runtime into the native CinterForge root under `Applications/Runtime/<platform>/<arch>/RuntimeEnv`. After a local Server rebuild, ordinary Terminal Build and Stage pick up the changed archive without rerunning Setup or contacting Cloudflare for RuntimeEnv. Windows and Linux use their own platform/architecture cache paths on their native hosts. A macOS cross-build does not download, extract, copy or test the independent foreign RuntimeEnv installations; Linux archives contain case-sensitive filenames and must be installed on a Linux filesystem. RuntimeEnv remains separately published; a standalone Terminal on each target host can acquire it using `code install`. There is no extra Terminal lifecycle target, CinterEnv change or Inform compiler migration in this drop.

### Story source previews (Code - OSS)

Use **Preview File** on an existing `.ni` or `.rive` workspace document. Inform 7 uses the Server-owned provisional source outline (not compiler certification): People, Places, Things, Actions, Rules, Scenes, authored topology/doors, relationships, initial state, sections and tests. Entries navigate to their source lines; unsaved edits are inspected without compiling or writing the file. Physical layouts continue to use the existing `layout.json` preview.

RiveScript has its own language and TextMate grammar. Its preview is a chat thread with input, Send and Reset. The verified native Server RuntimeEnv supplies the existing RiveScript Standard Brain and `Conversation` adapter, with the selected document's current buffer loaded as the script. A private subprocess preserves actual dialogue state while the preview is open, and is closed on reset, edit, tab disposal, workspace change or Terminal shutdown; abandoned sessions expire after 30 minutes. There is no extra service, client-side interpreter, character configuration UI or live game-state mutation. The script is never saved by the preview. `code install` / `code update` installs the accepted Server RuntimeEnv if needed.

Normal Terminal Build and Stage refresh the workbench/extension; the native Test phase verifies actual installed RuntimeEnv source inspection and RiveScript replies, memory, unsaved buffers and session isolation. No preview tests execute in Setup, Build or Stage.

### Preview design and customization

See [PreviewStyles](docs/PreviewStyles.md) for the shared preview stylesheet, project-owned Play and Website overrides, offline dependencies, and installed visual/interactive acceptance.

### DevTools component publication

The existing Setup, Build, Stage and Test phases are unchanged. After a successful Test, `./Cinter publish devtools beta` publishes seven separate packages. `./Cinter publish devtools <component> beta` publishes only the named package. `./Cinter install devtools <component>` acquires only that package from beta (or the explicitly selected distribution). Installed Terminal accepts `devtools install <path/to/source> <component>`. Omit the component to operate on all packages. An explicitly authorized unattended installation uses `./Cinter install devtools mac --yes` (or another named component).

For Kevin/Pete: `git pull --ff-only` then `./Cinter all dev` prepares the native app and the Server-owned local UCReg Workers account service. Open the full native app normally; the account transport automatically starts or reuses workerd on port 20350. No separate WebApp startup or account backend selection. Quit the native app before running `./Cinter run local` (delegated to WebApp), since both frontend hosts use port 20380. The same persistent account store serves both applications. The original version-2 UCReg SQLite database is a read-only migration source, not an active fallback; differing populated stores are refused. Fresh credentials are under `Builds/Applications/UCReg/Cloudflare/local-admin.json`. Native Dev remains Full; `entitlements account` tests real grants. Provider federation in the Worker transport is not yet enabled. See the WebApp Cloudflare-Staging runbook.

The local Mac developer commands `./Cinter all dev`, `./Cinter build dev`, `./Cinter run dev` and `./Cinter debug dev` check the required checkouts and native Mac DevTools before building. `all dev` checks before synchronizing content. The native `mac` and Mac VM-host `vm-mac` components are checked independently, including the managed Docker/Colima executables and Lima virtualization entitlement. If either component is missing or incomplete, the interactive command offers to install only that component using the existing size and confirmation prompt. No Windows/Linux guest archive or unrelated component is installed by this preflight. Declining stops the command. An unattended build or a direct Xcode Build action requires the tools to be installed first; neither prompts or downloads DevTools inside Xcode. A valid local installation is reused without contacting the distribution. The same preflight asks once for explicit Minecraft Java EULA and Privacy Policy acceptance using CraftMaster's existing installation receipt. Direct Xcode and unattended builds only verify that receipt; missing consent stops before assembly. No Minecraft download or launch is performed by this consent check. Local CLI development also provisions the pinned WebView source automatically through its existing Setup owner, before Xcode starts. A verified source tree is reused offline; a missing or damaged tree is repaired using the managed Python/TLS environment. Direct Xcode checks only and directs developers to `./Cinter build dev` if WebView is unavailable. The source receipt participates in native build dirty checking. No full release Setup or Windows/Linux acquisition is needed.

Components: `mac` (existing native Conda prefix, including Colima/Docker), `win` (MSYS2 and Windows SDK/runtime tools), `linux` (existing standalone Linux tools, currently HFS assembly), `vm-mac` (Lima/QEMU/LinuxKit), `vm-guests` (existing shared Linux/Windows cross-build OCI archive), `68k` (Retro68), and `shared` (WebView and other existing shared SDK inputs). The existing archive contents are partitioned, not duplicated. VM host tooling uses the native Mac prefix; the guest OCI image is not a standalone native Linux SDK. No live VM disks are packaged.

Full local developer assembly also runs Plugins `setup dev --prepared-only` after the prepared Catalog and provider indexes are staged. It installs all seven authored models and nine provider indexes into the native user root, with incremental content verification. It does not publish or confer commercial ownership; model inference remains a separate acceptance test.
