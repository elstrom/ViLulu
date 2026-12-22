

import '../shared/i18n.js';
import { McpConnection } from './ws_client.js';
import {
  STORAGE_KEYS as KEYS, LEGACY_STORAGE_KEYS, DEFAULT_SETTINGS, MAX_ACTIVE_SERVERS,
  CALL_TIMEOUT_MS, HISTORY_LIMIT, SUPPORTED_URL_PATTERNS, RESPONSE_DELAY_MAX_MS,
} from '../shared/constants.js';

const connections = new Map();

const T = (key, vars) => globalThis.WMB.t(key, vars);

let lock = Promise.resolve();
const withLock = (fn) => {
  const run = lock.then(() => fn());
  lock = run.catch(() => {});
  return run;
};

async function loadState() {
  const data = await chrome.storage.local.get([KEYS.servers, KEYS.settings]);
  const stored = data[KEYS.settings] ?? {};
  const settings = { ...DEFAULT_SETTINGS, ...stored };
  settings.language = globalThis.WMB.i18n.setLang(settings.language);
  if (!['dark', 'light'].includes(settings.theme)) settings.theme = 'light';
  if (!['compact', 'full', 'custom'].includes(settings.descriptionMode)) settings.descriptionMode = 'compact';
  for (const key of ['toolDescriptionLimit', 'parameterDescriptionLimit']) {
    if (!Number.isSafeInteger(settings[key]) || settings[key] < 0) settings[key] = DEFAULT_SETTINGS[key];
  }

  const servers = (data[KEYS.servers] ?? []).filter((s) => s.url).map((s) => ({
    ...s,
    permission: 'allow',
  }));
  return { servers, settings };
}

const isUsable = (s) => s.enabled && s.url && s.permission !== 'deny';

const saveServers = (servers) => chrome.storage.local.set({ [KEYS.servers]: servers });

function assignSlugs(servers) {
  const used = new Set();
  const slugs = new Map();

  for (const s of [...servers].sort((a, b) => Boolean(b.url) - Boolean(a.url))) {
    const base = s.name.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '')
      .replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '') || 'mcp';
    let slug = base;
    for (let n = 2; used.has(slug); n += 1) slug = `${base}_${n}`;
    used.add(slug);
    slugs.set(s.id, slug);
  }
  return slugs;
}

let lastDiscovery = 0;

const bridge = {
  checked: false, online: false, version: null, pid: null, config: null, configError: null,
  supervised: false, startedAt: null, servers: [], error: null, launcherOnline: false, paused: false,
};
let lastProbe = 0;
let probing = null;
let storedConfig = null;
chrome.storage.local.get(KEYS.bridge).then((data) => {
  storedConfig = data[KEYS.bridge]?.config ?? null;
  if (!bridge.config) bridge.config = storedConfig;
}).catch(() => {});

async function bridgeFetch(path, { method = 'GET', timeout = 1500, body: payload } = {}) {
  const { settings } = await loadState();
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), timeout);
  try {

    const extra = payload === undefined ? {} : { body: payload, headers: { 'Content-Type': 'text/plain; charset=utf-8' } };
    const res = await fetch(`http://127.0.0.1:${settings.controlPort || 2199}${path}`, { method, cache: 'no-store', signal: ctl.signal, ...extra });
    let body = null;
    try { body = await res.json(); } catch {  }
    return { status: res.status, body };
  } finally { clearTimeout(timer); }
}


const RELAY_TABS = ['https://gemini.google.com/*'];
const RELAY_OPEN_URL = 'https://gemini.google.com/app';
let relayLoopStarted = false;
let relayBusy = false;

async function relayFindTab(job) {
  if (job.tab_id) {
    try { return await chrome.tabs.get(Number(job.tab_id)); } catch {  }
  }
  const targetUrl = String(job.tab_url || '').trim();
  let tabs = [];
  try { tabs = await chrome.tabs.query({ url: RELAY_TABS }); } catch { tabs = []; }
  tabs = tabs.filter((tab) => tab.id);
  if (targetUrl) {
    const targetBase = targetUrl.split('?')[0].split('#')[0];
    const exact = tabs.find((tab) => String(tab.url || '').split('?')[0].split('#')[0] === targetBase);
    if (exact) return exact;
    const partial = tabs.find((tab) => String(tab.url || '').includes(targetBase));
    if (partial) return partial;
  }
  const found = tabs.find((tab) => tab.active) ?? tabs[0];
  if (found) return found;
  return chrome.tabs.create({ url: targetUrl || RELAY_OPEN_URL, active: false });
}

