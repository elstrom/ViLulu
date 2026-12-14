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
    const ws = new WebSocket(${proto}//${location.host}/ws/live);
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
    if (state.ws && state.ws.readyState === WebSocket.OPEN) {
      state.ws.send(JSON.stringify(payload));
    }
  }

  function updateVtsBadge(connected, modelName, lastError) {
    const badge = $('vtsBadge');
    const detail = $('vtsDetailText');
    if (connected) {
      badge.className = 'pill pill-ok';
      badge.textContent = VTS: Terhubung (${modelName || 'Lulu'});
      detail.textContent = Terhubung ke VTube Studio (${modelName || 'Lulu'}). Streaming parameter aktif pada 35 Hz.;
    } else {
      badge.className = 'pill pill-warn';
      badge.textContent = 'VTS: Terputus';
      detail.textContent = lastError
        ? Menunggu VTube Studio (port 8001): ${lastError}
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
      title.innerHTML = <span>${groupName}</span><span>${items.length}</span>;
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
        rng.id = rng_${p.id};
        rng.min = p.min;
        rng.max = p.max;
        rng.step = p.step;
        rng.value = p.default;

        const num = document.createElement('input');
        num.type = 'number';
        num.id = num_${p.id};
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
        body.appendChild(row);
      });

      box.appendChild(body);
      container.appendChild(box);
    });
  }

  function syncSlidersFromParams(params) {
    state.paramDefs.forEach((p) => {
      const val = params[p.id] !== undefined ? Number(params[p.id]) : p.default;
      const rng = $(rng_${p.id});
      const num = $(num_${p.id});
      if (rng) rng.value = val;
      if (num) num.value = Number(val.toFixed(3));
    });
    updateAvatarRadar(params);
  }

  function updateAvatarRadar(p) {
    const head = (′radarHead′);
consteyeL=('radarHead');
    const eyeL =(′radarHead′);
consteyeL=('radarEyeL');
    const eyeR = (′radarEyeR′);
constmouth=('radarEyeR');
    const mouth =(′radarEyeR′);
constmouth=('radarMouth');
    if (!head) return;
    const tx = (p.FaceAngleX || 0) * 0.35 + (p.ViLuluBodyX || 0) * 0.5;
    const ty = -(p.FaceAngleY || 0) * 0.35 - (p.ViLuluBodyY || 0) * 0.5;
    const rot = (p.FaceAngleZ || 0) * 0.6;
    head.style.transform = translate(${tx}px, ${ty}px) rotate(${rot}deg);

    const openL = Math.max(0.15, p.EyeOpenLeft !== undefined ? p.EyeOpenLeft : 1);
    const openR = Math.max(0.15, p.EyeOpenRight !== undefined ? p.EyeOpenRight : 1);
    const gx = (p.EyeLeftX || 0) * 3;
    const gy = -(p.EyeLeftY || 0) * 3;
    eyeL.style.transform = translate(${gx}px, ${gy}px) scaleY(${openL});
    eyeR.style.transform = translate(${gx}px, ${gy}px) scaleY(${openR});

    const mOpen = p.MouthOpen || 0;
    const mSmile = p.MouthSmile || 0;
    mouth.style.height = ${3 + mOpen * 11}px;
    mouth.style.width = ${10 + mSmile * 8}px;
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
    toast(Preset "${presetKey}" diterapkan ke ${kf.id});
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
        nama: (′projectNameInput′).value.trim()∣∣state.project.nama,
durasidetik:parseFloat(('projectNameInput').value.trim() || state.project.nama,
        durasi_detik: parseFloat((′projectNameInput′).value.trim()∣∣state.project.nama,
durasidetik:parseFloat(('durationInput').value) || 15.0,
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
        (′projectNameInput′).value=state.project.nama;
('projectNameInput').value = state.project.nama;
(′projectNameInput′).value=state.project.nama;
('jsonPathReadout').textContent = input/${state.project.nama}.json;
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
    const sel =$('projectSelect');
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
    const res = await fetch(/api/projects/${encodeURIComponent(nama)});
    if (!res.ok) return;
    state.project = await res.json();
    $('projectNameInput').value = state.project.nama;
    (′durationInput′).value=state.project.durasidetik;
('durationInput').value = state.project.durasi_detik;
(′durationInput′).value=state.project.durasidetik;
('jsonPathReadout').textContent = input/${state.project.nama}.json;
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

    $('activeKfBadge').textContent = Keyframe #${idx + 1} (${kf.id}) @ ${Number(kf.waktu).toFixed(2)}s;
    $('kfCountReadout').textContent = String(kfs.length);
    (′kfTimeInput′).value=kf.waktu;
('kfTimeInput').value = kf.waktu;
(′kfTimeInput′).value=kf.waktu;
('kfTimeInput').disabled = idx === 0 && kf.waktu === 0;
    (′kfEasingSelect′).value=kf.easing∣∣′easeinout′;
('kfEasingSelect').value = kf.easing || 'ease_in_out';
(′kfEasingSelect′).value=kf.easing∣∣′easeinout′;
('kfLabelInput').value = kf.label || '';
    (′kfTextInput′).value=kf.teks∣∣′′;
('kfTextInput').value = kf.teks || '';
(′kfTextInput′).value=kf.teks∣∣′′;
('btnDeleteKeyframe').disabled = idx === 0 && kf.waktu === 0;

    const audioBtn = (′btnPlayKeyframeAudio′);
constplayer=('btnPlayKeyframeAudio');
    const player =(′btnPlayKeyframeAudio′);
constplayer=('localAudioPlayer');
    if (kf.audio_file) {
      const parts = kf.audio_file.split('/');
      const fname = parts[parts.length - 1];
      const url = /api/audio/${encodeURIComponent(state.project.nama)}/${encodeURIComponent(fname)}?v=${Date.now()};
      $('kfAudioMeta').textContent = Audio siap (${Number(kf.audio_durasi || 0).toFixed(2)} dtk);
      audioBtn.disabled = false;
      player.src = url;
    } else {
      $('kfAudioMeta').textContent = 'Belum ada audio';
      audioBtn.disabled = true;
      player.removeAttribute('src');
      player.load();
    }

    syncSlidersFromParams(kf.params);
    sendWS({ type: 'set_params', params: kf.params });
    renderTimeline();
  }

  function setPlayhead(t, scrubVts = true) {
    const dur = parseFloat(state.project.durasi_detik) || 15.0;
    state.playhead = Math.max(0, Math.min(dur, Number(t) || 0));
$('playheadReadout').textContent = ${state.playhead.toFixed(2)}s;
    const px = state.playhead * state.zoomPxPerSec;
    $('playheadLine').style.left = ${px}px;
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
      toast(Keyframe sudah ada pada ${existing.waktu.toFixed(2)}s);
      return;
    }
    const baseKf = getSelectedKf();
    const newId = kf_${Date.now().toString(36).slice(-4)};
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
    toast(Keyframe ditambahkan pada ${newKf.waktu.toFixed(2)}s);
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
    const totalWidth = Math.max((′timelineScroll′).clientWidth,Math.ceil(dur∗zoom)+60);
constwrap=('timelineScroll').clientWidth, Math.ceil(dur * zoom) + 60);
    const wrap =(′timelineScroll′).clientWidth,Math.ceil(dur∗zoom)+60);
