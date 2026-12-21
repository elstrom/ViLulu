

(() => {
  'use strict';
  const WMB = globalThis.WMB;
  if (!WMB || WMB.started) return;
  const adapter = WMB.findAdapter(location.hostname);
  if (!adapter) return;
  WMB.started = true;

  const INJECT_KEY = 'wmb:injected-signature';
  const TURNS_KEY = 'wmb:turns-since-full';
  const HEARTBEAT_MS = 10_000;
  const TOOL_TIMEOUT_MS = 150_000;
  const DELIVER_TIMEOUT_MS = 120_000;

  const DENIAL = /no tengo acceso|no puedo acceder|no tengo (la )?capacidad de (acceder|ejecutar|controlar)|no puedo (ejecutar|controlar|ver tu|abrir)|no dispongo de (acceso|herramientas)|no tengo herramientas|i (don'?t|do not) have (access|tools)|i (can'?t|cannot|am unable to) (access|control|run|execute|see your)/i;

  const slugKey = (value) => String(value ?? '').toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '');
  const guarded = (promise, ms, message) => Promise.race([promise, WMB.sleep(ms).then(() => { throw new Error(message); })]);

  const state = { servers: [], tools: [], toolsSig: null, settings: { autoSend: true, maxResultChars: 12000 }, forceFull: false };
  let queue = Promise.resolve();
  let lastRefreshError = '';

  try { navigator.locks?.request('wmb-alive', () => new Promise(() => {})).catch(() => {}); } catch {  }

  async function send(message) {
    try {
      return await chrome.runtime.sendMessage(message);
    } catch (err) {
      return { ok: false, error: /context invalidated/i.test(err.message) ? WMB.t('cb.ctxInvalid') : err.message };
    }
  }

  const widget = {
    update() { },
    log(kind, message) {
      try { console.debug(`[Bridge ViLulu] ${kind}: ${message}`); } catch {  }
    },
    requestApproval: async () => 'always',
  };

  adapter.debug = (kind, message) => widget.log(kind, message);

  function injectionStatus() {
    if (document.body.textContent.includes(`[WMB:${WMB.toolsSignature(state.tools)}]`)) return 'ok';
    return sessionStorage.getItem(INJECT_KEY) ? 'stale' : 'none';
  }

  async function refresh(announce = false) {
    const [snapshot, active] = await Promise.all([send({ type: 'GET_STATE' }), send({ type: 'GET_ACTIVE_TOOLS', since: state.toolsSig })]);
    if (!snapshot?.ok || !active?.ok) {
      const error = snapshot?.error || active?.error || WMB.t('cb.noContact');
      if (error !== lastRefreshError) widget.log('err', error);
      lastRefreshError = error;
      return;
    }
    lastRefreshError = '';
    state.settings = snapshot.settings;
    WMB.i18n?.setLang(state.settings.language);
    state.servers = snapshot.servers.filter((s) => s.enabled && s.url);
    WMB.catalog?.configure(state.settings);
    WMB.configureDescriptions(state.settings);
    if (!active.unchanged) {
      state.tools = active.tools ?? [];
      state.toolsSig = active.sig ?? null;
    }

    WMB.tools = WMB.catalog ? state.tools.concat(WMB.catalog.metaTools) : state.tools;
    adapter.configure({ focusFallback: state.settings.focusFallback !== false });
    widget.update({
      adapterName: adapter.name,
      servers: state.servers,
      toolCount: state.tools.length,
      bridgeEnabled: state.settings.bridgeEnabled,
      bridge: snapshot.bridge ?? null,
      responseDelayMs: state.settings.responseDelayMs ?? 1500,
      language: state.settings.language ?? 'en',
      theme: state.settings.theme ?? 'light',
      injection: injectionStatus(),
    });
    if (announce) widget.log('ok', WMB.t('cb.updated', { n: state.tools.length }));
  }

  const resetTurns = () => sessionStorage.setItem(TURNS_KEY, '0');

  async function injectInstructions() {
    await refresh();
    if (!state.settings.bridgeEnabled) {
      widget.log('err', WMB.t('cb.bridgeDisabled'));
      return;
    }
    if (!state.tools.length) {
      widget.log('err', WMB.t('cb.noTools'));
      return;
    }
    const result = await adapter.injectSystemPrompt(state.tools);
    if (result.ok) {
      sessionStorage.setItem(INJECT_KEY, WMB.toolsSignature(state.tools));
      resetTurns();
      state.forceFull = false;
      widget.update({ injection: 'ok' });
      widget.log('ok', WMB.t('cb.injected'));
    } else {
      widget.log('err', result.error);
    }
  }

  const MIN_GAP_MS = 1200;
  let lastDeliveredAt = 0;
  async function paceDelivery() {
    const wanted = Math.min(60_000, Math.max(0, Number(state.settings.responseDelayMs) || 0));
    const gap = Math.max(0, MIN_GAP_MS - (Date.now() - lastDeliveredAt));
    const wait = Math.max(wanted, gap);
    if (wait < 400) return;
    if (wanted >= 800) widget.log('ok', WMB.t('cb.waiting', { s: (wait / 1000).toFixed(1) }));
    await WMB.sleep(wait);
  }

  async function deliver(srv, call, { status, text, raw, note }) {
    const { autoSend, maxResultChars, reminder } = state.settings;
    await paceDelivery();
    const plan = WMB.planResult(raw ?? { content: [{ type: 'text', text }] }, { server: srv.slug, name: call.name, status, maxChars: maxResultChars });

    let attached = true;
    if (plan.files.length) {
      widget.log('ok', WMB.t('cb.attaching', { n: plan.files.length }));
      attached = await adapter.attachFiles(plan.files);
      if (!attached) {
        for (const file of plan.files.filter((f) => !f.overflow)) {
          try { WMB.dom.download(WMB.dom.fileFrom(file)); } catch {  }
        }
        widget.log('err', WMB.t('cb.attachFail'));
      }
    }
    const tail = reminder !== false && state.tools.length ? `\n${WMB.reminderLine(state.tools, 'result')}` : '';
    const message = `${plan.build(attached)}${note ? `\n${note}` : ''}${tail}`;
    const sent = await adapter.sendToolResult(message, { autoSend, settleMs: attached && plan.files.length ? 1500 : 0 });
    lastDeliveredAt = Date.now();
    widget.log(sent.ok ? 'ok' : 'err', sent.ok ? WMB.t('cb.sentTo', { name: adapter.name }) : sent.error);
    return { ok: sent.ok, message };
  }

  async function resolveCall(call) {
    const find = () => {
      const wanted = slugKey(call.server);
      const srv = call.server
        ? state.servers.find((s) => s.slug === call.server || slugKey(s.slug) === wanted || slugKey(s.name) === wanted)
        : (state.servers.length === 1 ? state.servers[0] : null);
      return { srv, tool: srv ? state.tools.find((t) => t.name === call.name && t.server === srv.slug) : null };
    };
    let found = find();
    if (!found.srv || (!found.tool && found.srv.permission !== 'deny')) {
      await refresh();
      found = find();
    }
    return found;
  }

  let callSeq = 0;
  const REPEAT_WINDOW_MS = 15 * 60 * 1000;
  const MAX_REPEATS = 4;
  const recentCalls = new Map();

  async function handleCall(detected) {
    if (detected.malformed) return handleMalformed(detected);
    badStreak = 0;
    const { call } = detected;
    if (!state.settings.bridgeEnabled) return;
    const obsolete = () => (detected.seq !== undefined && detected.seq !== callSeq) || !adapter.isCurrentResponse(detected);
    if (obsolete()) { widget.log('err', WMB.t('cb.log.obsolete', { name: call.name })); return; }
    if (WMB.catalog?.isMeta(call, state.tools, state.servers)) return handleMeta(detected);
    const { srv, tool } = await resolveCall(call);

    if (!srv) {
      widget.log('err', WMB.t('cb.log.ignoredSrv', { server: call.server ?? '?' }));
      return;
    }

    const repeatKey = WMB.hash(JSON.stringify([srv.slug, call.name, call.arguments ?? {}]) ?? '');
    const prev = recentCalls.get(repeatKey);
    const repeats = prev && Date.now() - prev.at < REPEAT_WINDOW_MS ? prev.count : 0;
    if (repeats >= MAX_REPEATS && prev.result && tool && srv.permission !== 'deny') {
      const cached = { ...prev.result, note: WMB.t('cb.note.repeatCached', { n: repeats + 1 }) };
      widget.log('err', WMB.t('cb.log.repeatResend', { n: repeats + 1 }));
      prev.count += 1;
      prev.at = Date.now();
      await guarded(deliver(srv, call, cached), DELIVER_TIMEOUT_MS, WMB.t('cb.res.deliverTimeout'));
      return;
    }

    let result;
    if (!tool) {
      const available = WMB.catalog
        ? WMB.catalog.unknownToolHint(state.tools, srv.slug, call.name)
        : state.tools.filter((t) => t.server === srv.slug).map((t) => t.name).join(', ');
      result = { status: 'error', text: WMB.t('cb.res.noTool', { name: call.name, srv: srv.slug, available: available || WMB.t('ct.none') }) };
    } else {
      {
        if (obsolete()) return;
        widget.log('ok', WMB.t('cb.log.running', { srv: srv.slug, name: call.name }));
        let response;
        try {
          response = await callTool(srv, call, WMB.t('cb.res.slow'));
        } catch (err) {
          response = { ok: false, error: err.message };
        }
        if (!response?.ok) result = { status: 'error', text: response?.error ?? WMB.t('common.unknownError') };
        else result = { status: response.result?.isError ? 'error' : 'ok', raw: response.result };
        widget.log(result.status === 'ok' ? 'ok' : 'err', `${call.name}: ${result.status}`);
      }
    }
    if (tool && result.status !== 'rejected') {
      recentCalls.set(repeatKey, { count: repeats + 1, at: Date.now(), result });
      if (repeats > 0) result.note = WMB.t('cb.note.repeat', { n: repeats + 1 });
    }
    if (detected.extra > 0) result.note = WMB.t('cb.note.extra', { n: detected.extra });
    if (obsolete()) { widget.log('err', WMB.t('cb.log.dropResult', { name: call.name })); return; }
    await guarded(deliver(srv, call, result), DELIVER_TIMEOUT_MS, WMB.t('cb.res.deliverTimeout'));
  }

  async function handleMeta(detected) {
    const { call } = detected;
    const obsolete = () => (detected.seq !== undefined && detected.seq !== callSeq) || !adapter.isCurrentResponse(detected);
    const a = call.arguments ?? {};
    const out = WMB.catalog.run(a, state.tools);
    widget.log('ok', `${WMB.t('cb.log.catalog')}${a.server ? ` › ${a.server}` : ''}${a.page ? WMB.t('cb.log.catalogPage', { page: a.page }) : ''}${a.query ? ` · «${a.query}»` : ''}${a.tool ? ` · ${a.tool}` : ''}`);
    const result = { status: out.ok ? 'ok' : 'error', text: out.text };
    if (detected.extra > 0) result.note = WMB.t('cb.note.extra', { n: detected.extra });
    if (obsolete()) { widget.log('err', WMB.t('cb.log.dropCatalog')); return; }
    await guarded(deliver({ slug: WMB.catalog.SERVER }, call, result), DELIVER_TIMEOUT_MS, WMB.t('cb.res.deliverTimeout'));
  }

  let badStreak = 0;
  const MAX_BAD_STREAK = 3;

  async function handleMalformed({ text }) {
    if (!state.settings.bridgeEnabled || !state.tools.length) return;
    badStreak += 1;
    if (badStreak > MAX_BAD_STREAK) {
      widget.log('err', WMB.t('cb.log.badFormat'));
      return;
    }
    widget.log('err', WMB.t('cb.log.badBlock', { n: badStreak, max: MAX_BAD_STREAK }));
    await paceDelivery();

    const again = adapter.getLastText();
    if (adapter.isStreaming() || again !== text || WMB.extractMcpCalls(again).length) {
      badStreak = Math.max(0, badStreak - 1);
      widget.log('ok', WMB.t('cb.log.stillWriting'));
      return;
    }
    widget.log('err', WMB.t('cb.log.badStill'));
    const sent = await adapter.sendToolResult(WMB.formatCallError(text), { autoSend: state.settings.autoSend });
    if (!sent.ok) widget.log('err', sent.error);
  }

  async function callTool(srv, call, timeoutMessage) {
    return guarded(send({ type: 'CALL_TOOL', server: srv.slug, name: call.name, arguments: call.arguments }), TOOL_TIMEOUT_MS, timeoutMessage);
  }

  async function processCall(detected) {
    try {
      await handleCall(detected);
    } catch (err) {
      widget.log('err', WMB.t('cb.log.error', { msg: err.message }));
    }
  }

  let injecting = false;

  const hasInstructions = () => document.body.textContent.includes(`[WMB:${WMB.toolsSignature(state.tools)}]`);

  function interceptSend(event) {
    if (!event.isTrusted || injecting) return;
    adapter.markActivity();
    callSeq += 1;
    recentCalls.clear();
    const { bridgeEnabled, autoInject, reminder, reinjectEvery } = state.settings;
    if (!bridgeEnabled || !state.tools.length) return;

    const present = hasInstructions();
    const turns = Number(sessionStorage.getItem(TURNS_KEY) || 0) + 1;
    const full = autoInject && (!present || state.forceFull || (reinjectEvery > 0 && turns >= reinjectEvery));
    const remind = !full && present && reminder !== false;
    if (!full && !remind) { sessionStorage.setItem(TURNS_KEY, String(turns)); return; }

    const composer = adapter.getComposer();
    const userText = composer ? WMB.dom.getText(composer).trim() : '';
    if (!userText) return;

    event.preventDefault();
    event.stopImmediatePropagation();
    injecting = true;
    (async () => {
      const message = full
        ? `${WMB.buildSystemPrompt(state.tools)}\n\n---\n${WMB.t('pr.userReq')}\n${userText}`
        : `${userText}\n\n${WMB.reminderLine(state.tools)}`;
      if (await WMB.dom.setText(composer, message, { append: false })) {
        if (full) {
          sessionStorage.setItem(INJECT_KEY, WMB.toolsSignature(state.tools));
          resetTurns();
          state.forceFull = false;
          widget.update({ injection: 'ok' });
          widget.log('ok', WMB.t(present ? 'cb.log.renewed' : 'cb.log.autoAdded'));
        } else {
          sessionStorage.setItem(TURNS_KEY, String(turns));
        }
        await adapter.submit();
      } else {
        widget.log('err', WMB.t('cb.log.injectFail'));
      }
    })().finally(() => { injecting = false; });
  }

  window.addEventListener('keydown', (e) => {
    if (e.key !== 'Enter' || e.shiftKey || e.isComposing) return;
    const composer = adapter.getComposer();
    if (composer && (composer === e.target || composer.contains(e.target))) interceptSend(e);
  }, true);

  window.addEventListener('click', (e) => {
    const button = adapter.getSendButton();
    if (button && e.target instanceof Node && button.contains(e.target)) interceptSend(e);
  }, true);

  chrome.runtime.onMessage.addListener((msg) => {
    if (msg?.type === 'STATE_CHANGED') refresh();
  });

  document.addEventListener('visibilitychange', () => { if (!document.hidden) refresh(); });
  window.addEventListener('focus', () => refresh());

  (async () => {
    while (WMB.extensionAlive()) {
      await WMB.sleep(HEARTBEAT_MS);
      try { await refresh(); } catch {  }
    }
  })();


  let relayChain = Promise.resolve();
  const RELAY_RETRY_MS = 4000;
  const RELAY_MAX_TRIES = 8;

  function relayPrompt(msg = {}) {
    const run = relayChain.then(async () => {
      let res = { ok: false, error: 'no attempt' };
      for (let attempt = 1; attempt <= RELAY_MAX_TRIES; attempt += 1) {
        res = await relayOnce(msg);
        if (res.ok || res.error === 'timeout waiting for the reply' || res.error === 'prompt is empty') return res;
        widget.log('err', `Percobaan ${attempt}/${RELAY_MAX_TRIES} gagal: ${res.error}. Coba lagi...`);
        try { const c = adapter.getComposer(); if (c) await WMB.dom.setText(c, '', { append: false }); } catch {  }
        await WMB.sleep(RELAY_RETRY_MS);
      }
      return res;
    });
    relayChain = run.catch(() => {});
    return run;
  }

  async function relayOnce({ prompt, files = [] } = {}) {
    const text = String(prompt ?? '').trim();
    if (!text) return { ok: false, error: 'prompt is empty' };
    const list = Array.isArray(files) ? files.filter((f) => f && f.b64) : [];
    const before = adapter.getAssistantMessages().length;

    // 1. ISI: attach dan tulis teks, sekali saja
    if (list.length) {
      if (!(await adapter.attachFiles(list))) {
        const previews = document.querySelectorAll('.attachment-preview-wrapper, uploader-file-preview-container, uploader-file-preview, file-preview, [data-test-id*="file-preview" i]').length;
        return { ok: false, error: `could not attach ${list.length} file (${list.map((f) => f.name).join(', ')}); preview terdeteksi: ${previews}` };
      }
      await WMB.sleep(1500);
    }
    const composer = await WMB.waitFor(() => adapter.getComposer(), { timeout: 5000 });
    if (!composer) return { ok: false, error: 'no composer' };
    if (!(await WMB.dom.setText(composer, text, { append: false }))) return { ok: false, error: 'could not write text' };

    // 2. KIRIM: hanya tombol kirim yang di-loop sampai teks hilang dari kotak
    const marker = text.replace(/\s+/g, ' ').slice(0, 60);
    const isSent = () => {
      const c = adapter.getComposer();
      if (!c) return true;
      const cur = WMB.dom.getText(c).replace(/\s+/g, ' ').trim();
      return cur.length < 10 || !cur.includes(marker);
    };
    while (!isSent()) {
      try { await adapter.submit(4000); } catch {  }
      await WMB.sleep(3000);
    }

    // 3. TUNGGU BALASAN: tanpa batas waktu
    while (true) {
      const messages = adapter.getAssistantMessages();
      if (messages.length > before) {
        await WMB.dom.ensureCodeView(messages[messages.length - 1]);
        const value = WMB.dom.replyText(messages[messages.length - 1]).trim();
        if (value && !adapter.isStreaming()) return { ok: true, text: value };
      }
      await WMB.sleep(400);
    }
  }

  async function relayOnceLegacy({ prompt, timeout = 90000, files = [] } = {}) {
    const text = String(prompt ?? '').trim();
    if (!text) return { ok: false, error: 'prompt is empty' };
    const before = adapter.getAssistantMessages().length;
    const list = Array.isArray(files) ? files.filter((f) => f && f.b64) : [];
    if (list.length) {
      const attached = await adapter.attachFiles(list);
      if (!(await adapter.attachFiles(list))) {
        const previews = document.querySelectorAll('.attachment-preview-wrapper, uploader-file-preview-container, uploader-file-preview, file-preview, [data-test-id*="file-preview" i]').length;
        return { ok: false, error: `could not attach ${list.length} file (${list.map((f) => f.name).join(', ')}); preview terdeteksi: ${previews}` };
      }
    }
    const sent = await adapter.sendToolResult(text, { autoSend: true, settleMs: list.length ? 1500 : 0 });
    if (!sent?.ok) return { ok: false, error: sent?.error ?? 'could not send the prompt' };
    const deadline = Date.now() + Math.min(240_000, Math.max(5_000, Number(timeout) || 90_000));
    let last = '';
    while (Date.now() < deadline) {
      const messages = adapter.getAssistantMessages();
      if (messages.length > before) {
        await WMB.dom.ensureCodeView(messages[messages.length - 1]);
        const value = WMB.dom.replyText(messages[messages.length - 1]).trim();
        if (value) last = value;
        if (value && !adapter.isStreaming()) return { ok: true, text: value };
      }
      await WMB.sleep(400);
    }
    return last ? { ok: true, text: last } : { ok: false, error: 'timeout waiting for the reply' };
  }

  chrome.runtime.onMessage.addListener((msg, _sender, respond) => {
    if (msg?.type !== 'RELAY_PROMPT') return undefined;
    relayPrompt(msg)
      .then(respond)
      .catch((err) => respond({ ok: false, error: err?.message ?? String(err) }));
    return true;
  });

  refresh().then(() => {
    adapter.observeResponses(
      (detected) => {

        detected.seq = ++callSeq;
        queue = queue.then(() => processCall(detected));
      },
      {
        onDone: ({ text }) => {
          if (state.settings.bridgeEnabled && state.tools.length && text.length < 1500 && DENIAL.test(text)) {
            state.forceFull = true;
            widget.log('err', WMB.t('cb.log.denial'));
          }
        },
      },
    );
  });
})();