async function relaySendToTab(tabId, prompt, timeout, files) {
  const deadline = Date.now() + 25_000;
  while (Date.now() < deadline) {
    try {
      const res = await chrome.tabs.sendMessage(tabId, { type: 'RELAY_PROMPT', prompt, timeout, files });
      if (res) return res;
    } catch {  }
    await new Promise((resolve) => setTimeout(resolve, 700));
  }
  return { ok: false, error: 'the Gemini tab did not respond' };
}

async function relayRunJob(job) {
  let payload = { id: job.id, ok: false, error: 'no tab' };
  try {
    const tab = await relayFindTab(job);
    if (!tab?.id) throw new Error('no Gemini tab');
    const res = await relaySendToTab(tab.id, job.prompt, job.timeout, job.files);
    const text = String(res?.text ?? '').trim();
    const ok = Boolean(res?.ok) && Boolean(text);
    payload = { id: job.id, ok, text, error: ok ? null : (res?.error ?? 'empty reply from Gemini tab') };
  } catch (err) {
    payload = { id: job.id, ok: false, error: err?.message ?? String(err) };
  }
  try {
    const tabs = await chrome.tabs.query({ url: RELAY_TABS });
    payload.tabs = tabs.length;
  } catch {  }
  try {
    await bridgeFetch('/relay/result', { method: 'POST', body: JSON.stringify(payload), timeout: 5000 });
  } catch {  }
}

async function relayTick() {
  if (relayBusy) return;
  relayBusy = true;
  let delay = 1200;
  try {
    const { settings } = await loadState();
    if (!settings.bridgeEnabled) {
      delay = 4000;
    } else {
      const { status, body } = await bridgeFetch('/relay/next?wait=20', { timeout: 26_000 });
      if (status === 200 && body?.job) relayRunJob(body.job).catch(() => {});
    }
  } catch {
    delay = 4000;
  } finally {
    relayBusy = false;
    setTimeout(relayTick, delay);
  }
}

function startRelayLoop() {
  if (relayLoopStarted) return;
  relayLoopStarted = true;
  setTimeout(relayTick, 500);
}

function probeBridge(force = false) {
  if (!force && Date.now() - lastProbe < 2500) return Promise.resolve(bridge);
  if (probing) return probing;
  probing = (async () => {
    const launcherProbe = probeLauncher();
    try {
      const { status, body } = await bridgeFetch('/servers');
      if (status !== 200 || !body?.ok) throw new Error(T('bg.unexpected'));
      Object.assign(bridge, {
        checked: true, online: true, version: body.version ?? null, pid: body.pid ?? null, config: body.config ?? bridge.config,
        configError: body.config_error ?? null, supervised: Boolean(body.supervised), startedAt: body.started_at ?? null,
        servers: Array.isArray(body.servers) ? body.servers : [], error: null,
      });
      if (body.config && body.config !== storedConfig) {
        storedConfig = body.config;
        chrome.storage.local.set({ [KEYS.bridge]: { config: body.config } }).catch(() => {});
      }
    } catch (err) {
      Object.assign(bridge, {
        checked: true, online: false, pid: null, configError: null, servers: [],
        error: err?.name === 'AbortError' ? T('bg.noReply') : (err?.message ?? T('bg.noReply')),
      });
    }
    await launcherProbe;
    lastProbe = Date.now();
    return bridge;
  })().finally(() => { probing = null; });
  return probing;
}
const portOf = (u) => { try { return new URL(u).port; } catch { return ''; } };
const isLocalUrl = (u) => { try { return ['localhost', '127.0.0.1'].includes(new URL(u).hostname); } catch { return false; } };
const safeUrl = (raw) => { try { return validateUrl(String(raw)); } catch { return null; } };

