(() => {
  const state = {
    paramDefs: [],
    defaultParams: {},
    projects: [],
    project: {
      nama: 'lulu_intro_01',
      durasi_detik: 15.0,
      fps: 30,
      keyframes: []
    },
    selectedKfId: 'kf_000',
    playhead: 0.0,
    zoomPxPerSec: 90,
    isPlaying: false,
    ws: null,
    saveTimer: null,
    playTimer: null,
    playStartPerf: 0,
    playStartT: 0
  };

  const PRESETS = {
    neutral: {},
    happy_greet: {
      ViLuluBodyX: 2.5, ViLuluBodyY: 2.0, ViLuluBodyZ: -3.0,
      FaceAngleX: 5.0, FaceAngleY: 6.0, FaceAngleZ: -6.0,
      MouthSmile: 0.85, ViLuluEyeSmile: 0.75, ViLuluCheek: 0.65, Brows: 0.75
    },
    nod_yes: {
      ViLuluBodyY: -4.5, FaceAngleY: -14.0, MouthSmile: 0.45, EyeOpenLeft: 0.9, EyeOpenRight: 0.9
    },
    tilt_cute: {
      ViLuluBodyZ: 5.5, FaceAngleZ: 16.0, FaceAngleY: 4.0,
      MouthSmile: 0.7, ViLuluEyeSmile: 0.5, ViLuluCheek: 0.5
    },
    shy_blush: {
      ViLuluBodyX: -2.0, ViLuluBodyY: -3.0, FaceAngleX: -8.0, FaceAngleY: -10.0,
      EyeLeftX: 0.45, EyeLeftY: -0.3, ViLuluCheek: 0.95, MouthSmile: 0.4, Brows: 0.35
    },
    look_side: {
      ViLuluBodyX: 3.0, FaceAngleX: 18.0, EyeLeftX: 0.65, Brows: 0.65
    }
  };

  const $ = (id) => document.getElementById(id);

  function sendClientLog(level, source, message, stack = "") {
    try {
      fetch("/api/logs/client", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          level,
          source,
          message: String(message),
          url: window.location.href,
          stack: String(stack || "")
        }),
        keepalive: true
      }).catch(() => {});
    } catch (_) {}
  }

  window.addEventListener("error", (ev) => {
    sendClientLog("ERROR", "window.onerror", ev.message || "Script error", ev.error?.stack || `${ev.filename}:${ev.lineno}:${ev.colno}`);
  });

  window.addEventListener("unhandledrejection", (ev) => {
    const r = ev.reason;
    sendClientLog("ERROR", "unhandledrejection", r?.message || String(r), r?.stack || "");
  });

  // Detect rapid reload loops using sessionStorage
  (() => {
    try {
      const now = Date.now();
      const raw = sessionStorage.getItem("lulu_studio_loads") || "[]";
      const loads = JSON.parse(raw).filter((ts) => now - ts < 10000);
      loads.push(now);
      sessionStorage.setItem("lulu_studio_loads", JSON.stringify(loads));
      sendClientLog("INFO", "page.load", `Page loaded (count_10s=${loads.length})`);
      if (loads.length >= 4) {
        sendClientLog("ERROR", "reload.loop", `Detected ${loads.length} reloads within 10s! Halting automatic reload.`);
      }
    } catch (_) {}
  })();


  function toast(msg) {
    const el = document.createElement('div');
    el.className = 'toast';
    el.textContent = msg;
    $('toastContainer').appendChild(el);
    setTimeout(() => el.remove(), 3200);
  }

  function getSelectedKf() {
    const kfs = state.project.keyframes || [];
    return kfs.find((k) => k.id === state.selectedKfId) || kfs[0] || null;
  }

  function connectWS() {
    const proto = location.protocol === 'https:' ? 'wss:' : 'ws:';
    const ws = new WebSocket(`${proto}//${location.host}/ws/live`);
    ws.onopen = () => {
      state.ws = ws;
      ws.send(JSON.stringify({ type: 'ping' }));
    };
    ws.onmessage = (ev) => {
      try {
        const msg = JSON.parse(ev.data);
        if (msg.type === 'status') {
          updateVtsBadge(msg.connected, msg.model_name, msg.last_error);
        } else if (msg.type === 'pose' && msg.params) {
          syncSlidersFromParams(msg.params);
        }
      } catch (_) {}
    };
    ws.onclose = () => {
      state.ws = null;
      setTimeout(connectWS, 2000);
    };
  }

  function sendWS(payload) {
  console.log('[KE->VTS]', payload.type, payload.t !== undefined ? ('t='+payload.t) : '');
    if (state.ws && state.ws.readyState === WebSocket.OPEN) {
      state.ws.send(JSON.stringify(payload));
    }
  }

  function updateVtsBadge(connected, modelName, lastError) {
    const badge = $('vtsBadge');
    const detail = $('vtsDetailText');
    if (connected) {
      badge.className = 'pill pill-ok';
      badge.textContent = `VTS: Terhubung (${modelName || 'Lulu'})`;
      detail.textContent = `Terhubung ke VTube Studio (${modelName || 'Lulu'}). Streaming parameter aktif pada 35 Hz.`;
    } else {
      badge.className = 'pill pill-warn';
      badge.textContent = 'VTS: Terputus';
      detail.textContent = lastError
        ? `Menunggu VTube Studio (port 8001): ${lastError}`
        : 'Buka VTube Studio dan aktifkan plugin Rekam Lulu.';
    }
  }

  function renderSliders() {
    const container = $('slidersContainer');
    container.innerHTML = '';
    const groups = {};
    state.paramDefs.forEach((p) => {
      if (!groups[p.group]) groups[p.group] = [];
      groups[p.group].push(p);
    });

    Object.entries(groups).forEach(([groupName, items]) => {
      const box = document.createElement('div');
      box.className = 'param-group';
      const title = document.createElement('div');
      title.className = 'param-group-title';
      title.innerHTML = `<span>${groupName}</span><span>${items.length}</span>`;
      const rstBtn = document.createElement('button');
      rstBtn.className = 'btn btn-xs btn-ghost';
      rstBtn.textContent = 'Reset';
      rstBtn.title = 'Reset nilai grup ini ke default';
      rstBtn.addEventListener('click', () => resetGroupValues(items));
      title.appendChild(rstBtn);
      box.appendChild(title);

      const body = document.createElement('div');
      body.className = 'param-group-body';

      items.forEach((p) => {
        const row = document.createElement('div');
        row.className = 'slider-row';

        const lbl = document.createElement('label');
        lbl.title = p.id;
        lbl.textContent = p.label;

        const rng = document.createElement('input');
        rng.type = 'range';
        rng.id = `rng_${p.id}`;
        rng.min = p.min;
        rng.max = p.max;
        rng.step = p.step;
        rng.value = p.default;

        const num = document.createElement('input');
        num.type = 'number';
        num.id = `num_${p.id}`;
        num.min = p.min;
        num.max = p.max;
        num.step = p.step;
        num.value = p.default;

        const onValChange = (rawVal) => {
          const v = Math.max(p.min, Math.min(p.max, parseFloat(rawVal) || 0));
          rng.value = v;
          num.value = v;
          applyParamEdit(p.id, v);
        };

        rng.addEventListener('input', () => onValChange(rng.value));
        num.addEventListener('change', () => onValChange(num.value));

        row.appendChild(lbl);
        row.appendChild(rng);
        row.appendChild(num);
        const rstP = document.createElement('button');
        rstP.className = 'btn btn-xs btn-ghost';
        rstP.textContent = 'Reset';
        rstP.title = 'Reset nilai ini ke default';
        rstP.addEventListener('click', () => {
          const kf = getSelectedKf();
          if (!kf) return;
          kf.params[p.id] = p.default;
          syncSlidersFromParams(kf.params);
          sendWS({ type: 'set_params', params: kf.params });
          scheduleAutosave();
        });
        row.appendChild(rstP);
        body.appendChild(row);
        if (p.id === 'ViLuluBreath') {
          const brRow = document.createElement('div');
          brRow.className = 'slider-row';
          const brLab = document.createElement('label');
          brLab.className = 'checkbox-inline';
          const brCb = document.createElement('input');
          brCb.type = 'checkbox';
          brCb.id = 'chkAutoBreath';
          const brSp = document.createElement('span');
          brSp.textContent = 'Auto Breathing';
          brLab.appendChild(brCb);
          brLab.appendChild(brSp);
          brCb.addEventListener('change', (e) => setAutoBreath(e.target.checked));
          brRow.appendChild(brLab);
          body.appendChild(brRow);
        }
        if (p.id === 'EyeOpenRight') {
          const blRow = document.createElement('div');
          blRow.className = 'slider-row';
          const blLab = document.createElement('label');
          blLab.className = 'checkbox-inline';
          const blCb = document.createElement('input');
          blCb.type = 'checkbox';
          blCb.id = 'chkAutoBlink';
          const blSp = document.createElement('span');
          blSp.textContent = 'Auto Blink';
          blLab.appendChild(blCb);
          blLab.appendChild(blSp);
          blCb.addEventListener('change', (e) => { setAutoBlink(e.target.checked); const s = getSelectedKf(); if (s) applyEyeLock(s); });
          blRow.appendChild(blLab);
          body.appendChild(blRow);
        }
      });

      box.appendChild(body);
      container.appendChild(box);
    });
  }

  function resetGroupValues(items) {
    const kf = getSelectedKf();
    if (!kf) return;
    items.forEach((p) => { kf.params[p.id] = p.default; });
    syncSlidersFromParams(kf.params);
    sendWS({ type: 'set_params', params: kf.params });
    scheduleAutosave();
    toast('Nilai grup direset ke default');
  }

  let blinkOverride = null;
  let blinkTimer = null;
  function effectiveAutoBlink(kf) {
    let st = false;
    state.project.keyframes.forEach((k) => { if (k.waktu <= kf.waktu && typeof k.auto_blink === 'boolean') st = k.auto_blink; });
    return st;
  }
  function setAutoBlink(on) {
    const kfs = state.project.keyframes;
    for (let i = kfs.length - 1; i >= 0; i--) {
      if (String(kfs[i].id).startsWith('kf_blink_')) kfs.splice(i, 1);
    }
    kfs.forEach((kf) => {
      if (kf.eye_manual) {
        kf.params.EyeOpenLeft = kf.eye_manual.L;
        kf.params.EyeOpenRight = kf.eye_manual.R;
        delete kf.eye_manual;
      }
    });
    const sel = getSelectedKf();
    if (!sel) return;
    sel.auto_blink = on;
    scheduleAutosave();
    toast(on ? 'Auto blink mulai dari keyframe ini' : 'Auto blink berhenti di keyframe ini');
  }
  let breathTimer = null;
  function applyEyeLock(kf) {
    const on = effectiveFlag(kf, 'auto_blink');
    ['EyeOpenLeft', 'EyeOpenRight'].forEach((id) => {
      const rng = $('rng_' + id);
      const num = $('num_' + id);
      if (rng) rng.disabled = on;
      if (num) { num.disabled = on; num.placeholder = on ? 'auto' : ''; if (on) num.value = ''; }
    });
  }
  function effectiveFlag(kf, key) {
    let st = false;
    state.project.keyframes.forEach((k) => { if (k.waktu <= kf.waktu && typeof k[key] === 'boolean') st = k[key]; });
    return st;
  }
  function setAutoBreath(on) {
    const sel = getSelectedKf();
    if (!sel) return;
    sel.auto_breath = on;
    if (!on) sendWS({ type: 'set_params', params: sel.params });
    scheduleAutosave();
    toast(on ? 'Auto breathing mulai dari keyframe ini' : 'Auto breathing berhenti di keyframe ini');
    startBreathLoop();
  }
  function startBreathLoop() {
    if (breathTimer) return;
    const t0 = performance.now();
    breathTimer = setInterval(() => {
      const kf = getSelectedKf();
      if (!kf || !effectiveFlag(kf, 'auto_breath')) return;
      const v = Math.round((0.5 + 0.5 * Math.sin((performance.now() - t0) / 1800 * Math.PI)) * 100) / 100;
      sendWS({ type: 'set_params', params: { ...kf.params, ViLuluBreath: v, ...(effectiveFlag(kf, 'auto_blink') ? { EyeOpenLeft: 1.0, EyeOpenRight: 1.0 } : {}), ...(blinkOverride || {}) } });
      const rng = $('rng_ViLuluBreath');
      const num = $('num_ViLuluBreath');
      if (rng) rng.value = v;
      if (num) num.value = v;
    }, 50);
  }
  function syncSlidersFromParams(params) {
    console.log('[KE->UI] slider diisi', 'EyeOpenLeft=', params.EyeOpenLeft, 'FaceAngleX=', params.FaceAngleX, 'ViLuluBreath=', params.ViLuluBreath);
    state.paramDefs.forEach((p) => {
      const val = params[p.id] !== undefined ? Number(params[p.id]) : p.default;
      const rng = $(`rng_${p.id}`);
      const num = $(`num_${p.id}`);
      if (rng) rng.value = val;
      if (num) num.value = Number(val.toFixed(3));
    });
    updateAvatarRadar(params);
  }

  function updateAvatarRadar(p) {
    const head = $('radarHead');
    const eyeL = $('radarEyeL');
    const eyeR = $('radarEyeR');
    const mouth = $('radarMouth');
    if (!head) return;
    const tx = (p.FaceAngleX || 0) * 0.35 + (p.ViLuluBodyX || 0) * 0.5;
    const ty = -(p.FaceAngleY || 0) * 0.35 - (p.ViLuluBodyY || 0) * 0.5;
    const rot = (p.FaceAngleZ || 0) * 0.6;
    head.style.transform = `translate(${tx}px, ${ty}px) rotate(${rot}deg)`;

    const openL = Math.max(0.15, p.EyeOpenLeft !== undefined ? p.EyeOpenLeft : 1);
    const openR = Math.max(0.15, p.EyeOpenRight !== undefined ? p.EyeOpenRight : 1);
    const gx = (p.EyeLeftX || 0) * 3;
    const gy = -(p.EyeLeftY || 0) * 3;
    eyeL.style.transform = `translate(${gx}px, ${gy}px) scaleY(${openL})`;
    eyeR.style.transform = `translate(${gx}px, ${gy}px) scaleY(${openR})`;

    const mOpen = p.MouthOpen || 0;
    const mSmile = p.MouthSmile || 0;
    mouth.style.height = `${3 + mOpen * 11}px`;
    mouth.style.width = `${10 + mSmile * 8}px`;
    mouth.style.borderRadius = mSmile > 0.4 ? '2px 2px 10px 10px' : '4px';
  }

  function applyParamEdit(paramId, value) {
    const kf = getSelectedKf();
    if (!kf) return;
    kf.params[paramId] = value;
    updateAvatarRadar(kf.params);
    sendWS({ type: 'set_params', params: kf.params });
    scheduleAutosave();
  }

  function applyPreset(presetKey) {
    const kf = getSelectedKf();
    if (!kf) return;
    const base = { ...state.defaultParams, ...(PRESETS[presetKey] || {}) };
    kf.params = base;
    syncSlidersFromParams(kf.params);
    sendWS({ type: 'set_params', params: kf.params });
    scheduleAutosave();
    toast(`Preset "${presetKey}" diterapkan ke ${kf.id}`);
  }

  function clampToDef(id, v) {
    const d = state.paramDefs.find((p) => p.id === id);
    if (!d) return v;
    return Math.max(d.min, Math.min(d.max, v));
  }

  function setPosParam(id, v) {
    const kf = getSelectedKf();
    if (!kf) return;
    applyParamEdit(id, clampToDef(id, Math.round(v * 100) / 100));
    syncSlidersFromParams(kf.params);
  }

  function initMonitorDrag() {
    const vp = $('monitorViewport');
    if (!vp) return;
    let dragging = false;
    let lastX = 0;
    let lastY = 0;
    vp.addEventListener('pointerdown', (ev) => {
      if (state.isPlaying || ev.button !== 0) return;
      if (ev.target.closest('button, select, input')) return;
      dragging = true;
      lastX = ev.clientX;
      lastY = ev.clientY;
      vp.setPointerCapture(ev.pointerId);
    });
    vp.addEventListener('pointermove', (ev) => {
      if (!dragging || state.isPlaying) return;
      const kf = getSelectedKf();
      if (!kf) return;
      const dx = ev.clientX - lastX;
      const dy = ev.clientY - lastY;
      lastX = ev.clientX;
      lastY = ev.clientY;
      if (ev.shiftKey) {
        setPosParam('ViLuluBodyZ', (kf.params.ViLuluBodyZ || 0) + dx * 0.25);
      } else {
        setPosParam('FacePositionX', (kf.params.FacePositionX || 0) - dx * 0.12);
        setPosParam('FacePositionY', (kf.params.FacePositionY || 0) - dy * 0.12);
      }
    });
    const endDrag = () => { dragging = false; };
    vp.addEventListener('pointerup', endDrag);
    vp.addEventListener('pointercancel', endDrag);
    vp.addEventListener('wheel', (ev) => {
      if (state.isPlaying) return;
      const kf = getSelectedKf();
      if (!kf) return;
      ev.preventDefault();
      if (ev.shiftKey) {
      setPosParam('ViLuluBodyZ', (kf.params.ViLuluBodyZ || 0) - (ev.deltaY || ev.deltaX) * 0.1);
      } else {
      setPosParam('FacePositionZ', (kf.params.FacePositionZ || 0) - ev.deltaY * 0.06);
      }
    }, { passive: false });
    vp.addEventListener('dblclick', (ev) => {
      if (ev.target.closest('button, select, input')) return;
      const kf = getSelectedKf();
      if (!kf) return;
      ['FacePositionX', 'FacePositionY', 'FacePositionZ'].forEach((id) => { kf.params[id] = state.defaultParams[id] || 0; });
      syncSlidersFromParams(kf.params);
      sendWS({ type: 'set_params', params: kf.params });
      scheduleAutosave();
    });
  }
  function scheduleAutosave() {
    const badge = $('autosaveBadge');
    badge.className = 'pill pill-saving';
    badge.textContent = 'Menyimpan...';
    if (state.saveTimer) clearTimeout(state.saveTimer);
    state.saveTimer = setTimeout(saveProjectNow, 450);
  }

  async function saveProjectNow() {
    try {
      const payload = {
        nama: $('projectNameInput').value.trim() || state.project.nama,
        durasi_detik: parseFloat($('durationInput').value) || 15.0,
        fps: state.project.fps || 30,
        keyframes: state.project.keyframes
      };
      const res = await fetch('/api/projects/save', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      const data = await res.json();
      if (data.ok && data.project) {
        const prevSelected = state.selectedKfId;
        state.project = data.project;
        if (state.project.keyframes.some((k) => k.id === prevSelected)) {
          state.selectedKfId = prevSelected;
        } else if (state.project.keyframes.length) {
          state.selectedKfId = state.project.keyframes[0].id;
        }
        $('projectNameInput').value = state.project.nama;
        $('jsonPathReadout').textContent = `input/${state.project.nama}.json`;
        renderTimeline();
        refreshProjectDropdown(state.project.nama);
      }
      const badge = $('autosaveBadge');
      badge.className = 'pill pill-saved';
      badge.textContent = 'Auto-Saved';
    } catch (err) {
      $('autosaveBadge').className = 'pill pill-warn';
      $('autosaveBadge').textContent = 'Gagal Simpan';
    }
  }

  async function refreshProjectDropdown(activeName) {
    const res = await fetch('/api/projects');
    const data = await res.json();
    state.projects = data.projects || [];
    const sel = $('projectSelect');
    sel.innerHTML = '';
    state.projects.forEach((p) => {
      const opt = document.createElement('option');
      opt.value = p.nama;
      opt.textContent = p.filename;
      if (p.nama === activeName) opt.selected = true;
      sel.appendChild(opt);
    });
  }

  async function loadProject(nama) {
    const res = await fetch(`/api/projects/${encodeURIComponent(nama)}`);
    if (!res.ok) return;
    state.project = await res.json();
    $('projectNameInput').value = state.project.nama;
    $('durationInput').value = state.project.durasi_detik;
    $('jsonPathReadout').textContent = `input/${state.project.nama}.json`;
    state.selectedKfId = state.project.keyframes[0]?.id || 'kf_000';
    state.playhead = 0.0;
    selectKeyframe(state.selectedKfId, true);
    renderTimeline();
    await refreshProjectDropdown(state.project.nama);
  }

  function selectKeyframe(kfId, movePlayhead = false) {
    state.selectedKfId = kfId;
    const kfs = state.project.keyframes || [];
    const idx = kfs.findIndex((k) => k.id === kfId);
    const kf = kfs[idx];
    if (!kf) return;

    if (movePlayhead) {
      setPlayhead(kf.waktu, false);
    }

    $('activeKfBadge').textContent = `Keyframe #${idx + 1} (${kf.id}) @ ${Number(kf.waktu).toFixed(2)}s`;
    $('kfCountReadout').textContent = String(kfs.length);
    $('kfTimeInput').value = kf.waktu;
    $('kfTimeInput').disabled = idx === 0 && kf.waktu === 0;
    $('kfEasingSelect').value = kf.easing || 'ease_in_out';
      const chkB = $('chkAutoBlink'); if (chkB) chkB.checked = effectiveFlag(kf, 'auto_blink');
      const chkR = $('chkAutoBreath'); if (chkR) chkR.checked = effectiveFlag(kf, 'auto_breath');
      applyEyeLock(kf);
      startBreathLoop();
    $('kfLabelInput').value = kf.label || '';
    $('kfTextInput').value = kf.teks || '';
    $('btnDeleteKeyframe').disabled = idx === 0 && kf.waktu === 0;

    const audioBtn = $('btnPlayKeyframeAudio');
    const player = $('localAudioPlayer');
    if (kf.audio_file) {
      const parts = kf.audio_file.split('/');
      const fname = parts[parts.length - 1];
      const url = `/api/audio/${encodeURIComponent(state.project.nama)}/${encodeURIComponent(fname)}?v=${Date.now()}`;
      $('kfAudioMeta').textContent = `Audio siap (${Number(kf.audio_durasi || 0).toFixed(2)} dtk)`;
      audioBtn.disabled = false;
      player.src = url;
    } else {
      $('kfAudioMeta').textContent = 'Belum ada audio';
      audioBtn.disabled = true;
      player.removeAttribute('src');
      player.load();
    }

    syncSlidersFromParams(kf.params);
    renderTimeline();
  }

  function setPlayhead(t, scrubVts = true) {
    const dur = parseFloat(state.project.durasi_detik) || 15.0;
    state.playhead = Math.max(0, Math.min(dur, Number(t) || 0));
    $('playheadReadout').textContent = `${state.playhead.toFixed(2)}s`;
    const px = state.playhead * state.zoomPxPerSec;
    $('playheadLine').style.left = `${px}px`;
    if (scrubVts) {
      sendWS({
        type: 'scrub',
        t: state.playhead,
        keyframes: state.project.keyframes
      });
    }
  }

  function addKeyframeAtPlayhead() {
    const dur = parseFloat(state.project.durasi_detik) || 15.0;
    const t = Math.round(state.playhead * 100) / 100;
    const kfs = state.project.keyframes;
    const existing = kfs.find((k) => Math.abs(k.waktu - t) < 0.04);
    if (existing) {
      selectKeyframe(existing.id, false);
      toast(`Keyframe sudah ada pada ${existing.waktu.toFixed(2)}s`);
      return;
    }
    const baseKf = getSelectedKf();
    const newId = `kf_${Date.now().toString(36).slice(-4)}`;
    const newKf = {
      id: newId,
      waktu: Math.min(dur, Math.max(0.05, t)),
      easing: 'ease_in_out',
      params: { ...(baseKf ? baseKf.params : state.defaultParams) },
      teks: '',
      label: ''
    };
    kfs.push(newKf);
    kfs.sort((a, b) => a.waktu - b.waktu);
    selectKeyframe(newId, false);
    scheduleAutosave();
    toast(`Keyframe ditambahkan pada ${newKf.waktu.toFixed(2)}s`);
  }

  function deleteSelectedKeyframe() {
    const kfs = state.project.keyframes;
    const idx = kfs.findIndex((k) => k.id === state.selectedKfId);
    if (idx <= 0) {
      toast('Keyframe awal (0.00s) tidak dapat dihapus');
      return;
    }
    kfs.splice(idx, 1);
    const nextSel = kfs[Math.max(0, idx - 1)];
    selectKeyframe(nextSel.id, true);
    scheduleAutosave();
    toast('Keyframe dihapus');
  }

  function renderTimeline() {
    const dur = parseFloat(state.project.durasi_detik) || 15.0;
    const zoom = state.zoomPxPerSec;
    const rawWidth = Math.max($('timelineScroll').clientWidth, Math.ceil(dur * zoom) + 60);
    const totalWidth = Math.min(32000, rawWidth);
    const wrap = $('timelineCanvasWrap');
    wrap.style.width = `${totalWidth}px`;

    const ruler = $('rulerCanvas');
    ruler.width = totalWidth;
    const ctx = ruler.getContext('2d');
    ctx.clearRect(0, 0, totalWidth, 28);
    ctx.fillStyle = '#161619';
    ctx.fillRect(0, 0, totalWidth, 28);
    ctx.strokeStyle = '#3f3f46';
    ctx.fillStyle = '#a1a1aa';
    ctx.font = '10px Consolas, monospace';

    const step = zoom >= 120 ? 0.5 : (zoom >= 40 ? 1.0 : (zoom >= 15 ? 5.0 : 15.0));
    for (let s = 0; s <= dur + 0.001; s += step) {
      const x = Math.round(s * zoom) + 0.5;
      if (x > totalWidth) break;
      const isMajor = step >= 5 ? (Math.round(s) % (step * 2) === 0) : (Math.abs(s - Math.round(s)) < 0.01);
      ctx.beginPath();
      ctx.moveTo(x, isMajor ? 8 : 16);
      ctx.lineTo(x, 28);
      ctx.stroke();
      if (isMajor) {
        const lblTxt = s >= 60 ? `${Math.floor(s / 60)}m${String(Math.round(s % 60)).padStart(2, '0')}s` : `${s.toFixed(0)}s`;
        ctx.fillText(lblTxt, x + 3, 13);
      }
    }

    const motionLane = $('motionTrack');
    const audioLane = $('audioTrack');
    motionLane.style.backgroundSize = `${Math.max(10, zoom)}px 100%`;
    audioLane.style.backgroundSize = `${Math.max(10, zoom)}px 100%`;
    motionLane.innerHTML = '';
    audioLane.innerHTML = '';

    (state.project.keyframes || []).forEach((kf, idx) => {
      const leftPx = kf.waktu * zoom;
      const d = document.createElement('div');
      d.className = 'kf-diamond' +
        (kf.id === state.selectedKfId ? ' selected' : '') +
        ((kf.teks || '').trim() ? ' has-speech' : '');
      d.style.left = `${leftPx}px`;
      d.title = `#${idx + 1} (${kf.waktu.toFixed(2)}s) ${kf.label || ''}`;

      d.addEventListener('click', (ev) => ev.stopPropagation());
      d.addEventListener('mousedown', (ev) => {
        ev.stopPropagation();
        selectKeyframe(kf.id, true);
        setPlayhead(kf.waktu, true);
        console.log('[KE klik] #' + (idx + 1), kf.id, 'waktu', kf.waktu);
        if (ev.ctrlKey || (idx === 0 && kf.waktu === 0)) return;

        const startX = ev.clientX;
        const origTime = kf.waktu;
        const onMove = (mv) => {
          const dx = mv.clientX - startX;
          if (Math.abs(dx) < 4) return;
          const nextT = Math.max(0.05, Math.min(dur, origTime + dx / zoom));
          kf.waktu = Math.round(nextT * 20) / 20;
          setPlayhead(kf.waktu, true);
          $('kfTimeInput').value = kf.waktu;
          $('activeKfBadge').textContent = `Keyframe #${idx + 1} (${kf.id}) @ ${kf.waktu.toFixed(2)}s`;
          renderTimeline();
        };
        const onUp = () => {
          window.removeEventListener('mousemove', onMove);
          window.removeEventListener('mouseup', onUp);
          state.project.keyframes.sort((a, b) => a.waktu - b.waktu);
          scheduleAutosave();
        };
        window.addEventListener('mousemove', onMove);
        window.addEventListener('mouseup', onUp);
      });

      motionLane.appendChild(d);

      const teks = (kf.teks || '').trim();
      if (teks) {
        const clipDur = kf.audio_durasi || Math.max(1.2, teks.length * 0.075);
        const clip = document.createElement('div');
        clip.className = 'audio-clip' +
          (kf.id === state.selectedKfId ? ' selected' : '') +
          (kf.audio_file ? '' : ' pending');
        clip.style.left = `${leftPx}px`;
        clip.style.width = `${Math.max(12, clipDur * zoom)}px`;
        clip.textContent = teks;
        clip.title = `${kf.audio_file ? 'Audio Siap' : 'Belum Generate TTS'}: ${teks}`;
        clip.addEventListener('click', (ev) => {
          ev.stopPropagation();
          selectKeyframe(kf.id, true);
        });
        audioLane.appendChild(clip);
      }
    });

    $('playheadLine').style.left = `${state.playhead * zoom}px`;
  }

  async function generateTTSForSelected() {
    const kf = getSelectedKf();
    if (!kf) return;
    const teks = $('kfTextInput').value.trim();
    if (!teks) {
      toast('Isi teks dialog Lulu terlebih dahulu');
      return;
    }
    kf.teks = teks;
    const btn = $('btnGenerateTTS');
    btn.disabled = true;
    btn.textContent = 'Generating ArboTTS...';
    try {
      const res = await fetch('/api/tts/generate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          nama: $('projectNameInput').value.trim() || state.project.nama,
          keyframe_id: kf.id,
          teks,
          preview_audio: true
        })
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Gagal generate TTS');
      kf.audio_file = data.audio_file;
      kf.audio_durasi = data.audio_durasi;
      selectKeyframe(kf.id, false);
      await saveProjectNow();
      toast(`Suara & Lip-Sync berhasil dibuat (${data.audio_durasi}s)`);
    } catch (err) {
      toast(`Error TTS: ${err.message}`);
    } finally {
      btn.disabled = false;
      btn.textContent = 'Generate & Preview Suara + Lip-Sync';
    }
  }

  async function togglePlayPause() {
    if (state.isPlaying) {
      await stopPlayback(false);
      return;
    }
    const dur = parseFloat(state.project.durasi_detik) || 15.0;
    const startT = state.playhead >= dur - 0.05 ? 0.0 : state.playhead;
    const res = await fetch('/api/timeline/play', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        nama: state.project.nama,
        durasi_detik: dur,
        keyframes: state.project.keyframes,
        start_t: startT,
        play_audio: $('chkPlayAudio').checked
      })
    });
    if (!res.ok) return;
    state.isPlaying = true;
    state.playStartT = startT;
    state.playStartPerf = performance.now();
    $('btnPlayPause').textContent = 'Pause';

    const tick = () => {
      if (!state.isPlaying) return;
      const elapsed = (performance.now() - state.playStartPerf) / 1000.0;
      const curT = state.playStartT + elapsed;
      if (curT >= dur) {
        setPlayhead(dur, false);
        stopPlayback(false);
        return;
      }
      setPlayhead(curT, false);
      state.playTimer = requestAnimationFrame(tick);
    };
    state.playTimer = requestAnimationFrame(tick);
  }

  async function stopPlayback(resetZero = true) {
    state.isPlaying = false;
    if (state.playTimer) cancelAnimationFrame(state.playTimer);
    $('btnPlayPause').textContent = 'Play Timeline';
    await fetch('/api/timeline/stop', { method: 'POST' });
    if (resetZero) {
      setPlayhead(0.0, true);
    }
  }


  let exportPollTimer = null;

  async function refreshExportHistory() {
    try {
      const res = await fetch('/api/exports');
      const data = await res.json();
      const box = $('exportHistoryList');
      if (!box) return;
      const items = data.exports || [];
      if (!items.length) {
        box.innerHTML = '<div class="muted" style="font-size:11px;margin:0;">Belum ada file video di folder output/.</div>';
        return;
      }
      box.innerHTML = items.slice(0, 6).map((it) => `
        <div class="export-item">
          <span><code>${it.filename}</code> (${it.size_mb} MB)</span>
          <a href="${it.url}" download="${it.filename}">Download</a>
        </div>
      `).join('');
    } catch (_) {}
  }

  function applyExportUIState(st) {
    const badge = $('exportStatusBadge');
    const bar = $('exportProgressBar');
    const txt = $('exportStatusText');
    const btnExport = $('btnExportVideo');
    const btnCancel = $('btnCancelExport');
    const btnDl = $('btnDownloadExport');
    if (!badge) return;

    const status = st.status || 'idle';
    const pct = Math.max(0, Math.min(100, Number(st.progress || 0)));
    bar.style.width = `${pct}%`;
    txt.textContent = st.message || 'Siap export.';

    const busy = ['preparing', 'recording', 'finalizing'].includes(status);
    btnExport.disabled = busy;
    btnExport.textContent = busy ? `Rendering ${pct.toFixed(0)}%...` : '● Export Video';
    btnCancel.style.display = busy ? 'inline-block' : 'none';
    const btnCancelBar = $('btnCancelExportTop'); if (btnCancelBar) btnCancelBar.style.display = busy ? 'inline-block' : 'none';
    const btnCancelTop = $('btnCancelExportTop'); if (btnCancelTop) btnCancelTop.style.display = busy ? 'inline-block' : 'none';

    if (status === 'done' && st.output_url) {
      badge.textContent = `Selesai (${pct.toFixed(0)}%)`;
      btnDl.href = st.output_url;
      btnDl.download = st.output_file || 'lulu_export.mov';
      btnDl.style.display = 'inline-block';
    } else if (status === 'error') {
      badge.textContent = 'Error Export';
      btnDl.style.display = 'none';
    } else if (status === 'cancelled') {
      badge.textContent = 'Dibatalkan';
      btnDl.style.display = 'none';
    } else if (busy) {
      badge.textContent = `${status.toUpperCase()} (${pct.toFixed(0)}%)`;
      btnDl.style.display = 'none';
    } else {
      badge.textContent = 'Siap Export';
    }
  }

  function startExportPolling() {
    if (exportPollTimer) clearInterval(exportPollTimer);
    exportPollTimer = setInterval(async () => {
      try {
        const res = await fetch('/api/export/status');
        const st = await res.json();
        applyExportUIState(st);
        if (st.status === 'recording') {
          setPlayhead(st.t || 0, false);
        }
        if (!['preparing', 'recording', 'finalizing'].includes(st.status)) {
          clearInterval(exportPollTimer);
          exportPollTimer = null;
          const dot = $('monitorLiveDot');
          if (dot && camMode === 'webrtc') dot.className = 'rec-dot live';
          if (camMode === 'off' && $('camPlaceholderTitle')?.textContent?.includes('Merekam')) {
            startVtsCameraFeed($('monitorDeviceSelect')?.value || null);
          }
          if (st.status === 'done') {
            toast(st.message || 'Video selesai di-export!');
            await refreshExportHistory();
          } else if (st.status === 'error') {
            toast(`Export gagal: ${st.message}`);
          }
        }
      } catch (_) {}
    }, 350);
  }

  async function startVideoExport() {
    if (state.isPlaying) {
      await stopPlayback(false);
    }
    if (camMode === 'mjpeg') {
      stopVtsCameraFeed(true, 'Merekam ke File Video...', 'FFmpeg sedang mengambil alih VTubeStudioCam untuk render video.');
    }
    const dot = $('monitorLiveDot');
    if (dot && camMode === 'webrtc') dot.className = 'rec-dot recording';
    await saveProjectNow();
    const dur = parseFloat($('durationInput').value) || 15.0;
    const fmt = $('exportFormatSelect').value || 'mov';
    const res = await fetch('/api/export/start', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        nama: $('projectNameInput').value.trim() || state.project.nama,
        durasi_detik: dur,
        fps: state.project.fps || 30,
        keyframes: state.project.keyframes,
        format: fmt,
        skip_cable_check: true
      })
    });
    const data = await res.json();
    if (!res.ok) {
      toast(data.detail || 'Gagal memulai export video');
      return;
    }
    applyExportUIState(data.state || { status: 'preparing', progress: 2, message: 'Memulai render...' });
    startExportPolling();
    toast('Rendering & perekaman video dimulai...');
  }

  async function cancelVideoExport() {
    const res = await fetch('/api/export/cancel', { method: 'POST' });
    const data = await res.json();
    if (data.state) applyExportUIState(data.state);
    toast('Render video dibatalkan');
  }


  async function hardRefreshStudio(restartServer = true) {
    console.clear();
    const btn = $('btnHardRefresh');
    if (btn) {
      btn.disabled = true;
      btn.textContent = '↻ Restarting...';
    }
    try {
      await saveProjectNow();
    } catch (_) {}
    if (restartServer) {
      try {
        await fetch('/api/system/restart', { method: 'POST' });
      } catch (_) {}
      for (let i = 0; i < 60; i++) {
        await new Promise((r) => setTimeout(r, 300));
        try {
          const probe = await fetch(`/api/meta?t=${Date.now()}`, { cache: 'no-store' });
          if (probe.ok) break;
        } catch (_) {}
      }
    }
    if ('caches' in window) {
      try {
        const keys = await caches.keys();
        await Promise.all(keys.map((k) => caches.delete(k)));
      } catch (_) {}
    }
    const url = new URL(window.location.href);
    url.searchParams.set('_r', Date.now().toString());
    window.location.replace(url.toString());
  }


  let camStream = null;
  let camMode = 'off';

  function stopVtsCameraFeed(showPlaceholder = true, title = 'Feed Kamera Dijeda', desc = 'Klik Live Cam untuk menyambungkan kembali VTubeStudioCam.') {
    if (camStream) {
      try { camStream.getTracks().forEach((t) => t.stop()); } catch (_) {}
      camStream = null;
    }
    const vid = $('vtsCamVideo');
    const img = $('vtsCamFallbackImg');
    if (vid) { vid.srcObject = null; vid.style.display = 'none'; }
    if (img) { img.removeAttribute('src'); img.style.display = 'none'; }
    camMode = 'off';
    const dot = $('monitorLiveDot');
    if (dot) dot.className = 'rec-dot';
    const resBadge = $('camResReadout');
    if (resBadge) resBadge.textContent = 'CAM: Offline';
    const ph = $('monitorPlaceholder');
    if (ph) {
      ph.style.display = showPlaceholder ? 'flex' : 'none';
      if ($('camPlaceholderTitle')) $('camPlaceholderTitle').textContent = title;
      if ($('camPlaceholderDesc')) $('camPlaceholderDesc').innerHTML = desc;
    }
  }

  function startMjpegFallback() {
    const vid = $('vtsCamVideo');
    const img = $('vtsCamFallbackImg');
    const ph = $('monitorPlaceholder');
    const dot = $('monitorLiveDot');
    const resBadge = $('camResReadout');
    if (vid) { vid.srcObject = null; vid.style.display = 'none'; }
    if (!img) return;
    img.onload = () => {
      camMode = 'mjpeg';
      if (ph) ph.style.display = 'none';
      if (dot) dot.className = 'rec-dot live';
      if (resBadge) resBadge.textContent = `CAM: ${img.naturalWidth}x${img.naturalHeight} (Stream)`;
    };
    img.onerror = () => {
      stopVtsCameraFeed(true, 'VTubeStudioCam Tidak Terdeteksi', 'Buka VTube Studio → Settings → Camera → aktifkan <strong>Virtual Webcam</strong>, lalu klik Hubungkan.');
    };
    img.style.display = 'block';
    img.src = `/api/cam/mjpeg?fps=24&t=${Date.now()}`;
  }

  async function populateCameraDevices() {
    const sel = $('monitorDeviceSelect');
    if (!sel || !navigator.mediaDevices?.enumerateDevices) return null;
    const devices = await navigator.mediaDevices.enumerateDevices();
    const cams = devices.filter((d) => d.kind === 'videoinput');
    const prev = sel.value;
    sel.innerHTML = '';
    let vtsCam = null;
    cams.forEach((c, idx) => {
      const opt = document.createElement('option');
      opt.value = c.deviceId;
      const label = c.label || `Camera #${idx + 1}`;
      opt.textContent = label;
      if (/vtube/i.test(label)) vtsCam = c;
      sel.appendChild(opt);
    });
    if (vtsCam) {
      sel.value = vtsCam.deviceId;
    } else if (prev && cams.some((c) => c.deviceId === prev)) {
      sel.value = prev;
    }
    return vtsCam;
  }

  async function startVtsCameraFeed(preferredDeviceId = null) {
    const vid = $('vtsCamVideo');
    const img = $('vtsCamFallbackImg');
    const ph = $('monitorPlaceholder');
    const dot = $('monitorLiveDot');
    const resBadge = $('camResReadout');
    if (!vid) return;

    stopVtsCameraFeed(true, 'Menghubungkan ke VTubeStudioCam...', 'Meminta akses video feed dari VTube Studio Virtual Webcam...');

    if (!navigator.mediaDevices?.getUserMedia) {
      startMjpegFallback();
      return;
    }

    try {
      let targetId = preferredDeviceId;
      if (!targetId) {
        const found = await populateCameraDevices();
        if (found) targetId = found.deviceId;
      }

      const constraints = targetId
        ? { video: { deviceId: { exact: targetId }, width: { ideal: 1920 }, height: { ideal: 1080 }, frameRate: { ideal: 30 } }, audio: false }
        : { video: { width: { ideal: 1920 }, height: { ideal: 1080 } }, audio: false };

      let stream = await navigator.mediaDevices.getUserMedia(constraints);
      await populateCameraDevices();

      const sel = $('monitorDeviceSelect');
      const activeTrack = stream.getVideoTracks()[0];
      if (!preferredDeviceId && sel && sel.value && activeTrack && !/vtube/i.test(activeTrack.label || '')) {
        const vtsOpt = Array.from(sel.options).find((o) => /vtube/i.test(o.textContent));
        if (vtsOpt) {
          stream.getTracks().forEach((t) => t.stop());
          stream = await navigator.mediaDevices.getUserMedia({
            video: { deviceId: { exact: vtsOpt.value }, width: { ideal: 1920 }, height: { ideal: 1080 }, frameRate: { ideal: 30 } },
            audio: false
          });
          sel.value = vtsOpt.value;
        }
      }

      camStream = stream;
      if (img) { img.removeAttribute('src'); img.style.display = 'none'; }
      vid.srcObject = stream;
      vid.style.display = 'block';
      await vid.play().catch(() => {});

      camMode = 'webrtc';
      if (ph) ph.style.display = 'none';
      if (dot) dot.className = 'rec-dot live';

      const updateDims = () => {
        if (vid.videoWidth && resBadge) {
          const track = stream.getVideoTracks()[0];
          const fps = Math.round(track?.getSettings?.().frameRate || 30);
          resBadge.textContent = `CAM: ${vid.videoWidth}x${vid.videoHeight} @ ${fps}fps`;
        }
      };
      vid.onloadedmetadata = updateDims;
      setTimeout(updateDims, 250);
    } catch (err) {
      sendClientLog('WARN', 'vts.cam', `WebRTC getUserMedia fallback to MJPEG: ${err?.message || err}`);
      startMjpegFallback();
    }
  }

  function bindEvents() {
    $('projectSelect').addEventListener('change', (e) => loadProject(e.target.value));
    $('projectNameInput').addEventListener('change', scheduleAutosave);
    $('durationInput').addEventListener('change', () => {
      state.project.durasi_detik = Math.max(2, parseFloat($('durationInput').value) || 15);
      renderTimeline();
      scheduleAutosave();
    });

    $('btnNewProject').addEventListener('click', async () => {
      const slug = `lulu_scene_${Date.now().toString().slice(-4)}`;
      $('projectNameInput').value = slug;
      state.project = {
        nama: slug,
        durasi_detik: 15.0,
        fps: 30,
        keyframes: [{
          id: 'kf_000',
          waktu: 0.0,
          easing: 'ease_in_out',
          params: { ...state.defaultParams },
          teks: '',
          label: 'Pose Awal'
        }]
      };
      $('durationInput').value = 15;
      state.selectedKfId = 'kf_000';
      await saveProjectNow();
      selectKeyframe('kf_000', true);
      toast(`Skenario baru dibuat: ${slug}.json`);
    });


    $('btnToggleCam')?.addEventListener('click', () => {
      if (camMode !== 'off') {
        stopVtsCameraFeed(true, 'Preview Kamera Dimatikan', 'Klik <strong>Live Cam</strong> untuk mengaktifkan kembali tampilan VTubeStudioCam.');
      } else {
        startVtsCameraFeed($('monitorDeviceSelect')?.value || null);
      }
    });
    $('btnRetryCam')?.addEventListener('click', () => startVtsCameraFeed($('monitorDeviceSelect')?.value || null));
    $('monitorDeviceSelect')?.addEventListener('change', (e) => startVtsCameraFeed(e.target.value));
    $('monitorBgSelect')?.addEventListener('change', (e) => {
      const vp = $('monitorViewport');
      if (!vp) return;
      vp.classList.remove('bg-checker', 'bg-dark', 'bg-green');
      vp.classList.add(`bg-${e.target.value}`);
    });
    $('btnToggleGuides')?.addEventListener('click', () => {
      const g = $('monitorSafeGuides');
      if (!g) return;
      const show = g.style.display === 'none';
      g.style.display = show ? 'block' : 'none';
      $('btnToggleGuides').classList.toggle('btn-primary', show);
    });

    $('btnHardRefresh').addEventListener('click', () => hardRefreshStudio(true));
    $('btnExportVideo').addEventListener('click', startVideoExport);
    $('btnCancelExport').addEventListener('click', cancelVideoExport);
    $('btnCancelExportTop')?.addEventListener('click', cancelVideoExport);
    $('btnCancelExportTop')?.addEventListener('click', cancelVideoExport);
    $('btnDuplicateProject').addEventListener('click', async () => {
      const copyName = `${state.project.nama}_copy`;
      $('projectNameInput').value = copyName;
      state.project.nama = copyName;
      await saveProjectNow();
      toast(`Diduplikat ke ${copyName}.json`);
    });

    $('btnResetPose').addEventListener('click', () => applyPreset('neutral'));
    initMonitorDrag();
    document.querySelectorAll('[data-preset]').forEach((btn) => {
      btn.addEventListener('click', () => applyPreset(btn.dataset.preset));
    });

    $('kfTimeInput').addEventListener('change', () => {
      const kf = getSelectedKf();
      if (!kf) return;
      const dur = parseFloat(state.project.durasi_detik) || 15.0;
      kf.waktu = Math.max(0.05, Math.min(dur, parseFloat($('kfTimeInput').value) || 0.05));
      state.project.keyframes.sort((a, b) => a.waktu - b.waktu);
      selectKeyframe(kf.id, true);
      scheduleAutosave();
    });

    $('kfEasingSelect').addEventListener('change', () => {
      const kf = getSelectedKf();
      if (kf) {
        kf.easing = $('kfEasingSelect').value;
        scheduleAutosave();
      }
    });

    $('kfLabelInput').addEventListener('input', () => {
      const kf = getSelectedKf();
      if (kf) {
        kf.label = $('kfLabelInput').value;
        scheduleAutosave();
      }
    });

    $('kfTextInput').addEventListener('input', () => {
      const kf = getSelectedKf();
      if (kf) {
        kf.teks = $('kfTextInput').value;
        renderTimeline();
        scheduleAutosave();
      }
    });

    $('btnGenerateTTS').addEventListener('click', generateTTSForSelected);
    $('btnPlayKeyframeAudio').addEventListener('click', () => {
      const p = $('localAudioPlayer');
      if (p.src) {
        p.currentTime = 0;
        p.play();
      }
    });
    $('btnClearKeyframeText').addEventListener('click', () => {
      const kf = getSelectedKf();
      if (!kf) return;
      kf.teks = '';
      delete kf.audio_file;
      delete kf.audio_durasi;
      $('kfTextInput').value = '';
      selectKeyframe(kf.id, false);
      scheduleAutosave();
    });

    $('btnAddKeyframe').addEventListener('click', addKeyframeAtPlayhead);
    $('btnDeleteKeyframe').addEventListener('click', deleteSelectedKeyframe);

    $('btnPrevKf').addEventListener('click', () => {
      const kfs = state.project.keyframes;
      const idx = kfs.findIndex((k) => k.id === state.selectedKfId);
      if (idx > 0) selectKeyframe(kfs[idx - 1].id, true);
    });
    $('btnNextKf').addEventListener('click', () => {
      const kfs = state.project.keyframes;
      const idx = kfs.findIndex((k) => k.id === state.selectedKfId);
      if (idx >= 0 && idx < kfs.length - 1) selectKeyframe(kfs[idx + 1].id, true);
    });

    $('btnJumpStart').addEventListener('click', () => setPlayhead(0.0, true));
    $('btnPlayPause').addEventListener('click', togglePlayPause);
    $('btnStop').addEventListener('click', () => stopPlayback(true));

    $('timelineZoom').addEventListener('input', () => {
      state.zoomPxPerSec = parseInt($('timelineZoom').value, 10) || 90;
      renderTimeline();
    });

    const scrubFromClientX = (clientX) => {
      const rect = $('timelineCanvasWrap').getBoundingClientRect();
      const x = Math.max(0, clientX - rect.left);
      setPlayhead(x / state.zoomPxPerSec, true);
    };

    $('rulerCanvas').addEventListener('mousedown', (ev) => {
      scrubFromClientX(ev.clientX);
      const onMove = (mv) => scrubFromClientX(mv.clientX);
      const onUp = () => {
        window.removeEventListener('mousemove', onMove);
        window.removeEventListener('mouseup', onUp);
      };
      window.addEventListener('mousemove', onMove);
      window.addEventListener('mouseup', onUp);
    });

    $('motionTrack').addEventListener('click', (ev) => scrubFromClientX(ev.clientX));
    $('audioTrack').addEventListener('click', (ev) => scrubFromClientX(ev.clientX));

    window.addEventListener('keydown', (ev) => {
      if (ev.code === 'Space' && !['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement.tagName)) {
        ev.preventDefault();
        togglePlayPause();
      }
    });
  }

  async function init() {
    const metaRes = await fetch('/api/meta');
    const meta = await metaRes.json();
    state.paramDefs = meta.param_defs || [];
    state.defaultParams = meta.default_params || {};
    updateVtsBadge(meta.vts?.connected, meta.vts?.model_name, meta.vts?.last_error);

    renderSliders();
    bindEvents();
    connectWS();

    await refreshProjectDropdown();
    await refreshExportHistory();
    const firstProj = state.projects[0]?.nama || 'lulu_intro_01';
    await loadProject(firstProj);
    startVtsCameraFeed();
  }

  init();
})();
