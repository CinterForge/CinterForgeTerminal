# CinterForgeTerminal — Lifecycle-only testing instructions

**Plan checkpoint: December 16, 2026 (Drop 83 delivered; Drop 84 unfinished).** The target contracts below supersede conflicting older design text. They are not release certification. Current native evidence: Terminal compiled on macOS; Stories published; Plugins built, staged and tested before R2 publication failed; Assets sync conflict, UCReg separation, end-to-end Plugins publication and installed Terminal launch remain open. Do not publish or expose unfinished features as available.

### Current release sequence

1. Finish Registry separation and newest-file-wins synchronization; verify Kevin's clean Setup without Registry.
2. Complete Assets/Content private publication and Plugins native publication/consumer acceptance.
3. Restore Converter WebApp integration, build integrated Website/WebApp, stage and launch Terminal on macOS; verify free features and actual Catalog/installer runtime.
4. Finish hosted accounts, entitlements and cash register (real test Checkout, signed webhooks, grants, refund/revocation), then release Terminal. Companion follows; Code, Creative Suite I (Forge/Voxel), scoped Converter, IF/RuntimeSDK/Minecraft/Publisher and Candlewood, remaining Creative Suite, Identifire and Lagomorph follow the agreed phased roadmap. No unapproved release dates.

Native build success alone is not shipping acceptance. Clean workspace and installed-app tests, source/receipt continuity, supported UI, independent data install, offline Cinter, actual error reporting and rights checks are release gates.

### Independent UCReg lifecycle (planned; candidate not accepted)

Run from `CinterForgePlugins`: `./Cinter setup UCReg`, `./Cinter build UCReg`, `./Cinter stage UCReg`, `./Cinter test UCReg`, `./Cinter publish UCReg`, or `./Cinter all UCReg`. The source warehouse `Builds/Registry/UCReg` and Registry inputs remain private. Publish only reviewed, validated public artifacts from `Builds/Registry/Output` through the existing live Registry destination; preserve the existing manifest, ZIP/index and public consumer contracts. No Registry files in private Content distribution, standard Plugins distribution, Terminal or Installer Card payloads. Registry-related Magic, Pokémon and Yu-Gi-Oh! RAG production must be opt-in with explicit inputs. Kevin must be able to run the entire ordinary Plugins lifecycle without `Builds/Registry`, with no implicit Registry downloads. Identifire is Coming Soon; when released, its authorized Packs install required Registry data on demand. Existing local Registry data is not deleted. Do not run the new UCReg commands against Drop 83 as though already implemented.

### Rebuild boundary (current engineering rule)

Changes to maintainer-only build/publish scripts do not require rebuilding RuntimeEnv. Plugins consumes shared R2 publishing code directly from Server source. Terminal Card Service stages current application source separately from the tested Python environment. Catalog metadata changes do not rebuild Server; an actual consumer interface change requires restaging the affected application, not a blanket native environment rebuild. SDK changes rebuild the affected SDK only; native dependencies rebuild the affected environment only. RuntimeEnv currently includes overly broad tooling directories; narrowing packaging inputs and invalidation remains outstanding. Preserve shared runtime transport consumers and tested environment receipts. Drop 82's R2 timeout fix is source-consumed for Plugins, with no immediate Server rebuild.

**Updated:** 10 November 2026. This is part of the cumulative repository.

**The builder should run only the normal `./Cinter` lifecycle.** There are no
separate manual preflight, regression-test, browser, or log-inspection commands
required to complete this drop.

## Standard source build and verification (macOS builder)

```sh
./Cinter all all
```

This single command runs **Setup → Build → Stage → Test**. It does not
publish or launch the Terminal GUI. The explicit Test phase is the ONLY
place where release acceptance runs. Setup provisions all toolchains,
Bedrock/NetherNet inputs and guest images; Build compiles unpacked artifacts;
Stage copies/verifies those artifacts. None invokes the root smoke suite.

All **12** consolidated smoke checks live in **`host/lifecycle/test.py`**. The former
`tests/` directory, hundreds of micro-tests and JavaScript smoke harnesses
were physically deleted. `host/lifecycle/test.py` has a permanent rule: keep at most 50 tests;
if the count ever reaches 75, consolidate to fewer than 50. Real system tests
are preferred over fake Docker replies or monkeypatches. The suite performs
read-only receipt/signature/resource checks and real Bedrock/Linux/Windows
Bash/VNC/MSI acceptance on the staged macOS build machine. The official
Bedrock acceptance uses a disposable Builds workspace, never a player's world.
Missing setup inputs cause Test to fail; Test must not acquire dependencies.

Linux/Windows guest acceptance and its complete VM cleanup report are under
`CinterForge/Logs/CinterForgeTerminal/guest-connections-test.{json,log}`. The Bedrock
acceptance receipt remains at `CinterForge/Logs/CinterForgeTerminal/linuxkit-bedrock-acceptance.json`.
**A PASS requires the real Mac lifecycle**; source syntax checks performed
elsewhere cannot establish that guest VMs or native signing work.

