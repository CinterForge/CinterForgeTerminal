/*
 * CinterForgeMenus.js — CinterForge Terminal browser owner
 * PURPOSE: Shares native and HTML menu actions with live Code-OSS menu state and guest capability checks.
 * METHODS: requestCodeServiceMenus, terminalActionEnabled, terminalItems, codeMenuSnapshot, paintCodeMenuList, refreshCodeMenu, updateCodeMenuMode, readCodeServiceItems
 * STARTUP: Loaded in original dependency order from index.html and Discord view.
 * SHUTDOWN: Only releases browser-owned sessions; host controls VM lifetime.
 * CONTRACT: Browser modules share one explicit CinterForgeState; no implicit
 *   top-level globals, eval, dynamic compilation, or lifecycle imports.
 */
(() => {
  'use strict';
  const CinterForgeState = window.CinterForgeClientState || (window.CinterForgeClientState = Object.create(null));

  // Original source lines 2306–2306
CinterForgeState.codeMenuZone = CinterForgeState.$('code-menu-zone');

  // Original source lines 2307–2307
CinterForgeState.codeMenuRoots = new Map();

  // Original source lines 2308–2308
CinterForgeState.codeMenuNames = CinterForgeState.CODE_MENU_NAMES;

  // Original source lines 2309–2320
CinterForgeState.cinterTerminalActions = [
    ['code', 'New CinterForge Code Terminal'],
    ['mac', 'New Mac Bash'],
    ['linux', 'Open Linux Bash in Code-OSS'],
    ['win', 'Open Windows Bash in Code-OSS'],
    ['launcher:mac', 'Mac Launcher'],
    ['launcher:win', 'Windows Launcher'],
    ['launcher:linux', 'Linux Launcher'],
    ['server', 'New Server Log Terminal'],
    ['if', 'New Z-Machine Terminal'],
    ['minecraft', 'New Minecraft Terminal']
  ];

  // Original source lines 2325–2325
CinterForgeState.codeServiceMenus = new Map();

  // Original source lines 2326–2326
CinterForgeState.codeServiceActions = new Set();

  // Original source lines 2330–2335
CinterForgeState.requestCodeServiceMenus = function requestCodeServiceMenus() {
    if (!CinterForgeState.codeIsActive() || !CinterForgeState.codeFrame.contentWindow) return;
    CinterForgeState.codeFrame.contentWindow.postMessage({
      type: 'cinterforge-codeoss-menu-request'
    }, window.location.origin);
  };

  // Original source lines 2339–2351
// Use the same projected entitlement state as the workspace switcher.
// These checks are presentation only; the server still authorizes commands.
CinterForgeState.storyEntitlementAllowed = sku => {
    const c = window.Cinter;
    if (!c) return false;
    if (c.gDesktopAccountPolicy || (c.IsHostedBrowser?.() && !c.gWebFullAccess))
        return c.Accounts?.state?.status === 'authenticated' && c.Accounts.state.account?.entitlements?.includes(sku) === true;
    return !c.gDesktopEntitlementTest || c.gDesktopEntitlements?.has(sku) === true;
};
CinterForgeState.codeEntitlementAllowed = () => CinterForgeState.storyEntitlementAllowed('code');
CinterForgeState.terminalActionEnabled = function terminalActionEnabled(kind) {
    if (CinterForgeState.browserOnly) return kind === 'code' ? CinterForgeState.codeEntitlementAllowed() : ['native','mac'].includes(kind);
    if (window.Cinter?.IsTerminalPlayOnly?.()) return kind === 'code' && CinterForgeState.codeEntitlementAllowed();
    if (kind === 'mac') return CinterForgeState.platform === 'mac';
    // Code-OSS is a staged native web application, not a guest terminal.
    if (kind === 'code') return CinterForgeState.codeEntitlementAllowed();
    if (kind === 'win') return CinterForgeState.platform === 'win' ||
      (CinterForgeState.platform === 'mac' && CinterForgeState.devtoolsInstalled && CinterForgeState.guestReady.has('win'));
    if (kind === 'linux') return CinterForgeState.platform === 'linux' ||
      (CinterForgeState.platform === 'mac' && CinterForgeState.devtoolsInstalled && CinterForgeState.guestReady.has('linux'));
    if (kind === 'launcher:mac') return CinterForgeState.platform === 'mac';
    if (kind === 'launcher:win' || kind === 'launcher:linux')
      return CinterForgeState.platform === 'mac' && CinterForgeState.devtoolsInstalled && CinterForgeState.guestVncReady.has(kind.slice(9));
    if (kind === 'minecraft') return Boolean(CinterForgeState.minecraftMenuState);
    return true; // Existing working non-platform actions retain their behavior.
  };

  // Original source lines 2352–2359
CinterForgeState.codeTerminalKinds = Object.freeze({
    'cinterforge.newMacTerminal': 'mac',
    'cinterforge.newWindowsTerminal': 'win',
    'cinterforge.newLinuxTerminal': 'linux',
    'cinterforge.openMacLauncher': 'launcher:mac',
    'cinterforge.openWindowsLauncher': 'launcher:win',
    'cinterforge.openLinuxLauncher': 'launcher:linux'
  });

  // Original source lines 2360–2367
  CinterForgeState.devToolsRequestable = kind => !window.Cinter?.IsTerminalPlayOnly?.() && CinterForgeState.platform === 'mac' &&
    (kind === 'win' || kind === 'linux' ||
     kind === 'launcher:win' || kind === 'launcher:linux');

CinterForgeState.terminalItems = function terminalItems() {
    // The EXISTING CinterForge application commands, used outside Code mode.
    // Code mode uses the real Code-OSS menu without overriding any of its items.
    return CinterForgeState.cinterTerminalActions.map(([kind, title]) => ({
      title, action: `terminal:${kind}`,
      enabled: CinterForgeState.terminalActionEnabled(kind) || CinterForgeState.devToolsRequestable(kind)
    }));
  };

  // Original source lines 2369–2421
CinterForgeState.applicationMenus = new Map();
CinterForgeState.sentMenuModels = new Map();
CinterForgeState.storyState = {current: null, recent: []};
CinterForgeState.codeMenuSnapshot = function codeMenuSnapshot(name) {
    function clone(item) {
      if (item.separator) return {separator: true};
      const result = {...item};
      if (CinterForgeState.browserOnly && /^(app:|command:|discord:|lan:)/.test(String(item.action))) result.enabled = false;
      if (String(item.action).startsWith('terminal:')) {
        const kind = item.action.slice(9);
        result.enabled = CinterForgeState.terminalActionEnabled(kind) || CinterForgeState.devToolsRequestable(kind);
      }
      if (Array.isArray(item.children)) result.children = item.children.map(clone);
      if (item.action === 'command:story close' || item.action === 'command:story attach' || item.action === 'command:story build')
        result.enabled = Boolean(CinterForgeState.storyState.current);
      if (item.action === 'command:story build') result.enabled = Boolean(CinterForgeState.storyState.can_build);
      if (/^(?:command:)?story (?:publish|unpublish)(?: |$)/.test(String(item.action)))
        result.enabled = !CinterForgeState.browserOnly && CinterForgeState.storyEntitlementAllowed('publisher') &&
          Boolean(String(item.action).includes('unpublish') ? CinterForgeState.storyState.current : CinterForgeState.storyState.can_publish);
      if (['command:story launch java','command:story stop java','command:story convert','command:story launch bedrock'].includes(item.action))
        result.enabled = Boolean(CinterForgeState.storyState.bound_world);
      if (item.action === 'story recent') {
        const recent = CinterForgeState.storyState.recent || [];
        result.enabled = recent.length > 0;
        if (recent.length) result.children = recent.slice(0,5).map((project,i) => ({title:project.name, action:'command:story recent '+(i+1), enabled:Boolean(CinterForgeState.storyState.folders_ready)}));
      }
      if (name === 'Story' && !CinterForgeState.storyState.folders_ready && !String(item.action).startsWith('command:story folders '))
        result.enabled = false;
      if (name === 'Story' && CinterForgeState.storyState.folders_ready && ['command:story new','command:story open'].includes(item.action))
        result.enabled = true;
      if (CinterForgeState.browserOnly && /^(app:|command:|discord:|lan:)/.test(String(item.action))) result.enabled = false;
      if (!CinterForgeState.codeEntitlementAllowed() &&
          (name === 'Story' || String(item.action).startsWith('code:'))) result.enabled = false;
      if (window.Cinter?.IsTerminalPlayOnly?.()) {
        const action=String(item.action);
        if (name === 'Machines' || name === 'Services' || /^(discord:|lan:|machine:)/.test(action)) result.enabled=false;
        if (action.startsWith('command:') && !CinterForgeState.codeEntitlementAllowed()) result.enabled=false;
      }
      return result;
    }
    return (CinterForgeState.applicationMenus.get(name) || []).map(clone);
  };

  // Original source lines 2423–2455
// All application menus, including Machines, use the same recursive model.
CinterForgeState.setMachineMenuGroups = groups => {
    const items = CinterForgeState.applicationMenus.get('Machines');
    if (!items) return;
    for (const item of items) {
      const group = item.action.slice('machines:'.length);
      if (Object.hasOwn(groups, group)) item.children = groups[group];
    }
    CinterForgeState.refreshCodeMenu('Machines');
};
CinterForgeState.initializeMachineMenus = (data, byId) => {
      // Build the existing museum categories into the shared Machines menu.
      const menuLists = {
        terminal: [{title:'Server · Live log',action:'terminal:server',enabled:!CinterForgeState.browserOnly}],
        macintosh: [], beos: [], nextstep: []
      };
      /**
       * Assign a profile to the terminal, Macintosh, BeOS, or NeXTSTEP menu group.
       */
      const groupOf = profile => {
        if (profile.kind !== 'emulator') return 'terminal';
        if (profile.id.startsWith('beos-')) return 'beos';
        if (String(profile.disk || '').startsWith('NeXTSTEP')) return 'nextstep';
        return 'macintosh';
      };
      const displayed = new Set();
      const publicMachines = new Set(CinterForgeState.uniqueMuseumEmulators(data.emulators || [])
        .map(profile => profile.id));
      const available = [
        ...(data.profiles || []),
        ...(data.museum || []).map(item => byId.get(item.id)),
        ...(data.emulators || []),
        data.codeoss,
        ...(CinterForgeState.browserOnly ? CinterForgeState.profiles.filter(p => p.kind === 'published-game' || p.kind === 'joshua') : [])
      ].filter(Boolean);
      available.sort((a, b) => (a.year || 0) - (b.year || 0) || a.name.localeCompare(b.name));
      for (const profile of available) {
        if (!profile || displayed.has(profile.id) || profile.lagomorph ||
            (profile.kind === 'emulator' && !publicMachines.has(profile.id))) continue;
        displayed.add(profile.id);
        menuLists[groupOf(profile)].push({
          title: profile.kind === 'emulator' ? `${profile.disk} · ${profile.machine || profile.name}` : `${profile.year} ${profile.name}`,
          action: 'machine:' + profile.id, enabled: true
        });
      }
      CinterForgeState.setMachineMenuGroups(menuLists);
};
CinterForgeState.closeApplicationMenus = () => {
    for (const menu of CinterForgeState.codeMenuRoots.values()) {
      for (const nested of menu.querySelectorAll('details[open]')) nested.open = false;
      menu.open = false;
    }
};
// Use viewport-positioned flyouts so long scrollable machine lists do not clip
// their siblings. Open to the left near a window edge, as desktop menus do.
CinterForgeState.positionMenu = menu => {
    const label = menu.querySelector(':scope > summary');
    const panel = menu.querySelector(':scope > .terminal-menu-list');
    if (!label || !panel || !menu.open) return;
    const r = label.getBoundingClientRect();
    const nested = menu.classList.contains('terminal-code-submenu');
    const w = window.innerWidth, h = window.innerHeight;
    panel.classList.remove('menu-inline');
    panel.style.left = '0px'; panel.style.top = '0px';
    if (!nested) panel.style.width = '';
    const box = panel.getBoundingClientRect();
    // Freeze root width before an inline narrow-window child can contribute
    // its own intrinsic width to the parent's max-content sizing.
    if (!nested) panel.style.width = box.width + 'px';
    let x = nested ? r.right - 1 : r.left;
    if (nested && x + box.width > w - 4) {
      x = r.left - box.width + 1;
      if (x < 4) {
        // A very narrow window cannot fit two side-by-side menus. Keep the
        // selected category visible and expand its children inside the list.
        panel.classList.add('menu-inline');
        return;
      }
    }
    x = Math.max(4, Math.min(x, w - box.width - 4));
    let y = nested ? r.top : r.bottom;
    if (y + box.height > h - 4) y = Math.max(4, h - box.height - 4);
    panel.style.left = x + 'px'; panel.style.top = y + 'px';
};
CinterForgeState.wireMenu = (menu, label, panel) => {
    const enabled = () => label.getAttribute('aria-disabled') !== 'true';
    const closeNested = root => {
      for (const child of root.querySelectorAll('details[open]')) child.open = false;
    };
    label.addEventListener('click', event => {
      if (!enabled()) { event.preventDefault(); return; }
      if (menu.classList.contains('terminal-code-submenu')) {
        event.preventDefault(); menu.open = true;
      }
    });
    label.addEventListener('pointerenter', event => {
      if (event.pointerType === 'touch' || !enabled()) return;
      const siblings = [...menu.parentElement.children].filter(el => el.tagName === 'DETAILS');
      if (menu.classList.contains('terminal-code-submenu') || siblings.some(el => el.open)) menu.open = true;
    });
    menu.addEventListener('toggle', () => {
      if (!menu.open) { closeNested(menu); return; }
      if (!enabled()) { menu.open = false; return; }
      for (const other of menu.parentElement.children) {
        if (other !== menu && other.tagName === 'DETAILS') { closeNested(other); other.open = false; }
      }
      CinterForgeState.positionMenu(menu);
    });
    panel.addEventListener('scroll', () => {
      // A nested flyout follows its row if a long parent menu is scrolled.
      for (const child of panel.querySelectorAll('details[open]'))
        if (!child.querySelector(':scope > .menu-inline')) CinterForgeState.positionMenu(child);
    });
    label.addEventListener('keydown', event => {
      if (enabled() && (event.key === 'ArrowDown' || (menu.classList.contains('terminal-code-submenu') && event.key === 'ArrowRight'))) {
        event.preventDefault(); menu.open = true; CinterForgeState.positionMenu(menu);
        panel.querySelector(':scope > button:not(:disabled), :scope > details > summary:not([aria-disabled="true"])')?.focus();
      }
    });
    panel.addEventListener('keydown', event => {
      if (event.defaultPrevented) return;
      const rows = [...panel.querySelectorAll(':scope > button:not(:disabled), :scope > details > summary:not([aria-disabled="true"])')];
      const index = rows.indexOf(document.activeElement);
      if ((event.key === 'ArrowDown' || event.key === 'ArrowUp') && index !== -1) {
        event.preventDefault(); rows[(index + (event.key === 'ArrowDown' ? 1 : -1) + rows.length) % rows.length]?.focus();
      } else if (event.key === 'ArrowLeft' && menu.classList.contains('terminal-code-submenu')) {
        event.preventDefault(); menu.open = false; label.focus();
      }
    });
};
CinterForgeState.paintCodeMenuList = function paintCodeMenuList(container, items) {
    container.replaceChildren();
    for (const item of items) {
      if (item.separator) {
        const separator = document.createElement('hr');
        separator.setAttribute('role', 'separator');
        container.append(separator);
        continue;
      }
      if (Array.isArray(item.children)) {
        const submenu = document.createElement('details');
        submenu.className = 'terminal-menu terminal-code-submenu';
        submenu.dataset.action = item.action;
        const label = document.createElement('summary');
        label.textContent = item.title;
        label.setAttribute('aria-disabled', String(item.enabled === false || !item.children.length));
        const children = document.createElement('div');
        children.className = 'terminal-menu-list';
        CinterForgeState.paintCodeMenuList(children, item.children);
        submenu.append(label, children);
        container.append(submenu);
        CinterForgeState.wireMenu(submenu,label,children);
        continue;
      }
      const button = document.createElement('button');
      button.type = 'button';
      button.dataset.action = item.action;
      button.textContent = item.title;
      if (item.key) {
        const shortcut = document.createElement('span');
        shortcut.className = 'terminal-shortcut';
        shortcut.textContent = (CinterForgeState.platform === 'mac' ? '⌘' : 'Ctrl+') + item.key.toUpperCase();
        button.append(shortcut);
      }
      button.disabled = item.enabled === false;
      button.addEventListener('pointerenter', event => {
        if (event.pointerType !== 'touch') for (const sibling of container.children) if (sibling.tagName === 'DETAILS') sibling.open = false;
      });
      button.addEventListener('click', () => {
        CinterForgeState.closeApplicationMenus();
        void window.CinterMenuDispatch(item.action);
      });
      container.append(button);
    }
};

  // Original source lines 2457–2463
CinterForgeState.refreshCodeMenu = function refreshCodeMenu(name) {
    const entry = CinterForgeState.codeMenuRoots.get(name);
    if (!entry) return;
    const items = CinterForgeState.codeMenuSnapshot(name);
    const signature = JSON.stringify(items);
    if (CinterForgeState.sentMenuModels.get(name) === signature) return;
    CinterForgeState.sentMenuModels.set(name, signature);
    CinterForgeState.paintCodeMenuList(entry.cinterList, items);
    void CinterForgeState.nativeEvent('code-menu-model', {name, items});
  };

  // Original source lines 2465–2477
CinterForgeState.updateCodeMenuMode = function updateCodeMenuMode() {
    const enabled = CinterForgeState.codeIsActive();
    for (const [name, entry] of CinterForgeState.codeMenuRoots) {
      // Menus stay present and selectable in both modes. Individual
      // unsupported commands are visibly disabled by codeMenuSnapshot().
      const disabled = false;
      entry.classList?.toggle?.('code-menu-disabled', disabled);
      entry.querySelector?.('summary')?.setAttribute?.('aria-disabled', String(disabled));
      if (!enabled) entry.open = false;
    }
    void CinterForgeState.nativeEvent('code-menu-mode', {enabled});
    for (const name of CinterForgeState.codeMenuNames) CinterForgeState.refreshCodeMenu(name);
  };

  // Original source lines 2480–2503
window.CinterMenuDispatch = async function(action) {
    if (action === 'app:quit') {
      CinterForgeState.saveTerminalLayout();
      if (typeof window.cinterWindow === 'function') await window.cinterWindow({action: 'quit'});
      return;
    }
    if (action === 'app:relaunch') {
      CinterForgeState.saveTerminalLayout();
      if (typeof window.cinterWindow === 'function') await window.cinterWindow({action: 'relaunch'});
      else CinterForgeState.notice('Relaunch is available in the native application');
      return;
    }
    if (window.Cinter?.IsTerminalPlayOnly?.() && /^(machine:|lan:|discord:|services |deploy$)/.test(action)) return;
    if (window.Cinter?.IsTerminalPlayOnly?.() && action.startsWith('command:') && !CinterForgeState.codeEntitlementAllowed()) return;
    if (action === 'edit:copy') return CinterForgeState.copyTranscript();
    if (action === 'edit:paste') return CinterForgeState.pasteClipboard();
    if (action.startsWith('terminal:')) {
      const kind = action.slice(9);
      if (!CinterForgeState.terminalActionEnabled(kind) && !CinterForgeState.devToolsRequestable(kind)) return;
      return window.CinterTerminalNewTab(kind);
    }
    if (action.startsWith('machine:')) {
      const id = action.slice(8);
      if (CinterForgeState.profiles.some(profile => profile.id === id && !profile.lagomorph))
        return CinterForgeState.openSession(id);
      return CinterForgeState.notice('Unknown museum machine');
    }
    if (action === 'lan:manual') return CinterForgeState.promptLAN();
    if (action === 'lan:refresh') {
      try { await CinterForgeState.refreshLAN(); }
      catch (error) { CinterForgeState.notice('LAN: ' + error.message); }
      return;
    }
    if (action.startsWith('lan:connect:')) return CinterForgeState.connectToLAN(action.slice(12));
    if (action.startsWith('command:')) return CinterForgeState.dispatchApplicationCommand(action.slice(8));
    if (action === 'app:help') return CinterForgeState.applicationDialog('Terminal Help', 'Type help in Terminal for the command reference.');
    if (action === 'app:open-logs') return CinterForgeState.applicationDialog('Open Logs Folder', 'Not implemented');
    if (!action.startsWith('code:') || !CinterForgeState.codeEntitlementAllowed()) return;
    const command = action.slice(5);
    // The menu stays the same in all tabs. Open Code automatically when an
    // editor action is invoked; then use its existing command bridge.
    if (!CinterForgeState.codeIsActive()) await window.CinterTerminalNewTab('code');
    for (let attempt=0; attempt<100 && !(CinterForgeState.codeIsActive() && CinterForgeState.codeOwnerId && CinterForgeState.codeReady); attempt++)
      await new Promise(resolve=>setTimeout(resolve,100));
    if (!CinterForgeState.sendCodeCommand('vscode-command', {command}))
      CinterForgeState.applicationDialog('Code', 'The workbench is not ready.');
  };

  // Original source lines 2508–2517
CinterForgeState.hostTerminalMenuActions = Object.freeze({
    'New Terminal': 'native',
    'New Mac Bash': 'mac',
    'Open Linux Bash in Code-OSS': 'linux',
    'Open Windows Bash in Code-OSS': 'win',
    'New Server Log Terminal': 'server',
    'Mac Launcher': 'launcher:mac',
    'Windows Launcher': 'launcher:win',
    'Linux Launcher': 'launcher:linux'
  });

  // Original source lines 2518–2539
CinterForgeState.readCodeServiceItems = function readCodeServiceItems(items, sourceActions, menuName, depth = 0) {
    if (!Array.isArray(items) || depth > 8 || items.length > 200) return [];
    const output = [];
    for (const item of items) {
      if (item?.separator === true) { output.push({separator: true}); continue; }
      if (typeof item?.title !== 'string' || typeof item?.action !== 'string' ||
          item.title.length > 240 || item.action.length > 180) continue;
      const hostKind = menuName === 'Terminal' && depth === 0
        ? CinterForgeState.hostTerminalMenuActions[item.title] : null;
      const normalized = {title: item.title,
        action: hostKind ? `terminal:${hostKind}` : 'code:' + item.action,
        enabled: hostKind ? CinterForgeState.terminalActionEnabled(hostKind) : item.enabled !== false};
      if (Array.isArray(item.children)) {
        normalized.children = CinterForgeState.readCodeServiceItems(item.children, sourceActions,
          menuName, depth + 1);
      } else if (!hostKind) {
        sourceActions.add(normalized.action);
      }
      output.push(normalized);
    }
    return output;
  };

  // Original source lines 2543–2562
window.addEventListener('message', event => {
    if (event.source !== CinterForgeState.codeFrame.contentWindow || event.origin !== window.location.origin ||
        event.data?.type !== 'cinterforge-codeoss-menu-model') return;
    const groups = event.data.groups;
    if (!Array.isArray(groups)) return;
    const updated = new Map();
    const sourceActions = new Set();
    for (const group of groups) {
      if (!CinterForgeState.CODE_MENU_NAMES.includes(group?.name) || updated.has(group.name)) continue;
      updated.set(group.name, CinterForgeState.readCodeServiceItems(group.items, sourceActions, group.name));
    }
    if (!updated.size) return;
    CinterForgeState.codeServiceMenus.clear();
    CinterForgeState.codeServiceActions.clear();
    for (const [name, items] of updated) CinterForgeState.codeServiceMenus.set(name, items);
    for (const action of sourceActions) CinterForgeState.codeServiceActions.add(action);
    // The menu model is retained for all other Sessions. Refresh inactive
    // native/HTML menu entries as disabled stubs, without changing titles.
    // Code-OSS retains its own contextual menus in the HTML workbench.
  });

  // Original source lines 2564–2581
CinterForgeState.applicationDialog = (title,message) => {
    let dialog=document.getElementById('application-command-dialog');
    if (!dialog) {
      dialog=document.createElement('dialog'); dialog.id='application-command-dialog';
      dialog.style.cssText='color:#eee;background:#222;border:1px solid #666;border-radius:8px;padding:20px;max-width:480px;font:14px system-ui';
      const heading=document.createElement('h3'), body=document.createElement('p'), close=document.createElement('button');
      close.textContent='OK'; close.addEventListener('click',()=>dialog.close());
      dialog.append(heading,body,close); document.body.append(dialog);
    }
    dialog.querySelector('h3').textContent=title; dialog.querySelector('p').textContent=message;
    if (!dialog.open) dialog.showModal();
  };
CinterForgeState.publishStoryBuildCapability = canBuild => {
    CinterForgeState.codeCommands?.postMessage({type:'story-build-capability',canBuild});
    CinterForgeState.codeFrame?.contentWindow?.postMessage({type:'cinterforge-story-build-capability',canBuild},window.location.origin);
  };
CinterForgeState.refreshStoryMenu = async () => {
    if (CinterForgeState.browserOnly) { CinterForgeState.publishStoryBuildCapability(false); return; }
    if (!CinterForgeState.codeEntitlementAllowed()) {
      CinterForgeState.refreshCodeMenu('Story');
      CinterForgeState.publishStoryBuildCapability(false);
      return;
    }
    try {
      const state=await CinterForgeState.api('/code/command',{operation:'story-state'});
      // A revoke may have arrived while the read was in flight.
      if (!CinterForgeState.codeEntitlementAllowed()) return;
      CinterForgeState.storyState=state;
      CinterForgeState.refreshCodeMenu('Story');
      CinterForgeState.publishStoryBuildCapability(Boolean(state.can_build));
    } catch (error) {
      if (CinterForgeState.codeEntitlementAllowed()) console.warn('Story menu:',error.message);
    }
  };
window.addEventListener('cinterforge-entitlements-changed', () => {
    for (const name of CinterForgeState.codeMenuNames) CinterForgeState.refreshCodeMenu(name);
    void CinterForgeState.refreshStoryMenu();
  });
CinterForgeState.chooseStoryFolder = async group => {
    const current=await CinterForgeState.api('/code/command',{operation:'story-state'});
    const result=await CinterForgeState.api('/code/command',{operation:'choose-story-folder',group});
    const path=result.manual_folder ? window.prompt('Choose existing '+group+' folder (absolute path)',current[group==='projects'?'project_folder':'assets_folder']||'') : result.path;
    if (!path) return false;
    await CinterForgeState.saveCodeBeforeSwitch();
    const state=await CinterForgeState.api('/code/command',{operation:'application-command',args:['story','folders',group,path]});
    CinterForgeState.storyState=state;
    await CinterForgeState.refreshStoryMenu();
    return true;
  };
CinterForgeState.ensureStoryFolders = async (interactive = true) => {
    if (CinterForgeState.browserOnly) return true;
    if (!interactive) {
      try {
        const state=await CinterForgeState.api('/code/command',{operation:'story-state'});
        if (!state.folders_ready || !state.project_folder || !state.assets_folder) return false;
        // Only restore configured Code workspaces, never open a chooser or dialog.
        const prepared=CinterForgeState.codeFrame.dataset.loaded !== 'true'
          ? await CinterForgeState.api('/code/command',{operation:'prepare-code'}) : state;
        CinterForgeState.storyState=prepared;
        await CinterForgeState.refreshStoryMenu();
        return Boolean(prepared.folders_ready);
      } catch(error) { console.warn('Code restore:',error.message); return false; }
    }
    if (CinterForgeState.storyFolderGate) return CinterForgeState.storyFolderGate;
    CinterForgeState.storyFolderGate=(async()=>{
      try {
        let state=await CinterForgeState.api('/code/command',{operation:'story-state'});
        for(const [group,key] of [['projects','project_folder'],['assets','assets_folder']]) {
          if (!state[key]) {
            if (!await CinterForgeState.chooseStoryFolder(group)) return false;
            state=await CinterForgeState.api('/code/command',{operation:'story-state'});
          }
        }
        if (CinterForgeState.codeFrame.dataset.loaded !== 'true')
          state=await CinterForgeState.api('/code/command',{operation:'prepare-code'});
        CinterForgeState.storyState=state;
        await CinterForgeState.refreshStoryMenu();
        return Boolean(state.folders_ready);
      } catch(error) {
        CinterForgeState.applicationDialog('Story Folders',error.message);
        return false;
      }
    })();
    try {return await CinterForgeState.storyFolderGate;} finally {CinterForgeState.storyFolderGate=null;}
  };
CinterForgeState.dispatchApplicationCommand = async command => {
    const args=command.split(' ');
    if (args[0]==='story' && !CinterForgeState.codeEntitlementAllowed()) return;
    if (args[0]==='story' && ['publish','unpublish'].includes(args[1]) && !CinterForgeState.storyEntitlementAllowed('publisher')) return;
    try {
      if (args[0]==='story' && args[1]==='folders') {
        await CinterForgeState.chooseStoryFolder(args[2]);
        return;
      }
      if (command==='story new') {
        const value=window.prompt('New Project — name','');
        if (!value || !value.trim()) return;
        args.push(value.trim());
      }
      if (command==='story open') {
        const info=await CinterForgeState.api('/code/command',{operation:'story-state'});
        const choices=(info.projects||[]).map(p=>p.name).join('\n');
        const value=window.prompt('Open Story — name or absolute project folder'+(choices?'\n\n'+choices:''),'');
        if (!value) return;
        args.push(value);
      }
      if (args[0]==='story' && ['new','open','recent','close','build','publish'].includes(args[1]))
        await CinterForgeState.saveCodeBeforeSwitch();
      let result=await CinterForgeState.api('/code/command',{operation:'application-command',args});
      if (result.admin) {
        await CinterForgeState.openAssetTab(result.admin);
        CinterForgeState.notice('Select a Java world in CraftMaster → Worlds, then Bind Story.');
        return;
      }
      if (result.choose_source) {
        const value=window.prompt('Choose Inform source — enter the relative file path:\n\n'+result.sources.join('\n'),'');
        if (!value || !value.trim()) return;
        result=await CinterForgeState.api('/code/command',{operation:'application-command',args:['story','build',value.trim()]});
      }
      if (result.world_bound) CinterForgeState.applicationDialog('Bind World','Attached Java world: '+result.bound_world.name+'\n'+result.bound_world.path);
      else if (result.message) CinterForgeState.notice(result.message);
      else if (result.map) CinterForgeState.notice('CraftMaster conversion requested; see Map progress.');
      if (result.not_implemented) return CinterForgeState.applicationDialog(command,result.reason ? 'Not implemented: '+result.reason : 'Not implemented');
      if (result.build) {
        const kind=result.build.kind || 'build';
        const title=kind==='publish'?'Story Publish':kind==='unpublish'?'Story Unpublish':'Story Build';
        CinterForgeState.notice(title+' — '+result.build.story+'…');
        let cursor=0, publishedUrl='';
        for (;;) {
          const job=await CinterForgeState.api('/code/command',{operation:'build-story-output',id:result.build.id,cursor});
          cursor=job.cursor;
          if (job.output) {
            console.log(job.output);
            const url=job.output.match(/\[story-publish\] URL (https:\/\/[^\s]+)/);
            if (url) publishedUrl=url[1];
          }
          if (job.state!=='running') {
            CinterForgeState.applicationDialog(title,job.state==='passed'?(publishedUrl || title+' complete'):(job.error||title+' failed'));
            break;
          }
          await new Promise(resolve=>setTimeout(resolve,500));
        }
      }
      await CinterForgeState.refreshStoryMenu();
    } catch (error) { CinterForgeState.applicationDialog(command,error.message); }
  };
CinterForgeState.initializeApplicationMenus = async () => {
    const response=await fetch(CinterForgeState.ownerURL('data/application_menus.json'),{cache:'no-store'});
    if (!response.ok) throw new Error('Application menu catalog unavailable');
    const groups=await response.json();
    if (!CinterForgeState.codeMenuZone) throw new Error('Application menu mount missing');
    CinterForgeState.codeMenuNames=groups.map(group=>group.name);
    for (const {name,items:catalog} of groups) {
      CinterForgeState.applicationMenus.set(name,catalog);
      const menu=document.createElement('details'); menu.className='terminal-menu terminal-application-menu';
      const summary=document.createElement('summary'); summary.textContent=name;
      const items=document.createElement('div'); items.className='terminal-menu-list';
      menu.append(summary,items); menu.cinterList=items;
      CinterForgeState.codeMenuZone.append(menu); CinterForgeState.codeMenuRoots.set(name,menu);
      // Include every root in the shared close/Escape behavior.
      CinterForgeState.titleMenus.push(menu);
      CinterForgeState.wireMenu(menu,summary,items);
      menu.addEventListener('toggle',()=>{
        if (menu.open && name==='Story') void CinterForgeState.refreshStoryMenu();
      });
      CinterForgeState.refreshCodeMenu(name);
    }
    document.addEventListener('pointerdown', event => {
      if (!CinterForgeState.codeMenuZone.contains(event.target)) CinterForgeState.closeApplicationMenus();
    });
    window.addEventListener('resize', () => CinterForgeState.closeApplicationMenus());
    await CinterForgeState.refreshStoryMenu();
    // Detect source files added or removed in Code or by an external editor.
    setInterval(() => {
      if (CinterForgeState.codeEntitlementAllowed() && CinterForgeState.storyState.current && document.visibilityState !== 'hidden')
        void CinterForgeState.refreshStoryMenu();
    }, 5000);
  };
})();
