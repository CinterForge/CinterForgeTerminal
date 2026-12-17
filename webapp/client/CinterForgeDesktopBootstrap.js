/* The native HTTP owner inserts this script only in the authenticated Desktop page. */
window.CINTERFORGE_DESKTOP_HOST = true;
// Desktop is a workspace profile, not the Steam transport.
window.CINTERFORGE_HOST_MODE = "Terminal";
window.CINTERFORGE_WEB_MODE = false;

// The native ready callback must mean the integrated shell, not just the PTY
// owner, has initialized. Carry a result rather than an unhandled rejection.
let completeDesktopStartup;
window.CinterForgeDesktopStartup = {
    ready: new Promise(resolve => { completeDesktopStartup = resolve; }),
    isReady: false,
    settled: false,
    complete(error) {
        if (this.settled) return;
        this.settled = true;
        this.isReady = !error;
        completeDesktopStartup(error ? { ok: false, error: String(error.message || error) } : { ok: true });
    }
};

// Only the authenticated external developer shell forwards browser diagnostics.
// Do not serialize objects, request/response bodies, headers or stack traces.
(() => {
    const root = document.documentElement;
    if (root?.dataset.cinterBrowserDebug !== "true") return;
    const nativeFetch = window.fetch.bind(window);
    const token = root.dataset.cphToken;
    let sequence = 0;
    let pending = 0;
    let rateWindow = 0;
    let sent = 0;
    const endpoint = "/api/dev/browser-log";
    const safeText = value => {
        if (typeof value !== "string") return "[non-text omitted]";
        if (/\b(authorization|bearer|cookie|password|passwd|api[_ -]?key|access[_ -]?token|refresh[_ -]?token|secret|prompt|conversation|card contents)\b/i.test(value)) return "[sensitive diagnostic omitted]";
        return value.replace(/(?:data:|blob:)[^\s<>"']+/gi, "[data/blob URL omitted]")
            .replace(/([^\s<>"'?]+)\?[^\s<>"']*/g, "$1?[query omitted]")
            .replaceAll(token, "[redacted]").slice(0, 1800);
    };
    const safeURL = value => {
        try {
            const url = new URL(typeof value === "string" ? value : value.url, location.href);
            if (url.protocol !== "http:" && url.protocol !== "https:") return `${url.protocol} [URL omitted]`;
            return url.origin + url.pathname;
        } catch (_) { return "[URL omitted]"; }
    };
    const send = (level, kind, message) => {
        const now = Date.now();
        if (now - rateWindow >= 60000) { rateWindow = now; sent = 0; }
        if (pending >= 12 || sent >= 240) return;
        sent++;
        pending++;
        nativeFetch(endpoint, {method: "POST", credentials: "same-origin", cache: "no-store",
            headers: {"Content-Type": "application/json", "X-CPH-Token": token},
            body: JSON.stringify({level, kind, message: safeText(message), sequence: ++sequence})})
            .catch(() => {}).finally(() => { pending--; });
    };
    const diagnostic = value => value instanceof Error ? value.message : safeText(value);
    for (const level of ["log", "info", "warn", "error"]) {
        const original = console[level].bind(console);
        console[level] = (...args) => {
            original(...args);
            send(level, "console", args.slice(0, 5).map(diagnostic).join(" "));
        };
    }
    window.addEventListener("error", event => {
        if (event instanceof ErrorEvent) {
            send("error", "exception", `${event.message} (${safeURL(event.filename)}:${event.lineno}:${event.colno})`);
        } else {
            const target = event.target;
            if (target?.src || target?.href) send("error", "resource", safeURL(target.src || target.href));
        }
    }, true);
    window.addEventListener("unhandledrejection", event => send("error", "rejection", diagnostic(event.reason)));
    window.addEventListener("securitypolicyviolation", event => send("error", "csp",
        `${event.effectiveDirective}: ${safeURL(event.blockedURI)}`));
    window.fetch = async (...args) => {
        const url = safeURL(args[0]);
        try {
            const result = await nativeFetch(...args);
            if (!result.ok && !url.startsWith(location.origin + "/")) send("error", "fetch", `${url} HTTP ${result.status}`);
            return result;
        } catch (error) {
            send("error", "fetch", `${url}: ${diagnostic(error)}`);
            throw error;
        }
    };
    const open = XMLHttpRequest.prototype.open;
    const xhrURLs = new WeakMap();
    XMLHttpRequest.prototype.open = function(method, url, ...args) {
        xhrURLs.set(this, safeURL(url));
        return open.call(this, method, url, ...args);
    };
    const xhrSend = XMLHttpRequest.prototype.send;
    XMLHttpRequest.prototype.send = function(...args) {
        const url = xhrURLs.get(this);
        this.addEventListener("loadend", () => {
            if (this.status === 0 || (this.status >= 400 && !url?.startsWith(location.origin + "/")))
                send("error", "xhr", `${url}: HTTP ${this.status}`);
        }, {once: true});
        return xhrSend.apply(this, args);
    };
    send("info", "startup", "Browser diagnostic forwarding active");
})();