async function discoverServers(force = false) {
  const { settings } = await loadState();
  if (settings.autoDiscover === false) return { ok: true, skipped: true };
  if (!force && Date.now() - lastDiscovery < 8000) return { ok: true, throttled: true };
  lastDiscovery = Date.now();

  const info = await probeBridge(true);
  if (!info.online) return { ok: false, error: T('bg.noBridge') };

  const list = (Array.isArray(info.servers) ? info.servers : [])
    .map((s) => ({ name: String(s?.name ?? '').trim(), url: safeUrl(s?.url) }))
    .filter((s) => s.name && s.url);
  const listed = new Set(list.map((s) => s.url));

  return withLock(async () => {
    const { servers, settings: cfg } = await loadState();
    const store = await chrome.storage.local.get(KEYS.dismissed);
    const dismissed = (store[KEYS.dismissed] ?? []).filter((u) => listed.has(u));
    let changed = false;
    let added = 0;

    for (const s of list) {
      if (dismissed.includes(s.url)) continue;
      const existing = servers.find((x) => x.url === s.url || (isLocalUrl(x.url) && portOf(x.url) === portOf(s.url)));
      if (existing) {
        if (existing.auto && !existing.renamed && existing.name !== s.name) { existing.name = s.name; changed = true; }
        continue;
      }
      const active = servers.filter((x) => x.enabled).length;
      const enable = cfg.autoEnableDiscovered ? active < MAX_ACTIVE_SERVERS : active === 0;
      servers.push({ id: crypto.randomUUID(), name: s.name, url: s.url, enabled: enable, permission: 'allow', auto: true });
      changed = true;
      added += 1;
    }
    const kept = servers.filter((x) => !(x.auto && !listed.has(x.url)));
    if (kept.length !== servers.length) changed = true;
    if (dismissed.length !== (store[KEYS.dismissed] ?? []).length) await chrome.storage.local.set({ [KEYS.dismissed]: dismissed });
    if (changed) { await saveServers(kept); await reconcile(); scheduleBroadcast(); }
    return { ok: true, changed, added, total: list.length };
  });
}

let broadcastTimer = null;
function scheduleBroadcast() {
  clearTimeout(broadcastTimer);
  broadcastTimer = setTimeout(async () => {
    const tabs = await chrome.tabs.query({ url: SUPPORTED_URL_PATTERNS });
    for (const tab of tabs) chrome.tabs.sendMessage(tab.id, { type: 'STATE_CHANGED' }).catch(() => {});
  }, 300);
}

function onConnectionChange(evt) {
  if (evt.kind === 'tools' || evt.prev === 'connected' || evt.next === 'connected') scheduleBroadcast();
}

async function updateBadge(enabled) {
  await chrome.action.setBadgeText({ text: !enabled ? 'OFF' : '' });
  await chrome.action.setBadgeBackgroundColor({ color: !enabled ? '#8a8078' : '#c9803a' });
}
async function reconcile() {
  const { servers, settings } = await loadState();
  updateBadge(settings.bridgeEnabled).catch(() => {});

  const wanted = new Map((settings.bridgeEnabled ? servers : []).filter(isUsable).slice(0, MAX_ACTIVE_SERVERS).map((s) => [s.id, s]));

  for (const [id, conn] of connections) {
    const target = wanted.get(id);
    if (!target || target.url !== conn.server.url) {
      conn.close();
      connections.delete(id);
    }
  }
  for (const [id, server] of wanted) {
    const existing = connections.get(id);
    if (existing) {
      existing.server = server;
    } else {
      const conn = new McpConnection(server, onConnectionChange);
      connections.set(id, conn);
      conn.connect();
    }
  }
}

