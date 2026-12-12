

(() => {
  'use strict';
  const WMB = globalThis.WMB;

  WMB.clipDescription = (text, max = 0) => {
    const value = String(text ?? '').replace(/\s+/g, ' ').trim();
    return max > 0 && value.length > max ? `${value.slice(0, max)} [truncated]` : value;
  };
  const defaults = { descriptionMode: 'compact', toolDescriptionLimit: 400, parameterDescriptionLimit: 200 };
  let settings = { ...defaults };
  WMB.configureDescriptions = (value = {}) => {
    settings = { ...defaults };
    if (['compact', 'full', 'custom'].includes(value.descriptionMode)) settings.descriptionMode = value.descriptionMode;
    for (const key of ['toolDescriptionLimit', 'parameterDescriptionLimit']) {
      if (Number.isSafeInteger(value[key]) && value[key] >= 0) settings[key] = value[key];
    }
  };
  const limits = () => settings.descriptionMode === 'full' ? [0, 0]
    : settings.descriptionMode === 'custom' ? [settings.toolDescriptionLimit, settings.parameterDescriptionLimit] : [defaults.toolDescriptionLimit, defaults.parameterDescriptionLimit];

  function typeOf(schema) {
    if (!schema || typeof schema !== 'object') return 'any';
    if (Array.isArray(schema.enum)) return schema.enum.map((v) => JSON.stringify(v)).join('|');
    if (schema.const !== undefined) return JSON.stringify(schema.const);
    const union = schema.anyOf || schema.oneOf;
    if (Array.isArray(union)) return [...new Set(union.map(typeOf))].join('|');
    if (Array.isArray(schema.type)) return schema.type.join('|');
    if (schema.type === 'array') return `${typeOf(schema.items)}[]`;
    if (schema.type === 'object') return schema.properties ? `{${signature(schema)}}` : 'object';
    if (schema.type) return schema.type;
    const { title, description, ...rest } = schema;
    return Object.keys(rest).length ? JSON.stringify(rest) : 'any';
  }

  function signature(schema) {
    const required = new Set(schema.required ?? []);
    return Object.entries(schema.properties ?? {})
      .map(([key, prop]) => `${key}${required.has(key) ? '' : '?'}: ${typeOf(prop)}${prop?.default !== undefined ? ` = ${JSON.stringify(prop.default)}` : ''}`)
      .join(', ');
  }

  WMB.toolParams = (tool) => {
    const schema = tool?.inputSchema ?? {};
    return schema.type === 'object' || schema.properties ? signature(schema) : typeOf(schema);
  };

  WMB.toolsSignature = (tools) => WMB.hash(tools.map((t) => `${t.server}.${t.name}`).sort().join('|') + (WMB.catalog?.isActive(tools) ? '|catalogo' : '') + `|descripciones:${limits().join(',')}`);

  WMB.reminderLine = (tools, mode = 'user') => {
    if (WMB.catalog?.isActive(tools)) return WMB.catalog.reminder(tools, mode);
    const servers = [...new Set(tools.map((t) => t.server))].join(', ');
    return WMB.t(mode === 'result' ? 'pr.remind.result' : 'pr.remind.user', { servers, n: tools.length, use: WMB.t('pr.use') });
  };

  WMB.buildSystemPrompt = (tools) => {

    const [toolLimit, parameterLimit] = limits();
    const catalog = WMB.catalog?.isActive(tools) ? WMB.catalog.split(tools) : null;
    const byServer = new Map();
    for (const tool of tools) {
      if (!byServer.has(tool.server)) byServer.set(tool.server, { label: tool.serverLabel, tools: [] });
      byServer.get(tool.server).tools.push(tool);
    }

    const lines = [
      `[WMB:${WMB.toolsSignature(tools)}]`,
      WMB.t('pr.title'),
      WMB.t('pr.intro'),
      '',
      WMB.t('pr.fmtH'),
      WMB.t('pr.fmtP'),
      '```json',
      `{"mcp_call":{"server":"${WMB.t('pr.phServer')}","name":"${WMB.t('pr.phTool')}","arguments":{}}}`,
      '```',
      '',
      WMB.t('pr.rulesH'),
      WMB.t('pr.r1'),
      WMB.t('pr.r2'),
      WMB.t('pr.r3'),
      WMB.t('pr.r4'),
      WMB.t('pr.r5'),
      '',
      WMB.t('pr.toolsH'),
    ];
    if (catalog) lines.push(...WMB.catalog.intro(tools, catalog));

    if (byServer.size === 0) lines.push(WMB.t('pr.noServers'));
    let truncated = false;
    for (const [slug, { label, tools: serverTools }] of byServer) {
      if (catalog && !catalog.inline.has(slug)) continue;
      lines.push(`### \`${slug}\`${label && label !== slug ? ` (${label})` : ''}`);
      for (const tool of serverTools) {
        const schema = tool.inputSchema ?? {};
        const params = schema.type === 'object' || schema.properties ? signature(schema) : typeOf(schema);
        const description = WMB.clipDescription(tool.description, toolLimit);
        if (description.endsWith(' [truncated]')) truncated = true;
        lines.push(`- ${tool.name}(${params})${description ? `: ${description}` : ''}`);
        for (const [key, prop] of Object.entries(schema.properties ?? {})) {
          const detail = WMB.clipDescription(prop?.description, parameterLimit);
          if (detail.endsWith(' [truncated]')) truncated = true;
          if (detail) lines.push(`  · ${key}: ${detail}`);
        }
      }
    }
    if (truncated && WMB.catalog) lines.push('', WMB.t('ct.truncatedHint'));
    return lines.join('\n');
  };
})();