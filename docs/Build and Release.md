# Build and Release

**Plan checkpoint: December 16, 2026 (Drop 83 delivered; Drop 84 unfinished).** The target contracts below supersede conflicting older design text. They are not release certification. Current native evidence: Terminal compiled on macOS; Stories published; Plugins built, staged and tested before R2 publication failed; Assets sync conflict, UCReg separation, end-to-end Plugins publication and installed Terminal launch remain open. Do not publish or expose unfinished features as available.

### Current release sequence

1. Finish Registry separation and newest-file-wins synchronization; verify Kevin's clean Setup without Registry.
2. Complete Assets/Content private publication and Plugins native publication/consumer acceptance.
3. Restore Converter WebApp integration, build integrated Website/WebApp, stage and launch Terminal on macOS; verify free features and actual Catalog/installer runtime.
4. Finish hosted accounts, entitlements and cash register (real test Checkout, signed webhooks, grants, refund/revocation), then release Terminal. Companion follows; Code, Creative Suite I (Forge/Voxel), scoped Converter, IF/RuntimeSDK/Minecraft/Publisher and Candlewood, remaining Creative Suite, Identifire and Lagomorph follow the agreed phased roadmap. No unapproved release dates.

Native build success alone is not shipping acceptance. Clean workspace and installed-app tests, source/receipt continuity, supported UI, independent data install, offline Cinter, actual error reporting and rights checks are release gates.

### Rebuild boundary (current engineering rule)

Changes to maintainer-only build/publish scripts do not require rebuilding RuntimeEnv. Plugins consumes shared R2 publishing code directly from Server source. Terminal Card Service stages current application source separately from the tested Python environment. Catalog metadata changes do not rebuild Server; an actual consumer interface change requires restaging the affected application, not a blanket native environment rebuild. SDK changes rebuild the affected SDK only; native dependencies rebuild the affected environment only. RuntimeEnv currently includes overly broad tooling directories; narrowing packaging inputs and invalidation remains outstanding. Preserve shared runtime transport consumers and tested environment receipts. Drop 82's R2 timeout fix is source-consumed for Plugins, with no immediate Server rebuild.

### Prepared indexes, models and Installer Cards

Plugins drives Converter's nine provider index producers (PD12M, Objaverse, Polyhaven, Openclipart, Heroicons, Lucide, Kenney, Incompetech, Mixamo) and their tests. Publish the prepared SQLite files independently, with verified version, size and hash records, subject to rights review. A single Installer Card identifies each provider and its prepared index; no second Card or embedded index. Mixamo indexes repository metadata only, with pinned asset references; never publish or bulk-acquire FBX/GLB assets for indexing. Selected source assets are acquired directly on demand. Cinter ships its existing Pleias Q4 brain for immediate offline use. Forge's AI Control Plugin manages catalog-driven creative models (Mitsua Diffusion One, Depth Anything V2, RealESRGAN, RemBG and future models) using shared install/uninstall/update/verify infrastructure and direct anonymous source acquisition. Do not distribute Forge weights through Cloudflare. No standalone Mitsua installer artwork required. Maintain local model acquisition acceptance; no interactive sign-in or fabricated products. Prepared-index publication is implemented in delivered Drops 81–82 but live acceptance and end-user installer dispatch remain open.

### Private library synchronization (target, not yet accepted)

Stories and Assets use the native CinterForge Projects and Assets roots. `content internal` synchronizes only sibling Builds `Templates`, `SharedCode`, `Lagomorph`, `Research` and `RAG`. Exclude the **entire Registry tree** from inventory, transfer, and deletion scope, including old manifests; never remove existing local Registry data during migration. Exclude operational logs, Finder debris and generated application/toolchain output. The independent UCReg lifecycle belongs to Plugins, not CraftMaster or Terminal.

For private Stories, Assets and Content, identical SHA-256 hashes skip. Where bytes differ, compare original source modification timestamps preserved across staging and transfers: newer replaces older in either direction on Setup or Publish. Do not require `--replace` or create conflict copies when order is known. Equal or unavailable trustworthy timestamps with different bytes require an explicit diagnostic; never guess using staging timestamps. Verify transferred hashes and fail on actual errors. The delivered Drop 83 still uses the earlier conflict policy and includes Registry; the Drop 84 candidate is unfinished. Existing deletion protections and explicit scoped operations remain separate from this file-version policy.

If you want to get started right away:

```bash
./Cinter all all               # Setup -> Build -> Stage -> Test
./Cinter all all publish       # Same phases, then dryrun Publish; never uploads
./Cinter all all publish beta  # Complete beta publication
./Cinter all win publish internal  # Only Windows: MSI-only ZIP to private R2
./Cinter all mac publish beta     # macOS only to beta
./Cinter all linux publish internal  # Linux only to private R2
```

CinterForge Terminal is a reproducibly source-built product for **macOS, Windows and Linux**, with a separate optional unified DevTools distribution. A clean developer producer can regenerate its required outputs from an authored checkout and an empty sibling `Builds` tree; a consumer who installs the app does **not** run developer Setup.

This chapter describes the **repository build driver**. The Game Terminal's game commands and the `code` command are described in the [User Manual](Documentation/01%20-%20User%20Manual.md). When this repository is loaded in Code-OSS, these same `./Cinter` commands run from real integrated platform terminals.

## Owner boundaries

Terminal is the desktop consumer. CraftMaster owns the native converter, Minecraft hosting dependencies, report and pack assets. Server owns the shared hosted runtime. Setup acquires their current verified inputs (using existing sibling source when available); Build assembles the target-specific owner Stage into the native Terminal. The raw Terminal checkout deliberately does not contain copies of the owner report, Bedrock access/properties or server lifecycle controller. Python Setup validates the interpreter, not an incomplete application checkout. Installed-app acceptance belongs to Test.

Use the full source replacement for Drop 72: an overlay alone does not retire deleted source files. Keep sibling Builds and its verified dependency caches.

## Dirty-checked Setup

`./Cinter setup all` and `./Cinter setup win` reuse a completed Setup when
their authored Setup inputs and staged dependencies have not changed. Before
starting either the LinuxKit `c` producer or the shared x86-64 `t` guest, the
CLI checks a versioned receipt in
`Builds/Intermediates/CinterForgeTerminal/SetupCache/`. The receipt is written
**only after** the entire normal Setup succeeds and its owned VMs have shut
down. The read-only check inventories the already-staged toolchains, runtimes,
images and app dependencies using file identity/size/mtime/ctime; no Docker
process or VM is started to check a cache hit. Existing Build and Test phases
retain their stronger independent integrity and functional acceptance checks.

