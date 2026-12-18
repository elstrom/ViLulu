(() => {
  const btnMute = document.getElementById("btn-mute");
  const btnMuteLabel = document.getElementById("btn-mute-label");
  const btnPause = document.getElementById("btn-pause");
  const btnPauseLabel = document.getElementById("btn-pause-label");
  const btnClearQueue = document.getElementById("btn-clear-queue");

  const broadcastStatePill = document.getElementById("broadcast-state-pill");
  const liveIndicatorDot = document.getElementById("live-indicator-dot");
  const wsConnPill = document.getElementById("ws-conn-pill");
  const teleChats = document.getElementById("tele-chats");
  const teleReplies = document.getElementById("tele-replies");
  const teleQueue = document.getElementById("tele-queue");

  const tabChat = document.getElementById("tab-chat");
  const tabReply = document.getElementById("tab-reply");
  const chatCount = document.getElementById("chat-count");
  const replyCount = document.getElementById("reply-count");
  const chatList = document.getElementById("chat-list");
  const replyList = document.getElementById("reply-list");

  const testChatForm = document.getElementById("test-chat-form");
  const testChatInput = document.getElementById("test-chat-input");
  const btnSendTestChat = document.getElementById("btn-send-test-chat");
  const whisperForm = document.getElementById("whisper-form");
  const whisperInput = document.getElementById("whisper-input");
  const btnSendWhisper = document.getElementById("btn-send-whisper");
  const composerFeedback = document.getElementById("composer-feedback");

  const workbenchTabs = [
    { btn: document.getElementById("workbench-tab-catalog"), pane: document.getElementById("workbench-catalog") },
    { btn: document.getElementById("workbench-tab-faq"), pane: document.getElementById("workbench-faq") },
    { btn: document.getElementById("workbench-tab-persona"), pane: document.getElementById("workbench-persona") },
    { btn: document.getElementById("workbench-tab-tts"), pane: document.getElementById("workbench-tts") },
    { btn: document.getElementById("workbench-tab-record"), pane: document.getElementById("workbench-record") },

  ];

  const ttsSpeedInput = document.getElementById("tts-speed-input");
  const ttsStepsInput = document.getElementById("tts-steps-input");
  const btnSaveTts = document.getElementById("btn-save-tts");
  const ttsStatus = document.getElementById("tts-status");

  const btnRecordAudio = document.getElementById("btn-record-audio");
  const btnStopRecord = document.getElementById("btn-stop-record");
  const audioRecordPreview = document.getElementById("audio-record-preview");
  const btnUploadRecord = document.getElementById("btn-upload-record");
  const recordStatus = document.getElementById("record-status");
  const micSelect = document.getElementById("mic-select");

  let mediaRecorder = null;
  let recordedChunks = [];
  let recordedBlob = null;

  async function populateMics() {
    if (!navigator.mediaDevices || !navigator.mediaDevices.enumerateDevices) return;
    try {
      const devices = await navigator.mediaDevices.enumerateDevices();
      const audioInputs = devices.filter((d) => d.kind === "audioinput");
      if (audioInputs.length > 0) {
        micSelect.innerHTML = "";
        audioInputs.forEach((d, idx) => {
          const opt = document.createElement("option");
          opt.value = d.deviceId;
          opt.textContent = d.label || `Microphone ${idx + 1}`;
          micSelect.appendChild(opt);
        });
      }
    } catch (e) {
      console.warn("Gagal membaca daftar mikrofon:", e);
    }
  }

  const kujiForm = document.getElementById("kuji-import-form");
  const kujiNameInput = document.getElementById("kuji-name-input");
  const btnSearchKuji = document.getElementById("btn-search-kuji");
  const btnToggleManualKuji = document.getElementById("btn-toggle-manual-kuji");
  const kujiManualForm = document.getElementById("kuji-manual-form");
  const manualKujiSeries = document.getElementById("manual-kuji-series");
  const manualKujiPrizes = document.getElementById("manual-kuji-prizes");
  const btnSaveManualKuji = document.getElementById("btn-save-manual-kuji");
  const kujiStatus = document.getElementById("kuji-import-status");
  const kujiPreviewCard = document.getElementById("kuji-preview-card");
  const kujiPreviewImg = document.getElementById("kuji-preview-img");
  const kujiPreviewTitle = document.getElementById("kuji-preview-title");
  const kujiPreviewMeta = document.getElementById("kuji-preview-meta");
  const btnSaveKuji = document.getElementById("btn-save-kuji");

  const catalogCount = document.getElementById("catalog-count");
  const catalogList = document.getElementById("catalog-list");

  const faqAddForm = document.getElementById("faq-add-form");
  const faqQuestionInput = document.getElementById("faq-question-input");
  const faqAnswerInput = document.getElementById("faq-answer-input");
  const faqList = document.getElementById("faq-list");
  const faqStatus = document.getElementById("faq-status");

  const personaPromptInput = document.getElementById("persona-prompt-input");
  const personaFallbackInput = document.getElementById("persona-fallback-input");
  const personaClaimsInput = document.getElementById("persona-claims-input");
  const personaStatus = document.getElementById("persona-status");
  const btnSavePersona = document.getElementById("btn-save-persona");

  let isMuted = false;
  let isPaused = false;
  let pendingKujiPreview = null;
  let faqItems = [];
  const expandedSeries = new Set();

  async function apiPost(url, body) {
    const res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body || {}),
    });
    if (!res.ok) {
      throw new Error(`HTTP ${res.status}`);
    }
    return res.json();
  }

  function createChevronIcon(isOpen) {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("width", "14");
    svg.setAttribute("height", "14");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("fill", "none");
    svg.setAttribute("stroke", "currentColor");
    svg.setAttribute("stroke-width", "2");
    svg.setAttribute("stroke-linecap", "round");
    svg.setAttribute("stroke-linejoin", "round");
    svg.setAttribute("aria-hidden", "true");
    svg.classList.add("chevron-icon");
    if (isOpen) svg.classList.add("is-open");

    const poly = document.createElementNS("http://www.w3.org/2000/svg", "polyline");
    poly.setAttribute("points", "9 18 15 12 9 6");
    svg.appendChild(poly);
    return svg;
  }

  function setActiveChatTab(tab) {
    const panels = { chat: [chatList, document.getElementById("penonton-input")], reply: [replyList], admin: [document.getElementById("admin-list")] };
    const buttons = { chat: tabChat, reply: tabReply, admin: document.getElementById("tab-admin") };
    Object.keys(panels).forEach((key) => {
      const on = key === tab;
      panels[key].forEach((el) => el.classList.toggle("is-hidden", !on));
      buttons[key].classList.toggle("is-active", on);
      buttons[key].setAttribute("aria-selected", String(on));
    });
  }

  tabChat.onclick = () => setActiveChatTab("chat");
  tabReply.onclick = () => setActiveChatTab("reply");
  document.getElementById("tab-admin").onclick = () => setActiveChatTab("admin");

  workbenchTabs.forEach((entry, idx) => {
    entry.btn.onclick = () => {
      workbenchTabs.forEach((other, j) => {
        const active = idx === j;
        other.btn.classList.toggle("is-active", active);
        other.btn.setAttribute("aria-selected", String(active));
        other.pane.classList.toggle("is-hidden", !active);
      });
    };
  });






  // Rekam Konten: dropdown memilih sesi plan (lama atau baru). Sesi yang dipilih jadi sesi aktif.
  const recordSessionSelect = document.getElementById("record-session-select");
  const recordSessionName = document.getElementById("record-session-name");
  const recordPlanList = document.getElementById("record-plan-list");
  const recordPanelStatus = document.getElementById("record-panel-status");

  function setRecordStatus(text) {
    if (recordPanelStatus) recordPanelStatus.textContent = text;
  }

  function selectedRecordSession() {
    const value = recordSessionSelect ? Number(recordSessionSelect.value) : NaN;
    return Number.isInteger(value) && value > 0 ? value : null;
  }

  let lastPlanKey = "";

  async function loadRecordPlan() {
    if (!recordPlanList) return;
    recordPlanList.replaceChildren();
    try {
      const res = await fetch("/api/content/plan", { cache: "no-store" });
      const data = await res.json();
      const items = data.items || [];
      const planKey = data.id + ":" + items.length;
      if (planKey !== lastPlanKey) {
        lastPlanKey = planKey;
        console.log("[PLAN-WEB] plan aktif", data.id, "HTTP", res.status, "item", items.length);
      }
      if (data.id === null || data.id === undefined) {
        setRecordStatus("Belum ada plan.");
        return;
      }
      if (items.length === 0) {
        setRecordStatus("Plan #" + data.id + " masih kosong.");
        return;
      }
      setRecordStatus("Plan #" + data.id + ": " + items.length + " item plan.");
      items.forEach((item) => {
        const card = document.createElement("div");
        card.className = "record-plan-row";
        const head = document.createElement("strong");
        head.textContent = (item.urutan ?? "") + ". " + (item.judul ?? "(tanpa judul)");
        card.appendChild(head);
        const meta = document.createElement("div");
        meta.className = "micro-note";
        meta.textContent = "id " + item.id + " · status " + (item.status ?? "-") + " · v" + (item.version ?? "-");
        card.appendChild(meta);
        if (item.catatan) {
          const note = document.createElement("div");
          note.textContent = item.catatan;
          card.appendChild(note);
        }
        Object.keys(item).forEach((k) => {
          if (["id", "urutan", "judul", "catatan", "status", "version"].includes(k)) return;
          if (item[k] === null || item[k] === "") return;
          const extra = document.createElement("div");
          extra.className = "micro-note";
          extra.textContent = k + ": " + item[k];
          card.appendChild(extra);
        });
        recordPlanList.appendChild(card);
      });
    } catch (err) {
      console.error("[PLAN-WEB] gagal memuat plan", err);
      setRecordStatus("Gagal memuat plan. Periksa server.");
    }
  }

  async function loadRecordSessions() {
    if (!recordSessionSelect) return;
    try {
      const res = await fetch("/api/content/sessions", { cache: "no-store" });
      const data = await res.json();
      recordSessionSelect.replaceChildren();
      (data.sessions || []).forEach((s) => {
        const opt = document.createElement("option");
        opt.value = String(s.id);
        opt.textContent = (s.name ? s.name + " - " : "") + "#" + s.id + " (" + s.status + ") " + (s.started_at || "");
        recordSessionSelect.appendChild(opt);
      });
      const cur = await (await fetch("/api/content/plan", { cache: "no-store" })).json();
      if (cur.id) recordSessionSelect.value = String(cur.id);
      loadRecordPlan();
    } catch (err) {
      setRecordStatus("Gagal memuat daftar plan. Periksa server.");
    }
  }

  async function activateRecordSession(id) {
    await fetch("/api/content/session/" + id + "/activate", { method: "POST" });
    loadRecordPlan();
    if (window.loadAdminHistory) window.loadAdminHistory();
  }

  document.getElementById("workbench-tab-record")?.addEventListener("click", loadRecordSessions);
  window.loadRecordPlan = loadRecordPlan;
  document.getElementById("btn-record-refresh")?.addEventListener("click", loadRecordSessions);
  recordSessionSelect?.addEventListener("change", () => {
    const id = selectedRecordSession();
    if (id !== null) activateRecordSession(id);
  });

  document.getElementById("btn-session-new")?.addEventListener("click", async () => {
    const res = await fetch("/api/content/sessions?name=" + encodeURIComponent("Plan baru"), { method: "POST" });
    const d = await res.json();
    if (!d.ok) return setRecordStatus("Gagal membuat plan baru.");
    await loadRecordSessions();
    if (window.loadAdminHistory) window.loadAdminHistory();
  });

  let isRenamingSession = false;
  let originalSessionName = "";
  let renameSaving = false;

  function exitRenameMode() {
    isRenamingSession = false;
    recordSessionName?.classList.add("is-hidden");
    recordSessionSelect?.classList.remove("is-hidden");
  }

  function enterRenameMode() {
    const id = selectedRecordSession();
    if (id === null) return setRecordStatus("Pilih plan terlebih dahulu.");
    const opt = recordSessionSelect?.options[recordSessionSelect.selectedIndex];
    const currentLabel = opt ? opt.textContent : "";
    originalSessionName = currentLabel.includes(" - #") ? currentLabel.split(" - #")[0] : "";
    isRenamingSession = true;
    if (recordSessionName) {
      recordSessionName.value = originalSessionName;
      recordSessionName.classList.remove("is-hidden");
    }
    recordSessionSelect?.classList.add("is-hidden");
    recordSessionName?.focus();
    recordSessionName?.select();
  }

  async function submitSessionRename() {
    if (!isRenamingSession || renameSaving) return;
    const id = selectedRecordSession();
    const name = ((recordSessionName || {}).value || "").trim();
    if (id === null || !name || name === originalSessionName) {
      exitRenameMode();
      return;
    }
    renameSaving = true;
    try {
      await fetch("/api/content/session/" + id + "/rename?name=" + encodeURIComponent(name), { method: "POST" });
      setRecordStatus("Nama plan disimpan.");
      await loadRecordSessions();
    } finally {
      renameSaving = false;
      exitRenameMode();
    }
  }

  recordSessionSelect?.addEventListener("dblclick", enterRenameMode);

  recordSessionName?.addEventListener("blur", () => {
    submitSessionRename();
  });

  recordSessionName?.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      submitSessionRename();
    } else if (e.key === "Escape") {
      e.preventDefault();
      exitRenameMode();
    }
  });

  document.getElementById("btn-plan-clear")?.addEventListener("click", async () => {
    if (!confirm("Hapus semua item plan ini?")) return;
    const res = await fetch("/api/content/plan/clear", { method: "POST" });
    const d = await res.json();
    setRecordStatus(d.ok ? "Plan dihapus (" + d.deleted + " item)." : "Gagal menghapus plan.");
    loadRecordPlan();
  });

  function updateStatusBadge() {
    if (!broadcastStatePill || !liveIndicatorDot) return;
    broadcastStatePill.classList.remove("is-live", "is-paused", "is-muted");
    liveIndicatorDot.classList.remove("is-paused", "is-muted");
    if (isPaused) {
      broadcastStatePill.textContent = "PAUSED";
      broadcastStatePill.classList.add("is-paused");
      liveIndicatorDot.classList.add("is-paused");
    } else if (isMuted) {
      broadcastStatePill.textContent = "MUTED";
      broadcastStatePill.classList.add("is-muted");
      liveIndicatorDot.classList.add("is-muted");
    } else {
      broadcastStatePill.textContent = "ON AIR";
      broadcastStatePill.classList.add("is-live");
    }
  }  async function loadCatalog() {
    try {
      const res = await fetch("/api/catalog");
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      const products = data.products || [];
      const groups = new Map();
      products.forEach((p) => {
        const series = (p.specs && p.specs.seri) || "Produk Lainnya";
        if (!groups.has(series)) groups.set(series, []);
        groups.get(series).push(p);
      });

      catalogCount.textContent = `${groups.size} seri (${products.length} item)`;
      catalogList.innerHTML = "";

      if (groups.size === 0) {
        const empty = document.createElement("div");
        empty.className = "empty-placeholder";
        empty.textContent = "Katalog produk masih kosong.";
        catalogList.appendChild(empty);
        return;
      }

      groups.forEach((items, series) => {
        const isOpen = expandedSeries.has(series);
        const wrap = document.createElement("div");
        wrap.className = "catalog-group";

        const head = document.createElement("div");
        head.className = "catalog-group-head";

        const titleBtn = document.createElement("button");
        titleBtn.type = "button";
        titleBtn.className = "catalog-series-toggle";
        titleBtn.setAttribute("aria-expanded", String(isOpen));
        titleBtn.appendChild(createChevronIcon(isOpen));

        const titleText = document.createElement("span");
        titleText.textContent = `${series} (${items.length})`;
        titleBtn.appendChild(titleText);

        titleBtn.onclick = () => {
          if (expandedSeries.has(series)) expandedSeries.delete(series);
          else expandedSeries.add(series);
          loadCatalog();
        };

        const delSeriesBtn = document.createElement("button");
        delSeriesBtn.type = "button";
        delSeriesBtn.className = "deck-btn btn-sm btn-ghost-danger";
        delSeriesBtn.textContent = "Hapus Seri";
        delSeriesBtn.onclick = async () => {
          delSeriesBtn.disabled = true;
          try {
            await apiPost("/api/catalog/delete_series", { series });
            expandedSeries.delete(series);
            await loadCatalog();
          } catch (err) {
            kujiStatus.textContent = `Gagal menghapus seri: ${err.message}`;
            delSeriesBtn.disabled = false;
          }
        };

        head.appendChild(titleBtn);
        head.appendChild(delSeriesBtn);
        wrap.appendChild(head);

        if (isOpen) {
          const subList = document.createElement("div");
          subList.className = "catalog-sublist";
          items.forEach((p) => {
            const isSold = Number(p.stock) <= 0;
            const prizeLabel = (p.specs && p.specs.hadiah) || p.name;
            const row = document.createElement("div");
            row.className = `catalog-subitem${isSold ? " is-sold" : ""}`;

            const label = document.createElement("span");
            label.className = "catalog-subitem-label tabular";
            label.textContent = `#${p.etalase_no} ${prizeLabel} — ${isSold ? "SOLD" : "Tersedia"}`;

            const actions = document.createElement("div");
            actions.className = "catalog-subitem-actions";

            const soldBtn = document.createElement("button");
            soldBtn.className = "deck-btn btn-sm deck-btn-secondary";
            soldBtn.type = "button";
            soldBtn.textContent = isSold ? "Restock" : "Sold";
            soldBtn.onclick = async () => {
              soldBtn.disabled = true;
              try {
                await apiPost("/api/catalog/stock", { product_id: p.id, stock: isSold ? 1 : 0 });
                await loadCatalog();
              } catch (err) {
                kujiStatus.textContent = `Gagal memperbarui stok: ${err.message}`;
                soldBtn.disabled = false;
              }
            };

            const delBtn = document.createElement("button");
            delBtn.className = "deck-btn btn-sm btn-ghost-danger";
            delBtn.type = "button";
            delBtn.textContent = "Hapus";
            delBtn.onclick = async () => {
              delBtn.disabled = true;
              try {
                const delRes = await fetch(`/api/catalog/${encodeURIComponent(p.id)}`, { method: "DELETE" });
                if (!delRes.ok) throw new Error(`HTTP ${delRes.status}`);
                await loadCatalog();
              } catch (err) {
                kujiStatus.textContent = `Gagal menghapus item: ${err.message}`;
                delBtn.disabled = false;
              }
            };

            actions.appendChild(soldBtn);
            actions.appendChild(delBtn);
            row.appendChild(label);
            row.appendChild(actions);
            subList.appendChild(row);
          });
          wrap.appendChild(subList);
        }

        catalogList.appendChild(wrap);
      });
    } catch (err) {
      catalogCount.textContent = "Gagal memuat";
      kujiStatus.textContent = `Gagal memuat katalog: ${err.message}`;
    }
  }

  function renderFaqList() {
    faqList.innerHTML = "";
    if (faqItems.length === 0) {
      const empty = document.createElement("div");
      empty.className = "empty-placeholder";
      empty.textContent = "Belum ada FAQ tersimpan.";
      faqList.appendChild(empty);
      return;
    }

    faqItems.forEach((item, idx) => {
      const div = document.createElement("div");
      div.className = "faq-row";

      const head = document.createElement("div");
      head.className = "faq-row-head";

      const qSpan = document.createElement("span");
      qSpan.className = "faq-q";
      qSpan.textContent = item.question || "";

      const delBtn = document.createElement("button");
      delBtn.className = "deck-btn btn-sm btn-ghost-danger";
      delBtn.type = "button";
      delBtn.textContent = "Hapus";
      delBtn.onclick = async () => {
        delBtn.disabled = true;
        faqItems.splice(idx, 1);
        await saveFaqItems();
      };

      const aDiv = document.createElement("div");
      aDiv.className = "faq-a";
      aDiv.textContent = item.answer || "";

      head.appendChild(qSpan);
      head.appendChild(delBtn);
      div.appendChild(head);
      div.appendChild(aDiv);
      faqList.appendChild(div);
    });
  }

  async function saveFaqItems() {
    try {
      const res = await apiPost("/api/settings/faq", faqItems);
      if (res.ok) {
        faqStatus.textContent = `Tersimpan (${res.count} item)`;
        renderFaqList();
      } else {
        faqStatus.textContent = "Gagal menyimpan FAQ.";
      }
    } catch (err) {
      faqStatus.textContent = `Gagal menyimpan FAQ: ${err.message}`;
    }
  }

  async function loadFaqAndPersona() {
    try {
      const [faqResp, perResp, ttsResp] = await Promise.all([
        fetch("/api/settings/faq"),
        fetch("/api/settings/persona"),
        fetch("/api/settings/tts"),
      ]);
      if (!faqResp.ok || !perResp.ok || !ttsResp.ok) throw new Error("Gagal mengambil konfigurasi");
      const [faqRes, perRes, ttsRes] = await Promise.all([faqResp.json(), perResp.json(), ttsResp.json()]);
      faqItems = Array.isArray(faqRes.items) ? faqRes.items : [];
      renderFaqList();
      personaPromptInput.value = perRes.system_prompt || "";
      personaFallbackInput.value = perRes.safe_fallback_text || "";
      personaClaimsInput.value = (perRes.forbidden_claims || []).join("\n");
      ttsSpeedInput.value = String(ttsRes.speed ?? 1.05);
      ttsStepsInput.value = String(ttsRes.nfe_step ?? 16);
    } catch (err) {
      faqStatus.textContent = `Gagal memuat pengaturan: ${err.message}`;
    }
  }  function renderDashboard(data) {
    const st = data.state || {};
    const an = data.analytics || {};

    isMuted = Boolean(st.is_muted);
    isPaused = Boolean(st.is_paused);
    btnMuteLabel.textContent = isMuted ? "Unmute Suara" : "Mute Suara";
    btnPauseLabel.textContent = isPaused ? "Lanjut Live" : "Pause Live";
    updateStatusBadge();

    function formatLocalTime(ts) {
      if (!ts) return "";
      const d = new Date(ts);
      if (Number.isNaN(d.getTime())) return String(ts).slice(11, 19);
      return d.toLocaleTimeString("id-ID", { hour12: false });
    }

    const chats = (an.recent_chats || []).slice().reverse();
    const interactions = (an.recent_interactions || []).slice().reverse();
    const totalChats = Number(an.chats_received || chats.length || 0);
    const qDepth = Number(st.queue_depth ?? st.pending_queue ?? 0);

    chatCount.textContent = String(totalChats);
    replyCount.textContent = String(interactions.length);
    if (teleChats) teleChats.textContent = String(totalChats);
    if (teleReplies) teleReplies.textContent = String(interactions.length);
    if (teleQueue) teleQueue.textContent = String(qDepth);

    chatList.innerHTML = "";
    replyList.innerHTML = "";

    if (chats.length === 0) {
      const emptyChat = document.createElement("div");
      emptyChat.className = "empty-placeholder";
      emptyChat.textContent = "Belum ada chat penonton yang masuk.";
      chatList.appendChild(emptyChat);
    } else {
      chats.forEach((c) => {
        const chatDiv = document.createElement("div");
        chatDiv.className = "feed-row";
        const chatHead = document.createElement("div");
        chatHead.className = "feed-row-head";
        const chatUser = document.createElement("span");
        chatUser.className = "feed-speaker";
        chatUser.textContent = c.username || "Penonton";
        const chatTime = document.createElement("span");
        chatTime.className = "feed-time tabular";
        chatTime.textContent = formatLocalTime(c.timestamp);
        chatHead.appendChild(chatUser);
        chatHead.appendChild(chatTime);
        const chatBody = document.createElement("div");
        chatBody.className = "feed-body";
        chatBody.textContent = c.text || "";
        chatDiv.appendChild(chatHead);
        chatDiv.appendChild(chatBody);
        chatList.appendChild(chatDiv);
      });
    }

    if (interactions.length === 0) {
      const emptyReply = document.createElement("div");
      emptyReply.className = "empty-placeholder";
      emptyReply.textContent = "Belum ada balasan dari Lulu.";
      replyList.appendChild(emptyReply);
      return;
    }

    interactions.forEach((item) => {
      const timeStr = formatLocalTime(item.timestamp);
      const users = (item.usernames || []).join(", ") || "Penonton";

      const repDiv = document.createElement("div");
      repDiv.className = "feed-row";
      const repHead = document.createElement("div");
      repHead.className = "feed-row-head";
      const repSpeaker = document.createElement("span");
      repSpeaker.className = "feed-speaker feed-speaker-lulu";
      repSpeaker.textContent = users === "Lulu" ? "Lulu (Live Monolog)" : `Lulu → ${users}`;
      const repTime = document.createElement("span");
      repTime.className = "feed-time tabular";
      repTime.textContent = timeStr;
      repHead.appendChild(repSpeaker);
      repHead.appendChild(repTime);
      const repBody = document.createElement("div");
      repBody.className = "feed-body";
      repBody.textContent = item.assistant_text || "";
      repDiv.appendChild(repHead);
      repDiv.appendChild(repBody);
      replyList.appendChild(repDiv);
    });
  }

  if (btnClearQueue) {
    btnClearQueue.onclick = async () => {
      btnClearQueue.disabled = true;
      try {
        const res = await apiPost("/api/control/clear_queue", {});
        if (composerFeedback) composerFeedback.textContent = `Antrean dibersihkan (${res.cleared ?? 0} item).`;
        if (teleQueue) teleQueue.textContent = "0";
      } catch (err) {
        if (composerFeedback) composerFeedback.textContent = `Gagal hapus antrean: ${err.message}`;
      } finally {
        btnClearQueue.disabled = false;
      }
    };
  }

  btnMute.onclick = async () => {
    btnMute.disabled = true;
    try {
      const res = await apiPost("/api/control/mute", { muted: !isMuted });
      isMuted = Boolean(res.is_muted);
      btnMuteLabel.textContent = isMuted ? "Unmute Suara" : "Mute Suara";
      updateStatusBadge();
    } catch (err) {
      console.error("Gagal mengubah mute:", err);
    } finally {
      btnMute.disabled = false;
    }
  };

  btnPause.onclick = async () => {
    btnPause.disabled = true;
    try {
      const res = await apiPost("/api/control/pause", { paused: !isPaused });
      isPaused = Boolean(res.is_paused);
      btnPauseLabel.textContent = isPaused ? "Lanjut Live" : "Pause Live";
      if (!isPaused) {
        const ctx = ensureAudioContext();
        if (ctx && ctx.state === "suspended") {
          ctx.resume().catch(() => {});
        }
      }
      updateStatusBadge();
    } catch (err) {
      console.error("Gagal mengubah pause:", err);
    } finally {
      btnPause.disabled = false;
    }
  };

  btnToggleManualKuji.onclick = () => {
    kujiManualForm.classList.toggle("is-hidden");
    if (!kujiManualForm.classList.contains("is-hidden") && kujiNameInput.value.trim() && !manualKujiSeries.value.trim()) {
      manualKujiSeries.value = kujiNameInput.value.trim();
    }
  };

  kujiManualForm.onsubmit = async (e) => {
    e.preventDefault();
    const title = manualKujiSeries.value.trim();
    const prizes = manualKujiPrizes.value
      .split("\n")
      .map((line) => line.trim())
      .filter(Boolean)
      .map((name) => ({ name, image_url: "" }));
    if (!title || prizes.length === 0) {
      kujiStatus.textContent = "Isi nama seri Kuji dan minimal 1 hadiah.";
      return;
    }
    btnSaveManualKuji.disabled = true;
    kujiStatus.textContent = "Menyimpan Kuji manual...";
    try {
      const res = await apiPost("/api/catalog/save_kuji", { title, prizes });
      if (res.ok) {
        kujiStatus.textContent = `Tersimpan ${res.added_count} hadiah manual ke katalog.`;
        manualKujiSeries.value = "";
        manualKujiPrizes.value = "";
        kujiManualForm.classList.add("is-hidden");
        await loadCatalog();
      } else {
        kujiStatus.textContent = "Gagal menyimpan Kuji manual.";
      }
    } catch (err) {
      kujiStatus.textContent = `Gagal menyimpan Kuji manual: ${err.message}`;
    } finally {
      btnSaveManualKuji.disabled = false;
    }
  };  kujiForm.onsubmit = async (e) => {
    e.preventDefault();
    const query = kujiNameInput.value.trim();
    if (!query) return;
    btnSearchKuji.disabled = true;
    kujiStatus.textContent = "Mencari seri Kuji...";
    kujiPreviewCard.classList.add("is-hidden");
    try {
      const res = await apiPost("/api/catalog/search_kuji", { name_or_url: query });
      if (res.ok) {
        pendingKujiPreview = res;
        if (res.cover_image_url) {
          kujiPreviewImg.src = res.cover_image_url;
          kujiPreviewImg.classList.remove("is-hidden");
        } else {
          kujiPreviewImg.removeAttribute("src");
          kujiPreviewImg.classList.add("is-hidden");
        }
        kujiPreviewTitle.textContent = res.title;
        kujiPreviewMeta.textContent = `${(res.prizes || []).length} hadiah ditemukan`;
        kujiPreviewCard.classList.remove("is-hidden");
        kujiStatus.textContent = "Periksa seri Kuji, lalu klik Simpan ke Katalog.";
      } else {
        pendingKujiPreview = null;
        kujiStatus.textContent = `Gagal: ${res.error || "Tidak ditemukan"}`;
      }
    } catch (err) {
      pendingKujiPreview = null;
      kujiStatus.textContent = `Gagal mencari Kuji: ${err.message}`;
    } finally {
      btnSearchKuji.disabled = false;
    }
  };

  btnSaveKuji.onclick = async () => {
    if (!pendingKujiPreview) return;
    btnSaveKuji.disabled = true;
    try {
      const res = await apiPost("/api/catalog/save_kuji", {
        title: pendingKujiPreview.title,
        prizes: pendingKujiPreview.prizes,
      });
      if (res.ok) {
        kujiStatus.textContent = `Tersimpan ${res.added_count} hadiah ke katalog.`;
        kujiPreviewCard.classList.add("is-hidden");
        kujiNameInput.value = "";
        pendingKujiPreview = null;
        await loadCatalog();
      } else {
        kujiStatus.textContent = "Gagal menyimpan ke katalog.";
      }
    } catch (err) {
      kujiStatus.textContent = `Gagal menyimpan: ${err.message}`;
    } finally {
      btnSaveKuji.disabled = false;
    }
  };

  faqAddForm.onsubmit = async (e) => {
    e.preventDefault();
    const q = faqQuestionInput.value.trim();
    const a = faqAnswerInput.value.trim();
    if (!q || !a) return;
    faqItems.push({
      id: `FAQ-${String(faqItems.length + 1).padStart(3, "0")}`,
      question: q,
      keywords: q.toLowerCase().split(/\s+/).filter((w) => w.length > 2),
      answer: a,
    });
    faqQuestionInput.value = "";
    faqAnswerInput.value = "";
    await saveFaqItems();
  };

  btnSavePersona.onclick = async () => {
    btnSavePersona.disabled = true;
    personaStatus.textContent = "Menyimpan persona...";
    try {
      const claims = personaClaimsInput.value.split("\n").map((s) => s.trim()).filter(Boolean);
      const res = await apiPost("/api/settings/persona", {
        system_prompt: personaPromptInput.value,
        safe_fallback_text: personaFallbackInput.value,
        forbidden_claims: claims,
      });
      personaStatus.textContent = res.ok
        ? "Persona & Guardrail tersimpan dan langsung aktif tanpa restart."
        : "Gagal menyimpan Persona.";
    } catch (err) {
      personaStatus.textContent = `Gagal menyimpan Persona: ${err.message}`;
    } finally {
      btnSavePersona.disabled = false;
    }
  };

  btnSaveTts.onclick = async () => {
    btnSaveTts.disabled = true;
    ttsStatus.textContent = "Menyimpan pengaturan suara...";
    try {
      const res = await apiPost("/api/settings/tts", {
        speed: parseFloat(ttsSpeedInput.value) || 1.05,
        nfe_step: parseInt(ttsStepsInput.value, 10) || 16,
        ref_text: "",
      });
      ttsStatus.textContent = res.ok
        ? `F5-TTS (speed ${res.speed}, steps ${res.nfe_step}) tersimpan & langsung aktif.`
        : "Gagal menyimpan pengaturan suara.";
    } catch (err) {
      ttsStatus.textContent = `Gagal menyimpan suara: ${err.message}`;
    } finally {
      btnSaveTts.disabled = false;
    }
  };

  btnRecordAudio.onclick = async () => {
    try {
      const selectedDeviceId = micSelect ? micSelect.value : "";
      const constraints = {
        audio: selectedDeviceId ? { deviceId: { exact: selectedDeviceId } } : true,
      };
      const stream = await navigator.mediaDevices.getUserMedia(constraints);
      await populateMics();
      recordedChunks = [];
      mediaRecorder = new MediaRecorder(stream);
      mediaRecorder.ondataavailable = (e) => {
        if (e.data.size > 0) recordedChunks.push(e.data);
      };
      mediaRecorder.onstop = () => {
        recordedBlob = new Blob(recordedChunks, { type: "audio/webm" });
        audioRecordPreview.src = URL.createObjectURL(recordedBlob);
        audioRecordPreview.classList.remove("is-hidden");
        btnUploadRecord.classList.remove("is-hidden");
        recordStatus.textContent = "Rekaman selesai! Dengarkan preview atau klik Potong & Simpan.";
      };
      mediaRecorder.start();
      btnRecordAudio.classList.add("is-hidden");
      btnStopRecord.classList.remove("is-hidden");
      audioRecordPreview.classList.add("is-hidden");
      btnUploadRecord.classList.add("is-hidden");
      recordStatus.textContent = "Merekam suara... Silakan baca teks di atas!";
    } catch (err) {
      recordStatus.textContent = `Izin mikrofon gagal: ${err.message}`;
    }
  };

  btnStopRecord.onclick = () => {
    if (mediaRecorder && mediaRecorder.state !== "inactive") {
      mediaRecorder.stop();
      mediaRecorder.stream.getTracks().forEach((t) => t.stop());
      btnStopRecord.classList.add("is-hidden");
      btnRecordAudio.classList.remove("is-hidden");
    }
  };

  btnUploadRecord.onclick = async () => {
    if (!recordedBlob) return;
    btnUploadRecord.disabled = true;
    recordStatus.textContent = "Memotong bagian hening & menyimpan sampel...";
    try {
      const formData = new FormData();
      formData.append("audio", recordedBlob, "sample.webm");
      formData.append("ref_text", "Halo semuanya! Selamat datang di live shopping bareng aku, yuk kepoin hadiah keren hari ini!");

      const res = await fetch("/api/settings/tts/upload_sample", {
        method: "POST",
        body: formData,
      });
      let data;
      try {
        data = await res.json();
      } catch (jsonErr) {
        const rawText = await res.text();
        throw new Error(rawText || `Server error HTTP ${res.status}`);
      }
      if (data.ok) {
        recordStatus.textContent = `Berhasil disimpan! Durasi bersih: ${data.duration_seconds}s. F5-TTS langsung memakai suara ini.`;
      } else {
        recordStatus.textContent = `Gagal: ${data.error || "Gagal memproses"}`;
      }
    } catch (err) {
      recordStatus.textContent = `Gagal upload: ${err.message}`;
    } finally {
      btnUploadRecord.disabled = false;
    }
  };

  testChatForm.onsubmit = async (e) => {
    e.preventDefault();
    const text = testChatInput.value.trim();
    if (!text) return;
    btnSendTestChat.disabled = true;
    try {
      await apiPost("/api/tiktok/event", {
        event_type: "chat",
        user_id: "operator_test",
        username: "Tester",
        text,
      });
      testChatInput.value = "";
      if (composerFeedback) composerFeedback.textContent = "Chat simulasi terkirim.";
    } catch (err) {
      if (composerFeedback) composerFeedback.textContent = `Gagal kirim chat: ${err.message}`;
    } finally {
      btnSendTestChat.disabled = false;
    }
  };

  if (whisperForm) {
    whisperForm.onsubmit = async (e) => {
      e.preventDefault();
      const instruction = whisperInput.value.trim();
      if (!instruction) return;
      btnSendWhisper.disabled = true;
      try {
        const res = await apiPost("/api/control/whisper", { instruction, session_id: 0 });
        whisperInput.value = "";
        if (window.loadAdminHistory) window.loadAdminHistory();
        if (composerFeedback) {
          const count = (res.pending_whispers || []).length;
          composerFeedback.textContent = `Arahan dibisikkan ke Lulu (${count} antrean arahan).`;
        }
      } catch (err) {
        if (composerFeedback) composerFeedback.textContent = `Gagal mengirim bisikan: ${err.message}`;
      } finally {
        btnSendWhisper.disabled = false;
      }
    };
  }

  const adminStatusEl = document.getElementById('admin-instruction-status');
  const adminInstructionForm = document.getElementById('admin-instruction-form');
  const adminInstructionInput = document.getElementById('admin-instruction-input');
  const btnSendAdminInstruction = document.getElementById('btn-send-admin-instruction');
  if (adminInstructionForm) {
    adminInstructionForm.onsubmit = async (e) => {
      e.preventDefault();
      const text = adminInstructionInput.value.trim();
      if (!text) return;
      btnSendAdminInstruction.disabled = true;
      try {
        const res = await apiPost('/api/control/whisper', { instruction: '[INSTRUKSI ADMIN] ' + text, session_id: 0 });
        adminInstructionInput.value = '';
        if (composerFeedback) {
          adminStatusEl.textContent = 'Instruksi admin terkirim ke Lulu (' + (res.pending_whispers || []).length + ' antrean).';
        }
      } catch (err) {
        if (composerFeedback) adminStatusEl.textContent = 'Gagal mengirim instruksi admin: ' + err.message;
      } finally {
        btnSendAdminInstruction.disabled = false;
      }
    };
  }

  const sysComponentsList = document.getElementById("sys-components-list");
  const sysStatusNote = document.getElementById("sys-status-note");
  const btnSysStart = document.getElementById("btn-sys-start");
  const btnSysCheck = document.getElementById("btn-sys-check");
  const btnWebLog = document.getElementById("btn-web-log");
  const webLogBuffer = [];
  const WEB_LOG_MAX = 2000;
  ["log", "info", "warn", "error"].forEach(function (level) {
    const orig = console[level].bind(console);
    console[level] = function () {
      try {
        const text = Array.prototype.map.call(arguments, function (a) {
          if (typeof a === "string") return a;
          try { return JSON.stringify(a); } catch (e) { return String(a); }
        }).join(" ");
        webLogBuffer.push(new Date().toISOString() + " [" + level.toUpperCase() + "] " + text);
        if (webLogBuffer.length > WEB_LOG_MAX) webLogBuffer.shift();
      } catch (e) {}
      orig.apply(console, arguments);
    };
  });
  async function sendWebLog() {
    if (!btnWebLog) return;
    btnWebLog.disabled = true;
    try {
      const res = await fetch("/api/web-log", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ lines: webLogBuffer.slice() }) });
      const data = await res.json();
      console.log("[WEB-LOG] web.log ditulis ulang:", data.file, "baris:", data.lines);
      const txt = await (await fetch("/api/web-log", { cache: "no-store" })).text();
      console.log("=== ISI web.log ===\n" + txt);
      btnWebLog.textContent = "LOG OK";
    } catch (err) {
      console.error("[WEB-LOG] gagal kirim log", err);
      btnWebLog.textContent = "LOG gagal";
    } finally {
      btnWebLog.disabled = false;
      setTimeout(function () { btnWebLog.textContent = "LOG"; }, 3000);
    }
  }
  if (btnWebLog) btnWebLog.addEventListener("click", sendWebLog);

  function renderSystemComponents(components) {
    if (!sysComponentsList || !Array.isArray(components)) return;
    sysComponentsList.innerHTML = "";
    components.forEach((comp) => {
      const chip = document.createElement("span");
      chip.className = "sys-chip";
      chip.title = comp.detail || "";
      const dot = document.createElement("span");
      dot.className = "sys-dot " + (comp.running ? "is-on" : "is-off");
      const label = document.createElement("span");
      label.textContent = comp.name || comp.id || "Komponen";
      chip.appendChild(dot);
      chip.appendChild(label);
      sysComponentsList.appendChild(chip);
    });
  }

  function setSysButtonsDisabled(disabled) {
    if (btnSysStart) btnSysStart.disabled = disabled;
    if (btnSysCheck) btnSysCheck.disabled = disabled;
  }

  async function runSystemAction(endpoint, busyText, donePrefix) {
    setSysButtonsDisabled(true);
    if (sysStatusNote) sysStatusNote.textContent = busyText;
    try {
      const isGet = endpoint === "/api/system/status";
      const res = isGet ? await (await fetch(endpoint)).json() : await apiPost(endpoint, {});
      console.log('[sys-status]', endpoint, res);
      if (res && Array.isArray(res.components)) {
        renderSystemComponents(res.components);
        const activeCount = res.components.filter((c) => c.running).length;
        if (sysStatusNote) {
          sysStatusNote.textContent = donePrefix + " (" + activeCount + "/" + res.components.length + " aktif)";
        }
      }
    } catch (err) {
      if (sysStatusNote) sysStatusNote.textContent = "Gagal: " + err.message;
    } finally {
      setSysButtonsDisabled(false);
    }
  }

  if (btnSysStart) btnSysStart.onclick = () => runSystemAction("/api/system/start", "Menyalakan semua komponen...", "Start selesai");
  if (btnSysCheck) btnSysCheck.onclick = () => runSystemAction("/api/system/status", "Memeriksa komponen...", "Status terbarui");

  runSystemAction("/api/system/status", "Memeriksa komponen...", "Status terbarui");
  loadCatalog();

  setInterval(() => runSystemAction('/api/system/status', 'Memeriksa komponen...', 'Status terbarui'), 15000);

  let audioCtx = null;
  let nextAudioTime = 0;
  const DASHBOARD_LOCAL_AUDIO = true;

    var _dbgRecv = 0, _dbgSched = 0;
  window.addEventListener('error', function (e) { clientLog(`JS-ERROR ${e.message} @${e.filename}:${e.lineno}`); });
  window.addEventListener('unhandledrejection', function (e) { clientLog(`PROMISE-REJECT ${String(e.reason)}`); });
  document.addEventListener('visibilitychange', function () { clientLog(`visibility=${document.visibilityState}`); });
  clientLog(`PAGE-LOAD href=${location.href} ua=${navigator.userAgent.slice(0, 90)}`);
  setInterval(function () { clientLog(`HB ctx=${audioCtx ? audioCtx.state : 'x'} vis=${document.visibilityState} pending=${_pcmPending.length} unlockBtn=${!!document.getElementById('audioUnlockBtn')} recv=${_dbgRecv} sched=${_dbgSched} ctxTime=${audioCtx ? audioCtx.currentTime.toFixed(2) : '-'} nextAt=${(Number(nextAudioTime) || 0).toFixed(2)} host=${location.host}`); }, 15000);
  function clientLog(msg) { const line = "[AUDIO-WEB] " + msg; console.log(line); try { fetch("/api/debug/client_log", { method: "POST", headers: { "Content-Type": "text/plain" }, body: line, keepalive: true }).catch(function () {}); } catch (e) {} }
  function ensureAudioContext() {
    if (!audioCtx) {
      const Ctx = window.AudioContext || window.webkitAudioContext;
      if (Ctx) audioCtx = new Ctx();
      clientLog(`AUDIOCTX-NEW state=${audioCtx && audioCtx.state}`);
    }
    if (audioCtx && audioCtx.state === "suspended") {
      audioCtx.resume().catch(() => {});
    }
    return audioCtx;
  }

  document.addEventListener("pointerdown", ensureAudioContext, { passive: true });
  ["click","keydown","touchstart"].forEach(function (ev) { document.addEventListener(ev, ensureAudioContext, { passive: true }); });

  function _schedulePcm(ctx, b64, sampleRate) {
    const bin = atob(b64);
    const len = Math.floor(bin.length / 2);
    if (len === 0) return;
    const buf = ctx.createBuffer(1, len, sampleRate || 24000);
    const ch = buf.getChannelData(0);
    for (let i = 0; i < len; i++) {
      const lo = bin.charCodeAt(i * 2);
      const hi = bin.charCodeAt(i * 2 + 1);
      let s = (hi << 8) | lo;
      if (s >= 0x8000) s -= 0x10000;
      ch[i] = s / 32768;
    }
    const src = ctx.createBufferSource();
    src.buffer = buf;
    src.connect(ctx.destination);
    const now = ctx.currentTime;
    if (nextAudioTime < now) {
      nextAudioTime = now;
    }
    src.start(nextAudioTime);
    _dbgSched++; clientLog(`SCHED dur=${buf.duration.toFixed(2)} start=${nextAudioTime.toFixed(2)} now=${now.toFixed(2)} len=${len} sr=${sampleRate || 24000}`);
    nextAudioTime += buf.duration;
  }

  var _pcmPending = [];
  function _flushPcmPending(ctx) {
    nextAudioTime = ctx.currentTime;
    while (_pcmPending.length) {
      const p = _pcmPending.shift();
      _schedulePcm(ctx, p.b64, p.sr);
    }
  }
  function _showAudioUnlock() {
    if (document.getElementById('audioUnlockBtn')) return;
    const b = document.createElement('button');
    b.id = 'audioUnlockBtn';
    b.textContent = 'Klik untuk aktifkan suara';
    b.style.cssText = 'position:fixed;bottom:16px;right:16px;z-index:9999;padding:12px 18px;border:none;border-radius:10px;background:#6d28d9;color:#fff;font-size:15px;cursor:pointer;box-shadow:0 4px 14px rgba(0,0,0,.35)';
    b.onclick = function () {
      clientLog(`UNLOCK-CLICK`);
      const c = ensureAudioContext();
      if (!c) return;
      c.resume().then(function () {
        _flushPcmPending(c);
        b.remove();
      }).catch(function () {});
    };
    document.body.appendChild(b);
  }
  function playPcmBase64(b64, sampleRate) {
    _dbgRecv++; clientLog('pcm diterima, ctx.state=' + (audioCtx ? audioCtx.state : 'null') + ' bytes_b64=' + (b64 ? b64.length : 0));
    const ctx = ensureAudioContext();
    if (!ctx || !b64) return;
    if (ctx.state !== 'running') {
      _pcmPending.push({ b64: b64, sr: sampleRate });
      if (_pcmPending.length > 8) _pcmPending.shift();
      _showAudioUnlock();
      return;
    }
    if (_pcmPending.length) _flushPcmPending(ctx);
    _schedulePcm(ctx, b64, sampleRate);
  }
  let _planRev = null;
  let _planActive = null;
  function onPlanSignal(msg) {
    if (msg.plan_rev === undefined) return;
    if (_planRev === null) {
      _planRev = msg.plan_rev;
      _planActive = msg.plan_active;
      return;
    }
    if (msg.plan_rev !== _planRev || msg.plan_active !== _planActive) {
      _planRev = msg.plan_rev;
      _planActive = msg.plan_active;
      if (window.loadRecordPlan) window.loadRecordPlan();
    }
  }
  function connectWS() {
    const proto = location.protocol === "https:" ? "wss:" : "ws:";
    const ws = new WebSocket(`${proto}//${location.host}/ws/dashboard`);
    ws.onopen = () => {
      if (wsConnPill) {
        wsConnPill.textContent = "WS Terhubung";
        wsConnPill.classList.add("is-online");
      }
    };
    ws.onmessage = (evt) => {
      try {
        const msg = JSON.parse(evt.data);
        if (msg.type === "dashboard_state") {
          renderDashboard(msg);
          onPlanSignal(msg);
        } else if (msg.type === "audio_pcm") {
          if (DASHBOARD_LOCAL_AUDIO) playPcmBase64(msg.pcm_b64, msg.sample_rate);
        }
      } catch (err) {
        console.error("Dashboard WS parse error:", err);
      }
    };
    ws.onclose = () => {
      if (wsConnPill) {
        wsConnPill.textContent = "Menyambung ulang…";
        wsConnPill.classList.remove("is-online");
      }
      setTimeout(connectWS, 1500);
    };
  }

  loadCatalog();
  loadFaqAndPersona();
  populateMics();
  connectWS();
})();
