# 09 - Terminal Client

[Back to the User Manual](../01%20-%20User%20Manual.md)

**Primary orchestrator:** `webapp/CinterForgeTerminal.js`. **Owners:** ordered scripts in `webapp/index.html`, including `webapp/client/`, `webapp/codeoss/`, `webapp/client/asset/` and `webapp/client/minecraft/`.  
**Supporting files:** `webapp/index.html`, `webapp/terminal.css`, `webapp/startup.js`, `webapp/launcher/`, `webapp/joshua/`, `webapp/data/`, `webapp/views/`, and the separately staged `webapp/codeoss/` workbench.  
**Scope:** browser UI, workbench and native host responsibilities.

## Role and system boundary

The client is the **one served Terminal user interface** on Mac, Windows, Linux and supported LAN browsers. It renders tabs, terminal output, native-inspired menus, Code-OSS, machine emulators, the game/IF catalog, Bedrock EULA interactions, Discord and Launcher views. It does **not** own host processes or declare VM readiness. It asks the Python service to create/verify sessions and reads the resulting capability state. Native window, menu, clipboard and inspector operations use narrowly defined C++ WebView bindings when present.

## Browser owner responsibilities

| Area | Current code responsibilities |
| --- | --- |
| Authenticated bridge | `api()` sends same-origin JSON requests with the document-provided token; `nativeEvent()` reports authorized UI events to the WebView host |
| VT renderer | `VTOutput` consumes ANSI output, tracks cursor/scrollback, and renders the terminal surface |
| Global client state | Profile/catalog metadata, tab list, current session, `devtoolsInstalled`, `guestState`, `guestReady`, `guestVncReady` |
| Embedded computers | Code-OSS iframe and command bridge; Infinite Mac profiles and Lagomorph timing/boot sequence |
| Tab manager | Create, activate, close, preserve current output and focus per Session; tab order and persistence |
| Server Log | `openServerTab()` and `pollServerTab()` display the server's read-only rolling runtime log |
| Launchers | Windows/Linux/Mac launcher views and guest-backed staged-app requests; VNC availability must be independently verified |
| Games/IF/Discord | Separate session ownership for interpreters, save/restore, message history and command routing |
| PTY sessions | `openSession()`, `pollTab()`, `send()`, resize, close, reconnect and output generation/offset handling |
| Input, clipboard, keys | Focus/keyboard target, key translation, paste/copy and native clipboard integration |
| Menus | Shared menu actions, native/HTML menu dispatch, Code-OSS commands and action availability |
| Initialization and restoration | Fetch status and profiles, choose default Mac Bash, poll guest capabilities, restore only supported saved tabs |

## Architecture diagram

```mermaid
flowchart LR
    USER["Keyboard / menu / tabs"] --> CLIENT["CinterForgeTerminal.js\ninitialization only"]
    CLIENT --> API["CinterForgeAPI.js\nauthenticated same-origin /api/*"]
    API --> SERVER["CinterForgeTerminal.py\nCinterForgeHTTPRequestHandler"]
    SERVER --> PTY["PTY / ConPTY\nCinterForgeTerminalSession"]
    SERVER --> STATE["Guest status\nBash and VNC readiness"]
    SERVER --> LOG["CinterForgeRuntimeLog"]
    CLIENT --> CODE["Code-OSS iframe\nexisting extension bridge"]
    CLIENT --> EMULATOR["Machine / IF / Launcher\nSession content"]
    CLIENT <-->|"authorized native callbacks"| NATIVE["C++ WebView shell"]
    STATE --> CLIENT
    LOG --> CLIENT
    PTY --> SERVER
```

## Data flow: a shell keystroke

1. The user types into the focusable Terminal input. The client translates control keys and routes them to the **active tab**, not a global shell process.
2. `send()` uses the real terminal session ID and makes `/api/terminal/input` requests. The host-owned `CinterForgeTerminalSession` writes to its PTY/ConPTY (or verified guest PTY for that backend).
3. `pollTab()` requests `/api/terminal/poll` and uses its generation/offset to append output to the tab's renderer. A tab switch preserves the session and transcript without creating another worker.
4. Resize and close operations travel through `/api/terminal/resize` and `/api/terminal/close`. Code-OSS terminal requests use the existing `/host/code-shell-*` bridge and must not be confused with normal HTML Session tabs.

