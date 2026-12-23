/*
 * CinterForgeSessionIO.js — CinterForge Terminal browser owner
 * PURPOSE: Maintains host-backed terminal sessions, PTY polling, resize, open, reconnect and command dispatch.
 * METHODS: pollTab, openSession, adoptBedrockSession, reconnectTab, send, debuggerRequest
 * STARTUP: Loaded in original dependency order from index.html and Discord view.
 * SHUTDOWN: Only releases browser-owned sessions; host controls VM lifetime.
 * CONTRACT: Browser modules share one explicit CinterForgeState; no implicit
 *   top-level globals, eval, dynamic compilation, or lifecycle imports.
 */
(() => {
  'use strict';
  const CinterForgeState = window.CinterForgeClientState || (window.CinterForgeClientState = Object.create(null));

  // Original source lines 1768–1770
CinterForgeState.notice = text => {
    CinterForgeState.$('terminal-message').textContent = text;
    if (window.CinterForgeDesktop?.isVisible()) {
        window.Cinter?.UpdateStatusBar(String(text), { origin: 'Terminal' });
    }
  };

  // Original source lines 1774–1783
CinterForgeState.applyProfile = profile => {
    const style = CinterForgeState.$('terminal-overlay').style;
    style.setProperty('--bg', profile.background);
    style.setProperty('--fg', profile.foreground);
    style.setProperty('--accent', profile.accent);
    style.setProperty('--columns', String(profile.columns || 80));
    CinterForgeState.$('terminal-overlay').dataset.profile = profile.id;
    CinterForgeState.$('terminal-machine-title').textContent = profile.name.toUpperCase();
    if (!CinterForgeState.acceptUI) localStorage.setItem('cinterterminal.profile.' + CinterForgeState.platform, profile.id);
  };

  // Original source lines 1787–1793
CinterForgeState.terminalSize = () => {
    const el = CinterForgeState.$('terminal-screen');
    const output = CinterForgeState.$('terminal-output');
    const style = getComputedStyle(el), textStyle = getComputedStyle(output || el);
    const context = document.createElement('canvas').getContext('2d');
    context.font = `${textStyle.fontWeight} ${textStyle.fontSize} ${textStyle.fontFamily}`;
    const cell = context.measureText('MMMMMMMMMM').width / 10;
    const lineHeight = textStyle.lineHeight.endsWith('px') ? parseFloat(textStyle.lineHeight) : parseFloat(textStyle.fontSize) * (parseFloat(textStyle.lineHeight) || 1.35);
    const visible = el.clientWidth > 0 && el.clientHeight > 0;
    // The initial native session is created while its WebApp mount is hidden.
    // Never turn an unmeasurable width into a real twenty-column PTY.
    if (!visible && CinterForgeState.lastTerminalSize) return CinterForgeState.lastTerminalSize;
    const pad = name => parseFloat(style[name]) || 0;
    const width = (visible ? el.clientWidth : window.innerWidth || 0) - pad('paddingLeft') - pad('paddingRight');
    const height = (visible ? el.clientHeight : Math.max(0, (window.innerHeight || 0) - 150)) - pad('paddingTop') - pad('paddingBottom');
    const size = {
      cols: Math.max(20, Math.min(300, width > 0 && cell > 0 ? Math.floor(width / cell) : 80)),
      rows: Math.max(5, Math.min(120, height > 0 && lineHeight > 0 ? Math.floor(height / lineHeight) : 24))
    };
    if (visible) CinterForgeState.lastTerminalSize = size;
    return size;
  };

  // Original source lines 1797–1827
CinterForgeState.closeTerminalSocket = function closeTerminalSocket(tab) {
    const connection = tab.sessionSocket;
    tab.sessionSocket = null;
    tab.sessionSocketReady = false;
    tab.pendingTerminalFrames = [];
    if (connection) connection.close();
  };

  // 20300 remains HTTP/API for create and close. 20303 exclusively carries
  // normal live PTY input, output and window resize commands.
  CinterForgeState.terminalSocketCommand = function terminalSocketCommand(tab, command) {
    if (!tab?.session?.id) return false;
    if (CinterForgeState.browserOnly) {
      if (command.type === 'input') CinterForgeState.browserCommandInput(tab, command.data);
      return true;
    }
    if (tab.sessionSocketReady && tab.sessionSocket?.readyState === WebSocket.OPEN) {
      tab.sessionSocket.send(JSON.stringify(command));
    } else {
      const pending = tab.pendingTerminalFrames || (tab.pendingTerminalFrames = []);
      if (pending.length >= 256) {
        if (CinterForgeState.activeTab === tab) CinterForgeState.notice('Terminal transport is not connected; input queue full');
        return false;
      }
      pending.push(command);
    }
    return true;
  };

  CinterForgeState.pollTab = function pollTab(tab) {
    const id = tab.session?.id;
    if (!id || tab.closed || CinterForgeState.browserOnly) return;
    if (tab.sessionSocket) CinterForgeState.closeTerminalSocket(tab);
    const socket = new WebSocket(`ws://${location.hostname}:20303/session`);
    tab.sessionSocket = socket;
    tab.sessionSocketReady = false;
    tab.pendingTerminalFrames = tab.pendingTerminalFrames || [];
    tab.terminalReconnects = tab.terminalReconnects || 0;
    socket.addEventListener('open', () => {
      if (tab.closed || tab.session?.id !== id || tab.sessionSocket !== socket) return socket.close();
      socket.send(JSON.stringify({type:'attach', id, token:CinterForgeState.token}));
    });
    socket.addEventListener('message', event => {
      if (tab.closed || tab.session?.id !== id || tab.sessionSocket !== socket) return;
      let message;
      try { message = JSON.parse(event.data); }
      catch (_) { CinterForgeState.notice('Invalid terminal WebSocket message'); return; }
      if (message.type === 'attached') {
        tab.sessionSocketReady = true;
        tab.terminalReconnects = 0;
        for (const command of (tab.pendingTerminalFrames || []))
          socket.send(JSON.stringify(command));
        tab.pendingTerminalFrames = [];
        if (CinterForgeState.activeTab === tab) CinterForgeState.notice('Terminal connected on 20303');
      } else if (message.type === 'output') {
        if (message.output) tab.display.push(CinterForgeState.decode(message.output));
        if (message.bedrock_eula_requested && CinterForgeState.activeTab === tab) CinterForgeState.requestLicense();
        if (message.closed) {
          CinterForgeState.closeTerminalSocket(tab);
          if (['bedrock','java'].includes(tab.kind)) void CinterForgeState.api('/api/terminal/close', {id}).catch(() => {});
          if (CinterForgeState.activeTab === tab) CinterForgeState.notice(['bedrock','java'].includes(tab.kind) ? tab.label + ' Session exited' : 'Shell exited');
          tab.session = null;
          if (CinterForgeState.activeTab === tab) CinterForgeState.session = null;
          CinterForgeState.renderTabs();
        }
      } else if (message.error) {
        if (CinterForgeState.activeTab === tab) CinterForgeState.notice(message.error);
        CinterForgeState.closeTerminalSocket(tab);
      }
    });
    socket.addEventListener('close', () => {
      if (tab.sessionSocket !== socket || tab.closed || tab.session?.id !== id) return;
      tab.sessionSocket = null;
      tab.sessionSocketReady = false;
      if (tab.terminalReconnects++ < 3) {
        setTimeout(() => {
          if (!tab.closed && tab.session?.id === id && !tab.sessionSocket)
            CinterForgeState.pollTab(tab);
        }, 500 * tab.terminalReconnects);
      } else if (CinterForgeState.activeTab === tab) {
        CinterForgeState.notice('Terminal WebSocket 20303 disconnected; use Reconnect');
      }
    });
  };

  // Original source lines 1832–1952
CinterForgeState.openSession = async function openSession(profileId, backend = 'native') {
    if (CinterForgeState.browserOnly && backend !== 'native') throw new Error('Native sessions require installed Terminal');
    if (profileId === 'codeoss' && window.CinterForgeDesktop && !window.CinterForgeDesktop.entitled('Code')) {
      throw new Error('Code entitlement required');
    }
    // The museum, typed `code`, restored layouts and native menus all go
    // through this single readiness gate. A saved Code-OSS tab must never
    // load guest PTYs while the VM is still connecting.
    if (profileId === 'codeoss' && !await CinterForgeState.ensureStoryFolders()) return;
    if (profileId === 'codeoss' && !CinterForgeState.terminalActionEnabled('code') &&
        !await CinterForgeState.requestDevTools('code')) return;
    if ((backend === 'linux' || backend === 'win') && !CinterForgeState.terminalActionEnabled(backend) &&
        !await CinterForgeState.requestDevTools(backend)) return;
    // Code-OSS is singleton. Infinite Mac machine cards are also singleton
    // per OS version: different hardware profiles for the same OS must not
    // boot another copy. Keep the independent Lagomorph guest isolated, and
    // preserve direct macGame sessions until the host Game Cards replace them.
    const requestedProfile = CinterForgeState.profiles.find(p => p.id === profileId);
    const requestedKind = CinterForgeState.museumKind(requestedProfile);
    if (profileId === 'codeoss' || requestedKind === 'emulator' || requestedKind === 'joshua' || requestedKind === 'published-game') {
      const emulatorKey = profile => profile?.macGame || profile?.lagomorph
        ? profile.id : `${profile?.os || 'macos'}:${profile?.disk || profile?.id}`;
      const current = CinterForgeState.tabs.find(tab => {
        if (tab.closed || tab.backend !== backend) return false;
        if (profileId === 'codeoss' || requestedKind === 'joshua' || requestedKind === 'published-game')
          return tab.profileId === profileId;
        if (tab.kind !== 'emulator') return false;
        const previous = CinterForgeState.profiles.find(p => p.id === tab.profileId);
        return previous && emulatorKey(requestedProfile) === emulatorKey(previous);
      });
      if (current) {
        if (current !== CinterForgeState.activeTab) await CinterForgeState.activateTab(current);
        return current;
      }
    }
    // Do not drop a native/File-menu request while the initial PTY is still
    // connecting. Windows WebView2 can deliver the click during first startup.
    if (CinterForgeState.waiting) {
      return new Promise((resolve, reject) => CinterForgeState.queuedSessionOpens.push({ profileId, backend, resolve, reject }));
    }
    if (backend === 'minecraft') {
      // Menu and API both gate the attachment: never start a Bedrock VM here.
      try {
        const state = await CinterForgeState.api('/api/bedrock/status');
        if (!(state.running || state.starting)) {
          CinterForgeState.notice('Minecraft is disabled until bedrock run starts a server');
          return;
        }
      } catch (error) {
        CinterForgeState.notice('Minecraft unavailable: ' + error.message);
        return;
      }
    }
    CinterForgeState.waiting = true;
    const profile = CinterForgeState.profiles.find(p => p.id === profileId) || CinterForgeState.profiles[0];
    if (!profile) {
      CinterForgeState.waiting = false;
      CinterForgeState.notice('No terminal profiles available');
      return;
    }
    const buffer = CinterForgeState.makeBuffer();
    const tab = {
      key: ++CinterForgeState.tabSerial,
      label: backend === 'minecraft' ? 'Minecraft' :
        backend === 'linux' ? 'Linux Bash' : backend === 'win' ? 'Windows Bash' :
          (CinterForgeState.platform === 'mac' && backend === 'native' && profile.id === 'modern')
            ? 'Mac Bash' : CinterForgeState.museumKind(profile) === 'joshua' ? 'JOSHUA' : profile.name,
      profileId: profile.id,
      backend,
      kind: CinterForgeState.museumKind(profile),
      session: null,
      closed: false,
      display: new CinterForgeState.VTOutput(buffer),
      buffer
    };
    // Every tab owns its renderer and shell, but only the active tab renders
    // into the shared Terminal screen and receives keyboard input.
    tab.display.target = tab.buffer;
    CinterForgeState.tabs.push(tab);
    if (CinterForgeState.activeTab?.kind === 'if' && CinterForgeState.activeTab.game) CinterForgeState.activeTab.game.draft = CinterForgeState.$('terminal-input').value;
    if (CinterForgeState.activeTab?.kind === 'discord') CinterForgeState.activeTab.draft = CinterForgeState.$('terminal-input').value;
    if (CinterForgeState.activeTab && CinterForgeState.activeTab.kind !== 'if') {
      CinterForgeState.activeTab.display.target = CinterForgeState.activeTab.buffer;
      CinterForgeState.activeTab.display.render();
    }
    CinterForgeState.activeTab = tab;
    // New sessions select their tab directly instead of going through
    // activateTab(). Hide any existing gallery/map view here as well, or it
    // remains painted over the new emulator until the user switches tabs.
    for (const openTab of CinterForgeState.tabs) {
      if ((openTab.kind === 'craftmaster-map' || openTab.kind === 'asset-view') && openTab.mapFrame)
        openTab.mapFrame.hidden = true;
    }
    CinterForgeState.updateCodeMenuMode();
    CinterForgeState.session = null;
    CinterForgeState.selected = profile.id;
    CinterForgeState.display = tab.display;
    CinterForgeState.$('terminal-input').value = '';
    CinterForgeState.$('terminal-output').removeAttribute('data-if-echo');
    CinterForgeState.display.target = CinterForgeState.$('terminal-output');
    CinterForgeState.display.render();
    CinterForgeState.renderTabs();
    try {
      if (!CinterForgeState.acceptUI && !profile.lagomorph && !profile.macGame && tab.kind === 'terminal')
        if (!CinterForgeState.acceptUI) localStorage.setItem('cinterterminal.profile.' + CinterForgeState.platform, profile.id);
      if (tab.kind !== 'terminal') {
        CinterForgeState.notice('Opening ' + profile.name + ' emulator…');
        await CinterForgeState.showComputer(profile, tab);
        CinterForgeState.updateCodeMenuMode();
        CinterForgeState.$('terminal-overlay').dataset.profile = profile.id;
        CinterForgeState.$('terminal-machine-title').textContent = profile.name.toUpperCase();
        CinterForgeState.$('terminal-shell').textContent = `${profile.year} · ${profile.name}`;
        await CinterForgeState.nativeEvent('machine', { id: profile.id, kind: tab.kind });
        return;
      }
      CinterForgeState.showTerminal();
      CinterForgeState.applyProfile(profile);
      if (CinterForgeState.browserOnly) {
        tab.session = {id:'browser-'+tab.key, platform:'web', shell:'CinterForge'};
        tab.browserDraft = '';
        CinterForgeState.session = tab.session;
        CinterForgeState.$('terminal-shell').textContent = 'CinterForge';
        CinterForgeState.notice('Ready · type help for CinterForgeTerminal commands');
        tab.display.push('Welcome to CinterForge.\r\nSHALL WE PLAY A GAME?\r\n\r\n> ');
        CinterForgeState.focusTerminal();
        return tab;
      }
      CinterForgeState.notice('Connecting to ' + profile.name + ' session…');
      const size = CinterForgeState.terminalSize();
      tab.display.setSize(size);
      const created = await CinterForgeState.api('/api/terminal/open', { ...size, profile: profile.id, backend });
      if (tab.closed) {
        await CinterForgeState.api('/api/terminal/close', { id: created.id }).catch(() => { });
        return;
      }
      tab.session = created;
      if (CinterForgeState.activeTab === tab) {
        CinterForgeState.session = created;
        CinterForgeState.$('terminal-shell').textContent = `${created.platform} · ${created.shell}`;
        CinterForgeState.notice('Connected · type help for CinterForgeTerminal commands');
        CinterForgeState.$('terminal-input').focus();
      }
      await CinterForgeState.nativeEvent('terminal', { id: profile.id, kind: 'terminal' });
      void CinterForgeState.pollTab(tab);
    } catch (e) {
      if (CinterForgeState.activeTab === tab) {
        CinterForgeState.notice(e.message);
        tab.display.push(e.message + '\n');
      }
      await CinterForgeState.nativeEvent('error', { message: e.message });
    } finally {
      CinterForgeState.waiting = false;
      CinterForgeState.renderTabs();
      CinterForgeState.saveTerminalLayout();
      const next = CinterForgeState.queuedSessionOpens.shift();
      if (next) void CinterForgeState.openSession(next.profileId, next.backend).then(next.resolve, next.reject);
    }
  };

  // Original source lines 1960–1983
CinterForgeState.adoptBedrockSession = async function adoptBedrockSession(created) {
    if (!created?.id || CinterForgeState.tabs.some(tab => tab.session?.id === created.id)) {
      const existing = CinterForgeState.tabs.find(tab => tab.session?.id === created?.id);
      if (existing) await CinterForgeState.activateTab(existing);
      return;
    }
    const buffer = CinterForgeState.makeBuffer();
    const tab = {
      key: ++CinterForgeState.tabSerial,
      label: created.kind === 'java' ? 'Java' : 'Bedrock',
      profileId: 'modern',
      kind: created.kind === 'java' ? 'java' : 'bedrock',
      session: created,
      closed: false,
      display: new CinterForgeState.VTOutput(buffer),
      buffer
    };
    tab.display.target = tab.buffer;
    CinterForgeState.tabs.push(tab);
    await CinterForgeState.activateTab(tab);
    CinterForgeState.$('terminal-shell').textContent = tab.label + ' · live server console';
    CinterForgeState.notice(tab.label + ' has its own live terminal; the previous session is unchanged');
    void CinterForgeState.pollTab(tab);
  };

  // Original source lines 1984–1984
CinterForgeState.adoptingBedrock = false;

  // Original source lines 1985–1995
setInterval(async () => {
    if (CinterForgeState.adoptingBedrock || document.visibilityState === 'hidden') return;
    CinterForgeState.adoptingBedrock = true;
    try {
      const created = await CinterForgeState.api('/api/bedrock/terminal/next');
      if (created?.id) await CinterForgeState.adoptBedrockSession(created);
    } catch (_) { /* Browser or host may be shutting down. */ }
    finally {
      CinterForgeState.adoptingBedrock = false;
    }
  }, 500);

  // Original source lines 1999–2047
CinterForgeState.reconnectTab = async function reconnectTab() {
    if (!CinterForgeState.activeTab) {
      await CinterForgeState.openSession('modern');
      return;
    }
    const tab = CinterForgeState.activeTab;
    if (CinterForgeState.browserOnly && tab.kind === 'terminal') { CinterForgeState.focusTerminal(); return; }
    if (tab.kind === 'server') {
      tab.pollGeneration++;
      tab.cursor = 0;
      tab.display.reset();
      void CinterForgeState.pollServerTab(tab);
      return;
    }
    if (['bedrock','java'].includes(tab.kind)) {
      CinterForgeState.notice(tab.label + ' is a dedicated server Session. Start it from a regular terminal.');
      return;
    }
    if (tab.kind === 'if') {
      CinterForgeState.notice(tab.game ? 'Story is running in its own tab' : 'Story ended. Launch it again from a shell.');
      return;
    }
    if (tab.kind !== 'terminal') {
      // Reconnect is not permission to reconstruct a live Code-OSS workbench.
      if (tab.profileId === 'codeoss') return;
      await CinterForgeState.showComputer(CinterForgeState.profiles.find(p => p.id === tab.profileId), tab);
      return;
    }
    CinterForgeState.closeTerminalSocket(tab);
    if (tab.session) try {
      await CinterForgeState.api('/api/terminal/close', { id: tab.session.id });
    } catch (_) {/* closed */ }
    tab.session = null;
    CinterForgeState.session = null;
    tab.display.reset();
    try {
      const size = CinterForgeState.terminalSize();
      tab.display.setSize(size);
      const created = await CinterForgeState.api('/api/terminal/open', {
        ...size,
        profile: tab.profileId,
        backend: tab.backend || 'native'
      });
      tab.session = created;
      CinterForgeState.session = created;
      CinterForgeState.$('terminal-shell').textContent = `${created.platform} · ${created.shell}`;
      CinterForgeState.notice('Connected');
      void CinterForgeState.pollTab(tab);
      CinterForgeState.focusTerminal();
    } catch (error) {
      CinterForgeState.notice(error.message);
    }
  };

  // Original source lines 2052–2059
CinterForgeState.send = function send(data) {
    if (CinterForgeState.activeTab?.kind === 'if' || CinterForgeState.activeTab?.kind === 'discord') return;
    const tab = CinterForgeState.activeTab;
    if (!tab?.session) return;
    if (tab.kind !== 'bedrock') {
      CinterForgeState.terminalSocketCommand(tab, {type:'input', data});
      return;
    }
    // BDS has no interactive shell prompt. Edit a line in the WebView and
    // submit exactly one whole command to the existing server console API.
    // This prevents asynchronous server output from corrupting typed input.
    let draft = tab.bedrockDraft || '';
    for (const char of String(data)) {
      if (char === '\r' || char === '\n') {
        const command = draft.trim();
        draft = '';
        if (!command) continue;
        tab.bedrockDraft = '';
        tab.display.push('\r\nminecraft> ' + command + '\r\n');
        const previous = tab.bedrockCommands || Promise.resolve();
        tab.bedrockCommands = previous.catch(() => {}).then(() =>
          CinterForgeState.api('/api/bedrock/command', {command})
        ).catch(error => {
          if (!tab.closed) CinterForgeState.notice('Minecraft: ' + error.message);
        });
      } else if (char === '\x7f' || char === '\b') {
        draft = Array.from(draft).slice(0, -1).join('');
      } else if (char >= ' ' && char !== '\x7f' && draft.length < 2048) {
        draft += char;
      }
    }
    tab.bedrockDraft = draft;
    // An unsubmitted command is visible IN the console, never in the status
    // bar. It is presentation-only; Enter alone sends it to the server.
    if (CinterForgeState.activeTab === tab) tab.display.render();
  };

  // Original source lines 2064–2072
CinterForgeState.debuggerRequest = async function debuggerRequest() {
    try {
      await CinterForgeState.api('/api/debugger', {});
      CinterForgeState.notice('Inspector requested; available when the native Host enables it.');
    }
    catch (e) {
      CinterForgeState.notice(e.message);
    }
  };

  // Only a visible, connected PTY owns the current measured screen geometry.
  const observeTerminalSize = () => {
    const screen = CinterForgeState.$('terminal-screen');
    if (!screen || typeof ResizeObserver !== 'function') return;
    const observer = new ResizeObserver(() => {
      const tab = CinterForgeState.activeTab;
      if (!tab?.session || tab.kind !== 'terminal' || !screen.clientWidth || !screen.clientHeight) return;
      const size = CinterForgeState.terminalSize();
      if (tab.display.cols === size.cols && tab.display.rows === size.rows) return;
      tab.display.setSize(size);
      CinterForgeState.terminalSocketCommand(tab, {type:'resize', ...size});
    });
    observer.observe(screen);
  };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', observeTerminalSize, {once:true});
  else observeTerminalSize();
})();