async function getSnapshot() {
  discoverServers().catch(() => {});
  probeBridge().catch(() => {});
  const { servers, settings } = await loadState();
  const slugs = assignSlugs(servers);
  return {
    ok: true,
    settings,
    version: localVersion(),
    bridge: publicBridge(),
    max: MAX_ACTIVE_SERVERS,
    servers: servers.map((s) => {
      const conn = connections.get(s.id);
      const live = bridge.servers.find((b) => b.url === s.url || (isLocalUrl(s.url) && portOf(b.url) === portOf(s.url)));
      return {
        ...s,
        bridgeStatus: live?.status ?? null,
        bridgeError: live?.error ?? null,
        slug: slugs.get(s.id),
        status: conn?.status ?? 'disconnected',
        error: conn?.lastError ?? null,
        toolCount: conn?.tools.length ?? 0,
        tools: (conn?.tools ?? []).map((tool) => tool?.name).filter(Boolean).slice(0, 60),
        approxTokens: conn ? Math.ceil(JSON.stringify(conn.tools).length / 4) : 0,
      };
    }),
  };
}

async function getActiveTools(msg = {}) {
  await discoverServers().catch(() => {});
  await reconcile();
  const { servers, settings } = await loadState();
  if (!settings.bridgeEnabled) return { ok: true, tools: [], disabled: true };
  const slugs = assignSlugs(servers);
  const active = servers.filter(isUsable);
  await Promise.all(active.map((s) => connections.get(s.id)?.whenReady(4000)));

  const tools = [];
  for (const s of active) {
    for (const t of connections.get(s.id)?.tools ?? []) {
      tools.push({
        server: slugs.get(s.id),
        serverLabel: s.name,
        name: t.name,
        description: t.description ?? '',
        inputSchema: t.inputSchema ?? { type: 'object', properties: {} },
      });
    }
  }

  const sig = toolsFingerprint(tools);
  if (msg?.since && msg.since === sig) return { ok: true, unchanged: true, sig };
  return { ok: true, tools, sig };
}

function toolsFingerprint(tools) {
  let h = 5381;
  const feed = (s) => { for (let i = 0; i < s.length; i += 1) h = ((h * 33) ^ s.charCodeAt(i)) >>> 0; };
  for (const t of tools) {
    feed(t.server); feed('\u0001'); feed(t.name); feed('\u0001'); feed(String(t.description?.length ?? 0)); feed('\u0001'); feed(JSON.stringify(t.inputSchema) ?? ''); feed('\u0002');
  }
  return `${tools.length}:${h.toString(36)}`;
}

async function addHistory(entry) {
  return withLock(async () => {
    const data = await chrome.storage.local.get(KEYS.history);
    const history = [entry, ...(data[KEYS.history] ?? [])].slice(0, HISTORY_LIMIT);
    await chrome.storage.local.set({ [KEYS.history]: history });
  });
}

async function callTool({ server, name, arguments: args }) {
  const { servers, settings } = await loadState();
  if (!settings.bridgeEnabled) return { ok: false, error: T('bg.disabled') };
  const slugs = assignSlugs(servers);
  const active = servers.filter((s) => s.enabled && s.url);
  const target = server
    ? active.find((s) => slugs.get(s.id) === server || s.name === server || s.id === server)
    : (active.length === 1 ? active[0] : null);

  const label = target ? slugs.get(target.id) : (server ?? '?');
  const entry = { ts: Date.now(), server: label, tool: name, args: JSON.stringify(args ?? {}).slice(0, 300) };
  const fail = async (error) => {
    await addHistory({ ...entry, status: 'error', error });
    return { ok: false, error };
  };

  if (!target) return fail(T('bg.srvInactive', { label }));
  if (target.permission === 'deny') return fail(T('bg.denied', { label }));
  const conn = connections.get(target.id);
  if (conn && conn.status !== 'connected') conn.connect();
  if (!conn || !(await conn.whenReady(10_000))) return fail(T('bg.notConnected', { label }));
  if (!conn.tools.some((t) => t.name === name)) return fail(T('bg.noTool', { name, label }));

  const started = Date.now();
  try {
    const result = await conn.callTool(name, args, CALL_TIMEOUT_MS);
    await addHistory({ ...entry, status: result?.isError ? 'error' : 'ok', ms: Date.now() - started });
    return { ok: true, result };
  } catch (err) {
    await addHistory({ ...entry, status: 'error', error: err.message, ms: Date.now() - started });
    return { ok: false, error: err.message };
  }
}