**Other flows:** Code-OSS is a same-origin workbench iframe and existing extension; Launcher actions request `/api/launcher/*`; game/IF, Bedrock and Discord use their dedicated `/api/*` routes. The Server Log tab reads `/api/server/log`; it is a view of server events, not a second logging engine.

## Startup and readiness

The script first calls `/api/status`, obtains the platform and installed DevTools/guest state, then loads `/data/terminal_styles.json` and `/data/mac_games.json`. It populates the shared profile/menu model and initializes tabs.

- **Mac without verified installed DevTools:** immediately open real **Mac Bash** Session mode. The optional guest VM is not required.
- **Mac with DevTools:** immediately open real **Mac Bash**; Server Log remains a background tab. Boot is managed by Python, not by JS; the UI polls `/api/lifecycle/guest-status` and displays live output without stealing focus.
- **Linux/Windows native app:** open the normal native terminal session.
- **Code-OSS, guest Bash, and VNC:** have separate readiness conditions; Code is not a guest VM terminal. Code opens/focuses its own workbench after local Story-folder onboarding. Installation receipt, started VM, or active Docker container is not proof of a usable terminal or VNC socket.
- **Saved layout:** preserve the prior layout during the temporary Server Log view; reopen only the tabs whose connections have been established. A failed endpoint remains closed/unavailable while other healthy endpoints continue.

This is the intended contract and the current code already has separate `guestReady` and `guestVncReady` sets; the implementation should not reintroduce a single all-or-nothing readiness flag.

## Shutdown and reconnection

The browser saves its tab layout through `saveTerminalLayout()` and the `pagehide` hook. Switching or closing tabs should detach/close only the correct session; it must not stop another tab's shell or an app-owned VM. `beforeunload` is **not** the VM shutdown owner: Python and the native shell are. On the next launch, the client rehydrates the saved view only after server status says the endpoint is live. Connection failure must visibly update the menu and Server Log, not leave a blank VNC iframe or stale Code-OSS terminal.

## Browser module split

`webapp/CinterForgeTerminal.js` remains the final-loaded startup orchestrator. The active IF browser owner is `client/CinterForgeState.js` (not the older `CinterForgeIF.js` name). The workbench host is `codeoss/CinterForgeCodeOSS.js`. The terminal renderer is `client/CinterForgeTerminals.js`; Bedrock and map code live under `client/minecraft/`, and asset tabs under `client/asset/`. Modules share `window.CinterForgeClientState` and the existing authenticated HTTP bridge.

### Menus and authoring

- `data/application_menus.json` is the shared recursive fixed menu catalog. `CinterForgeMenus.js` builds HTML controls, sends the same model to macOS native menus and dispatches `terminal:`, `machine:`, `command:`, `code:`, `lan:` and `app:` routes. `CinterForgeLAN.js` opens/focuses Code and routes terminal modes and discovery. The pinned Code-OSS workbench retains its own contextual menu registry; it is not substituted into the outer fixed catalog.
- The integrated Desktop measures its visible HTML application menu with the existing ResizeObserver. The measured offset moves the entire shared WebApp header and workspace surfaces; the native session begins below the WebApp-owned header height. Hiding the menu removes its offset without changing the header or status bar.
- `CodeWorkspace` handles Story state through `/code/command`; both library roots gate Story operations, and Build depends on a `.ni` source. New Project uses the native library action and saves standard dirty editors before switching. Services configuration and transfer actions return explicit not-implemented results. Open Logs Folder and outer Z-machine creation also have missing dispatch implementations.
- `CinterForgeServer/cf/ifserver/resources/Code/IFPlayer/Authoring/codeoss_extension/extension.js` owns preview request/debounce and source navigation; `workbench_ui.js` renders the nine Story binding tabs. Unsaved Inform and overlay buffers go to the Server extractor via the authorized host route; no compilation or write. The inspector shows stable-ID and generated JSON statuses, and navigates to source/JSON. The layout viewer has separate XZ plan and XY elevation, following the selected source record. Markdown reuses the built-in renderer API with an inert local preview pane.
- Server produces the standalone `Game/` Glulx presentation. Legacy compiled-only sessions use the existing JavaScript Z-machine; neither interpreter owns native Minecraft state.

