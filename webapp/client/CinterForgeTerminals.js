/**
 * CinterForgeTerminals.js — bounded, per-tab VT output renderer.
 * PURPOSE: Render actual PTY output, ANSI controls, cursor and copied transcript
 * without owning the PTY itself or becoming an alternate terminal protocol.
 * METHODS: createVTOutput injects the owning UI's element/tab/draft callbacks;
 * CinterForgeVTOutput.push interprets output, prepend inserts earlier history,
 * transcript exports unmodified text, render paints cursor/scroll position,
 * and reset clears only the selected tab's display state.
 * STARTUP: loaded before CinterForgeTerminal.js and instantiated separately per tab.
 * SHUTDOWN: controller releases its tab object; no process to terminate here.
 * KEEP CURRENT: ANSI, Discord draft and scroll semantics are unchanged.
 */
(() => {
  'use strict';
  window.CinterForgeTerminals = Object.freeze({
    createVTOutput({getElement, getActiveTab, paintDiscordDraft}) {
  class CinterForgeVTOutput {
    /**
     * Create a bounded VT text renderer with a target element and independent cursor/history
     * state.
     */
    constructor(target) {
      this.target = target;
      this.lines = [''];
      this.history = [];
      this.current = 0;
      this.row = 0;
      this.cols = Infinity;
      this.rows = 24;
      this.wrapPending = false;
      this.esc = '';
    }

    /**
     * Return the committed text transcript without the visual caret or unsubmitted input.
     */
    transcript() {
      return this.history.concat(this.lines).join('\n');
    }

    /**
     * Interpret incoming printable text and supported ANSI controls, updating the current lines
     * and cursor.
     */
    setSize({cols, rows}) {
      if (!Number.isFinite(cols) || cols < 1) return;
      const changed = this.cols !== cols;
      this.cols = cols; this.rows = rows || this.rows;
      if (changed) {
        this.current = Math.min(this.current, cols - 1);
        this.wrapPending = false;
      }
    }

    push(text) {
      const moveRow = row => {
        this.row = Math.max(0, row);
        while (this.lines.length <= this.row) this.lines.push('');
      };
      for (const c of text) {
        if (this.esc) {
          this.esc += c;
          if (this.esc.length > 4096) { this.esc = ''; continue; }
          if (this.esc === '\u001b[' || this.esc === '\u001b]') continue;
          if (this.esc.startsWith('\u001b[')) {
            if (!/[@-~]/.test(c)) continue;
            const match = this.esc.match(/^\u001b\[([0-9;]*)([@-~])$/);
            if (match) {
              const args = match[1].split(';').map(Number), n = args[0] || 1;
              if (c !== 'm') this.wrapPending = false;
              const screenTop = Math.max(0, this.lines.length - this.rows);
              if (c === 'A') moveRow(Math.max(screenTop, this.row - n));
              else if (c === 'B') moveRow(Math.min(screenTop + this.rows - 1, this.row + n));
              else if (c === 'C') this.current = Math.min(this.cols - 1, this.current + n);
              else if (c === 'D') this.current = Math.max(0, this.current - n);
              else if (c === 'G') this.current = Math.min(this.cols - 1, n - 1);
              else if (c === 'H' || c === 'f') {
                moveRow(screenTop + Math.min(this.rows, n) - 1);
                this.current = Math.min(this.cols - 1, (args[1] || 1) - 1);
              } else if (c === 'J') {
                if (args[0] === 2 || args[0] === 3) {
                  this.history.push(...this.lines); this.lines = ['']; this.row = 0; this.current = 0;
                } else if (args[0] === 1) {
                  for (let i = screenTop; i < this.row; i++) this.lines[i] = '';
                  this.lines[this.row] = ' '.repeat(this.current + 1) + this.lines[this.row].slice(this.current + 1);
                } else {
                  this.lines[this.row] = this.lines[this.row].slice(0, this.current);
                  this.lines.splice(this.row + 1);
                }
              } else if (c === 'K') {
                const line = this.lines[this.row];
                if (args[0] === 1) this.lines[this.row] = ' '.repeat(this.current + 1) + line.slice(this.current + 1);
                else if (args[0] === 2) this.lines[this.row] = '';
                else this.lines[this.row] = line.slice(0, this.current);
              }
            }
            this.esc = '';
          } else if (this.esc.startsWith('\u001b]')) {
            if (c === '\u0007' || this.esc.endsWith('\u001b\\')) this.esc = '';
          } else this.esc = '';
          continue;
        }
        if (c === '\u001b') { this.esc = c; continue; }
        if (c === '\r') { this.current = 0; this.wrapPending = false; continue; }
        if (c === '\n') { moveRow(this.row + 1); this.current = 0; this.wrapPending = false; continue; }
        if (c === '\b') { this.current = Math.max(0, this.current - 1); this.wrapPending = false; continue; }
        if (c === '\t') { this.push(' '.repeat(8 - this.current % 8)); continue; }
        if (c.charCodeAt(0) < 32 || c === '\u007f') continue;
        if (this.wrapPending) { moveRow(this.row + 1); this.current = 0; this.wrapPending = false; }
        const old = this.lines[this.row];
        this.lines[this.row] = old.padEnd(this.current, ' ').slice(0, this.current) + c + old.slice(this.current + 1);
        if (this.current + 1 >= this.cols) this.wrapPending = true;
        else this.current++;
      }
      if (this.lines.length > 2500) {
        const removed = this.lines.length - 2500;
        this.history.push(...this.lines.splice(0, removed)); this.row = Math.max(0, this.row - removed);
      }
      this.render();
    }

    /**
     * Insert older Discord messages above the current view without losing the reader’s scroll
     * position.
     */
    prepend(text) {
      // Older Discord messages belong above the visible history, not below
      // the live input. Preserve the exact line currently being read.
      const earlier = String(text).split('\n');
      if (earlier[earlier.length - 1] === '') earlier.pop();
      if (!earlier.length) return;
      this.lines.unshift(...earlier);
      this.row += earlier.length;
      this.render({ insertedAbove: true });
    }

    /**
     * Draw the output and caret for the active view, respecting Discord’s draft and scroll-follow
     * mode.
     */
    render({ insertedAbove = false } = {}) {
      const activeTab = getActiveTab();
      if (this.target.dataset) this.target.dataset.vtGrid = activeTab?.kind === 'terminal' ? 'true' : 'false';
      // Put the insertion marker at the real VT cursor, without adding any
      // character to the copied transcript or the live shell input.
      const parent = this.target.parentElement;
      const previousTop = parent?.scrollTop || 0, previousHeight = parent?.scrollHeight || 0;
      const visibleDiscord = this.target === getElement('terminal-output') && activeTab?.kind === 'discord';
      const visibleBedrock = this.target === getElement('terminal-output') && activeTab?.kind === 'bedrock';
      const followTail = !visibleDiscord || activeTab.followTail;
      const line = this.lines[this.row] || '';
      const before = this.lines.slice(0, this.row).join('\n');
      const after = this.lines.slice(this.row + 1);
      const prefix = (this.row > 0 ? before + '\n' : '') + line.padEnd(this.current, ' ').slice(0, this.current);
      const suffix = line.slice(this.current) + (after.length ? '\n' + after.join('\n') : '');
      const caret = document.createElement('span');
      caret.className = 'terminal-cursor';
      caret.setAttribute('aria-hidden', 'true');
      // Discord's editable draft is a real DOM node. Never let the VT cursor
      // compete with the draft caret, or leave a CSS-only echo behind on redraw.
      this.target.replaceChildren(...(visibleDiscord
        ? [document.createTextNode(prefix + suffix)]
        : visibleBedrock
          ? [document.createTextNode(prefix + suffix +
              (line ? '\n' : '') + 'minecraft> ' + (activeTab.bedrockDraft || '')), caret]
          : [document.createTextNode(prefix), caret, document.createTextNode(suffix)]));
      if (visibleDiscord) {
        activeTab.visibleDraft = null;
        paintDiscordDraft(activeTab);
      }
      if (parent) {
        if (insertedAbove && visibleDiscord)
          parent.scrollTop = previousTop + Math.max(0, parent.scrollHeight - previousHeight);
        else if (followTail) parent.scrollTop = parent.scrollHeight;
        else parent.scrollTop = previousTop;
      }
    }

    /**
     * Clear this renderer’s retained lines, history, and cursor, then repaint.
     */
    reset() {
      this.lines = [''];
      this.history = [];
      this.current = 0; this.row = 0; this.wrapPending = false; this.esc = '';
      this.render();
    }
  }

      return CinterForgeVTOutput;
    }
  });
})();