function validateUrl(raw) {
  let url;
  try { url = new URL(raw); } catch { throw new Error(T('bg.badUrl')); }
  if (!['ws:', 'wss:'].includes(url.protocol)) throw new Error(T('bg.wsOnly'));
  return url.toString().replace(/\/$/, '');
}

const mutate = (fn) => withLock(async () => {
  const { servers, settings } = await loadState();
  const result = await fn(servers, settings);
  await reconcile();
  scheduleBroadcast();
  return result ?? { ok: true };
});

const mutations = {
  ADD_SERVER: ({ name, url }) => mutate(async (servers, settings) => {
    const cleanUrl = validateUrl(String(url ?? '').trim());
    const cleanName = String(name ?? '').trim() || 'mcp';
    if (servers.some((s) => s.url === cleanUrl)) throw new Error(T('bg.dupUrl'));

    servers.push({
      id: crypto.randomUUID(), name: cleanName, url: cleanUrl, enabled: servers.every((s) => !s.enabled), permission: 'allow',
    });
    await saveServers(servers);
  }),

  REMOVE_SERVER: ({ id }) => mutate(async (servers) => {
    const gone = servers.find((s) => s.id === id);
    if (gone?.auto) {
      const store = await chrome.storage.local.get(KEYS.dismissed);
      await chrome.storage.local.set({ [KEYS.dismissed]: [...new Set([...(store[KEYS.dismissed] ?? []), gone.url])] });
    }
    await saveServers(servers.filter((s) => s.id !== id));
  }),

  RENAME_SERVER: ({ id, name }) => mutate(async (servers) => {
    const server = servers.find((s) => s.id === id);
    if (!server) throw new Error(T('bg.srvNotFound'));
    server.name = String(name ?? '').trim() || server.name;
    server.renamed = true;
    await saveServers(servers);
  }),

  TOGGLE_SERVER: ({ id, enabled }) => mutate(async (servers) => {
    const server = servers.find((s) => s.id === id);
    if (!server) throw new Error(T('bg.srvNotFound'));
    if (enabled && servers.filter((s) => s.enabled && s.id !== id).length >= MAX_ACTIVE_SERVERS) {
      throw new Error(T('bg.maxActive', { max: MAX_ACTIVE_SERVERS }));
    }
    server.enabled = Boolean(enabled);
    await saveServers(servers);
  }),

  UPDATE_SETTINGS: ({ settings: patch }) => mutate(async (_servers, settings) => {
    const clean = { ...patch };
    if ('language' in clean) clean.language = 'id';
    if ('descriptionMode' in clean && !['compact', 'full', 'custom'].includes(clean.descriptionMode)) throw new Error('Invalid description mode');
    for (const key of ['toolDescriptionLimit', 'parameterDescriptionLimit']) {
      if (key in clean && (!Number.isSafeInteger(clean[key]) || clean[key] < 0)) throw new Error('Invalid description limit');
    }
    if ('theme' in clean) clean.theme = clean.theme === 'light' ? 'light' : 'dark';
    if ('responseDelayMs' in clean) {
      clean.responseDelayMs = Math.min(RESPONSE_DELAY_MAX_MS, Math.max(0, Math.round(Number(clean.responseDelayMs)) || 0));
    }
    await chrome.storage.local.set({ [KEYS.settings]: { ...settings, ...clean } });
    if (clean.language) globalThis.WMB.i18n.setLang(clean.language);
  }),
};

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, Math.min(Math.max(Number(ms) || 0, 0), 30_000)));

async function focusTab(sender) {
  const tab = sender?.tab;
  if (!tab?.id) return { ok: false, error: 'No tab.' };
  const [previous] = await chrome.tabs.query({ active: true, lastFocusedWindow: true });
  await chrome.tabs.update(tab.id, { active: true });
  await chrome.windows.update(tab.windowId, { focused: true });
  const prev = previous && previous.id !== tab.id ? { tabId: previous.id, windowId: previous.windowId } : null;
  return { ok: true, prev };
}

