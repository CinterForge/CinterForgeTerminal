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
