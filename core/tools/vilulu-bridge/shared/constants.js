

export const MAX_ACTIVE_SERVERS = 5;

export const RECOMMENDED_ACTIVE_SERVERS = 1;

export const STORAGE_KEYS = {
  servers: 'wmb_servers',
  settings: 'wmb_settings',
  history: 'wmb_history',
  dismissed: 'wmb_dismissed',
  bridge: 'wmb_bridge',
};

export const LEGACY_STORAGE_KEYS = ['wmb_update'];

export const PERMISSIONS = ['allow', 'ask', 'deny'];
export const PERMISSION_LABELS = { allow: 'Permitir siempre', ask: 'Preguntar siempre', deny: 'No permitir' };

export const DEFAULT_SETTINGS = {

  language: 'id',

  theme: 'light',

  bridgeEnabled: true,

  autoInject: true,


  autoSend: true,

  maxResultChars: 12000,

  reminder: true,

  reinjectEvery: 12,

  focusFallback: true,

  autoDiscover: true,

  autoEnableDiscovered: false,

  controlPort: 8199,

  responseDelayMs: 1500,

  descriptionMode: 'compact',
  toolDescriptionLimit: 400,
  parameterDescriptionLimit: 200,

  catalogThreshold: 40,

  catalogPageSize: 50,
};

export const RESPONSE_DELAY_MAX_MS = 60_000;

export const DEMO_SERVER = { name: 'demo', url: 'ws://localhost:8090' };

export const PROTOCOL_VERSION = '2025-03-26';
export const CALL_TIMEOUT_MS = 120_000;
export const HISTORY_LIMIT = 50;

export const SUPPORTED_URL_PATTERNS = [
  'https://chatgpt.com/*',
  'https://gemini.google.com/*',
  'https://claude.ai/*',
  'https://chat.deepseek.com/*',
  'https://grok.com/*',
  'https://*.grok.com/*',
  'https://grok.x.ai/*',
  'https://chat.z.ai/*',
  'https://z.ai/*',
  'https://chat.qwen.ai/*',
  'https://www.kimi.ai/*',
  'https://kimi.ai/*',
  'https://www.kimi.com/*',
  'https://kimi.com/*',
];