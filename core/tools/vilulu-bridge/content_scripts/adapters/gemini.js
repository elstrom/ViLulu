

(() => {
  'use strict';
  const WMB = globalThis.WMB;
  const log = (...args) => console.debug('[WMB · Gemini]', ...args);

  const PREVIEW = [
    '.attachment-preview-wrapper',
    'uploader-file-preview-container',
    'uploader-file-preview',
    'file-preview',
    '[data-test-id*="file-preview" i]',
  ].join(',');
  const BUSY = [
    'mat-progress-spinner', 'mat-spinner', 'mat-progress-bar', '[role="progressbar"]',
    '[class*="uploading" i]', '[class*="spinner" i]', '[class*="progress" i]',
  ].join(',');
  const UPLOAD_MAX_MS = 15_000;
  const UPLOAD_STABLE_MS = 800;

  class GeminiAdapter extends WMB.BaseAdapter {
    constructor() {
      super({
        id: 'gemini',
        name: 'Gemini',
        selectors: {
          composer: [
            'rich-textarea .ql-editor[contenteditable="true"]',
            'div.ql-editor[contenteditable="true"]',
            'div[role="textbox"][contenteditable="true"]',
            'textarea',
          ],
          sendButton: [
            'gem-icon-button.send-button.submit',
            'button.send-button.submit',
            'gem-icon-button.send-button:not(.stop)',
            'button.send-button:not(.stop)',
            'button[aria-label*="Kirim" i]',
            'gem-icon-button[aria-label*="Kirim" i]',
            'button[aria-label*="Send message" i]',
            'button[aria-label*="Enviar mensaje" i]',
            'button[aria-label*="Send" i]',
            'button[aria-label*="Enviar" i]',
          ],
          assistantMessages: [
            'model-response message-content',
            'model-response',
            'message-content',
            '.model-response-text',
          ],
          stopButton: [
            'gem-icon-button.send-button.stop',
            'button.send-button.stop',
            'button[aria-label*="Berhenti" i]',
            'button[aria-label*="Stop" i]',
            'button[aria-label*="Detener" i]',
            'button[aria-label*="Parar" i]',
          ],
        },
      });
    }

    matches(hostname) {
      return hostname === 'gemini.google.com';
    }

    #visibleStop() {
      for (const selector of this.selectors.stopButton) {
        let list;
        try { list = document.querySelectorAll(selector); } catch { continue; }
        for (const el of list) {
          if (!WMB.isVisible(el) || el.closest('[hidden], [aria-hidden="true"]')) continue;
          const style = getComputedStyle(el);
          if (style.visibility === 'hidden' || style.display === 'none' || Number(style.opacity) === 0) continue;
          return el;
        }
      }
      return null;
    }

    isStreaming() {
      return Boolean(this.#visibleStop());
    }

    getSendButton() {
      const el = super.getSendButton();
      if (!el) return null;
      if (el.tagName === 'BUTTON') return el;
      return el.querySelector('button') ?? el;
    }

    #textGone() {
      const composer = this.getComposer();
      return !composer || WMB.dom.getText(composer).trim().length === 0;
    }

    async activateSend(button) {
      const press = (el) => {
        const r = el.getBoundingClientRect();
        const pos = { clientX: r.left + r.width / 2, clientY: r.top + r.height / 2 };
        const base = { bubbles: true, cancelable: true, composed: true, view: window, button: 0, ...pos };
        const pointer = { ...base, pointerId: 1, pointerType: 'mouse', isPrimary: true };
        el.dispatchEvent(new PointerEvent('pointerdown', pointer));
        el.dispatchEvent(new MouseEvent('mousedown', base));
        el.dispatchEvent(new PointerEvent('pointerup', pointer));
        el.dispatchEvent(new MouseEvent('mouseup', base));
        el.dispatchEvent(new MouseEvent('click', base));
      };
      const attempts = [
        ['clic', () => button.click()],
        ['eventos de puntero', () => press(button)],
        ['componente gem-icon-button', () => {
          const host = button.closest('gem-icon-button');
          press(host && host !== button ? host : (button.parentElement ?? button));
        }],
        ['Enter', () => {
          const composer = this.getComposer();
          composer?.focus();
          const init = { key: 'Enter', code: 'Enter', keyCode: 13, which: 13, bubbles: true, cancelable: true };
          for (const type of ['keydown', 'keypress', 'keyup']) composer?.dispatchEvent(new KeyboardEvent(type, init));
        }],
        ['Ctrl+Enter', () => {
          const composer = this.getComposer();
          composer?.focus();
          const init = { key: 'Enter', code: 'Enter', keyCode: 13, which: 13, ctrlKey: true, bubbles: true, cancelable: true };
          for (const type of ['keydown', 'keypress', 'keyup']) composer?.dispatchEvent(new KeyboardEvent(type, init));
        }],
        ['MouseEvent click', () => {
          button.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true, composed: true, view: window }));
        }],
      ];
      for (const [name, run] of attempts) {
        if (this.#textGone()) return;
        run();
        if (await WMB.waitFor(() => this.#textGone(), { timeout: 2000, interval: 150 })) {
          log('enviado con:', name);
          return;
        }
        log('no envió con:', name);
      }
    }

    #inputRoot() {
      const composer = this.getComposer();
      return composer?.closest('input-area-v2, .input-area-container, .text-input-field, form') ?? document;
    }

    async #waitUploadsDone(timeout = UPLOAD_MAX_MS) {
      let sig = '';
      let since = 0;
      const ready = await WMB.waitFor(() => {
        const previews = Array.from(this.#inputRoot().querySelectorAll(PREVIEW));
        if (!previews.length) { sig = ''; return false; }
        if (previews.some((p) => p.querySelector(BUSY))) { sig = ''; return false; }
        const now = Date.now();
        const current = previews.map((p) => `${p.getElementsByTagName('*').length}:${(p.textContent || '').length}`).join('|');
        if (current !== sig) { sig = current; since = now; return false; }
        return now - since >= UPLOAD_STABLE_MS;
      }, { timeout, interval: 200 });
      if (!ready) log('no se pudo confirmar que el adjunto terminó de subirse; se envía igualmente');
      return Boolean(ready);
    }

    async sendToolResult(text, options = {}) {
      if (options.settleMs && options.autoSend !== false) await this.#waitUploadsDone();
      const result = await super.sendToolResult(text, options);
      if (!result.ok) {
        const stop = this.#visibleStop();
        log('el envío falló.', stop ? `Gemini figuraba «generando»: <${stop.tagName.toLowerCase()} class="${String(stop.className).slice(0, 80)}">` : 'No había indicador de «generando».');
      }
      return result;
    }
  }

  WMB.registerAdapter(new GeminiAdapter());
})();