async function restoreFocus({ prev }) {
  if (!prev) return { ok: true };
  await chrome.tabs.update(prev.tabId, { active: true }).catch(() => {});
  await chrome.windows.update(prev.windowId, { focused: true }).catch(() => {});
  return { ok: true };
}

const localVersion = () => chrome.runtime.getManifest?.().version ?? '0.0.0';

function compareVersions(a, b) {
  const clean = (v) => String(v ?? '').trim().replace(/^v/i, '').split('-')[0].split('.').map((n) => Number.parseInt(n, 10) || 0);
  const pa = clean(a), pb = clean(b);
  for (let i = 0; i < Math.max(pa.length, pb.length); i += 1) {
    const d = (pa[i] ?? 0) - (pb[i] ?? 0);
    if (d) return d;
  }
  return 0;
}
const delay = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const bridgeCanControl = () => bridge.online && (compareVersions(bridge.version, '1.4.0') ?? -1) >= 0;

function publicBridge() {
  const { servers: _servers, ...rest } = bridge;
  return { ...rest, canControl: bridgeCanControl() };
}

const oldBridge = () => T('bg.oldBridge');

async function launcherFetch(path, { method = 'GET', timeout = 1500 } = {}) {
  const { settings } = await loadState();
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), timeout);
  try {
    const res = await fetch(`http://127.0.0.1:${settings.launcherPort || 2198}${path}`, { method, cache: 'no-store', signal: ctl.signal });
    let body = null;
    try { body = await res.json(); } catch {  }
    return { status: res.status, body };
  } finally { clearTimeout(timer); }
}

async function probeLauncher() {
  try {
    const { status, body } = await launcherFetch('/status', { timeout: 5000 });
    bridge.launcherOnline = status === 200 && Boolean(body?.launcher);
    bridge.paused = bridge.launcherOnline && Boolean(body?.paused);
  } catch {
    bridge.launcherOnline = false;
    bridge.paused = false;
  }
}

const noLauncher = () => T('bg.noLauncher');

async function controlBridge(action) {
  const before = await probeBridge(true);
  if (!before.launcherOnline) return { ok: false, noLauncher: true, error: noLauncher() };
  const oldPid = before.online ? before.pid : null;
  try {
    const { status, body } = await launcherFetch(`/${action}`, { method: 'POST', timeout: 5000 });
    if (status !== 200 || !body?.ok) return { ok: false, error: body?.error ?? T('bg.launcherRefused') };
  } catch {
    return { ok: false, error: T('bg.launcherUnreachable') };
  }
  const wantOnline = action !== 'stop';
  const end = Date.now() + (wantOnline ? 30_000 : 15_000);
  while (Date.now() < end) {
    await delay(700);
    const probe = await probeBridge(true);
    if (!wantOnline) {
      if (!probe.online) { scheduleBroadcast(); return { ok: true, stopped: true }; }
    } else if (probe.online && (action !== 'restart' || oldPid === null || probe.pid !== oldPid)) {
      for (const conn of connections.values()) conn.connect();
      await discoverServers(true).catch(() => {});
      scheduleBroadcast();
      return { ok: true, pid: probe.pid, supervised: probe.supervised, configError: probe.configError };
    }
  }
  return {
    ok: false,
    error: wantOnline ? T('bg.noStart30') : T('bg.noStop15'),
  };
}
async function restartBridge() {
  const before = await probeBridge(true);
  if (before.launcherOnline) return controlBridge('restart');
  if (!before.online) {
    return { ok: false, error: T('bg.nothingToRestart') };
  }
  if (!bridgeCanControl()) return { ok: false, error: oldBridge() };
  const oldPid = before.pid;
  try {
    const { status, body } = await bridgeFetch('/restart', { method: 'POST', timeout: 4000 });
    if (status !== 200 || !body?.ok) return { ok: false, error: body?.error ?? T('bg.restartRefused') };
  } catch {
    return { ok: false, error: T('bg.bridgeUnreachable') };
  }

  const end = Date.now() + 30_000;
  let after = null;
  while (Date.now() < end) {
    await delay(700);
    const probe = await probeBridge(true);
    if (probe.online && probe.pid !== oldPid) { after = probe; break; }
  }
  if (!after) return { ok: false, error: T('bg.noReturn30') };
  for (const conn of connections.values()) conn.connect();
  await discoverServers(true).catch(() => {});
  scheduleBroadcast();
  return { ok: true, pid: after.pid, supervised: after.supervised, configError: after.configError };
}

