/* Exercise the actual session adapter against a small owner test double. */
const assert = require("node:assert/strict");
const vm = require("node:vm");
const fs = require("node:fs");
const path = require("node:path");

(async () => {
    const home = { key: 1, kind: "terminal", profileId: "modern", label: "Bash" };
    const emulator = { key: 2, kind: "emulator", profileId: "mac-plus", label: "Mac Plus" };
    const fiction = { key: 3, kind: "if", profileId: "if-game", label: "Zork" };
    const code = { key: 4, kind: "terminal", profileId: "codeoss", label: "Code" };
    const surface = { hidden: false, contains: () => false };
    const controls = new Map();
    const navigation = [];
    const owner = {
        tabs: [home, emulator, fiction, code], activeTab: home,
        async activateTab(tab) { this.activeTab = tab; },
        async closeTab(tab) { tab.closed = true; this.tabs = this.tabs.filter(item => item !== tab); }
    };
    const window = {
        CINTERFORGE_DESKTOP_HOST: true, CinterForgeClientState: owner,
        Cinter: { gActiveWorkspaces: ["Terminal", "Collection", "Cinter", "Forge", "Universe"],
            gCurrentWorkspace: "Terminal", gComponents: { WorkspaceSwitcher: {
                EnsureControl(name, id, icon, session) { controls.set(name, session); },
                RemoveSession(name) { controls.delete(name); }
            } },
            WorkspaceButtonClicked(name) { navigation.push(name); this.gCurrentWorkspace = name; }
        }
    };
    vm.runInNewContext(fs.readFileSync(path.join(__dirname, "../../webapp/client/CinterForgeDesktop.js"), "utf8"),
        { window, document: { getElementById: () => surface, activeElement: null } });
    const adapter = window.CinterForgeDesktop;
    adapter.synchronize();
    for (const name of ["Publish", "Convert", "Voxel", "Publisher", "Converter", "Collection", "Forge", "Cinter", "Universe"])
        assert.equal(adapter.isNativeWorkspace(name), false, name + " belongs to WebApp");
    assert.equal(adapter.isNativeWorkspace("Terminal"), true);
    assert.equal(adapter.isNativeWorkspace("Code"), true);
    assert.deepEqual([...controls.keys()], ["Session-2", "Session-3"]);
    assert.equal(adapter.allowedSession(code), false);
    await assert.rejects(adapter.select("Code"), /not entitled/);
    adapter.setVisible(false);
    assert.equal(surface.hidden, true);
    assert.equal(owner.tabs.length, 4);
    window.Cinter.gCurrentWorkspace = "Collection";
    owner.activeTab = fiction;
    adapter.synchronize();
    assert.equal(navigation.at(-1), "Session-3");
    await adapter.select("Session-2");
    assert.equal(owner.activeTab, emulator);
    await controls.get("Session-3").close();
    assert.equal(controls.has("Session-3"), false);
    assert.equal(owner.tabs.includes(emulator), true);
    adapter.setVisible(true);
    await adapter.select("Terminal");
    assert.equal(owner.activeTab, home);
    assert.equal(surface.hidden, false);
    // Exercise the actual WebApp initialization functions rather than
    // accepting a PTY-only fixture as evidence for the integrated shell.
    const webapp = path.join(__dirname, "../../../CinterForgeWebApp/static/Code/CinterForge.js");
    const bootstrap = path.join(__dirname, "../../webapp/client/CinterForgeDesktopBootstrap.js");
    const registry = JSON.parse(fs.readFileSync(path.join(__dirname,
        "../../../CinterForgeWebApp/static/Code/Workspaces/Workspaces.json"), "utf8"));
    const startupMessage = {style: {}, setAttribute() {}};
    const splash = {style: {}, querySelector: () => startupMessage};
    let reply = {ok: false, status: 503, body: {error: "CinterCore missing module"}};
    let requested = [];
    const context = {
        window: {location: {protocol: "http:", port: "20300", pathname: "/"}},
        document: {getElementById: () => splash},
        console: {log() {}, error() {}, warn() {}},
        performance: {now: () => 0},
        fetch: async (url, options) => {
            requested.push(url);
            assert.equal(options.cache, "no-store");
            return {ok: reply.ok, status: reply.status, text: async () => JSON.stringify(reply.body)};
        }
    };
    vm.createContext(context);
    vm.runInContext(fs.readFileSync(bootstrap, "utf8"), context);
    vm.runInContext(fs.readFileSync(webapp, "utf8"), context);
    assert.equal(context.window.CINTERFORGE_HOST_MODE, "Terminal");
    const app = context.Cinter;
    app.viewerServiceBase = "http://127.0.0.1:20300/card-service";
    app.gWorkspaces = registry;
    app.gOriginalWorkspacesJSON = {...registry};
    app.gActiveWorkspaces = [];
    app.log = () => {};
    app.UpdateProfileIdentityUI = () => {};
    app.EnsureWorkspaceControl = () => {};
    app.DownloadItem = () => {throw new Error("Desktop must not use the nullable download queue");};
    let initialized = false;
    await assert.rejects(app.InitializedCinterServer(() => {initialized = true;}), /HTTP 503: CinterCore missing module/);
    const failed = await context.window.CinterForgeDesktopStartup.ready;
    assert.equal(failed.ok, false);
    assert.match(startupMessage.textContent, /CinterCore missing module/);
    assert.equal(initialized, false);
    assert.deepEqual(app.gActiveWorkspaces, []);
    assert.equal(requested.length, 1);
    // Test a successful response separately; never turn the rejected startup
    // promise into an automatic retry in production.
    reply = {ok: true, status: 200, body: {app_mode: "Desktop", default_workspace: "Terminal", entitlements: []}};
    const payload = await app.FetchDesktopInitialization(app.viewerServiceBase + "/Code/Workspaces/app_mode.json?mode=Desktop");
    assert.equal(payload.default_workspace, "Terminal");
    reply.body = {app_mode: "Mobile", default_workspace: "ViewAR"};
    await assert.rejects(app.FetchDesktopInitialization("/app_mode.json"), /expected Desktop\/Terminal/);
    // Full developer mode shows ordinary workspaces, but never hidden
    // host-specific panes. Normal Desktop remains entitlement-gated.
    app.app_mode = "Desktop";
    app.gDesktopEntitlements = new Set();
    app.gDesktopDevelopmentAccess = false;
    app.gDesktopFullAccess = false;
    assert.equal(app.IsWorkspaceAvailable(registry.workspaces.find(entry => entry.name === "Code")), false);
    assert.equal(app.IsWorkspaceAvailable(registry.workspaces.find(entry => entry.name === "Identifire")), false);
    app.gDesktopDevelopmentAccess = true;
    app.gDesktopFullAccess = true;
    for (const name of ["Terminal", "Collection", "Cinter", "Forge", "Universe", "Code", "Publish", "Convert", "Voxel"]) {
        assert.equal(app.IsWorkspaceAvailable(registry.workspaces.find(entry => entry.name === name)), true, name);
    }
    for (const name of ["Plugin", "Mosaic", "Identifire", "Brewery", "Research", "Lobby", "DS", "ViewAR", "Template", "Help"]) {
        assert.equal(app.IsWorkspaceAvailable(registry.workspaces.find(entry => entry.name === name)), false, name);
    }
    const universe = registry.workspaces.find(entry => entry.name === "Universe");
    assert.equal(universe.sharedWorkspace, true);
    const webSource = fs.readFileSync(webapp, "utf8");
    assert.match(webSource, /const registry = "https:\/\/ucreg\.io\/registry\/"/);
    assert.match(webSource, /const sharedWorkspace = !nativeWorkspace && entry && entry\.sharedWorkspace;/);
    const publish = registry.workspaces.find(entry => entry.name === "Publish");
    assert.equal(publish.tools[0].route, "/craftmaster-admin/");
    assert.equal(publish.tools[0].nativeOnly, true);
    assert.equal(publish.tools[1].hostedOnly, true);
    // Exercise the shared render path itself, including both host policies.
    function element(tag) {
        return {tag, children: [], attrs: {}, setAttribute(k,v) {this.attrs[k]=v;},
            appendChild(child) {this.children.push(child);}, append(...children) {this.children.push(...children);},
            replaceChildren(...children) {this.children=children;}, addEventListener() {}};
    }
    const container = element("workspace");
    context.document = {getElementById: () => container, createElement: element,
        documentElement: {dataset: {cinterBrowserDebug: "true"}}};
    context.window.location.href = "http://127.0.0.1:20300/";
    context.window.location.hostname = "127.0.0.1";
    context.URL = URL;
    app.HasAnyRegistryCardsLoaded = () => {throw new Error("Universe must not read local Registry");};
    for (const native of [true, false]) {
        context.window.CINTERFORGE_DESKTOP_HOST = native;
        app.RenderSharedWorkspace(universe, 1);
        assert.equal(container.children[0].children[1].children[0].src, "https://ucreg.io/registry/");
        app.RenderSharedWorkspace(publish, 2);
        assert.equal(container.children[0].children[1].children[0].src,
            native ? "http://127.0.0.1:20300/craftmaster-admin/" : "https://candlewood.ucreg.io/atlas");
    }
    context.window.CINTERFORGE_DESKTOP_HOST = true;
    // The Steam transport requires the actual native reset handshake. A
    // Terminal page must neither send Steam messages nor wait on that bridge.
    const bridgeSource = fs.readFileSync(path.join(__dirname,
        "../../../CinterForgeWebApp/static/Code/Cinter/Communications/CinterBridge.js"), "utf8");
    for (const host of ["Terminal", "Browser", "Steam"]) {
        const messages = [];
        let timers = 0;
        const bridgeWindow = { CINTERFORGE_HOST_MODE: host };
        const bridgeContext = {
            window: bridgeWindow, console: {log() {}, warn() {}},
            alert: message => messages.push(message),
            setInterval: () => { timers++; return 1; }, clearInterval() {},
            setTimeout: () => { timers++; return 2; }, clearTimeout() {},
            fetch: () => { throw new Error("Steam commands must never use HTTP fallback"); }
        };
        vm.runInNewContext(bridgeSource, bridgeContext);
        const bridge = bridgeWindow.CinterBridge;
        if (host !== "Browser") bridge.reset();
        if (host === "Steam") {
            assert.equal(bridge.isSteamHost(), true);
            bridge._onNative(JSON.stringify({t: "pong"}));
            const pending = bridge.request("cinterforge.feature.inventory", {});
            assert.equal(messages.length, 1);
            const request = JSON.parse(messages[0].split("|")[1]);
            bridge._onNative(JSON.stringify({t: request.t, id: request.id, ok: true}));
            assert.equal((await pending).ok, true);
        } else {
            assert.equal(bridge.isSteamHost(), false);
            assert.equal((await bridge.request("cinterforge.feature.inventory", {})).ok, false);
            assert.equal((await bridge.request("cinter.command", {command: "/steam/overlay/status"})).ok, false);
            if (host === "Terminal") assert.equal(await bridge.ready(), false);
            assert.equal(messages.length, 0);
            assert.equal(timers, 0);
        }
    }
    console.log("Steam host handshake and Terminal/browser isolation passed");
    console.log("Desktop startup: actual HTTP error, no fallback or retry, strict Desktop response passed");
    console.log("Desktop session adapter: open/select/close, preserved session surface, entitlement gate passed");
})().catch(error => { console.error(error); process.exitCode = 1; });
