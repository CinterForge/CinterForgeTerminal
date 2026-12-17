/* The WebApp owns navigation; the existing Terminal client owns every session.
 * This adapter is loaded only in the native Desktop shell. It never creates a
 * replacement PTY, interpreter, emulator or session store.
 */
(() => {
    "use strict";
    if (window.CINTERFORGE_DESKTOP_HOST !== true) return;

    // The external debug browser has no OS menu. Reparent the original
    // titlebar before Terminal initializes its existing menu catalog. Keep
    // one menu mount outside the session surface so workspace changes cannot
    // hide it, including Code's full-workbench mode.
    const root = document.documentElement;
    if (root?.dataset.cinterBrowserDebug === "true") {
        const menu = document.querySelector("#terminal-overlay > .terminal-titlebar");
        if (!menu) throw new Error("Application menu mount missing");
        menu.id = "cinter-browser-menu";
        document.body.prepend(menu);
        const measure = () => root.style.setProperty("--cinter-browser-menu-height",
            `${menu.getBoundingClientRect().height}px`);
        new ResizeObserver(measure).observe(menu);
        measure();
    }

    const permanent = new Set(["Terminal", "Code", "Voxel", "Converter", "Publisher"]);
    let home = null;
    let selecting = false;
    let lastActive = null;
    const registered = new Map();
    const state = () => window.CinterForgeClientState;
    const switcher = () => window.Cinter?.gComponents?.WorkspaceSwitcher;
    const host = () => document.getElementById("cinter-native-workspaces");
    const sessionName = tab => tab === home ? "Terminal" : tab.profileId === "codeoss" ? "Code" : "Session-" + tab.key;
    const lookup = name => state()?.tabs?.find(tab => !tab.closed && sessionName(tab) === name);
    const entitled = name => window.Cinter?.gActiveWorkspaces?.includes(name) === true;
    const isVisible = () => Boolean(host() && !host().hidden);
    const allowedSession = tab => tab.profileId !== "codeoss" || entitled("Code");

    function synchronize() {
        const owner = state();
        const bar = switcher();
        if (!owner || !bar || !entitled("Terminal")) return;
        if (bar.track && !document.getElementById("native-session-add")) {
            const add = document.createElement("button");
            add.id = "native-session-add";
            add.type = "button";
            add.className = "workspaceSwitcherButton native-session-close";
            add.textContent = "+";
            add.title = "New Terminal session";
            add.setAttribute("aria-label", add.title);
            add.addEventListener("click", () => owner.openSession("modern", "native").catch(error => owner.notice(error.message)));
            bar.track.appendChild(add);
        }
        if (!home || home.closed || !owner.tabs.includes(home)) {
            home = owner.tabs.find(tab => tab.kind === "terminal" && tab.profileId === "modern") ||
                owner.tabs.find(tab => tab.profileId === "modern" && tab.session) || null;
        }
        const desired = new Map();
        for (const tab of owner.tabs) {
            if (!tab.closed && tab !== home && tab.profileId !== "codeoss" && allowedSession(tab)) desired.set(sessionName(tab), tab);
        }
        for (const [name, label] of registered) {
            if (!desired.has(name) || desired.get(name).label !== label) {
                bar.RemoveSession(name);
                registered.delete(name);
            }
        }
        for (const [name, tab] of desired) {
            if (registered.has(name)) continue;
            bar.EnsureControl(name, "native-" + name, "", {
                label: tab.label,
                close: async () => {
                    await owner.closeTab(tab);
                    synchronize();
                    if (window.Cinter.gCurrentWorkspace === name) {
                        window.Cinter.WorkspaceButtonClicked("Terminal");
                    }
                }
            });
            registered.set(name, tab.label);
        }
        // A session created from an existing menu or command must become an
        // actual dynamic workspace, not a second tab inside Terminal.
        const changed = lastActive !== owner.activeTab;
        lastActive = owner.activeTab;
        // Do not let PTY creation or saved-session restoration change the
        // application default before the Desktop initialization handshake.
        const startup = window.CinterForgeDesktopStartup;
        if ((!startup || startup.isReady) && !selecting && changed &&
            owner.activeTab && allowedSession(owner.activeTab)) {
            const name = sessionName(owner.activeTab);
            if (name !== window.Cinter.gCurrentWorkspace &&
                !(window.Cinter.gCurrentWorkspace === "Code" && owner.activeTab.profileId === "codeoss")) {
                window.Cinter.WorkspaceButtonClicked(name);
            }
        }
    }

    async function select(name) {
        const owner = state();
        if (!owner) throw new Error("Terminal session owner has not initialized");
        if (permanent.has(name) && !entitled(name)) throw new Error("Workspace is not entitled: " + name);
        selecting = true;
        try {
            if (name === "Terminal") {
                synchronize();
                if (!home) {
                    // Startup already opens the native shell. Do not race it
                    // with a second startup PTY. Its renderTabs will bind home.
                    if (!owner.tabs.length) return;
                    await owner.openSession("modern");
                    synchronize();
                }
                if (home) await owner.activateTab(home);
            } else if (name === "Code") {
                await window.CinterTerminalNewTab("code");
            } else if (permanent.has(name)) {
                throw new Error(name + " is not yet connected to the desktop session owner");
            } else {
                const tab = lookup(name);
                if (!tab || !allowedSession(tab)) throw new Error("Session is not available: " + name);
                await owner.activateTab(tab);
            }
        } finally {
            selecting = false;
        }
    }

    window.CinterForgeDesktop = {
        hasSession: name => Boolean(lookup(name) && allowedSession(lookup(name))),
        isNativeWorkspace: name => permanent.has(name) || Boolean(lookup(name)),
        isVisible,
        select,
        synchronize,
        setVisible(visible) {
            host().hidden = !visible;
            if (!visible && host().contains(document.activeElement)) document.activeElement.blur();
        },
        allowedSession,
        entitled
    };
})();