On an unchanged retry, Setup reports `CURRENT` and skips provisioning and VM
startup. On any missing or changed required input or output, it reports `DIRTY`,
invalidates the previous receipt and runs the normal reproducible Setup.
Individual provisioners may still reuse their own verified artifacts; source
changes conservatively invalidate the aggregate receipt. Interrupted or failed
Setup never writes a successful cache receipt. The authenticated **internal**
Lagomorph snapshot is still checked on every Setup invocation; when its local
source bytes and Macintosh metadata match the remote index, the large source
ZIP is not downloaded or unpacked again. This is not a way around Bedrock EULA
consent or a substitute for real Test acceptance.

All receipts, logs and downloads remain under the sibling `Builds` directory.
Build, Stage, Test and installed native-app runtime never provision or repair
Setup-owned dependencies.

## Optional published CraftMaster dependency

CraftMaster's native C++ CLI is maintained in the separate
`cinterforge-craftmaster` repository, not compiled from Terminal. Until its
first complete release is published, Terminal Setup leaves it alone. When
explicitly selected, **Setup alone** downloads the channel's signed R2 or
public HTTPS manifest and each native ZIP, verifies size and SHA-256, extracts
the staged assets, and rechecks local file hashes on subsequent Setup runs.

```sh
CINTER_CRAFTMASTER_CHANNEL=beta ./Cinter setup all
# Use internal (private CDN) or release instead of beta when appropriate.
```

The packages are stored under
`<workspace>/Builds/CinterForgeTerminal/Dependencies/CraftMaster/{mac,linux,win}/`.
`./Cinter setup win` selects only the Windows package. The shared Cloudflare
contract is `CinterForgeCraftMaster/Distribution/` in the private developer
bucket and public release bucket, and `CinterForgeCraftMaster/Distribution/beta/`
in the public beta bucket. There is no new CraftMaster HTTP server or port.

**The initial CLI advertises `java_to_bedrock=false` and cannot convert worlds.**
Downloading its placeholder package is not acceptance of working world
conversion or automatic inclusion in the installed Terminal app; native
Build/Stage packaging and runtime job orchestration remain separate integration
work. Do not enable a user-facing Convert action until the exporter is linked
and accepted.

## Existing lifecycle tests and durable lifecycle logs

Builders run `./Cinter` lifecycle commands only; there are no separate
manual source-layout preflight commands. `setup all` provisions the required
dependencies and reports failures from the operations that encounter them.
`test mac` runs the single `host/lifecycle/test.py` real smoke suite
against the completed staged release, plus a native WebView source syntax check. `all all` performs Setup → Build → Stage
→ Test on the Mac without publishing or claiming Windows/Linux native GUI
acceptance. The `all all publish` form runs the same phases and, only if Test succeeds,
packages a **dry run** without uploading. To upload explicitly, add `internal`,
`beta` or `release` after `publish`. A failed phase stops the sequence before
publication.

Code Setup uses the maintained CinterForgeCode fork. Prefer the complete local sibling checkout without pulling/resetting it; otherwise Setup clones/fast-forwards `cinterforge/cinterforge` under `Builds/Applications/CinterForgeTerminal/Dependencies/Sources`. The fork's `.nvmrc`, `packageManager` and `pnpm-lock.yaml` control provisioning. Setup installs the dependency closure in a disposable Builds worktree; it does not compile the browser workbench. Build uses the existing server-web bundler and Gulp scripts, applies the Terminal browser integration patches only in the disposable worktree, and assembles `Builds/InteractiveFiction/CodeOSS/Web`. The existing browser extension and static runtime validation remain mandatory. A metadata snapshot of the entire source checkout and verified output inventory skip unchanged compilation. If a source edit changes the snapshot without changing install inputs, Build refreshes the disposable worktree using the Setup-acquired pnpm store with offline resolution. Missing dependencies or changed lockfiles require Setup. The Voxel path follows the same maintained-fork policy, using npm and the fork's own `build-web` script through the existing Server adapter. No new public lifecycle commands. Native fork build and staged browser acceptance remain required.

Windows Setup also prints START/PASS/FAIL lines and an elapsed-time heartbeat
every 15 seconds during blocking dependency checks, Wine initialization,
and staged tool verification. These lines appear in the same lifecycle log; they are
not guessed completion percentages; the initial Wine boot now fails after 180 seconds if it cannot complete.

**Setup graphical preflight (both Linux and Windows):** After provisioning the
existing Linux sample and Windows cross images, and **before the first Wine
process**, Setup starts a temporary `Xvfb :99` screen in each isolated guest,
uses `xdpyinfo` to verify an actual 1280×800/24-bit X11 connection, connects
to `x11vnc` over loopback TCP and validates the RFB protocol banner, then
fetches `/vnc.html` from the guest's `websockify`/noVNC endpoint.  These are
real connection checks, not `--help` or executable-presence checks. Any
failure aborts Setup with the service logs and durable results at
`CinterForge/Logs/CinterForgeTerminal/{linux,windows}-gui-preflight.{log,json}`.
The checks run without published ports or external network access; all
preflight servers stop afterward. Every graphical Windows execution, including
`wineboot --init`, performs the same checks **inside its own container** and
runs Wine on the *verified live display* rather than another Xvfb instance.
This does not certify Windows PE or native GUI behavior; those are separate
acceptance gates. Build, Stage, Test and runtime never provision/repair these
services.

Each lifecycle command streams its output to the console **and** writes a
UTC timestamped `.log` plus a PASS/FAIL `.json` summary under
`CinterForge/Logs/CinterForgeTerminal/Lifecycle/`. Stable
`<command>.json` summaries identify the corresponding current logs.
Failures remain available after console output scrolls away; `status all`
remains read-only and does not create logs. See [Lifecycle Testing](Lifecycle%20Testing.md).

## Lifecycle: one owner for each stage