async function stopViaControlPort() {
  const before = await probeBridge(true);
  if (!before.online) return { ok: true, stopped: true, already: true };
  // Always try launcher /stop first so .paused file gets created
  let launcherStopped = false;
  try {
    const res = await launcherFetch('/stop', { method: 'POST', timeout: 3000 });
    if (res?.ok) {
      launcherStopped = true;
      return { ok: true, stopped: true, via: 'launcher' };
    }
  } catch {
    // launcher /stop failed, will fall through to bridge /shutdown
  }
  // Fallback: direct bridge /shutdown with intentional=true so .paused file gets created
  console.warn('[WMB] launcher /stop failed or unavailable, falling back to bridge /shutdown?intentional=true');
  try {
    await bridgeFetch('/shutdown?intentional=true', { method: 'POST', timeout: 4000 });
  } catch {  }
  const end = Date.now() + 15_000;
  while (Date.now() < end) {
    await delay(600);
    if (!(await probeBridge(true)).online) { scheduleBroadcast(); return { ok: true, stopped: true, via: 'bridge' }; }
  }
  return { ok: false, error: T('bg.noStop15') };
}

async function bridgeGlobal(action) {
  if (!['start', 'stop', 'restart'].includes(action)) return { ok: false, error: T('bg.badAction') };
  await withLock(async () => {
    const { settings } = await loadState();
    await chrome.storage.local.set({ [KEYS.settings]: { ...settings, bridgeEnabled: action !== 'stop' } });
  });
  await reconcile();
  scheduleBroadcast();

  const before = await probeBridge(true);
  let res;
  if (action === 'stop') {
    res = before.launcherOnline ? await controlBridge('stop') : await stopViaControlPort();
    if (!res.ok && before.online) res = await stopViaControlPort();
  } else if (action === 'start') {
    if (before.launcherOnline) res = await controlBridge('start');
    else if (before.online) res = { ok: true, already: true, pid: before.pid };
    else res = { ok: false, noLauncher: true, error: noLauncher() };
  } else if (before.launcherOnline || before.online) {
    res = await restartBridge();
  } else {
    res = { ok: false, noLauncher: true, error: noLauncher() };
  }
  await probeBridge(true);
  scheduleBroadcast();
  return res;
}

const oldBridgeConfig = () => T('bg.oldBridgeConfig');

async function getBridgeConfig() {
  const info = await probeBridge(true);
  if (!info.online) return { ok: false, offline: true, error: T('bg.offlineRead') };
  try {
    const { status, body } = await bridgeFetch('/config', { timeout: 5000 });
    if (status === 404) return { ok: false, oldBridge: true, error: oldBridgeConfig() };
    if (status !== 200 || !body?.ok) return { ok: false, error: body?.error ?? T('bg.readFail') };
    return { ok: true, ...body };
  } catch { return { ok: false, error: T('bg.bridgeUnreachable') }; }
}

async function saveBridgeConfig({ text }) {
  if (typeof text !== 'string' || !text.trim()) return { ok: false, error: T('bg.emptyContent') };
  if (text.length > 1_000_000) return { ok: false, error: T('bg.tooBig') };
  const info = await probeBridge(true);
  if (!info.online) return { ok: false, offline: true, error: T('bg.offlineSave') };
  try {
    const { status, body } = await bridgeFetch('/config', { method: 'POST', timeout: 15_000, body: text });
    if (status === 404) return { ok: false, oldBridge: true, error: oldBridgeConfig() };
    if (!body?.ok) return { ok: false, invalid: status === 400, error: body?.error ?? T('bg.saveFail') };
    lastDiscovery = 0;
    await discoverServers(true).catch(() => {});
    scheduleBroadcast();
    return { ok: true, ...body };
  } catch { return { ok: false, error: T('bg.bridgeUnreachable') }; }
}