The static-file allowlist, staging, Mac signing, release verification and Xcode resource copying must keep the authored script closure intact. No new transport or second browser state store is required.

## Maintenance contract and failure visibility

When changing the client, trace the whole action: UI event → API/binding → server state change → log/result → tab/menu state. Failures should show the endpoint, stage, cause, and the Server Log location. An empty VNC viewer is never a success state. Browser-only views must not pretend a local PTY or native capability exists. Never put tokens or secrets in JavaScript logs or persisted layouts.

**Related:** [Python server](10%20-%20Terminal%20Server.md), native shell, architecture.


## Current browser script inventory

The following is the actual deferred script sequence in `webapp/index.html`. Supporting dynamically imported modules remain under the corresponding feature directories. This is the startup list, not a claim that every feature is exercised at boot.

1. `webapp/client/CinterForgeAPI.js`
2. `webapp/client/CinterForgeTerminals.js`
3. `webapp/client/CinterForgeCapabilities.js`
4. `webapp/client/CinterForgeClientState.js`
5. `webapp/codeoss/CinterForgeCodeOSS.js`
6. `webapp/ocr/tesseract.min.js`
7. `webapp/client/CinterForgeEmulators.js`
8. `webapp/client/CinterForgeSessions.js`
9. `webapp/client/minecraft/CinterForgeCraftMasterMap.js`
10. `webapp/client/asset/CinterForgeAssetTabs.js`
11. `webapp/client/CinterForgeLaunchers.js`
12. `webapp/client/CinterForgeDiscord.js`
13. `webapp/client/CinterForgeLAN.js`
14. `webapp/client/CinterForgeState.js`
15. `webapp/client/CinterForgeSessionIO.js`
16. `webapp/client/CinterForgeInput.js`
17. `webapp/client/CinterForgeMenus.js`
18. `webapp/client/CinterForgeLayout.js`
19. `webapp/client/CinterForgeKeyboard.js`
20. `webapp/client/minecraft/CinterForgeBedrock.js`
21. `webapp/client/CinterForgeGuestStatus.js`
22. `webapp/client/CinterForgeCommands.js`
23. `webapp/joshua/audio/speech.js`
24. `webapp/joshua/app/presentation.js`
25. `webapp/joshua/app/bootSequence.js`
26. `webapp/CinterForgeTerminal.js`

### Supporting browser owners

- `webapp/client/CinterForgeRuntime.js` — supporting authored module, not an additional startup script.
- `webapp/client/startup.js` — supporting authored module, not an additional startup script.

`webapp/client/asset/` contains `CIFAsset.js`, `CIFAssetAssignment.js`, `CIFAssetBrowser.js`, `CIFAssetCloudflare.js`, `CIFAssetDownload.js`, `CIFAssetEditor.js`, `CIFAssetLibrary.js`, `CIFAssetLoader.js`, `CIFAssetMixamo.js`, `CIFAssetObjaverse.js`, `CIFAssetPD12M.js`, `CIFAssetPreview.js`, `CIFAssetRuntime.js`, `CIFAssetSound.js`, `CIFAssetThumbnail.js`, `CIFGltf21ExternalAssets.js`, `CinterForgeAssetTabs.js`.

`webapp/client/minecraft/` contains `CIFBlockify.js`, `CIFBlockifyBatch.js`, `CIFBlockifyMinecraftServer.js`, `CIFBlockifyPreview.js`, `CinterForgeBedrock.js`, `CinterForgeCraftMasterMap.js`, `CinterForgeJavaReport.js`, `CinterForgeVoxelLib.js`.

## Documentation and startup

Code mounts the packaged Documentation root read-only and opens the User Manual in Markdown preview on first entry. Later sessions restore the selected editor. No versioned local documentation copies are created. Local HTTP readiness does not depend on external provider credential checks; initialize optional services independently and update their availability when verified.