| Phase | Responsibility | Must not do |
|---|---|---|
| **Inspect** | Identify source, platform/ABI, rights and licenses, required inputs and hashes; report readiness | Change an installed user environment as an implicit side effect |
| **Setup** | Download/verify and **extract verified published ZIPs/DMGs only here**, into canonical sibling `Builds` when needed; provision pinned toolchains, **native Debian wixl/msitools toolchain inputs**; no smoke/acceptance tests | Leave Setup VMs running; shift extraction to Build or Stage |
| **Build** | Compile and sign three unpacked native apps; record the unified DevTools input inventory directly in `Builds` | ZIP/UnZIP, download, Stage or restart |
| **Stage** | Copy only built native application outputs to `steamapps`; do not stage DevTools, which stays at shared `CinterForge/Toolchains` | ZIP/UnZIP, provision, download or rebuild |
| **Test** | Run `host/lifecycle/test.py` (12 real source/artifact/system smoke checks), Bedrock, guest Bash/VNC, native MSI compiler acceptance; record evidence | ZIP/UnZIP, provision or download |
| **Publish** | Create the **Mac DMG, three ZIPs and Windows enterprise MSI only here**; notarize beta/release Mac DMGs; perform read-only CDN checks on dryrun, otherwise upload and verify | Run during ordinary `all all`, upload without an explicit destination or provision toolchains |
| **Reboot** | Restart only named running component: `server`, `docker`, `colima` or `app` | Build, Setup, Stage, ZIP/UnZIP or Publish |

Setup owns first-time toolchain provisioning and all extraction of verified published release ZIPs and Mac DMGs. Build produces an uncompressed four-target `four-built.json` inventory under `Builds/Applications/CinterForgeTerminal/Distribution/`; large DevTools source files stay in their canonical `Builds` locations without an extra 7 GB copy. Stage copies those files directly to Steam and verifies them, using fast unchanged-file receipts. Publish alone generates the Mac DMG, three distribution ZIPs, and an independently verified Windows x64 MSI. Reboot never compiles or packages.

## Publish channels (explicit upload authorization)

`./Cinter publish` and `./Cinter publish cfterminal` default to `dryrun`.
They prepare and verify the Mac DMG and the three ZIPs under sibling Builds,
then perform **read-only authenticated list checks** of both configured R2
buckets. Dryrun does **not** upload to either CDN, download the archives,
submit to Apple notarization, or edit README. It may reuse verified local
archives rather than recompressing unchanged DevTools.

| Mode | Destination | Purpose |
| --- | --- | --- |
| `dryrun` (default) | Local `Builds/Applications/CinterForgeTerminal/Distribution` | Package and verify both CDN connections; zero uploads |
| `internal` | `cdn-assets-dev` / `CinterForgeTerminal/Distribution/` | Internal developer/test builds |
| `beta` | `cinterforge` / `CinterForgeTerminal/Distribution/beta/` | Externally accessible test builds; verified unsigned HTTP |
| `release` | `cinterforge` / `CinterForgeTerminal/Distribution/` | Production/public release, unchanged stable URLs |

### Target-scoped lifecycle and Windows MSI

Every target selector is accepted in the same lifecycle form:

```bash
./Cinter all mac
./Cinter all win publish internal
./Cinter all linux publish beta
./Cinter all all publish release
```

`mac`, `win`, `linux` and `all` each run Setup → Build → Stage → Test,
with optional explicit Publish mode (`dryrun` if omitted). Targeted Build,
Stage, Test and Publish never package or upload other application platforms
or the optional **DevTools** archive. A Windows-only Setup provisions the
pinned Windows cross-build tools and MSI toolchain without LinuxKit/Bedrock
or Lagomorph Setup. The macOS/Linux Setup commands currently reuse the broader
common toolchain Setup, but still Build/Stage/Test/Publish their selected target.

**Native Debian `wixl` + `msitools`** are provisioned in the pinned Windows-cross
image **only during Setup**. Both are native Linux executables. WiX 3 Windows
binaries, Wine Mono and a PE32 Wine loader probe are not MSI compiler dependencies.
Setup compiles a *real tiny x64 MSI* from `README.txt`, checks Windows Installer
tables with `msiinfo`, and extracts the embedded README with `msiextract`. It also
compiles the identical minimal installer schema with the actual application
launcher filenames. No unsupported WiX UI extension or branding elements are used.
Results are recorded in
`CinterForge/Logs/CinterForgeTerminal/windows-msi-preflight.json` and
`CinterForge/Toolchains/WindowsMSI/msi-preflight.json`.
Setup fails if those real acceptance checks fail; a tool version probe alone
cannot pass. Only Setup provisions or changes the OCI image; Publish checks the
existing staged image and Setup acceptance receipt. The other patched Wine 11.15
MSYS2 shell/runtime verification remains separate and unchanged, as do the
Setup-managed `CinterForge/CFTVM` Colima/Wine guest-native volume paths and the
180-second Wine prefix initialization timeout.

Publish consumes the **existing unpacked Windows Build receipt** to create
`Builds/Applications/CinterForgeTerminal/Distribution/CinterForgeTerminal-win.msi`.
The MSI defaults to **`Program Files\CinterForge\CinterForge Terminal`**
(64-bit per-machine install), uses deterministic per-version `ProductCode`
and a stable `UpgradeCode`, and registers itself in Windows **Installed Apps / Add
or Remove Programs** with normal MSI uninstall enabled. Its single Start-menu
shortcut is owned by the installed executable's MSI component and removed by
the standard `RemoveShortcuts` uninstall action. It has no separate shortcut
creation script or installer UI and does **not** contain optional DevTools.

Setup compiles the real template MSI and inspects its compiled `Property`,
`Directory`, `CustomAction`, `InstallExecuteSequence`, and `Shortcut` tables for
per-machine scope, a Program Files default, manufacturer/name/version/product
identity, `RegisterProduct`/`PublishProduct`, and managed shortcut creation and
removal. A Type 51 `SetARPINSTALLLOCATION` assignment resolves `[INSTALLDIR]`
after `CostFinalize`, so Windows Installer can populate InstallLocation for
Add/Remove Programs. Windows Installer itself creates its native uninstall
registry entry and `UninstallString`; the package does not write arbitrary
uninstall registry keys. **Wine registry visibility is not a release gate**:
Wine is not native Windows Installed Apps. The MSI Setup receipt records the
compiled table evidence; actual Windows installation, registration, placement,
Start-menu removal, upgrade, and uninstall must be checked on a Windows PC
before promoting the MSI to production. Publish refuses an invalid Setup
receipt, but the receipt must not be represented as native Windows acceptance.