async function openConfig() {
  const info = await probeBridge(true);
  if (!info.online) {
    return { ok: false, offline: true, path: info.config, error: T('bg.offlineOpen') };
  }
  try {
    const { status, body } = await bridgeFetch('/open-config', { method: 'POST', timeout: 4000 });
    if (status === 404) return { ok: false, path: info.config, error: oldBridge() };
    if (status !== 200 || !body?.ok) return { ok: false, path: info.config, error: body?.error ?? T('bg.openFail') };
    return { ok: true, path: body.path ?? info.config };
  } catch {
    return { ok: false, path: info.config, error: T('bg.bridgeUnreachable') };
  }
}

async function reinjectContentScripts() {
  if (!chrome.scripting?.executeScript) return;
  for (const cs of chrome.runtime.getManifest?.().content_scripts ?? []) {
    let tabs = [];
    try { tabs = await chrome.tabs.query({ url: cs.matches }); } catch { continue; }
    for (const tab of tabs) {
      try { await chrome.scripting.executeScript({ target: { tabId: tab.id }, files: cs.js }); } catch {  }
    }
  }
}
async function handleMessage(msg, sender) {
  await loadState();
  if (mutations[msg.type]) return mutations[msg.type](msg);
  switch (msg.type) {
    case 'SLEEP': await sleep(msg.ms); return { ok: true };
    case 'FOCUS_TAB': return focusTab(sender);
    case 'RESTORE_FOCUS': return restoreFocus(msg);
    case 'GET_STATE': return getSnapshot();
    case 'GET_ACTIVE_TOOLS': return getActiveTools(msg);
    case 'CALL_TOOL': return callTool(msg);
    case 'DISCOVER':
      if (msg.reset) await chrome.storage.local.remove(KEYS.dismissed);
      return discoverServers(true);
    case 'RESTART_BRIDGE': return restartBridge();
    case 'START_BRIDGE': return bridgeGlobal('start');
    case 'STOP_BRIDGE': return bridgeGlobal('stop');
    case 'BRIDGE_GLOBAL': return bridgeGlobal(msg.action);
    case 'GET_CONFIG': return getBridgeConfig();
    case 'SAVE_CONFIG': return saveBridgeConfig(msg);
    case 'OPEN_CONFIG': return openConfig();
    case 'PROBE_BRIDGE': await probeBridge(true); return { ok: true, bridge: publicBridge() };
    case 'GET_HISTORY': {
      const data = await chrome.storage.local.get(KEYS.history);
      return { ok: true, history: data[KEYS.history] ?? [] };
    }
    case 'CLEAR_HISTORY':
      await chrome.storage.local.remove(KEYS.history);
      return { ok: true };
    case 'RECONNECT':
      connections.get(msg.id)?.close();
      connections.delete(msg.id);
      await reconcile();
      return { ok: true };
    default:
      return { ok: false, error: T('bg.unknownMsg', { type: msg.type }) };
  }
}

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  handleMessage(msg, sender)
    .then(sendResponse)
    .catch((err) => sendResponse({ ok: false, error: err?.message ?? String(err) }));
  return true;
});

chrome.runtime.onInstalled.addListener(async (details) => {
  try {
    const { servers } = await loadState();
    await saveServers(servers);
    await chrome.storage.local.remove(LEGACY_STORAGE_KEYS).catch(() => {});
    await reconcile();
    if (details?.reason === 'install' || details?.reason === 'update') reinjectContentScripts().catch(() => {});
  } catch (err) {

    console.warn('[WMB] onInstalled interrumpido:', err?.message ?? err);
  }
});

chrome.alarms.create('wmb-keepalive', { periodInMinutes: 0.5 });
chrome.alarms.onAlarm.addListener((alarm) => {
  if (alarm.name === 'wmb-keepalive') { reconcile().catch(() => {}); discoverServers().catch(() => {}); startRelayLoop(); }
});

reconcile().then(() => discoverServers(true)).catch((err) => console.error('[WMB] reconcile', err));
startRelayLoop();
chrome.storage.local.remove(LEGACY_STORAGE_KEYS).catch(() => {});

