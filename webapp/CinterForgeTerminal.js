/*
 * CinterForgeTerminal.js — CinterForge Terminal browser owner
 * PURPOSE: Thin last-loaded client entry point: performs initial status, restores sessions, and attaches lifecycle DOM listeners.
 * METHODS: Event handlers and per-tab state.
 * STARTUP: Loaded in original dependency order from index.html and Discord view.
 * SHUTDOWN: Only releases browser-owned sessions; host controls VM lifetime.
 * CONTRACT: Browser modules share one explicit CinterForgeState; no implicit
 *   top-level globals, eval, dynamic compilation, or lifecycle imports.
 */
(() => {
  'use strict';
  const CinterForgeState = window.CinterForgeClientState || (window.CinterForgeClientState = Object.create(null));

  // Terminal uses the same narration and speech settings as the bundled JOSHUA
  // game; the real shell prints the greeting, so its typewriter targets are
  // deliberately off-screen. This is browser audio, never PTY output.
  function playJoshuaWelcome() {
    if (!window.JoshuaBootSequence || !window.JoshuaSpeech || !window.JoshuaPresentation) return;
    // The macOS WebKit speech voice list can omit Zarvox even when it is
    // installed. Use the authenticated native Mac voice for this greeting,
    // while retaining JOSHUA's timing and all other platforms' speech paths.
    const welcomeSpeech = CinterForgeState.platform === 'mac' ? {
      async typeSpeak(text, target, delay, options) {
        // Type independently without playing a second, incorrect Web Speech voice.
        const typing = window.JoshuaSpeech.typeSpeak(text, target, delay,
          { ...options, muted: true });
        const narration = (async () => {
          await new Promise(resolve => setTimeout(resolve,
            Math.max(0, options.speechStartDelayMs || 0)));
          const part = text === 'Welcome to CinterForge.' ? 'welcome' : 'question';
          try {
            const result = await CinterForgeState.api('/api/startup/speech', { part });
            if (!result.spoken) console.warn('Zarvox startup speech unavailable:', result.error);
          } catch (error) {
            console.warn('Zarvox startup speech failed:', error);
          }
        })();
        await Promise.all([typing, narration]);
      }
    } : window.JoshuaSpeech;
    void window.JoshuaBootSequence.runBootMessages({
      typePrelude: () => { },
      playBootNoise: () => { },
      createGreetingTarget: () => ({ textContent: '' }),
      createPlayPromptTarget: () => ({ textContent: '' }),
      greetingText: 'Welcome to CinterForge.',
      playPromptText: 'SHALL WE PLAY A GAME?',
      playPromptSpokenText: 'Shall... we... play... eh... game?',
      lang: 'en',
      speed: window.JoshuaPresentation.DEFAULT_SPEED,
      speech: welcomeSpeech,
      sleep: ms => new Promise(resolve => setTimeout(resolve, ms))
    }).catch(() => { /* A missing native speech voice must not prevent Terminal startup. */ });
  }

  // Original source lines 3141–3275
  (async () => {
    try {
      const browser = CinterForgeState.browserOnly;
      let playOnly = false;
      if (browser) {
        CinterForgeState.platform = 'web';
      } else {
        const status = await CinterForgeState.api('/api/status');
        CinterForgeState.platform = status.platform;
        playOnly = status.terminal_play_only === true;
        CinterForgeState.updateGuestCapabilities(status);
      }
      document.documentElement?.setAttribute?.('data-cinter-platform', CinterForgeState.platform);
      CinterForgeState.setWindowsApplicationMenus();
      await CinterForgeState.initializeApplicationMenus();

      const data = await (await fetch(CinterForgeState.ownerURL('data/terminal_styles.json'), { cache: 'no-store' })).json();
      CinterForgeState.profiles = [
        ...(data.profiles || []),
        ...(data.emulators || []),
        data.codeoss,
        { id: 'joshua', name: 'JOSHUA', year: 2026, kind: 'joshua' }
      ].filter(Boolean);
      if (browser) {
        try {
          const response = await fetch(CinterForgeState.ownerURL('games.json'), {cache:'no-store'});
          if (!response.ok) throw new Error('HTTP ' + response.status);
          const catalog = await response.json();
          if (catalog.schema !== 'cinterforge.terminal.browser-games.v1' || !Array.isArray(catalog.games)) throw new Error('Invalid game catalog');
          for (const game of catalog.games) {
            if (!/^[A-Za-z0-9_-]+$/.test(game.id) || game.id === 'joshua') continue;
            const url = new URL(game.url, CinterForgeState.ownerURL(''));
            if (url.username || url.password || (url.origin !== location.origin && url.protocol !== 'https:')) continue;
            CinterForgeState.profiles.push({id:'published-'+game.id, name:game.title || game.id, command:game.id, kind:'published-game', url:url.href, year:2026});
          }
          CinterForgeState.browserMedia = catalog.media || {};
        } catch (error) { console.error('[Terminal] Published catalog:', error); }
      }
      const byId = new Map(CinterForgeState.profiles.map(profile => [profile.id, profile]));
      CinterForgeState.initializeMachineMenus(data, byId);
      const macData = await (await fetch(CinterForgeState.ownerURL('data/mac_games.json'), { cache: 'no-store' })).json();
      CinterForgeState.macCatalog = new Map((macData.games || []).map(game => [game.command, game]));
      const stored = localStorage.getItem('cinterterminal.profile.' + CinterForgeState.platform);
      const initial = stored === 'quadra-650' ? data.defaults[CinterForgeState.platform] : (stored || data.defaults[CinterForgeState.platform]);
      // Normal startup keeps the default Session non-blocking while the
      // Terminals list initializes.  Native acceptance must NOT start that
      // concurrent PTY: openSession has a single-open guard, and an in-flight
      // Apple II connection previously made its VT100 probe a false failure.
      const initialId = byId.has(initial) ? initial : data.defaults[CinterForgeState.platform];
      if (browser) {
        await CinterForgeState.openSession('modern');
      } else if (!CinterForgeState.acceptUI && !playOnly) {
        if (CinterForgeState.platform === 'mac') {
          // Mac Bash and classic Macintosh emulators do NOT depend on Colima.
          // Always open the native shell first; the VM and its log run behind it.
          try { CinterForgeState.startupGuestRestore = JSON.parse(localStorage.getItem(CinterForgeState.layoutKey) || 'null'); }
          catch (_) { CinterForgeState.startupGuestRestore = null; }
          const previous = Array.isArray(CinterForgeState.startupGuestRestore?.tabs)
            ? CinterForgeState.startupGuestRestore.tabs : [];
          // The Macintosh game catalog has dynamic emulator profiles. Recover
          // those already-open tabs from the same local catalog; do not fetch
          // or start any new game unless it was in the saved layout.
          for (const tab of previous) {
            const id = typeof tab?.profileId === 'string' ? tab.profileId : '';
            if (!id.startsWith('macgame-') || byId.has(id)) continue;
            const game = CinterForgeState.macCatalog.get(id.slice('macgame-'.length));
            if (!game) continue;
            const emulator = byId.get(game.emulator_profile);
            if (!emulator || !emulator.machine || !emulator.disk) continue;
            const profile = {
              id, name: game.title,
              machine: emulator.machine, disk: emulator.disk,
              kind: 'emulator', year: emulator.year, macGame: true
            };
            CinterForgeState.profiles.push(profile);
            byId.set(id, profile);
          }
          // Filtering obsolete tab records must also translate the saved
          // active index; otherwise a different emulator steals the foreground.
          const kept = previous.map((tab, index) => ({ tab, index })).filter(({ tab }) =>
            tab && tab.backend !== 'minecraft' && (tab.kind === 'server' || tab.kind === 'launcher' &&
              ['mac', 'win', 'linux'].includes(tab.backend) ||
              tab.profileId === 'codeoss' && !window.CinterForgeDesktop || byId.has(tab.profileId) &&
              ['terminal', 'emulator', 'joshua'].includes(tab.kind)));
          const active = kept.findIndex(item => item.index === CinterForgeState.startupGuestRestore?.active);
          CinterForgeState.startupGuestRestore = {
            ...CinterForgeState.startupGuestRestore, active,
            tabs: kept.map(item => item.tab)
          };
          CinterForgeState.retainingPriorLayout = CinterForgeState.startupGuestRestore.tabs.length > 0;
          void CinterForgeState.openSession('modern', 'native');
          void CinterForgeState.openServerTab(false); // Live background log, never startup foreground.
        } else if (window.CinterForgeDesktop) {
          void CinterForgeState.openSession('modern', 'native');
        } else {
          let saved;
          try { saved=JSON.parse(localStorage.getItem(CinterForgeState.layoutKey)||'null'); } catch (_) {}
          const selected=saved?.tabs?.[saved.active];
          if (selected?.profileId==='codeoss') {
            void (async()=>{
              if(await CinterForgeState.ensureStoryFolders()) await CinterForgeState.openSession('codeoss');
              if (!CinterForgeState.tabs.some(t=>!t.closed)) await CinterForgeState.openSession(initialId);
            })();
          } else void CinterForgeState.openSession(initialId);
        }
      }
      // The JOSHUA welcome is spoken once per Terminal WebView startup,
      // not once per Bash tab, and does not run during native UI acceptance.
      if (!CinterForgeState.acceptUI && !playOnly) playJoshuaWelcome();
      if (window.CINTERFORGE_DESKTOP_HOST === true) {
        const startup = window.CinterForgeDesktopStartup;
        if (!startup) throw new Error('Missing integrated Desktop startup contract');
        const result = await startup.ready;
        if (!result.ok) throw new Error(result.error);
      }
      await CinterForgeState.nativeEvent('ready', { menu: (data.museum || []).length, profile: initialId });
      // Restore saved local Macintosh machines immediately. Only verified
      // Linux/Windows guest Bash and VNC tabs wait for guest readiness.
      if (!CinterForgeState.acceptUI && CinterForgeState.platform === 'mac' && CinterForgeState.retainingPriorLayout)
        void CinterForgeState.restoreConnectedGuestTabs();
      if (!browser && !CinterForgeState.acceptUI) void CinterForgeState.refreshLAN().catch(() => { });
      if (CinterForgeState.acceptUI && playOnly) {
        // Installed Terminal exercises its actual game-only workspace. The
        // real game client is already staged and mounted by the shared shell.
        const until = async (predicate, label) => {
          const deadline = Date.now() + 15000;
          while (Date.now() < deadline) {
            const value = predicate();
            if (value) return value;
            await new Promise(resolve => setTimeout(resolve, 100));
          }
          throw new Error(label);
        };
        const frame = document.querySelector('#workspace iframe[data-play-only-terminal]');
        if (!frame) throw new Error('Play-only Terminal frame missing');
        const gameClient = await until(() => {
          const child = frame.contentWindow?.CinterForgeClientState;
          return child?.browserOnly && child.activeTab?.session?.id?.startsWith('browser-') && child;
        }, 'Play-only game prompt did not initialize');
        const prompt = gameClient.activeTab;
        gameClient.browserCommandInput(prompt, 'games\r');
        await prompt.browserCommands;
        if (!gameClient.$('terminal-output').textContent.includes('JOSHUA')) throw new Error('Game catalog not displayed');
        gameClient.browserCommandInput(prompt, 'system\r');
        await prompt.browserCommands;
        if (!gameClient.$('terminal-output').textContent.includes('unavailable browser command')) throw new Error('Non-game command was not rejected');
        gameClient.browserCommandInput(prompt, 'play joshua\r');
        await prompt.browserCommands;
        const game = gameClient.activeTab;
        if (game?.profileId !== 'joshua' || !gameClient.emulatorFrames.get(game.key)) throw new Error('JOSHUA game did not open');
        await gameClient.closeTab(game);
        if (gameClient.activeTab !== prompt) throw new Error('Game prompt did not resume');
        if (window.Cinter.gActiveWorkspaces.some(name => name !== 'Terminal') && window.Cinter.Accounts.state.status !== 'authenticated') throw new Error('Anonymous workspaces were exposed');
        await CinterForgeState.nativeEvent('play-only', { catalog: true, commandRejected: true, game: 'joshua', returned: true });
      } else if (CinterForgeState.acceptUI) {
        // Exercise two real Sessions sequentially, using a public museum Mac
        // rather than the private Lagomorph Quadra.  No background default
        // PTY competes with the native VT100 callback.
        for (const id of ['mac-plus', 'vt100-terminal']) {
          if (!byId.has(id)) throw new Error('Missing museum entry: ' + id);
          await CinterForgeState.openSession(id);
          if (CinterForgeState.activeTab?.profileId !== id)
            throw new Error('Museum Session did not open: ' + id);
          if (id === 'vt100-terminal' && (!CinterForgeState.session?.id || CinterForgeState.activeTab.session !== CinterForgeState.session))
            throw new Error('VT100 PTY did not open');
          if (id === 'mac-plus' && CinterForgeState.computerView.hidden)
            throw new Error('Mac Plus emulator Session did not open');
        }
      }
    } catch (e) {
      CinterForgeState.notice(e.message);
      await CinterForgeState.nativeEvent('error', { message: e.message });
    }
  })();

  // Original source lines 3276–3281
  setInterval(
    () => {
      if (!CinterForgeState.browserOnly && document.visibilityState === 'visible' && !CinterForgeState.acceptUI && !CinterForgeState.codeMenuRoots.get('Machines')?.open)
        void CinterForgeState.refreshLAN().catch(() => { });
    },
    12000);

  // Original source lines 3282–3289
  window.addEventListener(
    'resize',
    () => {
      if (!CinterForgeState.browserOnly && CinterForgeState.session) {
        const size = CinterForgeState.terminalSize();
        CinterForgeState.api('/api/terminal/resize', { id: CinterForgeState.session.id, ...size }).catch(e => CinterForgeState.notice(e.message));
      }
    });

  // Original source lines 3291–3293
  window.addEventListener('beforeunload', () => {
    if (!CinterForgeState.browserOnly && CinterForgeState.tabs.length) navigator.sendBeacon?.('/__noop');
  });

})();