When diagnosing a lifecycle phase, supported independent commands remain:

```sh
./Cinter setup all
./Cinter build all
./Cinter stage all
./Cinter test mac
```

No other test commands are expected from the builder. If one fails, the full
console transcript and a machine-readable result are retained automatically.

## CraftMaster dependency reuse and isolated Bedrock acceptance

Terminal consumes CraftMaster's latest completed owner Build/Stage receipts, not a
second Terminal-owned source fingerprint. When changing CraftMaster itself, run its
own lifecycle first. Existing successful owner outputs are reused by Terminal;
missing Build outputs bootstrap normally and a newer Build is staged on the host.
A Terminal-only edit never invalidates a completed CraftMaster Build. Windows DLL
assembly is reused when its native binary is unchanged.

Ordinary Setup acquires the immutable beta TestGrounds fixture in Builds, without
installing, scanning or comparing the playable Java save. Explicit `setup testgrounds`
can still request installation of that world under the normal preservation policy.
Test copies the verified fixture to a disposable Builds directory, uses an isolated
Bedrock package cache and unique Steam Run directory, and executes the real native
server smoke. The playable world and its Bedrock conversion are not acceptance inputs.
The normal server must be stopped before native acceptance to avoid a port conflict.
Acceptance logs remain under `CinterForge/Logs/CinterForgeTerminal/BedrockAcceptance`.

The Code-OSS reuse gate checks the existing source/adapter key and required Web
runtime rather than comparing a recursive output metadata inventory. Windows compiler
Build no longer executes Wine acceptance probes; guest acceptance remains in Test.

## Incremental DevTools Build (persistent dirty checking)

`./Cinter build all` stores a small per-target input/ZIP metadata cache in
`<workspace>/Builds/Intermediates/CinterForgeTerminal/ReleaseInputCache/<release>/`.
The first run with the new implementation may perform a full checksum comparison
of an existing artifact to establish the cache. Subsequent builds with unchanged
source toolchains and output ZIP identity print:

```text
[TERMINAL BUILD] devtools clean (cached inputs and ZIP): reusing ...zip
```

Changes to tools or the archive invalidate the fast path and trigger the
existing full ZIP and source SHA-256 verification. A real changed toolchain is
rebuilt; application-only changes cannot dirty DevTools. The cache does not
change release contents, publication requirements, or stage receipts.

**Builder action:** only the normal `./Cinter all all` lifecycle or the
existing `./Cinter build all` phase. The entire decision and final PASS/FAIL
appear automatically in `CinterForge/Logs/CinterForgeTerminal/Lifecycle/`.
If Build fails, provide the current `.log` named by `build-all.json`;
a prior successful Build log cannot explain a new failure.

## Automatic macOS Stage recovery (restart-safe-v2)

The November 10 `./Cinter all all` log shows Setup/Build **PASS** and Stage
**FAIL** because `CinterForge Terminal.app.previous-stage` already exists.
The exact error is emitted by the older Stage source, not the recovery code.
The corrected Stage prints this marker in the persisted lifecycle log:

```text
[TERMINAL STAGE] macOS recovery protocol: restart-safe-v2
```

After validating the release ZIP and candidate app signature, Stage recovers
interrupted states automatically:

- **App absent, backup present:** Restore the previous app before replacement.
- **App and backup both present:** Preserve the stale rollback copy under
  sibling `Builds/Intermediates/CinterForgeTerminal/StageRecovery/macOS/`.
  Works even when the Steam and Builds directories are on different devices.
- **Final installed app fails verification:** Roll back to the previous app.
- **Unsafe symlink or corrupted package:** Stop with an explicit failure; do
  not delete or overwrite untrusted contents.

A successful recovery includes `RECOVERED ...` in the Stage log if a stale
backup was found, then an `installed mac -> ...` message and a PASS JSON result.
No recovery line is expected when no stale backup exists.

**No Finder action or manual preflight is required.** To resume from the
already built ZIPs, the builder runs only:

```sh
./Cinter stage all
./Cinter test mac
```

Alternatively, `./Cinter all all` repeats Setup → Build → Stage → Test.
The Stage log and `stage-all.json` must show PASS on the real Mac
before considering this fix host-accepted. Container tests alone are not native
macOS acceptance.

## Development and installed-runtime log separation

The mode of execution is authoritative. Invoking `./Cinter` lifecycle commands
or launching Terminal explicitly in repository/VS Code development mode uses the
sibling workspace `Builds` for developer artifacts, dependencies, caches,
and `CinterForge/Logs/CinterForgeTerminal/Runtime/` for development server logs.

