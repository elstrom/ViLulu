(function () {
  function loadAdminHistory() {
    var box = document.getElementById("admin-history");
    if (!box) return;
    fetch("/api/admin/history?limit=50", { cache: "no-store" })
      .then(function (r) { return r.json(); })
      .then(function (data) {
        var items = (data && data.items) || [];
        box.innerHTML = "";
        if (items.length === 0) { box.innerHTML = '<div class="empty-placeholder">Belum ada riwayat chat admin.</div>'; return; }
        items.forEach(function (it) {
          var row = document.createElement("div");
          row.className = "feed-row";
          var t = document.createElement("span");
          t.className = "feed-time tabular";
          t.textContent = new Date(it.ts * 1000).toLocaleString("id-ID");
          var m = document.createElement("div");
          m.textContent = it.message;
          row.appendChild(t); row.appendChild(m); box.appendChild(row);
        });
      })
      .catch(function () { box.textContent = "Gagal memuat riwayat admin."; });
  }
  function buildAdminPanel() {
    var list = document.getElementById("admin-list");
    var box = document.getElementById("admin-history");
    if (!list || !box || document.getElementById("admin-chat-form")) return;
    var form = document.createElement("form");
    form.id = "admin-chat-form";
    form.className = "composer-form";
    form.innerHTML = '<input id="admin-token-input" type="password" placeholder="Token admin" /><input id="admin-chat-input" type="text" placeholder="Chat admin untuk Lulu" autocomplete="off" /><button id="btn-send-admin-chat" class="deck-btn deck-btn-primary" type="submit">Kirim Chat Admin</button><span id="admin-chat-feedback" class="micro-note"></span>';
    list.insertBefore(form, list.firstChild);
    list.insertBefore(box, form.nextSibling);
    var tok = document.getElementById("admin-token-input");
    tok.value = sessionStorage.getItem("vilulu_admin_token") || "";
    form.onsubmit = function (e) {
      e.preventDefault();
      var msgEl = document.getElementById("admin-chat-input");
      var fb = document.getElementById("admin-chat-feedback");
      var text = msgEl.value.trim();
      var token = tok.value.trim();
      if (!text || !token) { fb.textContent = "Isi token dan pesan."; return; }
      sessionStorage.setItem("vilulu_admin_token", token);
      fetch("/api/admin/chat", { method: "POST", headers: { "Content-Type": "application/json", "x-admin-token": token }, body: JSON.stringify({ message: text }) })
        .then(function (r) {
          if (!r.ok) { fb.textContent = "Gagal: HTTP " + r.status; return; }
          msgEl.value = ""; fb.textContent = "Terkirim."; loadAdminHistory();
        })
        .catch(function (err) { fb.textContent = "Gagal kirim: " + err.message; });
    };
  }
  buildAdminPanel();
  var tabAdmin = document.getElementById("tab-admin");
  if (tabAdmin) tabAdmin.addEventListener("click", function () { buildAdminPanel(); loadAdminHistory(); });
})();(function () {
  function ensureVtsBox() {
    var avatar = document.querySelector(".avatar-panel");
    if (!avatar || document.getElementById("vts-live-img")) return;
    var img = document.createElement("img");
    img.id = "vts-live-img";
    img.alt = "Kamera VTube Studio (virtual cam)";
    img.style.cssText = "width:100%;height:360px;object-fit:contain;border-radius:12px;background:#111";
    avatar.innerHTML = "";
    var label = document.createElement("div");
    label.textContent = "Sumber: kamera virtual VTube Studio";
    label.style.cssText = "font-size:12px;opacity:.7;margin:4px 0";
    avatar.appendChild(label);
    avatar.appendChild(img);
    img.src = "/api/vts_stream.mjpg";
  }
  ensureVtsBox();
})();