constwrap=('timelineCanvasWrap');
    wrap.style.width = ${totalWidth}px;

    const ruler = $('rulerCanvas');
    ruler.width = totalWidth;
    const ctx = ruler.getContext('2d');
    ctx.clearRect(0, 0, totalWidth, 28);
    ctx.fillStyle = '#161619';
    ctx.fillRect(0, 0, totalWidth, 28);
    ctx.strokeStyle = '#3f3f46';
    ctx.fillStyle = '#a1a1aa';
    ctx.font = '10px Consolas, monospace';

    const step = zoom >= 120 ? 0.5 : 1.0;
    for (let s = 0; s <= dur + 0.001; s += step) {
      const x = Math.round(s * zoom) + 0.5;
      const isMajor = Math.abs(s - Math.round(s)) < 0.01;
      ctx.beginPath();
      ctx.moveTo(x, isMajor ? 8 : 16);
      ctx.lineTo(x, 28);
      ctx.stroke();
      if (isMajor) {
        ctx.fillText(${s.toFixed(0)}s, x + 3, 13);
      }
    }

    const motionLane = (′motionTrack′);
constaudioLane=('motionTrack');
    const audioLane =(′motionTrack′);
constaudioLane=('audioTrack');
    motionLane.style.backgroundSize = ${zoom}px 100%;
    audioLane.style.backgroundSize = ${zoom}px 100%;
    motionLane.innerHTML = '';
    audioLane.innerHTML = '';

    (state.project.keyframes || []).forEach((kf, idx) => {
      const leftPx = kf.waktu * zoom;
      const d = document.createElement('div');
      d.className = 'kf-diamond' +
        (kf.id === state.selectedKfId ? ' selected' : '') +
        ((kf.teks || '').trim() ? ' has-speech' : '');
      d.style.left = ${leftPx}px;
      d.title = #${idx + 1} (${kf.waktu.toFixed(2)}s) ${kf.label || ''};

      d.addEventListener('mousedown', (ev) => {
        ev.stopPropagation();
        selectKeyframe(kf.id, true);
        if (idx === 0 && kf.waktu === 0) return;

        const startX = ev.clientX;
        const origTime = kf.waktu;
        const onMove = (mv) => {
          const dx = mv.clientX - startX;
          const nextT = Math.max(0.05, Math.min(dur, origTime + dx / zoom));
          kf.waktu = Math.round(nextT * 20) / 20;
          setPlayhead(kf.waktu, true);
          (′kfTimeInput′).value=kf.waktu;
('kfTimeInput').value = kf.waktu;
(′kfTimeInput′).value=kf.waktu;
('activeKfBadge').textContent = Keyframe #${idx + 1} (${kf.id}) @ ${kf.waktu.toFixed(2)}s;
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
        clip.style.left = ${leftPx}px;
        clip.style.width = ${Math.max(36, clipDur * zoom)}px;
        clip.textContent = teks;
        clip.title = ${kf.audio_file ? 'Audio Siap' : 'Belum Generate TTS'}: ${teks};
        clip.addEventListener('click', (ev) => {
          ev.stopPropagation();
          selectKeyframe(kf.id, true);
        });
        audioLane.appendChild(clip);
      }
    });

    $('playheadLine').style.left = ${state.playhead * zoom}px;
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
          nama:$('projectNameInput').value.trim() || state.project.nama,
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
      toast(Suara & Lip-Sync berhasil dibuat (${data.audio_durasi}s));
    } catch (err) {
      toast(Error TTS: ${err.message});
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

  function bindEvents() {
$('projectSelect').addEventListener('change', (e) => loadProject(e.target.value));
    (′projectNameInput′).addEventListener(′change′,scheduleAutosave);
('projectNameInput').addEventListener('change', scheduleAutosave);
(′projectNameInput′).addEventListener(′change′,scheduleAutosave);
('durationInput').addEventListener('change', () => {
      state.project.durasi_detik = Math.max(2, parseFloat($('durationInput').value) || 15);
      renderTimeline();
      scheduleAutosave();
    });

$('btnNewProject').addEventListener('click', async () => {
      const slug = lulu_scene_${Date.now().toString().slice(-4)};
      (′projectNameInput′).value=slug;
state.project=
nama:slug,
durasidetik:15.0,
fps:30,
keyframes:[
id:′kf000′,
waktu:0.0,
easing:′easeinout′,
params:...state.defaultParams,
teks:′′,
label:′PoseAwal′
]
;
('projectNameInput').value = slug;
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
(′projectNameInput′).value=slug;
state.project=
nama:slug,
durasidetik:15.0,
fps:30,
keyframes:[
id:′kf000′,
waktu:0.0,
easing:′easeinout′,
params:...state.defaultParams,
teks:′′,
label:′PoseAwal′
]
;
('durationInput').value = 15;
      state.selectedKfId = 'kf_000';
      await saveProjectNow();
      selectKeyframe('kf_000', true);
      toast(Skenario baru dibuat: ${slug}.json);
    });

    $('btnDuplicateProject').addEventListener('click', async () => {
      const copyName = ${state.project.nama}_copy;
      $('projectNameInput').value = copyName;
      state.project.nama = copyName;
      await saveProjectNow();
      toast(Diduplikat ke ${copyName}.json);
    });

    $('btnResetPose').addEventListener('click', () => applyPreset('neutral'));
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
        kf.easing =$('kfEasingSelect').value;
        scheduleAutosave();
      }
    });

    $('kfLabelInput').addEventListener('input', () => {
      const kf = getSelectedKf();
      if (kf) {
        kf.label =$('kfLabelInput').value;
        scheduleAutosave();
      }
    });

    $('kfTextInput').addEventListener('input', () => {
      const kf = getSelectedKf();
      if (kf) {
        kf.teks =$('kfTextInput').value;
        renderTimeline();
        scheduleAutosave();
      }
    });

    (′btnGenerateTTS′).addEventListener(′click′,generateTTSForSelected);