The canonical Windows download `CinterForgeTerminal-win.zip` contains **only**
`CinterForgeTerminal-win.msi` (one archive member, no directory wrapping),
not the entire staged Windows product folder or the bare MSI. The Windows
scoped `win-artifacts.json` records the ZIP hash,
its size, and the enclosed MSI SHA-256. Both target-scoped Windows Publish and
full four-artifact Publish use this same route. Local ZIP construction and
byte-for-byte extraction verification must finish before full-channel uploads.
MSI signing, when configured, must occur before this ZIP step; the current
pipeline does not claim an Authenticode signature without a Windows signing key.

On Apple Silicon, Setup also provisions pinned `msitools=0.106` through the
existing micromamba-managed macOS prefix under `Builds`, without Homebrew or
global installs. The subsequent Test phase compiles and inspects a native ARM64 smoke
MSI and the full installer template. Once Test acceptance is recorded in
`CinterForge/Toolchains/WindowsMSI/mac-native-msi-preflight.json`,
Publish uses native `wixl`, `msiinfo` and `msiextract`, avoiding Docker/QEMU for
MSI assembly. Publish **never installs tools**. Older verified Test receipts, other
hosts and native compiler failures use the already-provisioned Debian AMD64
Docker toolchain as fallback. The MSI input fingerprint is based on verified
SHA-256 content, release and packaging recipe, not timestamps, so identical
Windows builds reuse the same verified MSI. A changed or damaged MSI is rebuilt
in clean scratch and verified before atomically replacing the distribution MSI.
Actual Windows installation, upgrade and uninstall acceptance remain required
before production deployment. These packages are not Windows code-signed
unless a separate signing identity is configured and verified.

Target-only publishing writes `mac-artifacts.json`, `linux-artifacts.json`, or
`win-artifacts.json` to the existing channel root; separate local
`<target>-packages.json` receipts cache unchanged archives without modifying the
original all-platform `four-artifacts.json`. Windows `win-artifacts.json`
covers the single MSI-only Windows ZIP. Full publishing includes that same
installer ZIP as the Windows entry in `four-artifacts.json`, verifying the MSI
**before uploading any full-release artifacts**.
Only changed scoped artifacts need R2 transfer/round-trip checks, and DevTools
are not consulted in a scoped run. Internal testing publishes to private
`cdn-assets-dev/CinterForgeTerminal/Distribution/`.

Only `beta` and `release` demand public notarization/Gatekeeper verification
of the Mac DMG. Only `release` can update the managed public README download
section and production Lagomorph sidecar. The beta folder has its own
`four-artifacts.json`, isolated from production. Both CDN publications verify
R2 content by SHA-256 after upload, and public channels additionally verify
unsigned HTTP delivery. Use `./Cinter verify beta` or `./Cinter verify public`
if public CDN propagation is delayed; these checks do not re-upload packages.

For repeated publication, the verified local DevTools ZIP is reused using its
Build content fingerprint and archive identity, without another multi-GB hash
or recompression pass. When publishing from a different BUILDER without the
local DevTools ZIP, explicit channels consult only the existing small R2
manifest: a matching Build fingerprint, object size and R2 modification-order
check allow the already published ZIP to be referenced directly, with **no
local ZIP creation, SDK upload or SDK download**. When a Mac/Linux/Windows
package changes, only changed packages are transferred and SHA-checked; the
previously verified DevTools object remains untouched. Any SDK input change or
insufficient remote verification makes Publish create and verify a new ZIP.
Dryrun still prepares/verifies all four local artifacts and never uploads.

The commands remain atomic: no implicit Build, Stage or Setup during Publish.
For combined runs, `./Cinter all all publish` is **still dryrun**;
`./Cinter all all publish beta` and `./Cinter all all publish release` are
explicit uploads, and execute only after all earlier phases pass.

## macOS direct distribution: signed drag-to-Applications DMG

Local `./Cinter all all` may use an ad-hoc macOS signature if no
Developer ID is configured; this is appropriate for local development,
**not** for public downloads. The Xcode project's **Release** Signing &
Capabilities configuration selects the Developer ID Application certificate
and Team for both Xcode and `./Cinter` publication, including in the embedded
Mac Bash shell. The CLI resolves Xcode's macOS SDK-specific signing settings
against valid identities in the host user's Keychain; no duplicate certificate
or manually exported signing-identity variable is required. The private key
never leaves Keychain.

Apple notarization separately requires an authenticated `xcrun notarytool`
Keychain profile. The Xcode Release `CINTER_MAC_NOTARY_PROFILE` setting names
that profile; it is **not** the app provisioning profile. On an explicit public
beta/release Publish, the pipeline checks Xcode's selected profile first, then
its previously validated per-machine profile name under sibling
`Builds/Applications/CinterForgeTerminal/Configuration/notary-profile.json`, then the
standard `CinterForgeTerminal` profile name. It validates access to Apple's
notary service **before any MSI packaging or CDN upload**. If the profile is
missing, interactive Mac Bash offers to reuse another stored profile or runs
Apple's own password-masked `notarytool store-credentials` prompt once for the
Xcode-selected Team. The private key and notarization credentials remain in
the user's macOS Keychain; only a nonsecret profile name is remembered in
Builds. A noninteractive builder with no profile fails before packaging. A
network/authentication failure never overwrites stored credentials or causes
an unnotarized public upload. No standalone shell setup command is required;
`./Cinter publish beta` completes this flow inside CinterForgeTerminal.

```sh
./Cinter all all publish release  # explicit full lifecycle and public Release
# Or, separately, from the same integrated Mac Bash shell:
# ./Cinter all all
# ./Cinter publish cfterminal release
```

Build signs the final filtered macOS packaging copy with the Developer ID,
hardened runtime and timestamp, submits a temporary ZIP to Apple notarization,
staples the accepted ticket to a **Publish-only copy** of the already-signed
Build app, revalidates its signature, then builds `CinterForgeTerminal-mac.dmg`
with the app icon, an `/Applications` shortcut, and an installation `README.md`.
Publish notarizes and staples the final DMG, verifies its mounted contents and
Gatekeeper status, and only then uploads the manifest and image.
Stage directly copies the already-signed unpacked Build app. Public Publish
independently checks the *final DMG's mounted app* with `codesign`, `stapler validate` and Gatekeeper before
uploading. A missing identity/profile or rejected notarization must fail
explicitly; it must never silently publish an ad-hoc developer build.

