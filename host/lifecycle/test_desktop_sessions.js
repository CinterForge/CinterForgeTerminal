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
    assert.equal(universe.sharedWorkspace, undefined);
    const webSource = fs.readFileSync(webapp, "utf8");
    assert.match(webSource, /const sharedWorkspace = !nativeWorkspace && entry && entry\.sharedWorkspace;/);
    const publish = registry.workspaces.find(entry => entry.name === "Publish");
    assert.equal(publish.tools[0].url, "http://127.0.0.1:20330/admin/");
    assert.equal(publish.tools[0].nativeOnly, true);
    assert.equal(publish.tools[1].hostedOnly, true);
    // Actual public archive format and canonical CSV/UCI parser, with a
    // controlled HTTP response. Never accept an installed Registry fallback.
    const codeDir = path.dirname(webapp);
    const JSZip = require(path.join(codeDir, "Libs/Zip/jszip.min.js"));
    const archive = new JSZip();
    const magic = "WIZCSTSCRY1993LEA#1en", pokemon = "POKEMNPTCG1999BASE#2en";
    archive.file("Cards/WIZCST/Cards.csv", "UCI,CardName,CardType,SetName,ImageURL\n" + magic + ',"Alpha, Card",Creature,Alpha,https://cards.scryfall.io/example.jpg\n');
    archive.file("Cards/POKEMN/Cards.csv", "UCI,CardName,CardType,SetName,ImageURL\n" + pokemon + ",Public Pokemon,Creature,Base,https://images.pokemontcg.io/example.png\n");
    const bytes = await archive.generateAsync({type: "uint8array"});
    context.JSZip = JSZip;
    context.URL = URL;
    context.URLSearchParams = URLSearchParams;
    vm.runInContext(fs.readFileSync(path.join(codeDir, "Cinter/Document/CinterUCI.js"), "utf8"), context);
    vm.runInContext(fs.readFileSync(path.join(codeDir, "Workspaces/Universe/Universe.js"), "utf8"), context);
    app.gUCIMode = "view";
    app.gUCRegData = {WIZCST: {Cards: {index: ["private-card"], "private-card": {card_name: "Private"}}}};
    const privateRegistry = app.gUCRegData;
    app.ShowZoomify = () => {};
    let status = "", shown = "";
    app.UpdateStatus = text => {status = text;};
    app.GetRegistryCompactMetadataForUCI = app.EnsureRegistryVirtualMetadataForPublisher = app.SetActiveRegistryPublisher = () => {throw new Error("Universe must not read local Registry");};
    context.CinterZoomify = {UpdateZoomifyView() {}, GenerateZoomifyPOIs() {return {};}};
    context.parent = {window: {Z: {showImage(id, url) {shown = url;}}}};
    const viewer = new context.UniverseWorkspace();
    viewer.gCinter = app;
    viewer.properties = JSON.parse(fs.readFileSync(path.join(codeDir, "Workspaces/Universe/Universe.json"), "utf8"));
    viewer.publicRegistryData = {}; viewer.publicRegistryEpoch = 0;
    const menus = {};
    viewer.FillOptGroup = (id, group, labels, current, values) => {menus[id] = {labels, current, values}; return true;};
    let publicRequests = 0;
    context.fetch = async (url, options) => {
        publicRequests++;
        assert.equal(url, "/api/universe/public-registry");
        assert.equal(options.credentials, "same-origin");
        return {ok: true, arrayBuffer: async () => bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength)};
    };
    app.SetUCI(magic);
    assert.equal(await viewer.LoadPublicRegistry(), true);
    assert.equal(shown, "https://cards.scryfall.io/example.jpg");
    assert.equal(viewer.GetRegistryRecordForUCI(app.GetCurrentUCI()).card_name, "Alpha, Card");
    assert.ok(menus.Types.values.includes("publisher:POKEMN"));
    assert.ok(menus.Cards.values.includes(magic));
    assert.equal(await viewer.LoadPublisherAndSelectFirst("POKEMN"), true);
    assert.equal(shown, "https://images.pokemontcg.io/example.png");
    assert.equal(viewer.BuildRegistryCollectionCardRef(pokemon, null).snapshot.title, "Public Pokemon");
    assert.equal(publicRequests, 1);
    context.window.CINTERFORGE_DESKTOP_HOST = false;
    context.fetch = async (url, options) => {
        assert.equal(url, "https://regzips.ucreg.io/reg/Cards.zip");
        assert.equal(options.credentials, "omit");
        return {ok: true, arrayBuffer: async () => bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength)};
    };
    assert.equal(await viewer.LoadPublicRegistry(), true);
    context.window.CINTERFORGE_DESKTOP_HOST = true;
    assert.equal(app.gUCRegData, privateRegistry);
    assert.equal(privateRegistry.WIZCST.Cards.index[0], "private-card");
    context.fetch = async () => ({ok: false, status: 503});
    assert.equal(await viewer.LoadPublicRegistry(), false);
    assert.match(status, /Public Registry unavailable: HTTP 503/);
    assert.match(menus.Years.labels[0], /Public Registry unavailable: HTTP 503/);
    assert.equal(viewer.GetFirstLoadedRegistryUCI(), "");
    assert.equal(app.gUCRegData, privateRegistry);
    // Exercise the direct Admin startup/navigation path and hosted isolation.
    function element(tag) {
        return {tag, children: [], attrs: {}, setAttribute(k,v) {this.attrs[k]=v;},
            appendChild(child) {this.children.push(child); child.parentNode=this;}, append(...children) {children.forEach(child=>this.appendChild(child));},
            replaceChildren(...children) {this.children=[]; this.append(...children);}, addEventListener() {}};
    }
    const container = element("workspace");
    context.document = {getElementById: () => container, createElement: element,
        documentElement: {dataset: {cinterBrowserDebug: "true"}}};
    context.window.location.href = "http://127.0.0.1:20300/";
    context.window.location.hostname = "127.0.0.1";
    context.window.location.origin = "http://127.0.0.1:20300";
    context.window.addEventListener = context.window.removeEventListener = () => {};
    context.window.CINTERFORGE_DESKTOP_HOST = true;
    let adminRequests = 0;
    context.fetch = async (url, options) => {
        adminRequests++;
        assert.equal(url, "/api/bedrock/report/open");
        assert.equal(options.method, "POST");
        assert.equal(JSON.parse(options.body).workspace, "Publish");
        return {ok: true, json: async () => ({kind: "craftmaster-admin", url: "http://127.0.0.1:20330/admin/", request_id: "test-view"})};
    };
    app._workspaceNavigation = 2;
    await app.RenderSharedWorkspace(publish, 2);
    const body = container.children[0].children[1];
    const adminFrame = body.children.find(child => child.tag === "iframe");
    assert.ok(adminFrame);
    const adminURL = new URL(adminFrame.src);
    assert.equal(adminURL.origin, "http://127.0.0.1:20330");
    assert.equal(adminURL.pathname, "/admin/");
    assert.equal(adminURL.searchParams.get("navigation_parent"), "http://127.0.0.1:20300");
    assert.equal(adminURL.searchParams.get("view"), "test-view");
    assert.equal(adminRequests, 1);
    context.fetch = async () => ({ok: false, status: 503, json: async () => ({error: "Missing controller"})});
    app._workspaceNavigation = 3;
    await app.RenderSharedWorkspace(publish, 3);
    const failureBody = container.children[0].children[1];
    assert.match(failureBody.children[0].textContent, /CraftMaster Admin unavailable: Missing controller/);
    assert.ok(!failureBody.children.some(child => child.tag === "iframe"));
    context.window.CINTERFORGE_DESKTOP_HOST = false;
    context.fetch = () => {throw new Error("Hosted Publish cannot open private Admin");};
    app._workspaceNavigation = 4;
    app.RenderSharedWorkspace(publish, 4);
    assert.equal(container.children[0].children[1].children[0].src, "https://candlewood.ucreg.io/atlas");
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