('btnGenerateTTS').addEventListener('click', generateTTSForSelected);
(′btnGenerateTTS′).addEventListener(′click′,generateTTSForSelected);
('btnPlayKeyframeAudio').addEventListener('click', () => {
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
    (′btnDeleteKeyframe′).addEventListener(′click′,deleteSelectedKeyframe);

('btnDeleteKeyframe').addEventListener('click', deleteSelectedKeyframe);

(′btnDeleteKeyframe′).addEventListener(′click′,deleteSelectedKeyframe);

('btnPrevKf').addEventListener('click', () => {
      const kfs = state.project.keyframes;
      const idx = kfs.findIndex((k) => k.id === state.selectedKfId);
      if (idx > 0) selectKeyframe(kfs[idx - 1].id, true);
    });
    ('btnNextKf').addEventListener('click', () => {
      const kfs = state.project.keyframes;
      const idx = kfs.findIndex((k) => k.id === state.selectedKfId);
      if (idx >= 0 && idx < kfs.length - 1) selectKeyframe(kfs[idx + 1].id, true);
    });

('btnJumpStart').addEventListener('click', () => setPlayhead(0.0, true));
    (′btnPlayPause′).addEventListener(′click′,togglePlayPause);
('btnPlayPause').addEventListener('click', togglePlayPause);
(′btnPlayPause′).addEventListener(′click′,togglePlayPause);
('btnStop').addEventListener('click', () => stopPlayback(true));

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

    (′motionTrack′).addEventListener(′click′,(ev)=>scrubFromClientX(ev.clientX));
('motionTrack').addEventListener('click', (ev) => scrubFromClientX(ev.clientX));
(′motionTrack′).addEventListener(′click′,(ev)=>scrubFromClientX(ev.clientX));
('audioTrack').addEventListener('click', (ev) => scrubFromClientX(ev.clientX));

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
    const firstProj = state.projects[0]?.nama || 'lulu_intro_01';
    await loadProject(firstProj);
  }

  init();
})();