The first actual downloaded DMG and Mac application must still be tested under normal
Gatekeeper quarantine. Notarization and DMG-level checks alone are not a
substitute for native interactive acceptance.

## Repository commands

```sh
./Cinter setup all              # prepare and verify the complete source producer closure
./Cinter build cfterminal all  # compile/sign four unpacked outputs under Builds
./Cinter stage all              # copy validated unpacked files directly into steamapps
./Cinter reboot server          # restart Python and reload JS/HTML/CSS WebView
./Cinter reboot docker          # restart owned engine and both reusable guests
./Cinter reboot colima          # restart owned VM, Docker and both guests
./Cinter reboot app             # restart already-built native application
./Cinter test mac               # target-native macOS acceptance
./Cinter status all             # read-only package/stage status
./Cinter all all                # Setup -> Build -> Stage -> Test; NO publish
./Cinter all all publish        # Setup -> Build -> Stage -> Test -> local dryrun only
./Cinter all all publish beta   # explicit beta upload after Test PASS
./Cinter all all publish release # explicit production upload after Test PASS
./Cinter all mac                # macOS-only Build / Stage / Test after shared Setup
./Cinter all win publish internal   # Windows MSI-only ZIP, private Cloudflare
./Cinter all linux publish internal # Linux ZIP only, private Cloudflare
./Cinter all mac publish beta       # Mac DMG only, public beta
./Cinter windows cross-test     # Windows PE / Wine cross-compatibility evidence
./Cinter publish                # default dryrun: package + read-only test of both CDNs
./Cinter publish cfterminal dryrun  # same explicit dryrun
./Cinter publish cfterminal internal # internal CDN; not public
./Cinter publish cfterminal beta    # public CDN /beta/ folder
./Cinter publish cfterminal release # existing public production location
./Cinter fetch all              # verified private development retrieval
./Cinter fetch public           # verified public retrieval
```

On Windows, the equivalent supported source bootstrap is `Cinter.cmd`; the installed Terminal application is not the repository bootstrap script. Native Host diagnostics and build actions are available under `./Cinter host ...`; there is no separate `CPH` launcher. App-specific publishing, such as Lagomorph media, remains an explicit, separately scoped operation and is not silently included in a normal Terminal app publish.

**`all all` never publishes, and `all all publish` is dryrun-only.** Only `all all publish internal|beta|release` performs an upload, after Test succeeds. The beta and release paths both enforce the notarized-macOS-release gate, SHA-256 checks and unsigned public HTTP verification. Neither dryrun nor beta changes the production README download links. A failed Setup, Build, Stage, Test, or Publish exits nonzero and is captured in the normal lifecycle log. Successful automated Test does not by itself establish interactive native Windows/Linux GUI acceptance. This applies in the Code-OSS workbench as well. A Code-OSS workspace with `CinterForgeTerminal` loaded can edit any permitted source file and invoke this **same** lifecycle through its real Mac, Win and Linux integrated terminals. The host's producer creates all three target applications; genuinely native Windows and Linux GUI acceptance still takes place on their respective target systems.

## Setup from empty generated state

The producer assumes the authored Terminal repository and documented external inputs exist, but **does not assume pre-existing VM disks, caches, OCI images, LinuxKit images, Python installations or local Docker services**. It uses Xcode as the only assumed preinstalled Mac development suite, with normal OS security/virtualization authorizations.

1. Resolve `<repo>/../Builds` and all generated paths, establish pinned source, tools and archive hashes, verify input licenses and acquire the supported toolchain closure.
2. Mac Bootstrap provisions Xcode-dependent tools, signed Lima, Docker CLI/Buildx, LinuxKit CLI and pinned, prebuilt native macOS ARM64 QEMU (both `qemu-img` and `qemu-system-x86_64`) **without starting a VM**. LinuxKit Setup starts the single `c` Docker producer for the ARM64 kernel and guest runtime inputs. Use short physical Lima/Colima paths under `CinterForge/CFTVM/U`, pinned tools and signed/entitled VM-host processes. No Docker Desktop/Homebrew dependency.
3. Compile/verify the **custom ARM64 LinuxKit kernel with VirtioFS enabled**, package its kernel/initrd/cmdline and Mac LAN relayd launcher, and refresh its generated guest manifest when inputs change. Cache hits require hash/receipt validation; clean state builds from pinned source.
4. Build/verify the ARM64 kernel, guest glibc and ARM64 NetherNet probe through the **same** `c` producer; release `c` before the actual LinuxKit/Bedrock guest acceptance. After Bedrock passes, start the separately managed QEMU **x86-64** `t` Docker guest and build the single Debian AMD64 Linux/Windows image there, not through ARM64 `c` binfmt/Rosetta. Reuse `t` for cross-build, Wine/MSYS2, Linux Bash and both VNC acceptances; release it on success, failure or interruption. Do not introduce a `w` VM or depend on CFOS's comprehensive Ubuntu image.
5. Provision/check portable Python and native runtime closures for each release target, the Code-OSS web workbench and extensions, JS Z-machine, game/IF catalogs and native WebView dependencies. The maintained Code fork uses its own pnpm workspace and lockfiles, including its declared installation roots; the old upstream npm Copilot installation patch is retired. The existing nonproduction extension exclusion remains a browser packaging decision. The CinterForge-owned browser extension remains intact. Connecting a local AI provider (including Pleias) is separate from provisioning the editor; this does not claim that chat inference is configured. For Lagomorph, **pull the complete authored `Builds/Lagomorph` tree from the authenticated internal CDN before generating its HFS disks**. Download a single `Builds-Lagomorph.zip` snapshot from the internal `cdn-assets-dev` R2 bucket; verify its committed manifest, whole-ZIP SHA-256, each file hash and empty directories before updating the local source. Previously published per-file snapshots remain readable for migration. A missing snapshot is a Setup error; the source pull must not contact public release media. Respect independent licensed media inputs rather than fabricating substitutes.
6. Provision and verify the official Bedrock archive and guest runtime inputs needed for later acceptance (respecting the official EULA). **Do not launch Bedrock or run an acceptance test during Setup.** Test subsequently starts a disposable isolated server, checks networking/console, and stops it; never touch the player's worlds.
7. Write versioned setup manifests and logs. On success, error, interrupt or owning-process death, stop the owned `c` LinuxKit producer, `t` AMD64 producer and temporary children; leave unrelated VMs untouched. Persistent managed caches may be retained for the next validated build.

