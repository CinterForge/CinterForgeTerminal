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
    for (const name of ["Publish", "Media", "Voxel", "Publisher", "Converter", "Collection", "Forge", "Cinter", "Universe"])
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
        console: {log() {}, error() {}, warn() {}, info() {}},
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
    assert.equal(app.IsWorkspaceAvailable(registry.workspaces.find(entry => entry.name === "Identifire")), true);
    assert.equal(app.IsWorkspaceAvailable(registry.workspaces.find(entry => entry.name === "Vault")), true);
    app.gDesktopDevelopmentAccess = true;
    app.gDesktopFullAccess = true;
    for (const name of ["Terminal", "Collection", "Cinter", "Forge", "Identifire", "Vault", "Universe", "Code", "Publish", "Media", "Voxel"]) {
        assert.equal(app.IsWorkspaceAvailable(registry.workspaces.find(entry => entry.name === name)), true, name);
    }
    for (const name of ["Plugin", "Mosaic", "Brewery", "Research", "Lobby", "DS", "ViewAR", "Template", "Help"]) {
        assert.equal(app.IsWorkspaceAvailable(registry.workspaces.find(entry => entry.name === name)), false, name);
    }
    assert.deepEqual(registry.workspaces.filter(entry => app.IsWorkspaceAvailable(entry)).map(entry => entry.name),
        ["Terminal", "Collection", "Cinter", "Forge", "Universe", "Code", "Publish", "Media", "Voxel", "Identifire", "Vault"]);
    assert.deepEqual(Array.from(app.GetIdentifireBuiltInPluginSpecs(), spec => spec.template_name),
        ["UCREG-MAGIC", "UCREG-POKEMON", "UCREG-YUGIOH"]);
    // In native developer mode, use the independently staged UCReg owner,
    // not an embedded Registry database or a public download.
    const originalFetch = context.fetch;
    const originalRegistryLoader = app.LoadRegistryZipBytesForPublisher;
    const originalGetPlugin = app.GetIdentifirePlugin;
    const originalBundleLoader = app.EnsureIdentifirePluginBundleLoaded;
    app.GetIdentifirePlugin = () => ({plugin_id:"UCREG-SCRY", publisher_code:"WIZCST"});
    app.EnsureIdentifirePluginBundleLoaded = () => {throw new Error("Developer registry must not require Card payload");};
    context.fetch = async (url, options) => {
        assert.equal(url, "/card-service/identifire/registry?publisher=WIZCST");
        assert.equal(options.cache, "no-store");
        return {ok: true, arrayBuffer: async () => new Uint8Array([80,75,3,4]).buffer};
    };
    app.LoadRegistryZipBytesForPublisher = (publisher, bytes, source, callback, options) => {
        assert.equal(publisher,"WIZCST");
        assert.deepEqual(Array.from(bytes), [80,75,3,4]);
        assert.equal(options.load_recognition, false);
        return Promise.resolve({ok:true,cards:1});
    };
    assert.equal((await app.LoadIdentifirePluginRegistry("UCREG-SCRY", null, {load_recognition:false})).cards,1);
    context.fetch = async () => ({ok:false,status:404,text:async()=>"Missing prepared UCReg archive"});
    assert.match((await app.LoadIdentifirePluginRegistry("UCREG-SCRY", null, {})).error,/Missing prepared UCReg archive/);
    context.fetch = originalFetch;
    app.LoadRegistryZipBytesForPublisher = originalRegistryLoader;
    app.GetIdentifirePlugin = originalGetPlugin;
    app.EnsureIdentifirePluginBundleLoaded = originalBundleLoader;
    const vaultEntry = registry.workspaces.find(entry => entry.name === "Vault");
    assert.equal(vaultEntry.viewOf, undefined);
    assert.equal(vaultEntry.html, "Vault.html");
    assert.match(vaultEntry.json, /Vault\/Vault.json$/);
    assert.equal(vaultEntry.nativeWorkspace, undefined);
    const universe = registry.workspaces.find(entry => entry.name === "Universe");
    assert.equal(universe.sharedWorkspace, undefined);
    const webSource = fs.readFileSync(webapp, "utf8");
    assert.match(webSource, /const sharedWorkspace = !nativeWorkspace && entry && entry\.sharedWorkspace;/);
    // Media owns one title-bar switcher. Convert is initially active, Search
    // uses the existing local index page, Suite offers external publishers.
    const media = registry.workspaces.find(entry => entry.name === "Media");
    const mediaElement = tag => ({tag, children: [], attributes: {},
        append(...nodes) { this.children.push(...nodes); },
        appendChild(node) { this.children.push(node); return node; },
        replaceChildren(...nodes) { this.children = nodes; },
        setAttribute(key, value) { this.attributes[key] = value; },
        addEventListener(event, listener) { this[event] = listener; }});
    const originalDocument = context.document;
    const originalLocation = context.window.location;
    const originalNativeHost = context.window.CINTERFORGE_DESKTOP_HOST;
    const mediaRoot = mediaElement("workspace");
    context.document = {getElementById: () => mediaRoot, createElement: mediaElement, documentElement: {dataset: {}}};
    context.window.location = {href: "http://127.0.0.1:20300/", hostname: "127.0.0.1"};
    context.window.CINTERFORGE_DESKTOP_HOST = true;
    context.URL = URL;
    app.RenderSharedWorkspace(media, 1);
    const [mediaHeader, mediaBody] = mediaRoot.children[0].children;
    const tabs = mediaHeader.children[1].children;
    assert.deepEqual(tabs.map(button => button.textContent), ["Suite", "Search", "Convert"]);
    assert.equal(mediaHeader.className, "media-workspace__header");
    assert.equal(mediaHeader.children[1].className, "media-workspace__modes");
    assert.ok(tabs.every(button => button.className === "filter-chip media-workspace__mode"));
    const mediaSubtitle = mediaHeader.children[0].children[1].children[1];
    assert.equal(mediaSubtitle.textContent, "FFmpeg · ImageMagick · Assimp");
    assert.equal(tabs[2].attributes["aria-pressed"], "true");
    assert.match(mediaBody.children[0].src, /MediaEncoder\/index.html\?embedded=1$/);
    tabs[1].click();
    assert.equal(mediaSubtitle.textContent, "Asset Search");
    assert.match(mediaBody.children[0].src, /DataSources\/index.html\?embedded=1$/);
    tabs[0].click();
    assert.equal(mediaSubtitle.textContent, "Creative Suite");
    assert.equal(mediaBody.children[0].className, "media-suite");
    assert.equal(mediaBody.children[0].children[2].children.length, media.suiteApps.length);
    const suiteCards = mediaBody.children[0].children[2].children;
    assert.deepEqual(media.suiteApps.map(app => app.name), ["GIMP", "Krita", "Inkscape", "Scribus", "Blender", "Kdenlive", "Natron", "Tenacity"]);
    for (const [index, card] of suiteCards.entries()) {
        assert.equal(card.className, "media-suite__card");
        const app = media.suiteApps[index];
        assert.equal(card.children[0].children[1].children[0].textContent, app.name);
        assert.equal(card.children[1].children.length, 5);
        assert.equal(card.children[1].children[0].href, app.links.downloads);
        assert.equal(card.children[1].children[0].target, "_blank");
        assert.ok(card.children[1].children.every(link => link.rel === "noopener noreferrer"));
    }
    tabs[2].click();
    assert.match(mediaBody.children[0].src, /MediaEncoder\/index.html\?embedded=1$/);
    context.document = originalDocument;
    context.window.location = originalLocation;
    context.window.CINTERFORGE_DESKTOP_HOST = originalNativeHost;
    const publish = registry.workspaces.find(entry => entry.name === "Publish");
    assert.equal(publish.tools[0].url, "http://127.0.0.1:20330/admin/");
    assert.equal(publish.tools[0].nativeOnly, true);
    assert.equal(publish.tools[1].hostedOnly, true);
    // Cold-start Forge must initialize and use the same CardIO instance.
    const coldCardIO = function () {
        this.LoadCinterCardFromMemory = (image, blob, callback) => callback({fixture: true});
        this.GetSVGTemplateBundle = (data, name) => ({svgSource: "<svg/>", name});
    };
    context.CinterCardIO = coldCardIO;
    app.controlCardIO = null;
    app.templateSourceBundles = {};
    context.URL = {createObjectURL: () => "blob:fixture", revokeObjectURL: () => {}};
    context.Image = class {set src(value) {this.onload();}};
    vm.runInContext(fs.readFileSync(path.join(path.dirname(webapp), "Workspaces/Forge/Forge.js"), "utf8"), context);
    const coldForge = Object.create(context.ForgeWorkspace.prototype);
    coldForge.gCinter = app;
    coldForge.buildTemplateCardUrl = () => "/fixture.jpg";
    coldForge.registerTemplateCardBundle = (name, bundle) => bundle;
    const originalDownload = app.DownloadItem;
    app.DownloadItem = (url, key, type, callback) => callback({fixture: true});
    assert.equal((await coldForge.loadTemplateCardBundle("AICTRL-Full-Silver", true)).svgSource, "<svg/>");
    assert.ok(app.controlCardIO instanceof coldCardIO);
    app.DownloadItem = originalDownload;
    // Read the actual registry over the native startup transport, not a stale download queue.
    app.gWorkspaceSettings = {};
    reply.body = registry;
    let loadedRegistry = false;
    await app.LoadMasterWorkspaceJSON(() => {loadedRegistry = true;});
    assert.equal(loadedRegistry, true);
    assert.ok(app.gWorkspaceSettings.Identifire && app.gWorkspaceSettings.Vault);
    console.log("Cold Forge CardIO and native workspace registry passed");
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
    // Exercise real Collection selection, not a synthetic Pack Forge session.
    const collectionContext = {window: {}, console: {log() {}, warn() {}, info() {}}};
    vm.createContext(collectionContext);
    const codeRoot = path.join(__dirname, "../../../CinterForgeWebApp/static/Code");
    for (const file of ["CinterApplicationState.js", "Workspaces/Collection/Collection.js", "Workspaces/Vault/Vault.js"])
        vm.runInContext(fs.readFileSync(path.join(codeRoot, file), "utf8"), collectionContext);
    const cinter = {gCurrentControlCard: {metadata: {template_name: "AICTRL-Full-Silver"}}};
    const state = new collectionContext.window.CinterApplicationState(cinter);
    cinter.GetApplicationState = () => state;
    cinter.SetCurrentApplicationCardType = (kind, options) => state.setCurrentCardType(kind, options.templateName);
    const selectedBefore = cinter.gCurrentControlCard;
    const collection = new collectionContext.CollectionWorkspace();
    const vault = new collectionContext.VaultWorkspace();
    assert.notEqual(vault, collection);
    assert.ok(vault instanceof collectionContext.CollectionWorkspace);
    assert.equal(vault.constructor, collectionContext.VaultWorkspace);
    const vaultPanel = {getAttribute: name => name === "data-section-key" ? "vault" : null, open: false};
    const panels = {children: [vaultPanel]};
    let detailsVisible = false;
    vault.getCollectionWorkspaceRoot = () => ({querySelector: () => panels,
        classList: {remove: name => {detailsVisible = name === "ws--no-right";}}});
    vault.configureCollectionView(true);
    assert.equal(vaultPanel.open, true);
    assert.equal(detailsVisible, true);
    assert.equal(vault._vaultOnly, true);
    assert.equal(collection._vaultOnly, undefined);
    panels.children.push({getAttribute: () => "steam"});
    assert.throws(() => vault.configureCollectionView(true), /dedicated Vault-only/);
    console.log("Separate Vault controller and Vault-only mount passed");
    collection.gCinter = cinter;
    collection.getExplicitCardUrlFromGalleryItem = item => item.card_url;
    collection.BuildCollectionGalleryKey = (scope, parent, folder) => [scope, parent, folder].join('/');
    collection.GetCarouselEntryByUCI = () => null;
    collection.GetCarouselEntryByFile = () => null;
    collection.GetForgeTemplateKindForGalleryContext = () => 'pack';
    collection._packManifest = {packs: [{artifact_name: 'PACK-FORGE-CraftMaster',
        content_id: 'PACK-FORGE-CraftMaster', pack_title: 'CraftMaster',
        contents: [{name: 'Included Card'}], installer: {kind: 'feature'}, payload_installed: true}]};
    let panel, properties, inspector;
    collection.panelRenderer = {setValues(values) {properties = values;}, setSchema(schema) {panel = schema;}, render() {}};
    collection.renderTemplateMenu = () => {};
    collection.renderPackContentsInspector = card => {inspector = card.__packManifestEntry;};
    collection.UpdateViewer = () => {};
    collection.loadCardFromURL = () => {throw Error('Catalog Pack should not decode an editable Card');};
    const file = 'PACK-FORGE-CraftMaster.jpg';
    collection.loadCardFromBrowserEntry({name: file, folder: 'CraftMaster', kind: 'pack',
        scope: 'steam-packs', role: 'pack_card', card_url: '/cinter/file?ref=pack'}, 'CraftMaster', file, file, 'Packs');
    assert.equal(properties.title, 'CraftMaster');
    assert.equal(properties.install_status, 'Installed');
    assert.equal(panel.cinterui.panel.sections[0].id, 'pack-identity');
    assert.equal(inspector.contents[0].name, 'Included Card');
    assert.equal(inspector.installer.kind, 'feature');
    assert.equal(state.GetCollectionSelection().kind, 'pack');
    assert.equal(state.currentCardType, 'aictrl-full');
    assert.equal(cinter.gCurrentControlCard, selectedBefore);
    assert.equal(state.GetSessionType('pack'), null);
    collectionContext.window.CINTERFORGE_DESKTOP_HOST = true;
    const packRows = collection.normalizePackContentRows({...inspector, models_folder_name: 'Builds/Packs/Built/Fake', steam_app_id: '42'});
    assert.equal(packRows.length, 1);
    assert.equal(collection.getPackAggregateStatus(packRows, inspector).button, 'Installed');
    assert.equal(collection.getPackAggregateStatus(packRows, inspector).action, 'none');
    assert.equal(collection.getPackAggregateStatus(packRows, {payload_installed:false}).button, 'Installer unavailable');
    assert.equal(collection.getCachedPackContentStatus(packRows[0]).label, 'Included in Pack');
    console.log('Collection Pack selection and native status passed; no DLC installer action');
    // Native Cinter uses the same authenticated story and save APIs as the
    // existing Terminal IFPlayer. VM boundary double tests orchestration only.
    const ifCalls = [];
    const ifContext = {window: {CINTERFORGE_DESKTOP_HOST: true}, URLSearchParams,
        document: {documentElement:{dataset:{cphToken:'token'}}}, console,
        fetch: async (url, options) => {
            assert.equal(options.headers['X-CPH-Token'], 'token');
            ifCalls.push([url, options.method || 'GET', options.body]);
            const result = url === '/api/if/catalog' ? {stories:[{id:'example', title:'Example'}]} :
                {found:false, story_sha256:'hash'};
            return {ok:true, json:async()=>result, arrayBuffer:async()=>new Uint8Array([3]).buffer};
        }};
    vm.createContext(ifContext);
    vm.runInContext(fs.readFileSync(path.join(codeRoot, 'Workspaces/Cinter/Cinter.js'), 'utf8'), ifContext);
    ifContext.window.CinterZMachineRuntime = class {
        constructor(binary, options) { assert.equal(options.host.zmachineBaseUrl, '/zmachine/'); this.ended=false; }
        async start(state) { assert.equal(state, null); return 'Welcome'; }
        async command(text) { assert.equal(text, 'look'); return 'Room'; }
        async snapshot() {return {schema:'cinterforge.if.quetzal.v1',data_base64:'fixture'};}
    };
    const nativeFiction = new ifContext.CinterWorkspace();
    nativeFiction.gCinter = {gInteractiveFiction:{stories:[]}};
    nativeFiction.RenderInteractiveFictionStories = ()=>{}; nativeFiction.UpdateInteractiveFictionUi = ()=>{}; nativeFiction.RenderMessages = ()=>{};
    await nativeFiction.LoadInteractiveFictionStateFromCinter();
    assert.equal(nativeFiction.interactiveFiction.stories[0].id,'example');
    const opened = await nativeFiction.NativeInteractiveFictionCommand('/interactive-fiction/start?story=example');
    assert.equal(opened.output,'Welcome');
    const move = await nativeFiction.NativeInteractiveFictionCommand('/interactive-fiction/input?text=look');
    assert.equal(move.output,'Room');
    await nativeFiction.TerminalIFSave();
    const stopped = await nativeFiction.NativeInteractiveFictionCommand('/interactive-fiction/stop');
    assert.equal(stopped.autosaved,true);
    assert.equal(nativeFiction._terminalIFSession,null);
    assert.equal(JSON.parse(ifCalls.find(row=>row[1]==='POST')[2]).vm_state.schema,'cinterforge.if.quetzal.v1');
    console.log('Terminal Cinter authenticated IF catalog/start/turn/save/stop passed');
    const viewerContext = {console, window:{}};
    vm.createContext(viewerContext);
    vm.runInContext(fs.readFileSync(path.join(codeRoot,'Cinter/Render/Cinter3D.js'),'utf8'),viewerContext);
    const previewViewer = Object.create(viewerContext.Cinter3D.prototype);
    const newScene={meshes:[{}]}, oldScene={};
    const staleMesh={getScene:()=>oldScene}, currentMesh={getScene:()=>newScene};
    previewViewer.scene=newScene; previewViewer._baseCardPreviewMeshes=[staleMesh,currentMesh]; previewViewer.IsPreviewCandidateMesh=()=>true;
    assert.equal(previewViewer.GetPrimaryCardPreviewMeshes().length,1);
    assert.equal(previewViewer.GetPrimaryCardPreviewMeshes()[0],currentMesh);
    assert.equal(previewViewer.ApplyPrimaryCardTextureToMesh(currentMesh,{getScene:()=>oldScene}),false);
    console.log('Card preview rejects stale mesh and texture scene ownership');
    const canonicalBundle = {templateName:'CONV-CINTER', svgSource:'<svg/>', cacheKey:'template-card://CONV-CINTER'};
    const legacyViewer = Object.create(viewerContext.Cinter3D.prototype);
    let registered = null;
    legacyViewer.gCinter = {
        LoadTemplateCardBundle: async name => {assert.equal(name,'CONV-CINTER');return canonicalBundle;},
        EnsureTemplateHostPluginLoaded: async name => {assert.equal(name,'CONV-CINTER'); registered={name};return registered;},
        GetCinterForgePlugin: () => registered
    };
    assert.equal(await new Promise(resolve=>legacyViewer.LoadTemplateCardBundle('template-card://CONV-CINTER',resolve)),canonicalBundle);
    legacyViewer.pluginInitState={}; legacyViewer.loadedPlugins={};
    legacyViewer.CreatePluginInstanceForViewer=(name,plugin)=>plugin;
    legacyViewer.RunPluginInitializeOnce=(name,plugin,callback)=>callback(plugin);
    assert.equal((await new Promise(resolve=>legacyViewer.EnsurePlugin('CONV-CINTER',resolve))).name,'CONV-CINTER');
    console.log('CONV SVG template reader and installed plugin loading passed');
    // Use the real save implementation with a failed native XHR.
    context.window.CINTERFORGE_DESKTOP_HOST = true;
    context.window.location.origin = 'http://127.0.0.1:20300';
    app.viewerServiceBase = 'http://wrong-origin.invalid';
    context.Blob = Blob;
    context.FormData = class {append() {}};
    let savedRequest;
    context.XMLHttpRequest = class {
        open(method, url) {savedRequest = [method, url];}
        send() {this.status = 0; this.responseText = ''; this.onerror({type:'error'});}
    };
    await assert.rejects(app.SaveCardWithMetadataAsync({__cinterforgePreparedSaveRequest:true, uci:'fixture', embed_template_bundle:false}, new Blob(['jpeg'],{type:'image/jpeg'})), /Card save network error: POST http:\/\/127\.0\.0\.1:20300\/card-service\/saveCard\?fixture/);
    assert.deepEqual(savedRequest, ['POST','http://127.0.0.1:20300/card-service/saveCard?fixture']);
    console.log('Native Card save reports actionable transport errors');
    console.log("Steam host handshake and Terminal/browser isolation passed");
    console.log("Desktop startup: actual HTTP error, no fallback or retry, strict Desktop response passed");
    console.log("Desktop session adapter: open/select/close, preserved session surface, entitlement gate passed");
})().catch(error => { console.error(error); process.exitCode = 1; });
