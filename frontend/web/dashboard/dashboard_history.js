(function () {
  function ensureHistoryBox() {
    var list = document.getElementById("admin-list");
    if (!list) return null;
    var box = document.getElementById("admin-history");
    if (!box) {
      box = document.createElement("div");
      box.id = "admin-history";
      box.className = "log-viewport";
      box.style.cssText = "max-height:180px;overflow:auto;margin-bottom:8px";
      list.insertBefore(box, list.firstChild);
    }
    return box;
  }
  function loadAdminHistory() {
    var box = ensureHistoryBox();
    if (!box) return;
    var sid = "0";
    fetch("/api/admin/history?limit=50&session_id=" + encodeURIComponent(sid), { cache: "no-store" })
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
  function ensureVisionButtons() {
    var list = document.getElementById("admin-list");
    if (!list || document.getElementById("vision-toggle-row")) return;
    var row = document.createElement("div");
    row.id = "vision-toggle-row";
    row.style.cssText = "display:flex;align-items:center;gap:8px;margin-bottom:8px;width:100%;min-width:0;box-sizing:border-box";
    row.innerHTML = '<button id="btn-vision" class="deck-btn deck-btn-secondary" type="button" style="flex-shrink:0">OnV</button><select id="camera-select" class="deck-btn deck-btn-secondary" style="flex:1;min-width:0;max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap"><option value="">Pilih kamera</option></select>';
    list.insertBefore(row, list.firstChild);
    var btnVision = document.getElementById("btn-vision");
    if (btnVision) btnVision.addEventListener("click", toggleVision);
    setVisionButton();
    syncVisionState();
  }
  var visionOn = false;
  function setVisionButton() {
    var b = document.getElementById("btn-vision");
    if (b) {
      b.textContent = visionOn ? "OnV" : "OfV";
      b.style.background = "#d1d5db";
      b.style.color = "#1f2937";
      b.style.borderColor = "#cbd5e1";
    }
    var dot = document.getElementById("vision-status-dot");
    if (dot) {
      dot.style.background = visionOn ? "#27ae60" : "#c0392b";
      dot.style.boxShadow = visionOn ? "0 0 6px rgba(39,174,96,0.7)" : "0 0 6px rgba(192,57,43,0.6)";
      dot.title = visionOn ? "Vision ON" : "Vision OFF";
      dot.setAttribute("aria-label", visionOn ? "Vision ON" : "Vision OFF");
    }
  }
  function postVisionState(on) {
    fetch("/api/vision/state", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ on: on }) }).catch(function () {});
  }
  function syncVisionState() {
    fetch("/api/vision/state", { cache: "no-store" })
      .then(function (r) { return r.json(); })
      .then(function (d) { visionOn = !!(d && d.vision_on); setVisionButton(); })
      .catch(function () {});
  }
  function toggleVision() {
    visionOn = !visionOn;
    setVisionButton();
    postVisionState(visionOn);
    if (visionOn) takeSnapshot();
  }
  function takeSnapshot() {
    var btn = document.getElementById("btn-snapshot");
    if (btn) { btn.disabled = true; btn.textContent = "Memotret..."; }
    fetch("/api/camera/snapshot", { method: "POST" })
      .then(function (r) {
        return r.json().then(function (d) {
          if (!r.ok) throw new Error(d.detail || ("HTTP " + r.status));
          return d;
        });
      })
      .then(function (d) {
        if (btn) { btn.textContent = "Tersimpan"; btn.title = d.file || ""; }
      })
      .catch(function (err) {
        if (btn) { btn.textContent = "Gagal"; btn.title = err.message; }
      })
      .then(function () {
        if (btn) {
          btn.disabled = false;
          setTimeout(function () { btn.textContent = "Foto"; }, 4000);
        }
      });
  }
  function loadCameras() {
    var sel = document.getElementById("camera-select");
    if (!sel) return;
    fetch("/api/cameras", { cache: "no-store" })
      .then(function (r) { return r.json(); })
      .then(function (data) {
        var cams = (data && data.cameras) || [];
        sel.innerHTML = "";
        var ph = document.createElement("option");
        ph.value = "";
        ph.textContent = cams.length ? "Pilih kamera" : "Tidak ada kamera";
        sel.appendChild(ph);
        cams.forEach(function (name) {
          var o = document.createElement("option");
          o.value = name; o.textContent = name; sel.appendChild(o);
        });
        var saved = localStorage.getItem("vilulu_camera") || "";
        if (saved && cams.indexOf(saved) !== -1) {
          sel.value = saved;
        } else {
          localStorage.removeItem("vilulu_camera");
          sel.value = "";
        }
        sel.onchange = function () { localStorage.setItem("vilulu_camera", sel.value); };
      })
      .catch(function () { sel.innerHTML = '<option value="">Gagal memuat kamera</option>'; });
  }
  window.loadAdminHistory = loadAdminHistory;
  ensureVisionButtons();
  loadCameras();
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", loadAdminHistory);
  } else {
    loadAdminHistory();
  }
  var tabAdmin = document.getElementById("tab-admin");
  if (tabAdmin) tabAdmin.addEventListener("click", loadAdminHistory);
})();(function () {
  function ensureVtsBox() {
    var avatar = document.querySelector(".avatar-panel");
    if (!avatar || document.getElementById("vts-live-img")) return;
    var img = document.createElement("img");
    img.id = "vts-live-img";
    img.alt = "Kamera VTube Studio (virtual cam)";
    img.style.cssText = "width:100%;height:360px;object-fit:contain;border-radius:12px;background:#111";
    var keepBox = avatar.querySelector("#exBox"); avatar.innerHTML = "";
    var label = document.createElement("div");
    label.textContent = "Sumber: kamera virtual VTube Studio";
    label.style.cssText = "font-size:12px;opacity:.7;margin:4px 0";
    avatar.appendChild(label);
    avatar.appendChild(img); if (keepBox) avatar.appendChild(keepBox);
    img.src = "/api/vts_stream.mjpg";
  }
  ensureVtsBox();
})();