Producer-time official Bedrock acceptance is separate from **end-user Bedrock installation**, which occurs on explicit request in the installed Game Terminal only after the user's own EULA acceptance. No Bedrock executable is bundled as a general-purpose freely redistributable native app component.

## Build: four unpacked outputs (no ZIP)

| Target | Output |
|---|---|
| **macOS** | Signed native app and bundled runtime files |
| **Windows** | Native executable, WebView2 and MSYS2 Bash runtime |
| **Linux** | Native ELF, GTK/WebKitGTK runtime closure |
| **DevTools** | Existing pinned multi-platform toolchains, referenced in-place under `Builds` |

Build creates `Builds/Applications/CinterForgeTerminal/Distribution/four-built.json`, containing hashes, paths, modes and fingerprints for all four outputs. It does not compress or extract anything. In particular, it does not duplicate the multi-gigabyte DevTools closure. Signing the filtered macOS app belongs to Build; notarization's temporary upload archive belongs to Publish.

## Stage: direct copy and verify (no ZIP)

`stage all` checks the Build inventory and copies its unpacked files into:

```text
<CINTERFORGE_ROOT>/Applications/
  macOS/CinterForge Terminal/<release>/
  Windows/CinterForge Terminal/<release>/
  Linux/CinterForge Terminal/<release>/
  DevTools/CinterForge Terminal/<release>/
```

Unchanged DevTools files are not copied again. Stage preserves unrelated files and existing user data and retains the macOS app replacement/rollback mechanism. It never downloads, extracts or creates an archive.

**Shared macOS VM:** Stage does not copy or provision guest state. Repository Setup
prepares the single `CinterForge/CFTVM/T/` guest. Once the user explicitly selects a
Source directory for DevTools, both developer and installed Terminal use that
same `CinterForge/CFTVM/T/`, protected by the existing exclusive Colima lifetime and
VM mutation locks. No second `~/Library/Caches/CFTVM/T` disk is staged. VM
state is not included in the application or DevTools distribution archive;
only the corresponding verified toolchains are published. Normal lightweight
app launch does not create `Builds` or start a guest.


## Reboot and application-owned guest lifetime

The native app checks for installed DevTools on launch (and after installation). If available, it starts one dedicated managed Colima `t` profile and Docker engine, with exactly one persistent Debian AMD64 container providing both native Linux Bash and Wine/MSYS2 Windows Bash. Every Terminal and Code-OSS session uses `docker exec` into that same guest with a separate platform PTY; tabs never create a new VM/container. The host filesystem and mounted volumes are made available inside guests, with macOS enforcing host permissions.

The native owner cleans up its single shared Debian guest container, Colima and Python services when quitting. An independent process watches the native app to recover ownership after Xcode Stop or a crash. Unrelated containers and Setup's `c` producer are never terminated. `reboot docker` restarts Docker and guests, `reboot colima` restarts Colima/Docker/guests, `reboot server` swaps the Python service and reloads the WebView, and `reboot app` relaunches already-built native binaries. Development `reboot server` reloads Python and authored web assets directly from the current repository without recompilation. Reboot never invokes Setup, Build, Stage, Test, Publish, ZIP or UnZIP.

The `t` profile has **one writable macOS host-root QEMU/9p share**, mapped to `/host/mac` in the VM and the one shared Debian guest container. This is not a folder allowlist: host paths, including `/Volumes/<disk name>` and paths containing spaces, retain their normal directory hierarchy. Do **not** add nested `/Volumes` or individual-drive shares on top of `/`: Lima rejects overlapping mount locations. Access continues to depend on the host's real filesystem permissions and on which mounted volumes the QEMU/9p mount actually exposes; Terminal never attempts to override those OS decisions. An old disposable `t` profile with overlapping shares is reconfigured at next startup, after checking that no unrelated containers are active. If the host virtualization layer refuses an external volume, that limitation cannot be solved by changing a Terminal-side folder permission.

A new native owner waits for the previous crash guardian to complete Colima cleanup before starting its guests. **`reboot server` keeps the same native app PID and reuses its existing guardian**, so a Python service reload cannot lock itself out or create another VM. If the native worker or HTTP listener dies unexpectedly, the native window closes and the guardian finishes cleanup. During shutdown, if the host Docker socket is unavailable, cleanup inspects the dedicated Colima profile over SSH before stopping it; uncertain or unrelated workloads produce an explicit failure rather than being killed blindly. No app-level restart triggers provisioning or any repository lifecycle phase.

## Test: observable application acceptance

Test the **actual staged native app**, not a loose sample window. The required behaviors include:

- Mac `WKWebView`, Windows WebView2 and Linux WebKitGTK actual launch, keyboard/focus/clipboard, native JS callbacks and the native File/Edit/New Terminal menu.
- Default **Game Terminal** with modified WarGames/JOSHUA, direct game commands, IF story launch/saves, Infinite Mac, museum navigation and unmodified Lagomorph easter egg.
- `code` → Code-OSS open folder/workspace, real file save, relaunch persistence, Mac three integrated platform terminals and Windows/Linux one native terminal; genuine in-workspace `./Cinter` operations.
- `devtools list|install|uninstall|report`, including confirmation, download size/path, hash and tool-version checks, the Markdown report and preservation of user content during removal.
- Bedrock runtime/EULA, official server launch, live Minecraft console attachment/re-attachment, server commands, host-relayed LAN connectivity, and shutdown of exactly the app-owned LinuxKit VM and helpers.
- Real per-platform package launch and exit, no orphaned owned children, no source-checkout dependency and no accidental implicit Publish.

A Mac-target-native run cannot prove Windows/Linux GUI acceptance. A Wine PE test and Linux Xvfb smoke are valuable evidence but do not replace real WebView2 or a native Linux desktop session. Test reports are generated under `CinterForge/Logs`, not committed as public design docs.

## Publishing, verification and distribution