The shared Xcode **Run/Debug** scheme passes `--developer`; the native
launcher resolves the workspace's sibling `Builds` from its Xcode build product
path (under `Builds/Xcode/Products`) **before** starting the Python server.
Its runtime logs are at `CinterForge/Logs/CinterForgeTerminal/Runtime/`, and its
managed `t` guest state is under `CinterForge/CFTVM/T`. Xcode Debug is not sandboxed
so its already-verified developer toolchains can run in the sibling workspace;
Release signing and installed-app mode remain unchanged. No files inside
`Contents/Resources/Builds` are used as writable developer state.

An installed/downloaded native app uses the actual installed Steam library for
writable state, optional DevTools, and live Server and shell session logs:

```text
<selected-steamapps>/common/CinterForge/Logs/CinterForgeTerminal/server-*.log
<selected-steamapps>/common/CinterForge/Logs/CinterForgeTerminal/Sessions/*.log
```

**The installed app must never create or write `Builds`.** The packaged
read-only `Contents/Resources/Builds` directory is merely the historical
resource closure name, not a runtime output location. The Server Terminal tab
streams the same authenticated log and displays its exact disk location.

## Open Logs Folder and consolidated diagnostics

The native **Terminal → Open Logs Folder** command opens the active host log
folder (not a browser download, a VM disk or the signed app Resources):

- Repository lifecycle and Xcode developer runs: `CinterForge/Logs/CinterForgeTerminal/`
- Installed native app: `<selected-steamapps>/common/CinterForge/Logs/CinterForgeTerminal/`

The root contains `Lifecycle/`, `Runtime/` (developer Server Log and sessions),
`VM/c/` (Setup Lima serial/host-agent), `VM/t/` (app Lima serial/host-agent),
`Guests/VNC/`, `Guests/Launch/`, `Bedrock/`, and `CMake/` as appropriate.
The runtime writes guest GUI/VNC/launcher logs directly through the existing
host mount, and mirrors Lima's own files while booting. CMake's internal error
and configure diagnostics are copied after a lifecycle run; the active CMake
cache/build tree and Lima sockets/disks remain in their required build/state
directories. Operating-system-managed crash reports remain owned by the OS;
Terminal's own crash/error output and lifecycle FAIL records belong in Logs.
No code path should write new Terminal logs into guest `/tmp`, `Logs/Bedrock`,
or the Steam Bedrock server installation.

## Where all results are stored

```text
CinterForge/Logs/CinterForgeTerminal/Lifecycle/
    setup-all.log
    setup-all.json
    build-all.log
    build-all.json
    stage-all.log
    stage-all.json
    test-mac.log
    test-mac.json
    all-all.log
    all-all.json
```

Log names are stable per operation and target; each invocation replaces its previous log and JSON result. Nested phases each
write a log, and `all all` keeps a complete parent transcript. Each JSON result
records the command, UTC start/finish, exit code, duration, PASS/FAIL and exact
log location. An interrupted invocation records INTERRUPTED. `status all` is
read-only and does not create logs. Generated content stays under the sibling
Builds tree, **never under the source repository**.

## Public release (only after acceptance)

```sh
./Cinter publish cfterminal release
```

Only `release` uploads to the production destination. Omitting the destination
runs a local dryrun and checks both CDN connections without uploading.
`internal` uploads privately; `beta` uploads under the public `/beta/` folder.

Release Publish verifies uploads and public downloads, then updates the managed
macOS/Windows/Linux links at the top of README. Failed publication cannot
advance the README. If CDN propagation is delayed and a valid upload receipt
already exists, the supported lifecycle retry is:

```sh
./Cinter verify public
```

Both commands also write full logs and JSON results automatically. This does
not automatically commit/push README to Git. No `curl`/browser checks, manual
preflight or independent `python`/`node` commands are required of the builder.

## Validation status of this delivered source

- **Observed in a Linux development container for this single-suite source:**
  all six repository-structure and authored-input checks pass; the root
  `host/lifecycle/test.py` discovers 12 test cases in total. The six hardware-dependent
  Mac release checks cannot run in the Linux container.
- **Observed in the user's prior Mac lifecycle log before this restructuring:**
  Setup, Build and Stage passed, including actual Bedrock, cross-toolchain,
  Bash/VNC, app packaging and VM shutdown. The old simulated regression suite
  subsequently stalled during Test and was removed from this source.
- **Not observed for this new drop:** a full `./Cinter all all` on the actual
  Mac builder after the lifecycle/test separation, native Windows WebView2,
  native Linux WebKitGTK, live beta publish or first-boot cold acceptance.

Only update acceptance statuses from actual lifecycle logs.


**Native host storage (December 15, 2026):** `Toolchains`, `CFTVM` (U and T), and all first-party `Logs` live directly under the native `CINTERFORGE_ROOT`, never under developer Builds. Builds remains the owner of produced application artifacts and disposable build intermediates. The pinned Endstone wheel cache is `Builds/Applications/CinterForgeCraftMaster/Endstone`; the public CDN object prefix is unchanged. CinterForgeOS remains out of scope.