`four-artifacts.json` describes the **one macOS DMG + Linux/Windows ZIPs (no DevTools ZIP)** with sizes, SHA-256 digests, release IDs and target metadata. Explicit private/public Publish selects the configured Cloudflare destination and checks remote results; Fetch verifies the same manifest and bytes before use. Client applications obtain public downloads without redistributing publisher secrets.

For Lagomorph, `./Cinter publish lagomorph public` uploads a single ZIP of the complete original `Builds/Lagomorph` tree to internal `cdn-assets-dev` and its staged ISO plus HFS floppies to the public `cinterforge` bucket. `./Cinter pull lagomorph source` retrieves and verifies only the internal source; this command is automatically part of Setup and `./Cinter all all`. `./Cinter pull lagomorph` explicitly restores internal source **and** published HFS media. The internal source snapshot is independent of the public application release number. Publishing remains explicit; Setup, Build, Stage and Test never upload artwork.

Game/media publishing—including the existing **Lagomorph** image/manual/Battles distribution—is independent and license-gated. Never publish private Steamworks assets, unlicensed Macintosh ROMs/system images, commercial game media, private repositories, or raw Build caches as public releases.

### README download links and publish completion

The first section of the public repository `README.md` contains three **current
native application download links** (macOS arm64, Windows x64, Linux x64),
versioned from the public `four-artifacts.json` release. Each separately installable DevTools component uses its own `devtools-<component>-artifacts.json` manifest, not the application manifest.

The repository entry point `./Cinter publish cfterminal release` uploads and SHA-checks the
three native release archives and the MSI sidecar, verifies access to the **public** HTTPS download URLs,
then updates the README links **locally** to that verified release. The download
block is bounded by stable comments so an update cannot overwrite other README
content. Repeated publication is idempotent and never runs `git push`.

If Cloudflare propagation is delayed (for example, an initial HTTP 403), the
publisher keeps its authenticated verified R2 receipt and leaves README
unchanged. `./Cinter verify public` retries the public HTTP checks without
reuploading release archives and updates README after success. The internal
and beta channels, dryrun, ordinary Build/Stage and Lagomorph-only publication
do not change production README download links. The operator reviews and commits the README
change to Git; public release publication does not automatically publish
source-code changes.

Before committing, inspect `git diff -- README.md` and verify the three URLs
using a browser or the approved public HTTP test. A release should not be
advertised as live merely because the source-level URL tests passed.

## Repository layout, logs and support

Only authored source and public documentation belong in this repository. All SDKs, Python environments, clones, caches, VM disks, logs, intermediate products and release ZIPs/DMGs are generated within sibling `<workspace>/Builds` (or documented installed game/runtime data within `steamapps`). No hidden home-directory cache is a mandatory input. Toolchain and acceptance diagnostics are under `CinterForge/Logs/CinterForgeTerminal` and named related `CinterForge/Logs` paths. `status all` is read-only and never upgrades a missing or untested artifact into a successful receipt.

## Standard direct-download Mac DMG convention

For every CinterForge macOS application distributed outside the Mac App Store:

- Build produces a **signed `.app`** with its product logo in `Contents/Resources/AppIcon.icns`; local Stage copies this unpacked app directly and never mounts a DMG.
- Explicit **Publish** alone creates `Product-mac.dmg` with the signed app, `Applications` symlink, and `README.md`. On public releases it notarizes/staples the DMG and verifies the mounted app. The resulting checksum and size go into the release manifest before Cloudflare upload.
- **Setup** alone downloads a verified published DMG, mounts it read-only into a managed `Builds/Intermediates` location and copies the app into the normal `Builds` location. Setup unmounts it even on failure.
- No Developer ID private keys, provisioning profile files or notary credentials ship in the image. Apple Keychain and Xcode own credentials; the existing `CINTER_MAC_SIGN_IDENTITY` / `CINTER_MAC_NOTARY_PROFILE` references remain supported.
- This DMG is a drag-to-Applications **disk image**, not a `.pkg` installer; `Developer ID Application` signs the app, while `Developer ID Installer` is reserved for `.pkg`.

The reusable image helper lives in `host/mac/mac_dmg.py`. It accepts the app path, volume name, README, and target path so the same packaging convention can be applied to other CinterForge Mac applications without introducing another lifecycle phase.

### Lagomorph HFS build on the existing Linux guest

On macOS, Setup reads the author-owned classic Macintosh files and their
FinderInfo/resource forks using the existing `ditto`/AppleDouble process. It
converts them to MacBinary II in sibling `Builds/Intermediates`. The **existing
`t` Debian AMD64 image** (already provisioned for Linux Bash/Wine/MSYS2)
then assembles all three HFS Standard volumes in one network-disabled Docker
execution, round-trips the classic application and verifies its resource fork.
It uses the official Debian Bookworm `hfsutils` 3.2.6-15 AMD64 `.deb` (SHA-256
pinned to Debian's published hash) because Debian Trixie does not ship this
package. The 78 KB `.deb` is downloaded and verified by Mac Setup and extracted
**inside Linux**, with no Homebrew, no host-global installation, no extra VM,
and no Wine-image rebuild. Source assets remain unchanged; generated media are
published only with the separate Lagomorph publish command.

### Diagnostic beta — broad Hardened Runtime experiment

`./Cinter all all publish beta` signs the macOS Beta with **all six** Xcode
Hardened Runtime exceptions enabled at once (JIT, unsigned executable memory,
DYLD variables, disable library validation, disable executable page protection,
and Debugging Tool). The same applies to an explicit Mac-only Beta Publish.
These exceptions apply to the diagnostic Beta only: ordinary Builds and
`publish release` do not enable them. The `Debugging Tool` entitlement is
`com.apple.security.cs.debugger`, **not** `get-task-allow`, which can cause
Apple notarization to reject a release. The final signing and notarization
still must succeed; the Beta is not considered verified until the actual
signed customer artifact passes the existing release checks. Never ship this
broad-exception signing policy in production.

## Classic Macintosh 68K application (System 7+)

The `app/68k/` target compiles a genuine classic Macintosh
`CinterForgeTerminal` APPL using the offline, Setup-provisioned Retro68 toolchain.
Build generates classic Finder icons from `app/build/resources/AppIcon.png`,
Game Card pixels from `webapp/cards/GameCard.png`, and a raw **8 MiB HFS
Standard** disk with Finder volume name **CinterForge Terminal**. It reuses
Lagomorph's proven HFS formatter, MacBinary resource-fork handling and
root-level `APPL` packaging, while placing the editable `Game.txt` at the
root and extra resources under `Support Files`. Neither the
compiler nor Docker is required by the running Mac emulator.

This is a **fourth CinterForge Terminal application platform**, independent of
Assets/content packs. The immutable raw application artifact is named
**`CinterForgeTerminal.68k.img`** (no ZIP). Build owns
`Builds/Applications/CinterForgeTerminal/Build/68k/CinterForgeTerminal.68k.img`;
Stage copies the verified image into
`Builds/Applications/CinterForgeTerminal/Distribution/CinterForgeTerminal.68k.img`,
next to the Mac DMG, Windows ZIP and Linux ZIP created during Publish.
Build and Stage receipts remain under
`Builds/Intermediates/CinterForgeTerminal/InfiniteMac/`.

To run only the 68K application lifecycle, with a fast, **offline** toolchain
check rather than full Setup:

```sh
./Cinter all 68k publish beta
```

This executes the 68K Setup check, Build, Stage, and Publish without
reprovisioning or rebuilding Mac, Windows, Linux, Bedrock, CraftMaster or
Lagomorph. You can also run each phase independently:

```sh
./Cinter setup 68k
./Cinter build 68k
./Cinter stage 68k
./Cinter test 68k
./Cinter publish cfterminal 68k beta
```

Supported publication channels are `internal`, `beta`, and `public`
(`release` remains a compatible alias). `all all publish beta` now includes
the 68K image as well as the existing application/DevTools outputs. The
publisher uploads only the selected 68K disk plus its scoped integrity
manifest and checks Cloudflare's authenticated SHA-256 round trip. Public
beta/release additionally require **HTTP 206**, HFS signature `BD` at byte
1024, and CORS for `https://infinitemac.org`. A failed public range check is
not a successful publication.

Supported **System 7, Mac OS 7, Mac OS 8 and Mac OS 9** emulator profiles mount
this image using Infinite Mac's `disk_url`, alongside the existing system disk
and `infinite_hd=true` software disk request. System 6 and earlier are
excluded. The existing fixed-media Lagomorph launch is not changed. Infinite
Mac manages the writable per-session overlay: neither edits to `Game.txt` nor
user files modify the published master. Real guest boot and game launching
still require acceptance in a supported emulator; source and HFS checks do
not establish guest acceptance.


### Independent DevTools producer

For a clean local developer build, start with `./Cinter setup devtools` in
Terminal before Server Setup. The macOS tools live in the native CinterForge
Application Support root, which contains spaces. Setup corrects the Conda
`pkg-config` shell wrapper before executing its version and Cairo probes; it
preserves the package cache and does not require reinstallation. A consumer
manifest GET fails immediately with its actual URL/error (including HTTP 404);
it does not retry or invoke the independent producer automatically.

From the Terminal repository, `./Cinter all devtools publish beta` provisions the toolchain from upstream inputs, builds its inventory, stages and tests the SDK, and publishes the individual DevTools ZIPs and their manifests from the tested inventory. It does not build Terminal, CraftMaster, Server, Code-OSS, game media, or any Creative Suite product. Mac/Xcode and network access to upstream tools are prerequisites; an existing SDK or another CinterForge build is not. The SDK remains in `CinterForge/Toolchains` and does not copy live VM disks. `./Cinter all all publish beta` builds/publishes applications, including 68K, but never builds or publishes the SDK. Terminal and Server Setup reuse a compatible local SDK, otherwise download the beta components and verify their manifests and bytes. `CINTER_DEVTOOLS_DISTRIBUTION` may select the existing production HTTPS Distribution instead. There is no source-build fallback in consumer Setup. Publish the independent beta SDK before testing a clean consumer. Native end-to-end acceptance of this split is pending.


## Product dependency acquisition (Drop 16)

Terminal uses a complete local CraftMaster sibling as-is and delegates local owner Setup/Build/Stage through the existing dirty gate. Otherwise Terminal Setup acquires the verified CraftMaster platform archive from the owner's public beta distribution (or release via `CINTER_CRAFTMASTER_DISTRIBUTION_CHANNEL=release`), restoring the canonical `Builds/Applications/CinterForgeCraftMaster/Stage/<platform>`. Build reuses that Stage without compiling CraftMaster. It contains the native binary and actual owner-authored runtime/data files. A missing/invalid publication is an error, not authorization to clone a product. For local CraftMaster only, its Setup may clone its maintained LevelDB source library if absent. Published CraftMaster requires no LevelDB source. Server/Code/Voxel prebuilt handoffs are not implemented yet; missing local inputs for those integrations still block Setup. DevTools remains an independent published SDK. Native acceptance remains required before release.

### WebApp prerequisite for application Build

Before building a new Terminal application, run the existing owner lifecycle
for Server → CraftMaster → Plugins → WebApp. The Website's `./Cinter build web`
produces `Builds/WebApps/CinterForgeWebApp/2026/manifest.json` and the integrated
`websites/dev` tree. Terminal validates the existing owner receipt; it does
not build WebApp or Packs during Stage. A missing or mismatched site stops
application Build with its actual path. The reusable Host SDK lifecycle is
unchanged. The new site is packaged but not yet selected as the native shell.

### Desktop Card service prerequisite

Terminal Build consumes the Server-owned `Builds/Applications/CinterForgeServer/Staged/0.1.0/Environments/<target>/<arch>/CinterEnv.zip` alongside the verified WebApp package. The target tuples are mac/arm64, win/x64 and linux/x64. The application build copies the current Server source into its immutable `CardService/Application` payload and verifies the archive manifest before extracting the interpreter. Native launch reads `CardService/launch.json`; it does not download, provision or inspect a checkout. Complete the existing Server → CraftMaster → Plugins → WebApp → Terminal lifecycle before installing.


**Native host storage (December 15, 2026):** `Toolchains`, `CFTVM` (U and T), and all first-party `Logs` live directly under the native `CINTERFORGE_ROOT`, never under developer Builds. Builds remains the owner of produced application artifacts and disposable build intermediates. The pinned Endstone wheel cache is `Builds/Applications/CinterForgeCraftMaster/Endstone`; the public CDN object prefix is unchanged. CinterForgeOS remains out of scope.
