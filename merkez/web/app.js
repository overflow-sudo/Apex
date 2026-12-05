/* APEX Control Center — web paneli. Derleme adımı yok, ES5 (eski Android Chrome): ok fonksiyonu, template literal,
   ?. ve ?? yok. Sunucu: /api/* (oturum çerezi + X-CSRF-Token), canlı olaylar: /api/events (SSE). */
(function () {
  "use strict";

  var S = {
    user: null, csrf: null, setup: false, version: "",
    devices: [], dev: null, catalog: null, finance: null, quick: [], profiles: [],
    view: "overview", cmds: {}, hist: {}, histRange: 60, offset: 0,
    pairing: null, editQuick: false, activity: null, settings: null, modal: null, displayUntil: 0, profileForm: null
  };
  var VIEWS = [
    ["overview", "Genel Bakış", "bolt"], ["devices", "Cihazlar", "desktop"], ["audio", "Ses", "volume"],
    ["displays", "Ekranlar", "monitor"], ["performance", "Performans", "chip"], ["media", "Medya", "music"],
    ["profiles", "Profiller", "tune"], ["apps", "Uygulamalar", "layers"], ["integrations", "Entegrasyonlar", "link"],
    ["activity", "Etkinlik", "list"], ["settings", "Ayarlar", "sliders"]
  ];
  var ICONS = {
    bolt: '<path d="M13 2 4 14h7l-1 8 9-12h-7z"/>',
    gamepad: '<path d="M7 7h10a5 5 0 0 1 5 5v1.5a3.5 3.5 0 0 1-6.3 2.1L14.5 14h-5l-1.2 1.6A3.5 3.5 0 0 1 2 13.5V12a5 5 0 0 1 5-5z"/><path d="M7.5 9.5v4M5.5 11.5h4"/>',
    desktop: '<rect x="2" y="4" width="20" height="13" rx="1"/><path d="M8 21h8M12 17v4"/>',
    monitor: '<rect x="2" y="4" width="20" height="13"/><path d="M8 21h8M12 17v4"/>',
    music: '<path d="M9 18V5l11-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="17" cy="16" r="3"/>',
    volume: '<path d="M11 5 6 9H2v6h4l5 4z"/><path d="M15.5 8.5a5 5 0 0 1 0 7M18.5 5.5a9.5 9.5 0 0 1 0 13"/>',
    mute: '<path d="M11 5 6 9H2v6h4l5 4z"/><path d="M16 9l6 6M22 9l-6 6"/>',
    headphones: '<path d="M3 18v-6a9 9 0 0 1 18 0v6"/><path d="M21 19a2 2 0 0 1-2 2h-2v-7h4zM3 19a2 2 0 0 0 2 2h2v-7H3z"/>',
    mic: '<rect x="9" y="2" width="6" height="12" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v4M8 22h8"/>',
    micoff: '<rect x="9" y="2" width="6" height="12" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v4M8 22h8M3 3l18 18"/>',
    power: '<path d="M12 2v10"/><path d="M18.4 6.6a9 9 0 1 1-12.8 0"/>',
    chip: '<rect x="6" y="6" width="12" height="12"/><rect x="9.5" y="9.5" width="5" height="5"/><path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4"/>',
    temp: '<path d="M14 14.8V4a2 2 0 0 0-4 0v10.8a4 4 0 1 0 4 0z"/><path d="M12 9v8"/>',
    play: '<path d="M7 4.5v15l12-7.5z" fill="currentColor"/>',
    pause: '<path d="M7 4h3.5v16H7zM13.5 4H17v16h-3.5z" fill="currentColor" stroke="none"/>',
    next: '<path d="M5 5l10 7-10 7z" fill="currentColor"/><path d="M18.5 5v14"/>',
    prev: '<path d="M19 5L9 12l10 7z" fill="currentColor"/><path d="M5.5 5v14"/>',
    pulse: '<path d="M3 12h4l2.5-6 4 12L16 12h5"/>',
    sliders: '<path d="M4 6h9M17 6h3M4 12h3M11 12h9M4 18h11M19 18h1"/><circle cx="15" cy="6" r="2"/><circle cx="9" cy="12" r="2"/><circle cx="17" cy="18" r="2"/>',
    tune: '<path d="M3 6h11M18 6h3M3 12h4M11 12h10M3 18h13M20 18h1"/><circle cx="16" cy="6" r="2"/><circle cx="9" cy="12" r="2"/><circle cx="18" cy="18" r="2"/>',
    layers: '<path d="M12 3 2 8l10 5 10-5z"/><path d="M2 13l10 5 10-5"/>',
    link: '<path d="M10 14a4.5 4.5 0 0 0 6.4 0l3-3a4.5 4.5 0 0 0-6.4-6.4l-1 1"/><path d="M14 10a4.5 4.5 0 0 0-6.4 0l-3 3a4.5 4.5 0 0 0 6.4 6.4l1-1"/>',
    list: '<path d="M8 6h13M8 12h13M8 18h13M3.5 6h.01M3.5 12h.01M3.5 18h.01" stroke-width="2"/>',
    lock: '<rect x="4" y="10" width="16" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/>',
    moon: '<path d="M20 14.5A8.5 8.5 0 1 1 9.5 4a7 7 0 0 0 10.5 10.5z"/>',
    refresh: '<path d="M21 12a9 9 0 1 1-2.6-6.4L21 8"/><path d="M21 3v5h-5"/>',
    check: '<path d="M4.5 12.5l5 5L20 7"/>', close: '<path d="M6 6l12 12M18 6L6 18"/>',
    plus: '<path d="M12 5v14M5 12h14"/>', battery: '<rect x="2" y="7" width="17" height="10" rx="1"/><path d="M22 10.5v3"/>',
    palette: '<path d="M12 3a9 9 0 1 0 0 18c1.1 0 1.6-.8 1.6-1.6 0-.5-.2-.8-.5-1.2-.3-.4-.5-.7-.5-1.2 0-.9.7-1.6 1.6-1.6H16a5 5 0 0 0 5-5C21 6.6 17 3 12 3z"/>',
    keyboard: '<rect x="2" y="6" width="20" height="12" rx="1"/><path d="M8.5 14.5h7"/>',
    wake: '<path d="M12 2v6"/><path d="M5 9a8 8 0 1 0 14 0"/><path d="M12 13l3 3"/>',
    up: '<path d="M6 15l6-6 6 6"/>', down: '<path d="M6 9l6 6 6-6"/>', trash: '<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"/>',
    finance: '<path d="M3 17l5-5 4 4 8-8"/><path d="M15 8h5v5"/>'
  };

  // ================= yardımcılar =================
  function icon(n) { return '<svg class="i" viewBox="0 0 24 24">' + (ICONS[n] || ICONS.bolt) + "</svg>"; }
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
  function $(id) { return document.getElementById(id); }
  function now() { return Date.now() / 1000; }
  function isNum(v) { return typeof v === "number" && isFinite(v); }
  function dec(v, d) { return v.toFixed(d).replace(".", ","); }
  function fmtBytes(b) {
    if (!isNum(b)) return "—";
    var u = ["B", "KB", "MB", "GB", "TB"], i = 0;
    while (b >= 1024 && i < u.length - 1) { b /= 1024; i++; }
    return dec(b, b >= 100 || i === 0 ? 0 : 1) + " " + u[i];
  }
  function fmtRate(b) { return isNum(b) ? fmtBytes(b) + "/sn" : "—"; }
  function fmtDur(s) {
    if (!isNum(s)) return "—";
    var m = Math.floor(s / 60), d = Math.floor(m / 1440), h = Math.floor(m / 60) % 24;
    return d ? d + " gün " + h + " sa" : h ? h + " sa " + (m % 60) + " dk" : (m % 60) + " dk";
  }
  function ago(ts) {
    if (!isNum(ts)) return "hiç";
    var s = now() - S.offset - ts;
    if (s < 45) return "az önce";
    if (s < 3600) return Math.round(s / 60) + " dk önce";
    if (s < 86400) return Math.round(s / 3600) + " sa önce";
    var d = new Date(ts * 1000);
    return d.toLocaleDateString("tr-TR") + " " + d.toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit" });
  }
  function clock(ts) { return new Date(ts * 1000).toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit", second: "2-digit" }); }
  function money(v, para) {
    if (!isNum(v)) return "—";
    var s = Math.round(Math.abs(v)).toString().replace(/\B(?=(\d{3})+(?!\d))/g, ".");
    return (v < 0 ? "-" : "") + (para === "TRY" || !para ? "₺" + s : s + " " + para);
  }
  function pct(v, sign) { return isNum(v) ? (sign && v > 0 ? "+" : "") + "%" + dec(v * 100, 2) : "—"; }
  function dev() { for (var i = 0; i < S.devices.length; i++) if (S.devices[i].id === S.dev) return S.devices[i]; return null; }
  function st() { var d = dev(); return (d && d.state) || {}; }
  function tel() { var d = dev(); return d && d.telemetry; }
  function supports(name) {
    var d = dev();
    if (!d) return false;
    if (S.catalog && S.catalog.commands[name] && S.catalog.commands[name].server) return true;
    return d.online && d.commands.indexOf(name) >= 0;
  }

  // ================= API =================
  function api(method, path, body) {
    var opt = { method: method, credentials: "same-origin", headers: { "X-CSRF-Token": S.csrf || "" } };
    if (body !== undefined) { opt.headers["Content-Type"] = "application/json"; opt.body = JSON.stringify(body); }
    return fetch(path, opt).then(function (r) {
      return r.json().then(function (d) { d._status = r.status; return d; }, function () { return { ok: false, error: "HTTP " + r.status, _status: r.status }; });
    }, function () { return { ok: false, error: "Sunucuya ulaşılamadı", _status: 0 }; }).then(function (d) {
      if (d._status === 401 && S.user && path !== "/api/login") { S.user = null; closeEvents(); render(); }
      return d;
    });
  }

  // ================= canlı olaylar (SSE) =================
  var es = null, esRetry = null;
  function openEvents() {
    if (es || !window.EventSource) return;
    es = new EventSource("/api/events");
    es.onmessage = function (e) { try { onEvent(JSON.parse(e.data)); } catch (x) { } };
    es.onerror = function () {
      if (es && es.readyState === 2) { es = null; clearTimeout(esRetry); esRetry = setTimeout(function () { if (S.user) { openEvents(); refresh(); } }, 4000); }
    };
  }
  function closeEvents() { if (es) { es.close(); es = null; } }

  function upsertDevice(d) {
    if (!d) return;
    for (var i = 0; i < S.devices.length; i++) {
      if (S.devices[i].id === d.id) {
        var keep = S.devices[i];
        d.state = d.state || keep.state; d.telemetry = d.telemetry || keep.telemetry;
        S.devices[i] = d; return;
      }
    }
    S.devices.push(d);
    if (!S.dev) S.dev = d.id;
  }
  function onEvent(ev) {
    var k = ev.kind, d = ev.data, i;
    if (k === "device") { upsertDevice(d); schedule(); }
    else if (k === "device_deleted") { S.devices = S.devices.filter(function (x) { return x.id !== d.id; }); if (S.dev === d.id) S.dev = S.devices.length ? S.devices[0].id : null; schedule(); }
    else if (k === "state") { for (i = 0; i < S.devices.length; i++) if (S.devices[i].id === d.device_id) { S.devices[i].state = d.state; S.devices[i].last_seen = now(); } schedule(); }
    else if (k === "telemetry") {
      for (i = 0; i < S.devices.length; i++) if (S.devices[i].id === d.device_id) S.devices[i].telemetry = d.telemetry;
      if (d.device_id === S.dev && S.hist[S.dev]) pushHist(d.telemetry);
      if (S.view === "overview" || S.view === "performance") schedule();
    }
    else if (k === "command") { onCommand(d); }
  }

  // ================= komutlar =================
  function onCommand(c) {
    S.cmds[c.id] = c;
    if (c.status === "completed" && c.result && c.result.needs_confirm) S.displayUntil = now() + (c.result.revert_in || 20);
    if ((c.name === "display.confirm" || c.name === "display.revert" || c.name === "display.all") && c.status === "completed") S.displayUntil = 0;
    toasts();
    schedule();
  }
  function busy(name) {
    for (var id in S.cmds) { var c = S.cmds[id]; if (c.name === name && c.device_id === S.dev && ["pending", "sent", "acknowledged", "running"].indexOf(c.status) >= 0) return true; }
    return false;
  }
  function send(name, params, confirmed) {
    var spec = S.catalog && S.catalog.commands[name];
    if (spec && spec.confirm && !confirmed) {
      S.modal = { title: spec.title, text: confirmText(name), ok: spec.title, danger: spec.risk === "power",
        run: function () { send(name, params, true); } };
      return renderModal();
    }
    var d = dev();
    if (!d) return;
    api("POST", "/api/devices/" + d.id + "/commands", { name: name, params: params || {}, confirm: !!confirmed }).then(function (r) {
      if (r.command) onCommand(r.command);
      else toast(r.error || "Komut gönderilemedi", "failed");
    });
  }
  function confirmText(name) {
    var n = (dev() || {}).name || "Bilgisayar";
    return { "power.shutdown": n + " kapatılacak. Kaydedilmemiş işler kaybolabilir.",
      "power.restart": n + " yeniden başlatılacak. Kaydedilmemiş işler kaybolabilir.",
      "power.sleep": n + " uyku moduna alınacak.", "app.close": "Uygulamaya kapanma isteği gönderilecek." }[name] || "Emin misin?";
  }

  // ================= bildirimler =================
  var toastBox = null, plainToasts = [];
  function toast(text, cls) { plainToasts.push({ text: text, cls: cls || "", at: now() }); toasts(); setTimeout(toasts, 6200); }
  function toasts() {
    if (!toastBox) { toastBox = document.createElement("div"); toastBox.id = "toasts"; document.body.appendChild(toastBox); }
    var t = now(), html = "", list = [], id;
    for (id in S.cmds) list.push(S.cmds[id]);
    list.sort(function (a, b) { return a.created - b.created; });
    list.forEach(function (c) {
      var fin = ["completed", "failed", "timeout", "rejected"].indexOf(c.status) >= 0;
      var age = t - S.offset - (c.finished || c.created);
      if (fin && age > 6) return;
      html += '<div class="toast ' + esc(c.status) + '"><span class="st">' + esc(c.label) + "</span><b>" + esc(c.title) + "</b>" +
        (c.error ? '<div class="small dim">' + esc(c.error) + "</div>" : "") + (c.status === "completed" ? resultNote(c) : "") + "</div>";
    });
    plainToasts = plainToasts.filter(function (x) { return t - x.at < 6; });
    plainToasts.forEach(function (x) { html += '<div class="toast ' + esc(x.cls) + '">' + esc(x.text) + "</div>"; });
    toastBox.innerHTML = html;
  }
  function resultNote(c) {
    var r = c.result || {};
    if (r.message) return '<div class="small dim">' + esc(r.message) + "</div>";
    if (r.note) return '<div class="small dim">' + esc(r.note) + "</div>";
    if (r.checks) return '<div class="small dim">' + r.checks.map(function (x) { return (x.ok ? "✓ " : "✗ ") + esc(x.item); }).join(" · ") + "</div>";
    return "";
  }

  // ================= çizim =================
  var timer = null;
  function schedule() { if (!timer) timer = setTimeout(function () { timer = null; renderMain(); }, 200); }
  function holding() {
    var a = document.activeElement;
    return a && /^(INPUT|SELECT|TEXTAREA)$/.test(a.tagName) && a.type !== "range" || S.dragging;
  }
  function post(root) {
    var els = root.querySelectorAll("[data-w]"), i;
    for (i = 0; i < els.length; i++) els[i].style.width = Math.max(0, Math.min(100, +els[i].getAttribute("data-w"))) + "%";
    els = root.querySelectorAll("[data-bg]");
    for (i = 0; i < els.length; i++) els[i].style.backgroundImage = "url('" + els[i].getAttribute("data-bg") + "')";
  }

  function render() {
    var app = $("app");
    if (!S.user) { app.innerHTML = S.setup ? setupView() : loginView(); return; }
    var nav = VIEWS.map(function (v) {
      return '<button class="nav' + (S.view === v[0] ? " on" : "") + '" data-view="' + v[0] + '">' + icon(v[2]) + "<span>" + esc(v[1]) + "</span></button>";
    }).join("");
    app.innerHTML = '<div class="shell"><nav class="rail"><div class="brand">APEX</div>' + nav + '</nav><div class="main">' +
      '<div class="top" id="top"></div><div class="content" id="content"></div></div></div>';
    renderMain();
  }
  function renderMain() {
    if (!S.user || !$("content")) return;
    if (holding()) { schedule(); return; }
    $("top").innerHTML = topBar();
    var c = $("content"), y = c.scrollTop, fn = VIEW_FN[S.view] || overview;
    c.innerHTML = displayBar() + fn();
    c.scrollTop = y;
    post(c);
  }
  function topBar() {
    var v = VIEWS.filter(function (x) { return x[0] === S.view; })[0] || VIEWS[0], d = dev(), sel = "";
    if (S.devices.length > 1) {
      sel = '<select id="devsel">' + S.devices.map(function (x) { return '<option value="' + esc(x.id) + '"' + (x.id === S.dev ? " selected" : "") + ">" + esc(x.name) + (x.mock ? " (mock)" : "") + "</option>"; }).join("") + "</select>";
    }
    var pill = !d ? '<span class="pill">Cihaz yok</span>' : d.online ? '<span class="pill ok"><span class="dot ok"></span>' + esc(d.name) + " · çevrimiçi</span>"
      : '<span class="pill bad"><span class="dot bad"></span>' + esc(d.name) + " · çevrimdışı</span>";
    return "<h1>" + esc(v[1]) + '</h1><span class="sp"></span>' + sel + pill;
  }
  function displayBar() {
    var p = st().display_pending, left = Math.round(S.displayUntil - now());
    if (!p && left <= 0) return "";
    return '<div class="banner warn confirmbar row"><div class="grow"><b>Ekran değişikliği onay bekliyor.</b> ' +
      (left > 0 ? left + " sn içinde onaylanmazsa eski düzene dönülecek." : "Onaylanmazsa kısa süre içinde eski düzene dönülecek.") + "</div>" +
      cmdBtn("display.confirm", {}, "Koru", "check", "pri sm") + cmdBtn("display.revert", {}, "Geri al", "refresh", "sm") + "</div>";
  }
  function deviceBanner() {
    var d = dev();
    if (!d) return '<div class="banner">Henüz eşleşmiş cihaz yok. <a href="#" data-view="devices">Cihazlar</a> sayfasından bir kurulum anahtarı oluştur.</div>';
    var out = "";
    if (d.mock) out += '<div class="banner mock">GELİŞTİRME · SAHTE VERİ — bu bir Mock Agent, gerçek bir bilgisayar değil.</div>';
    if (!d.online) out += '<div class="banner bad">' + esc(d.name) + " çevrimdışı · son görülme " + esc(ago(d.last_seen)) +
      ". Aşağıdaki değerler son bilinen durumdur." + (supports("power.wake") ? " " + cmdBtn("power.wake", {}, "Wake-on-LAN ile aç", "wake", "sm") : "") + "</div>";
    if (d.revoked) out += '<div class="banner bad">Bu cihazın erişimi kaldırılmış.</div>';
    return out;
  }
  function cmdBtn(name, params, title, ic, cls, on) {
    var ok = supports(name), b = busy(name);
    return '<button class="btn ' + (cls || "") + (on ? " on" : "") + (b ? " busy" : "") + '" data-cmd="' + esc(name) + "\" data-params='" +
      esc(JSON.stringify(params || {})) + "'" + (ok ? "" : " disabled title=\"" + esc(unsupportedWhy(name)) + "\"") + ">" + (ic ? icon(ic) : "") + esc(title) + "</button>";
  }
  function unsupportedWhy(name) {
    var d = dev();
    if (!d) return "Cihaz yok";
    if (!d.online) return "Cihaz çevrimdışı";
    return "Bu cihaz desteklemiyor";
  }
  function na(reason) {
    var r = String(reason || "");
    var label = r.indexOf("unsupported") === 0 ? "Desteklenmiyor" : "Okunamıyor";
    var detail = r.split(":").slice(1).join(":").trim();
    return '<span class="na" title="' + esc(r) + '">' + label + (detail ? " · " + esc(detail) : "") + "</span>";
  }
  function staleNote() {
    var t = tel(), d = dev();
    if (!t) return '<span class="dim small">Telemetri henüz gelmedi</span>';
    var age = now() - S.offset - t.ts;
    if (!d.online || age > 30) return '<span class="warn small">Veri eski · ' + esc(ago(t.ts)) + "</span>";
    return '<span class="dim small">Canlı · ' + esc(clock(t.ts)) + "</span>";
  }

  // ---------- metrikler ----------
  function metric(label, value, unit, pctv, sub, hot, reason) {
    var v = isNum(value) ? '<div class="big">' + esc(value % 1 ? dec(value, 1) : value) + "<small>" + esc(unit || "") + "</small></div>"
      : '<div class="big">—</div>' + (reason ? na(reason) : "");
    return '<div class="metric' + (hot ? " hot" : "") + '"><div class="lbl">' + esc(label) + "</div>" + v +
      (isNum(pctv) ? '<div class="bar"><i data-w="' + pctv + '"></i></div>' : "") + (sub ? '<div class="sub">' + esc(sub) + "</div>" : "") + "</div>";
  }
  function metricsBlock(full) {
    var t = tel();
    if (!t) return '<div class="card dim">Telemetri yok. Cihaz bağlandığında burada canlı değerler görünür.</div>';
    var s = t.sample || {}, u = t.unavailable || {}, cpu = s.cpu || {}, gpu = s.gpu || {}, ram = s.ram || {};
    var ramPct = isNum(ram.used) && ram.total ? ram.used * 100 / ram.total : null;
    var vPct = isNum(gpu.vram_used) && gpu.vram_total ? gpu.vram_used * 100 / gpu.vram_total : null;
    var out = metric("CPU", r1(cpu.util), "%", cpu.util, cpu.name, cpu.util >= 90, u["cpu.util"]) +
      metric("GPU", r1(gpu.util), "%", gpu.util, gpu.name, gpu.util >= 95, u["gpu.util"]) +
      metric("RAM", isNum(ram.used) ? +(ram.used / 1073741824).toFixed(1) : null, isNum(ram.total) ? "/ " + Math.round(ram.total / 1073741824) + " GB" : "GB", ramPct,
        isNum(ramPct) ? "%" + Math.round(ramPct) + " dolu" : "", ramPct >= 90, u.ram) +
      metric("VRAM", isNum(gpu.vram_used) ? +(gpu.vram_used / 1073741824).toFixed(1) : null, isNum(gpu.vram_total) ? "/ " + Math.round(gpu.vram_total / 1073741824) + " GB" : "GB", vPct,
        isNum(vPct) ? "%" + Math.round(vPct) + " dolu" : "", vPct >= 95, u["gpu.vram"]) +
      metric("CPU sıcaklığı", r0(cpu.temp), "°C", cpu.temp, "", cpu.temp >= 85, u["cpu.temp"]) +
      metric("GPU sıcaklığı", r0(gpu.temp), "°C", gpu.temp, "", gpu.temp >= 85, u["gpu.temp"]);
    if (full) {
      out += metric("CPU frekansı", r0(cpu.freq_mhz), "MHz", null, "", false, u["cpu.freq_mhz"]) +
        metric("GPU frekansı", r0(gpu.freq_mhz), "MHz", null, "", false, u["gpu.freq_mhz"]) +
        metric("Disk okuma", null, "", null, "", false) .replace('<div class="big">—</div>', '<div class="big">' + esc(fmtRate((s.disk_io || {}).read_bps)) + "</div>" + (u.disk_io ? na(u.disk_io) : "")) +
        metric("Disk yazma", null, "", null, "", false).replace('<div class="big">—</div>', '<div class="big">' + esc(fmtRate((s.disk_io || {}).write_bps)) + "</div>") +
        metric("İndirme", null, "", null, "", false).replace('<div class="big">—</div>', '<div class="big">' + esc(fmtRate((s.net || {}).rx_bps)) + "</div>" + (u.net ? na(u.net) : "")) +
        metric("Yükleme", null, "", null, "", false).replace('<div class="big">—</div>', '<div class="big">' + esc(fmtRate((s.net || {}).tx_bps)) + "</div>") +
        metric("Açık kalma", null, "", null, "", false).replace('<div class="big">—</div>', '<div class="big">' + esc(fmtDur(s.uptime)) + "</div>");
      var pw = s.power || {};
      out += metric("CPU gücü", r0(pw.cpu_w), "W", null, "", false, isNum(pw.cpu_w) ? null : u.power || "unsupported") +
        metric("GPU gücü", r0(pw.gpu_w), "W", null, "", false, isNum(pw.gpu_w) ? null : u.power || "unsupported");
    }
    return '<div class="metrics">' + out + "</div>";
  }
  function r0(v) { return isNum(v) ? Math.round(v) : null; }
  function r1(v) { return isNum(v) ? Math.round(v) : null; }

  // ================= görünümler =================
  function overview() {
    var d = dev(), s = st(), t = tel(), out = deviceBanner();
    if (!d) return out;
    var mode = s.mode || {}, prof = (mode.profiles || []).filter(function (p) { return p.key === mode.current; })[0];
    out += '<div class="grid">';
    out += '<div class="card c4"><h2>Durum</h2><dl class="kv"><dt>Bağlantı</dt><dd>' + (d.online ? '<span class="ok">Çevrimiçi</span>' : '<span class="bad">Çevrimdışı</span>') + "</dd>" +
      "<dt>Son görülme</dt><dd>" + esc(d.online ? "şimdi" : ago(d.last_seen)) + "</dd>" +
      "<dt>Aktif mod</dt><dd>" + esc(prof ? prof.title : mode.current === null && mode.profiles ? "Özel ayar" : "—") + "</dd>" +
      "<dt>Açık kalma</dt><dd>" + esc(t ? fmtDur((t.sample || {}).uptime) : "—") + "</dd>" +
      "<dt>Oturum</dt><dd>" + esc((s.session || {}).user || "—") + "</dd></dl></div>";
    out += '<div class="card c8"><h2>Hızlı işlemler <span class="r"><button class="btn sm" data-act="edit-quick">' + (S.editQuick ? "Bitti" : "Düzenle") + "</button></span></h2>" + quickDeck() + "</div>";
    out += '<div class="c12"><div class="row"><span class="grow"></span>' + staleNote() + "</div></div>";
    out += '<div class="c12">' + metricsBlock(false) + "</div>";
    out += '<div class="card c4"><h2>Ses</h2>' + audioQuick() + "</div>";
    out += '<div class="card c4"><h2>Ekranlar</h2>' + displayTiles(true) + "</div>";
    out += '<div class="card c4"><h2>Çalan</h2>' + mediaCard(false) + "</div>";
    out += '<div class="card c6"><h2>Pil</h2>' + batteries() + "</div>";
    out += '<div class="card c6"><h2>Modlar</h2>' + modeTiles() + "</div>";
    out += '<div class="card c12"><h2>Portföy <span class="r"><a href="#" data-view="integrations">Ayrıntı</a></span></h2>' + financeMini() + "</div>";
    return out + "</div>";
  }
  function quickDeck() {
    var items = S.quick || [];
    if (S.editQuick) return quickEditor();
    if (!items.length) return '<div class="dim">Hızlı işlem yok. Düzenle ile ekle.</div>';
    return '<div class="deck">' + items.map(function (q) {
      var ok = supports(q.command), b = busy(q.command);
      return '<button class="tile' + (b ? " busy" : "") + '" data-cmd="' + esc(q.command) + "\" data-params='" + esc(JSON.stringify(q.params || {})) + "'" +
        (ok ? "" : " disabled title=\"" + esc(unsupportedWhy(q.command)) + "\"") + ">" + icon(q.icon) + '<span class="t">' + esc(q.title) + "</span></button>";
    }).join("") + "</div>";
  }
  function presets() {
    var s = st(), out = [];
    ((s.mode || {}).profiles || []).forEach(function (p) { out.push({ title: p.title, icon: p.icon || "bolt", command: "mode.apply", params: { name: p.key } }); });
    (S.profiles || []).forEach(function (p) { var b = {}; for (var k in p) if (k !== "id" && k !== "title") b[k] = p[k]; out.push({ title: p.title, icon: "tune", command: "profile.apply", params: { profile: b } }); });
    out.push({ title: "Oynat / duraklat", icon: "play", command: "media.toggle", params: {} }, { title: "Sonraki", icon: "next", command: "media.next", params: {} },
      { title: "Önceki", icon: "prev", command: "media.prev", params: {} }, { title: "Sesi kapat", icon: "mute", command: "audio.mute", params: { on: true } },
      { title: "Sesi aç", icon: "volume", command: "audio.mute", params: { on: false } }, { title: "Mikrofonu kapat", icon: "micoff", command: "audio.mic_mute", params: { on: true } },
      { title: "Mikrofonu aç", icon: "mic", command: "audio.mic_mute", params: { on: false } }, { title: "Ses %30", icon: "volume", command: "audio.volume", params: { level: 30 } },
      { title: "Ses %60", icon: "volume", command: "audio.volume", params: { level: 60 } }, { title: "Bütün ekranlar", icon: "monitor", command: "display.all", params: {} },
      { title: "Ekranları uyut", icon: "moon", command: "display.sleep", params: {} }, { title: "Kilitle", icon: "lock", command: "power.lock", params: {} },
      { title: "Uyku", icon: "moon", command: "power.sleep", params: {} }, { title: "Wake-on-LAN", icon: "wake", command: "power.wake", params: {} },
      { title: "Discord mikrofonu", icon: "mic", command: "discord.mute", params: {} });
    ((s.apps || {}).launchable || []).forEach(function (a) { out.push({ title: a.title, icon: "layers", command: "app.launch", params: { id: a.id } }); });
    return out;
  }
  function quickEditor() {
    var items = S.quick || [], pre = presets();
    var rows = items.map(function (q, i) {
      return "<div>" + icon(q.icon) + '<span class="grow">' + "&nbsp;" + esc(q.title) + ' <span class="dim small">' + esc(q.command) + '</span></span><span class="act">' +
        '<button class="btn sm" data-qmove="' + i + '" data-dir="-1">' + icon("up") + '</button><button class="btn sm" data-qmove="' + i + '" data-dir="1">' + icon("down") +
        '</button><button class="btn sm danger" data-qdel="' + i + '">' + icon("trash") + "</button></span></div>";
    }).join("");
    return '<div class="list">' + (rows || '<div class="dim">Boş</div>') + '</div><div class="row"><label class="field grow"><span>Ekle</span><select id="qadd">' +
      pre.map(function (p, i) { return '<option value="' + i + '">' + esc(p.title) + " — " + esc((S.catalog.commands[p.command] || {}).title || p.command) + "</option>"; }).join("") +
      '</select></label><button class="btn pri" data-act="quick-add">' + icon("plus") + "Ekle</button></div>";
  }
  function saveQuick() {
    api("POST", "/api/quick-actions", { items: S.quick }).then(function (r) { if (r.ok) { S.quick = r.items; } else toast(r.error, "failed"); renderMain(); });
  }
  function audioQuick() {
    var a = st().audio, out = (a && a.out) || {}, inp = (a && a.in) || {};
    if (!a) return '<div class="dim">Ses durumu yok</div>';
    var vol = isNum(out.volume) ? Math.round(out.volume) : null;
    return '<div class="row"><span class="grow ell">' + esc(out.name || "Varsayılan çıkış") + '</span><span class="mono">' + (vol === null ? "—" : "%" + vol) + "</span></div>" +
      '<input type="range" min="0" max="100" step="1" data-range="audio.volume" value="' + (vol === null ? 0 : vol) + '"' + (supports("audio.volume") && vol !== null ? "" : " disabled") + ">" +
      '<div class="row">' + cmdBtn("audio.mute", { on: !out.muted }, out.muted ? "Sesi aç" : "Sesi kapat", out.muted ? "volume" : "mute", "sm", out.muted) +
      cmdBtn("audio.mic_mute", { on: !inp.muted }, inp.muted ? "Mikrofonu aç" : "Mikrofonu kapat", inp.muted ? "micoff" : "mic", "sm", inp.muted) + "</div>";
  }
  function displayTiles(compact) {
    var ds = st().displays;
    if (!ds) return '<div class="dim">Ekran listesi yok</div>';
    return '<div class="tiles">' + ds.map(function (m) {
      var ok = supports("display.only");
      return '<button class="tile' + (m.active ? " on" : "") + (busy("display.only") ? " busy" : "") + '" data-cmd="display.only" data-params=\'' + esc(JSON.stringify({ name: m.name })) + "'" + (ok ? "" : " disabled") + ">" +
        icon("monitor") + '<span class="t ell">' + esc(m.label) + '</span><span class="s">' + esc(m.res + " · " + m.hz + " Hz") + (m.primary ? " · ana" : "") + (m.active ? "" : " · kapalı") + "</span></button>";
    }).join("") + "</div>" + (compact ? '<div>' + cmdBtn("display.all", {}, "Hepsini aç", "desktop", "sm") + "</div>" : "");
  }
  function mediaCard(big) {
    var m = st().media, d = dev();
    if (!m) return '<div class="dim">Şu an çalan bir şey yok' + (d && !d.online ? " (cihaz çevrimdışı)" : "") + "</div>";
    var p = m.dur ? Math.min(100, m.pos * 100 / m.dur) : null;
    var cover = m.cover && d && d.online ? '<div class="cover" data-bg="/api/devices/' + esc(d.id) + "/cover?v=" + esc(m.title) + '"></div>' : '<div class="cover"></div>';
    return '<div class="media">' + cover + '<div class="grow"><div class="ell"><b>' + esc(m.title) + '</b></div><div class="dim ell">' + esc(m.artist) + '</div><div class="mute small">' + esc(m.app) +
      (m.playing ? "" : " · duraklatıldı") + "</div>" + (p !== null ? '<div class="prog"><i data-w="' + p + '"></i></div><div class="tiny dim mono">' + esc(mmss(m.pos)) + " / " + esc(mmss(m.dur)) + "</div>" : "") +
      '</div></div><div class="ctl">' + cmdBtn("media.prev", {}, "", "prev", "sm") + cmdBtn("media.toggle", {}, "", m.playing ? "pause" : "play", "pri sm") + cmdBtn("media.next", {}, "", "next", "sm") + "</div>";
  }
  function mmss(s) { if (!isNum(s)) return "—"; s = Math.round(s); return Math.floor(s / 60) + ":" + ("0" + (s % 60)).slice(-2); }
  function batteries() {
    var t = tel(), b = t && (t.sample || {}).batteries, u = (t && t.unavailable) || {};
    var names = { mouse: "Fare", keyboard: "Klavye", headset: "Kulaklık" }, out = "";
    ["mouse", "keyboard", "headset"].forEach(function (k) {
      var x = b && b[k];
      if (!x) { out += metric(names[k], null, "", null, "", false, u["batteries." + k] || u.batteries || "unavailable"); return; }
      var sub = (x.name || "") + (x.charging ? " · şarjda" : "") + (!isNum(x.pct) && isNum(x.last) ? " · son %" + x.last + " " + ago(x.last_at) : "");
      out += metric(names[k], x.pct, "%", x.pct, sub, isNum(x.pct) && x.pct <= 15 && !x.charging, isNum(x.pct) ? null : (x.state === "NOT_CONNECTED" ? "unavailable: uykuda" : "unavailable: kapalı"));
    });
    return '<div class="metrics">' + out + "</div>";
  }
  function modeTiles() {
    var mode = st().mode || {};
    if (!mode.profiles) return '<div class="dim">Mod bilgisi yok</div>';
    return '<div class="tiles">' + mode.profiles.map(function (p) {
      var ok = supports("mode.apply");
      return '<button class="tile' + (mode.current === p.key ? " on" : "") + (busy("mode.apply") ? " busy" : "") + '" data-cmd="mode.apply" data-params=\'' + esc(JSON.stringify({ name: p.key })) + "'" + (ok ? "" : " disabled") + ">" +
        icon(p.icon) + '<span class="t">' + esc(p.title) + '</span><span class="s">' + esc(p.sub || "") + "</span></button>";
    }).join("") + "</div>";
  }
  function financeMini() {
    var f = S.finance;
    if (!f || !f.ok) return '<div class="dim">' + esc((f && f.error) || "Finance verisi yok") + "</div>";
    var p = ((f.data || {}).portfoyler || [])[0];
    if (!p) return '<div class="dim">Portföy yok</div>';
    var total = isNum(p.toplam) ? money(p.toplam, p.para) : isNum(p.fiyatli) ? "≈" + money(p.fiyatli, p.para) : "—";
    return '<div class="row"><div class="grow"><div class="big">' + esc(total) + '</div><div class="dim small">' + esc(p.ad || "Portföy") + (f.stale ? ' · <span class="warn">özet eski (' + esc(ago(f.mtime)) + ")</span>" : " · " + esc(ago(f.mtime))) + "</div>" +
      (p.fiyatsiz ? '<div class="warn small">' + p.fiyatsiz + " varlığın fiyatı alınamadı; toplam ve K/Z hesaplanamıyor</div>" : "") + '</div><div><div class="' + (p.gun < 0 ? "bad" : "ok") + ' mono">' + esc(isNum(p.gun) ? money(p.gun, p.para) + " (" + pct(p.gun_yuzde, true) + ")" : "Bugün —") +
      '</div><div class="dim small mono">K/Z ' + esc(isNum(p.kz) ? money(p.kz, p.para) + " (" + pct(p.kz_yuzde, true) + ")" : "—") + "</div></div></div>";
  }

  function devicesView() {
    var out = '<div class="grid"><div class="card c12"><h2>Yeni cihaz eşleştir</h2>' + pairingBox() + "</div>";
    if (!S.devices.length) out += '<div class="card c12 dim">Henüz cihaz yok.</div>';
    S.devices.forEach(function (d) {
      var lc = d.last_command;
      out += '<div class="card c6"><h2>' + esc(d.name) + (d.mock ? " · MOCK" : "") + ' <span class="r">' + (d.revoked ? '<span class="pill bad">Erişim kaldırıldı</span>' : d.online ? '<span class="pill ok">Çevrimiçi</span>' : '<span class="pill bad">Çevrimdışı</span>') + "</span></h2>" +
        '<dl class="kv"><dt>Cihaz kimliği</dt><dd class="mono small">' + esc(d.id) + "</dd><dt>Bilgisayar adı</dt><dd>" + esc(d.hostname || "—") + "</dd><dt>İşletim sistemi</dt><dd>" + esc(d.os || "—") +
        "</dd><dt>Ajan sürümü</dt><dd>" + esc(d.agent_version || "—") + "</dd><dt>IP</dt><dd>" + esc(d.ip || "—") + "</dd><dt>Son bağlantı</dt><dd>" + esc(d.online ? "şimdi" : ago(d.last_seen)) +
        "</dd><dt>Son heartbeat</dt><dd>" + esc(ago(d.last_heartbeat)) + "</dd><dt>Son komut</dt><dd>" + esc(lc ? lc.title + " · " + ago(lc.at) : "—") + "</dd><dt>Yetenekler</dt><dd>" + d.commands.length + " komut" +
        "</dd><dt>Jeton</dt><dd>" + esc(d.token_issued ? ago(d.token_issued) + " verildi" : "—") + "</dd><dt>Finance verisi</dt><dd>" + (d.perms.finance === false ? "Kapalı" : "Açık") + "</dd></dl>" +
        '<div>' + (d.revoked ? '<button class="btn danger sm" data-dev="delete" data-id="' + esc(d.id) + '">' + icon("trash") + "Sil</button>" :
          '<button class="btn sm" data-dev="rename" data-id="' + esc(d.id) + '">Adını değiştir</button><button class="btn sm" data-dev="finance" data-id="' + esc(d.id) + '">Finance: ' + (d.perms.finance === false ? "aç" : "kapat") +
          '</button><button class="btn sm" data-dev="rotate" data-id="' + esc(d.id) + '">Jetonu yenile</button><button class="btn sm danger" data-dev="revoke" data-id="' + esc(d.id) + '">Erişimi kaldır</button>') + "</div></div>";
    });
    return out + "</div>";
  }
  function pairingBox() {
    var p = S.pairing;
    if (!p || p.expires < now() - S.offset) {
      return '<p class="dim small">Bir kurulum anahtarı oluştur, sonra Windows bilgisayarda <b>Merkez_Esle.bat</b> dosyasını çalıştırıp anahtarı yapıştır. Anahtar 10 dakika geçerlidir ve bir kez kullanılabilir.</p>' +
        '<button class="btn pri" data-act="pair">' + icon("plus") + "Kurulum anahtarı oluştur</button>";
    }
    var left = Math.max(0, Math.round(p.expires - now() + S.offset));
    return '<div class="row"><div class="grow"><div class="dim small">Kod</div><div class="code">' + esc(p.code) + '</div></div><div class="dim small">' + Math.floor(left / 60) + ":" + ("0" + (left % 60)).slice(-2) + " kaldı</div></div>" +
      '<div class="dim small">Kurulum anahtarı (Merkez_Esle.bat bunu ister):</div><div class="keybox" id="pairkey">' + esc(p.key) + '</div>' +
      '<div class="tiny dim">Sunucu CA parmak izi: <span class="mono">' + esc(p.fingerprint) + "</span></div>" +
      '<button class="btn sm" data-act="copykey">Kopyala</button><button class="btn sm" data-act="pair">Yeni anahtar</button>';
  }

  function audioView() {
    var a = st().audio, out = deviceBanner();
    if (!a) return out + '<div class="card dim">Ses durumu yok.</div>';
    out += '<div class="grid"><div class="card c6"><h2>Seviye</h2>' + audioQuick() +
      '<div class="dim small">Mikrofon seviyesi</div><input type="range" min="0" max="100" data-range="audio.volume.in" value="' + (isNum((a.in || {}).volume) ? Math.round(a.in.volume) : 0) + '"' + (supports("audio.volume") && a.in && isNum(a.in.volume) ? "" : " disabled") + "></div>";
    out += '<div class="card c6"><h2>Voicemeeter</h2>' + (((st().voicemeeter || {}).profiles || []).length ? ((st().voicemeeter || {}).profiles).map(function (x) { return cmdBtn("voicemeeter.load", { name: x }, x.replace(/\.xml$/i, ""), "sliders", "sm"); }).join("") : '<div class="dim">İzinli Voicemeeter profili yok</div>') + "</div>";
    out += '<div class="card c6"><h2>Çıkış aygıtı</h2>' + devList(a.outputs) + "</div>";
    out += '<div class="card c6"><h2>Giriş aygıtı</h2>' + devList(a.inputs) + "</div>";
    out += '<div class="card c12"><h2>Uygulamalar</h2>' + (a.apps && a.apps.length ? a.apps.map(function (x) {
      return '<div class="row"><span class="grow ell">' + esc(x.name) + ' <span class="dim small">' + esc(x.app) + '</span></span><span class="mono small">' + (isNum(x.volume) ? "%" + Math.round(x.volume) : "—") + "</span></div>" +
        '<input type="range" min="0" max="100" data-range="audio.app_volume" data-app="' + esc(x.app) + '" value="' + (isNum(x.volume) ? Math.round(x.volume) : 0) + '"' + (supports("audio.app_volume") ? "" : " disabled") + ">";
    }).join("") : '<div class="dim">Ses çalan uygulama yok</div>') + "</div></div>";
    return out;
  }
  function devList(list) {
    if (!list || !list.length) return '<div class="dim">Aygıt yok</div>';
    return '<div class="list">' + list.map(function (x) {
      var ok = supports("audio.set_default");
      return '<button class="item' + (x.default ? " on" : "") + '" data-cmd="audio.set_default" data-params=\'' + esc(JSON.stringify({ id: x.id })) + "'" + (ok ? "" : " disabled") + '><span class="check"></span><span class="grow"><span class="name ell">' + esc(x.name) +
        '</span><br><span class="dim small">' + esc(x.device) + (isNum(x.volume) ? " · %" + Math.round(x.volume) : "") + (x.muted ? " · sessiz" : "") + "</span></span></button>";
    }).join("") + "</div>";
  }

  function displaysView() {
    var ds = st().displays, out = deviceBanner(), f = (dev() || {}).features || {};
    out += '<div class="grid"><div class="card c12"><h2>Sadece bu ekran</h2><p class="dim small">Tek ekrana geçişte ' + (f.display_rollback || 20) + " sn içinde <b>Koru</b>'ya basmazsan eski düzene dönülür (yanlışlıkla bütün ekranların kullanılamaz hale gelmesine karşı).</p>" + displayTiles(false) +
      '<div>' + cmdBtn("display.all", {}, "Bütün ekranları aç", "desktop") + cmdBtn("display.sleep", {}, "Ekranları uyut", "moon") + "</div></div>";
    out += '<div class="card c12"><h2>Ana ekran</h2>' + (ds ? '<div class="list">' + ds.map(function (m) {
      return '<button class="item' + (m.primary ? " on" : "") + '" data-cmd="display.primary" data-params=\'' + esc(JSON.stringify({ name: m.name })) + "'" + (supports("display.primary") && !m.primary ? "" : " disabled") + '><span class="check"></span><span class="grow">' + esc(m.label) +
        ' <span class="dim small">' + esc(m.res + " · " + m.hz + " Hz") + (m.active ? "" : " · kapalı") + "</span></span></button>";
    }).join("") + "</div>" : '<div class="dim">Ekran listesi yok</div>') +
      '<p class="tiny dim">Parlaklık: ' + (f.brightness ? "destekleniyor" : "desteklenmiyor (DDC/CI bu sürümde yok)") + "</p></div></div>";
    return out;
  }

  // ---------- performans ----------
  function pushHist(t) {
    var h = S.hist[S.dev], s = t.sample || {}, ram = s.ram || {}, gpu = s.gpu || {};
    if (!h) return;
    h.points.push({ ts: t.ts, cpu: (s.cpu || {}).util, gpu: gpu.util, cpu_t: (s.cpu || {}).temp, gpu_t: gpu.temp,
      ram: isNum(ram.used) && ram.total ? ram.used * 100 / ram.total : null, rx: (s.net || {}).rx_bps, tx: (s.net || {}).tx_bps });
    var cut = now() - S.offset - S.histRange * 60;
    while (h.points.length && h.points[0].ts < cut) h.points.shift();
  }
  function loadHist() {
    var id = S.dev;
    if (!id) return;
    api("GET", "/api/devices/" + id + "/telemetry?minutes=" + S.histRange).then(function (r) { if (r.ok) { S.hist[id] = { points: r.points, range: S.histRange }; renderMain(); } });
  }
  function chart(points, keys, max) {
    var w = 600, h = 120, t1 = now() - S.offset, t0 = t1 - S.histRange * 60, lines = "";
    if (!max) { max = 1; points.forEach(function (p) { keys.forEach(function (k) { if (isNum(p[k]) && p[k] > max) max = p[k]; }); }); }
    keys.forEach(function (k, i) {
      var pts = points.filter(function (p) { return isNum(p[k]); }).map(function (p) { return (((p.ts - t0) / (t1 - t0)) * w).toFixed(1) + "," + (h - Math.min(1, p[k] / max) * (h - 4) - 2).toFixed(1); });
      if (pts.length > 1) lines += '<polyline class="' + (i ? "ln2" : "ln") + '" points="' + pts.join(" ") + '"/>';
    });
    return '<svg class="chart" viewBox="0 0 ' + w + " " + h + '" preserveAspectRatio="none"><line class="gr" x1="0" y1="' + h / 2 + '" x2="' + w + '" y2="' + h / 2 + '"/>' + (lines || "") + "</svg>" + (lines ? "" : '<div class="dim small">Bu aralıkta veri yok</div>');
  }
  function performanceView() {
    var out = deviceBanner(), h = S.hist[S.dev];
    if (!h || h.range !== S.histRange) { loadHist(); h = { points: [] }; }
    var ranges = [[60, "1 sa"], [360, "6 sa"], [1440, "24 sa"], [10080, "7 gün"]];
    out += '<div class="row"><span class="grow">' + staleNote() + '</span><span class="seg">' + ranges.map(function (r) { return '<button data-range-h="' + r[0] + '" class="' + (S.histRange === r[0] ? "on" : "") + '">' + r[1] + "</button>"; }).join("") + "</span></div>";
    out += metricsBlock(true);
    var p = h.points;
    out += '<div class="grid"><div class="card c6"><h2>CPU / GPU kullanımı <span class="r legend">düz CPU · kesikli GPU</span></h2>' + chart(p, ["cpu", "gpu"], 100) + "</div>";
    out += '<div class="card c6"><h2>Sıcaklık <span class="r legend">düz CPU · kesikli GPU (°C)</span></h2>' + chart(p, ["cpu_t", "gpu_t"], 100) + "</div>";
    out += '<div class="card c6"><h2>RAM %</h2>' + chart(p, ["ram"], 100) + "</div>";
    out += '<div class="card c6"><h2>Ağ <span class="r legend">düz indirme · kesikli yükleme</span></h2>' + chart(p, ["rx", "tx"]) + "</div>";
    var t = tel(), disks = t && (t.sample || {}).disks;
    out += '<div class="card c6"><h2>Diskler</h2>' + (disks && disks.length ? disks.map(function (d) { var pc = d.total ? d.used * 100 / d.total : null; return '<div class="row"><span class="grow">' + esc(d.mount) + '</span><span class="mono small">' + esc(fmtBytes(d.used)) + " / " + esc(fmtBytes(d.total)) + '</span></div><div class="bar"><i data-w="' + pc + '"></i></div>'; }).join("") : '<div class="dim">Disk bilgisi yok</div>') + "</div>";
    var fans = t && (t.sample || {}).fans, u = (t && t.unavailable) || {};
    out += '<div class="card c6"><h2>Fanlar</h2>' + (fans && fans.length ? '<table class="t">' + fans.map(function (f) { return "<tr><td>" + esc(f.name) + '</td><td class="num">' + f.rpm + " RPM</td></tr>"; }).join("") + "</table>" : na(u.fans || "unsupported")) + "</div>";
    out += '<div class="card c12 tiny dim">Geçmiş ' + esc(((S.settings || {}).settings || {}).retention_days || 7) + " gün saklanır (Ayarlar). Okunamayan değerler sıfır yerine “Desteklenmiyor / Okunamıyor” olarak gösterilir.</div></div>";
    return out;
  }

  function mediaView() {
    return deviceBanner() + '<div class="grid"><div class="card c8"><h2>Şu an çalan</h2>' + mediaCard(true) + '</div><div class="card c4"><h2>Bilgi</h2><p class="dim small">Medya Windows oturumundan (SMTC) okunur: Spotify, tarayıcı, Apple Music (EAMusic) vb. Düğmeler Windows medya tuşlarını kullanır, o an çalan uygulamaya gider.</p></div></div>';
  }

  function profilesView() {
    var out = deviceBanner() + '<div class="grid"><div class="card c12"><h2>Mevcut modlar</h2>' + modeTiles() + "</div>";
    out += '<div class="card c12"><h2>Özel profiller <span class="r"><button class="btn sm" data-act="profile-new">' + icon("plus") + "Yeni profil</button></span></h2>";
    if (S.profileForm) out += profileForm();
    out += (S.profiles.length ? '<div class="list">' + S.profiles.map(function (p, i) {
      var b = {}; for (var k in p) if (k !== "id" && k !== "title") b[k] = p[k];
      return '<div><span class="grow"><b>' + esc(p.title) + '</b><br><span class="dim small">' + esc(profileSummary(p)) + '</span></span><span class="act">' + cmdBtn("profile.apply", { profile: b }, "Uygula", "check", "sm pri") +
        '<button class="btn sm" data-pedit="' + i + '">Düzenle</button><button class="btn sm danger" data-pdel="' + i + '">' + icon("trash") + "</button></span></div>";
    }).join("") + "</div>" : '<div class="dim">Özel profil yok.</div>') + "</div></div>";
    return out;
  }
  function profileSummary(p) {
    var a = [];
    if (p.monitors) a.push("Ekran: " + (p.monitors === "all" ? "hepsi" : p.monitors === "keep" ? "değişmez" : p.monitors.length + " ekran"));
    if (p.out) a.push("Çıkış: " + p.out); if (p.inp) a.push("Giriş: " + p.inp);
    if (isNum(p.volume)) a.push("Ses %" + p.volume); if (p.mic_muted != null) a.push("Mikrofon " + (p.mic_muted ? "kapalı" : "açık"));
    if (p.voicemeeter) a.push("Voicemeeter: " + p.voicemeeter); if (p.theme != null) a.push("Tema: " + (p.theme || "sade")); if (p.lighting != null) a.push("Işık " + (p.lighting ? "açık" : "kapalı"));
    return a.join(" · ") || "Boş";
  }
  function opt(v, label, cur) { return '<option value="' + esc(v) + '"' + (String(cur) === String(v) ? " selected" : "") + ">" + esc(label) + "</option>"; }
  function profileForm() {
    var f = S.profileForm, s = st(), ds = s.displays || [], a = s.audio || {}, th = (s.theme || {}).choices || [];
    var mon = '<div class="list">' + ds.map(function (m) {
      var on = f.monitors && f.monitors !== "all" && f.monitors !== "keep" && f.monitors.indexOf(m.name) >= 0;
      return '<label><input type="checkbox" data-pmon="' + esc(m.name) + '"' + (on ? " checked" : "") + "> " + esc(m.label) + "</label>";
    }).join("") + "</div>";
    return '<div class="card"><label class="field"><span>Profil adı</span><input type="text" id="pf_title" maxlength="40" value="' + esc(f.title || "") + '"></label>' +
      '<label class="field"><span>Ekranlar</span><select id="pf_monmode">' + opt("", "Değiştirme", f.monitors ? (f.monitors === "all" ? "all" : "list") : "") + opt("all", "Hepsini aç", f.monitors === "all" ? "all" : "") + opt("list", "Seçilenler", f.monitors && f.monitors !== "all" && f.monitors !== "keep" ? "list" : "") + "</select></label>" + mon +
      '<label class="field"><span>Ana ekran</span><select id="pf_primary">' + opt("", "Değiştirme", f.primary || "") + ds.map(function (m) { return opt(m.name, m.label, f.primary || ""); }).join("") + "</select></label>" +
      '<label class="field"><span>Ses çıkışı</span><select id="pf_out">' + opt("", "Değiştirme", f.out || "") + (a.outputs || []).map(function (d) { return opt(d.name, d.name, f.out || ""); }).join("") + "</select></label>" +
      '<label class="field"><span>Ses girişi</span><select id="pf_inp">' + opt("", "Değiştirme", f.inp || "") + (a.inputs || []).map(function (d) { return opt(d.name, d.name, f.inp || ""); }).join("") + "</select></label>" +
      '<label class="field"><span>Ses seviyesi (boş = değiştirme)</span><input type="number" min="0" max="100" id="pf_volume" value="' + (isNum(f.volume) ? f.volume : "") + '"></label>' +
      '<label class="field"><span>Mikrofon</span><select id="pf_mic">' + opt("", "Değiştirme", f.mic_muted == null ? "" : String(f.mic_muted)) + opt("false", "Açık", String(f.mic_muted)) + opt("true", "Kapalı", String(f.mic_muted)) + "</select></label>" +
      '<label class="field"><span>Voicemeeter</span><select id="pf_vm">' + opt("", "Değiştirme", f.voicemeeter || "") + ((s.voicemeeter || {}).profiles || []).map(function (x) { return opt(x, x, f.voicemeeter || ""); }).join("") + "</select></label>" +
      '<label class="field"><span>Tema</span><select id="pf_theme">' + opt("__keep", "Değiştirme", f.theme == null ? "__keep" : f.theme) + opt("", "Sade", f.theme == null ? "__keep" : f.theme) + th.map(function (x) { return opt(x.id, x.title, f.theme == null ? "__keep" : f.theme); }).join("") + "</select></label>" +
      '<label class="field"><span>Klavye ışığı</span><select id="pf_light">' + opt("", "Değiştirme", f.lighting == null ? "" : String(f.lighting)) + opt("true", "Açık", String(f.lighting)) + opt("false", "Kapalı", String(f.lighting)) + "</select></label>" +
      '<div class="err" id="pf_err"></div><button class="btn pri" data-act="profile-save">' + icon("check") + 'Kaydet</button><button class="btn" data-act="profile-cancel">Vazgeç</button></div>';
  }
  function readProfileForm() {
    var f = { id: S.profileForm.id, title: $("pf_title").value.trim() }, mm = $("pf_monmode").value;
    if (mm === "all") f.monitors = "all";
    else if (mm === "list") { f.monitors = []; var cb = document.querySelectorAll("[data-pmon]"); for (var i = 0; i < cb.length; i++) if (cb[i].checked) f.monitors.push(cb[i].getAttribute("data-pmon")); }
    if ($("pf_primary").value) f.primary = $("pf_primary").value;
    if ($("pf_out").value) f.out = $("pf_out").value;
    if ($("pf_inp").value) f.inp = $("pf_inp").value;
    if ($("pf_volume").value !== "") f.volume = parseInt($("pf_volume").value, 10);
    if ($("pf_mic").value) f.mic_muted = $("pf_mic").value === "true";
    if ($("pf_vm").value) f.voicemeeter = $("pf_vm").value;
    if ($("pf_theme").value !== "__keep") f.theme = $("pf_theme").value;
    if ($("pf_light").value) f.lighting = $("pf_light").value === "true";
    return f;
  }
  function saveProfiles(list, after) {
    api("POST", "/api/profiles", { items: list }).then(function (r) {
      if (r.ok) { S.profiles = r.items; if (after) after(); renderMain(); }
      else { var e = $("pf_err"); if (e) e.textContent = r.error; else toast(r.error, "failed"); }
    });
  }

  function appsView() {
    var a = st().apps, out = deviceBanner();
    if (!a) return out + '<div class="card dim">Uygulama bilgisi yok.</div>';
    out += '<div class="grid"><div class="card c6"><h2>Öndeki uygulama</h2><div class="big ell">' + esc(a.foreground || "—") + "</div></div>";
    out += '<div class="card c6"><h2>Başlat / kapat</h2>' + (a.launchable && a.launchable.length ? '<div class="list">' + a.launchable.map(function (x) {
      return '<div><span class="grow">' + esc(x.title) + ' <span class="dim small">' + (x.running ? "açık" : "kapalı") + '</span></span><span class="act">' + cmdBtn("app.launch", { id: x.id }, "Başlat", "play", "sm") + (x.closable ? cmdBtn("app.close", { id: x.id }, "Kapat", "close", "sm danger") : "") + "</span></div>";
    }).join("") + "</div>" : '<p class="dim small">İzinli uygulama yok. Windows\'ta config.py içine <span class="mono">MERKEZ = {"uygulamalar": {...}}</span> ekle (docs/WINDOWS_INSTALLATION.md). Güvenlik için panelden yol ya da komut girilemez.</p>') + "</div>";
    out += '<div class="card c12"><h2>Açık pencereli uygulamalar <span class="r small">' + (a.running || []).length + "</span></h2>" + ((a.running || []).length ? a.running.map(function (n) { return '<span class="pill">' + esc(n) + "</span> "; }).join("") : '<div class="dim">—</div>') + "</div></div>";
    return out;
  }

  function integrationsView() {
    var d = dev(), f = (d || {}).features || {}, out = '<div class="grid"><div class="card c12"><h2>Apex Finance <span class="r small">salt okunur</span></h2>' + financeFull() + "</div>";
    out += '<div class="card c6"><h2>Kumanda eklentileri</h2>' + (d && f.plugins ? '<p class="tiny dim">Bilgisayardaki kumandada yüklü olanlar. "Yüklü" çalıştığı anlamına gelmez; her eklentinin kendi durumu yerel arayüzde.</p>' + f.plugins.map(function (p) { return '<span class="pill">' + esc(p) + "</span> "; }).join("") : '<div class="dim">Cihaz bağlı değil</div>') + "</div>";
    out += '<div class="card c6"><h2>Discord</h2>' + (supports("discord.mute") ? cmdBtn("discord.mute", {}, "Mikrofon (sustur)", "mic") + cmdBtn("discord.deafen", {}, "Kulaklık (sağırlaştır)", "headphones") : '<div class="dim">Discord eklentisi bu cihazda yok ya da cihaz çevrimdışı</div>') + "</div>";
    if (d) {
      out += '<div class="card c12"><h2>Wake-on-LAN</h2><p class="dim small">Gereksinimler: BIOS\'ta Wake on LAN açık, ağ kartında "Wake on Magic Packet" açık, kapatmada Hızlı Başlangıç kapalı ve PC kabloyla aynı ağda. Paketin gittiği doğrulanır; açıldığı cihaz bağlanınca görülür.</p>' +
        '<div class="row"><label class="field grow"><span>MAC adresi</span><input type="text" id="wol_mac" value="' + esc(d.wol.mac) + '" placeholder="AA:BB:CC:DD:EE:FF"></label><label class="field grow"><span>Yayın adresi (isteğe bağlı)</span><input type="text" id="wol_bc" value="' + esc(d.wol.broadcast) + '" placeholder="192.168.1.255"></label></div>' +
        '<button class="btn" data-act="wol-save">Kaydet</button>' + cmdBtn("power.wake", {}, "Şimdi uyandır", "wake") + "</div>";
    }
    return out + "</div>";
  }
  function financeFull() {
    var f = S.finance;
    if (!f || !f.ok) return '<div class="banner bad">' + esc((f && f.error) || "Finance verisi yok") + ". Control Center çalışmaya devam eder.</div>";
    return ((f.data || {}).portfoyler || []).map(function (p) {
      var g = (p.grafik || []).map(function (v, i) { return { ts: i, v: v, inv: (p.grafik_yatirilan || [])[i] }; });
      var max = 1; g.forEach(function (x) { if (x.v > max) max = x.v; if (x.inv > max) max = x.inv; });
      var line = function (k) { return g.map(function (x, i) { return (i * 600 / Math.max(1, g.length - 1)).toFixed(1) + "," + (118 - (x[k] / max) * 112).toFixed(1); }).join(" "); };
      return financeMini() + (g.length > 1 ? '<svg class="chart" viewBox="0 0 600 120" preserveAspectRatio="none"><polyline class="ln" points="' + line("v") + '"/><polyline class="ln2" points="' + line("inv") + '"/></svg><div class="legend">düz değer · kesikli yatırılan · ' + esc(p.grafik_ilk || "") + " → " + esc(p.grafik_son || "") + "</div>" : "") +
        '<table class="t"><tr><th>Varlık</th><th class="num">Değer</th><th class="num">Ağırlık</th><th class="num">K/Z</th><th class="num">Bugün</th></tr>' + (p.varliklar || []).map(function (x) {
          return "<tr><td><b>" + esc(x.sembol) + '</b> <span class="dim small">' + esc(x.ad) + '</span></td><td class="num">' + esc(money(x.deger, p.para)) + '</td><td class="num">' + esc(isNum(x.agirlik) ? pct(x.agirlik) : "—") +
            '</td><td class="num ' + (x.kz < 0 ? "bad" : "ok") + '">' + esc(isNum(x.kz_yuzde) ? pct(x.kz_yuzde, true) : "—") + '</td><td class="num">' + esc(isNum(x.gun) ? money(x.gun, p.para) : "—") + "</td></tr>";
        }).join("") + "</table>" + ((p.dagilim || []).length ? '<p class="small dim">Dağılım: ' + p.dagilim.map(function (x) { return esc(x.ad) + " " + pct(x.oran); }).join(" · ") + "</p>" : "");
    }).join("");
  }

  var EVENT_LABELS = {
    "login.success": "Giriş yapıldı", "login.failed": "Hatalı giriş", "login.rate_limited": "Giriş sınırı aşıldı", "logout": "Çıkış yapıldı",
    "setup.done": "İlk kurulum tamamlandı", "setup.failed": "Hatalı kurulum kodu", "password.changed": "Parola değişti", "password.failed": "Parola değişimi reddedildi", "password.reset_cli": "Parola sunucudan sıfırlandı",
    "pairing.create": "Kurulum anahtarı oluşturuldu", "pairing.success": "Cihaz eşleşti", "pairing.failed": "Eşleştirme reddedildi",
    "agent.connect": "Ajan bağlandı", "agent.disconnect": "Ajan bağlantısı kesildi", "agent.auth_failed": "Ajan kimlik doğrulaması başarısız",
    "device.revoke": "Cihaz erişimi kaldırıldı", "device.delete": "Cihaz silindi", "device.rename": "Cihaz adı değişti", "device.settings": "Cihaz ayarı değişti",
    "device.rotate_requested": "Jeton yenileme istendi", "device.token_rotated": "Jeton yenilendi",
    "command.sent": "Komut gönderildi", "command.completed": "Komut tamamlandı", "command.failed": "Komut başarısız", "command.timeout": "Komut zaman aşımı", "command.rejected": "Komut reddedildi", "command.server": "Sunucu komutu",
    "settings.change": "Ayarlar değişti", "quick_actions.change": "Hızlı işlemler değişti", "profiles.change": "Profiller değişti"
  };
  function activityView() {
    if (!S.activity) { loadActivity(); return '<div class="dim">Yükleniyor…</div>'; }
    return '<div class="card"><table class="t"><tr><th>Zaman</th><th>Olay</th><th>Kim / Cihaz</th><th>Ayrıntı</th><th>IP</th></tr>' + S.activity.map(function (e) {
      var det = e.detail ? (e.detail.name ? ((S.catalog.commands[e.detail.name] || {}).title || e.detail.name) : "") + (e.detail.error ? " · " + e.detail.error : "") + (e.detail.reason ? " · " + e.detail.reason : "") + (e.detail.username && !e.username ? e.detail.username : "") : "";
      return '<tr><td class="small mono">' + esc(new Date(e.ts * 1000).toLocaleString("tr-TR")) + "</td><td>" + esc(EVENT_LABELS[e.event] || e.event) + '</td><td class="small">' + esc(e.username || "") + (e.device_name ? " " + esc(e.device_name) : "") + '</td><td class="small dim">' + esc(det) + '</td><td class="small mono dim">' + esc(e.ip || "") + "</td></tr>";
    }).join("") + '</table><button class="btn sm" data-act="activity-more">Daha eski</button><button class="btn sm" data-act="activity-reload">Yenile</button></div>';
  }
  function loadActivity(before) {
    api("GET", "/api/activity?limit=100" + (before ? "&before=" + before : "")).then(function (r) {
      if (!r.ok) return;
      S.activity = before ? (S.activity || []).concat(r.events) : r.events; renderMain();
    });
  }

  function settingsView() {
    if (!S.settings) { api("GET", "/api/settings").then(function (r) { if (r.ok) { S.settings = r; renderMain(); } }); return '<div class="dim">Yükleniyor…</div>'; }
    var s = S.settings.settings;
    var num = function (id, label, v, lo, hi) { return '<label class="field"><span>' + esc(label) + " (" + lo + "–" + hi + ')</span><input type="number" id="set_' + id + '" min="' + lo + '" max="' + hi + '" value="' + esc(v) + '"></label>'; };
    return '<div class="grid"><div class="card c6"><h2>Saklama ve örnekleme</h2>' + num("retention_days", "Telemetri geçmişi (gün)", s.retention_days, 1, 365) + num("history_every", "Geçmişe yazma aralığı (sn)", s.history_every, 5, 600) +
      num("live_interval", "Panel açıkken telemetri (sn)", s.live_interval, 1, 30) + num("idle_interval", "Panel kapalıyken telemetri (sn)", s.idle_interval, 5, 300) + num("audit_retention_days", "Etkinlik kaydı (gün)", s.audit_retention_days, 7, 3650) +
      num("command_retention_days", "Komut geçmişi (gün)", s.command_retention_days, 7, 3650) + '<button class="btn pri" data-act="settings-save">Kaydet</button></div>' +
      '<div class="card c6"><h2>Parola</h2><label class="field"><span>Mevcut parola</span><input type="password" id="pw_old" autocomplete="current-password"></label><label class="field"><span>Yeni parola (en az 10 karakter)</span><input type="password" id="pw_new" autocomplete="new-password"></label>' +
      '<div class="err" id="pw_err"></div><button class="btn" data-act="pw-save">Parolayı değiştir</button><p class="tiny dim">Değişince diğer oturumların kapanır.</p></div>' +
      '<div class="card c6"><h2>Sertifika</h2><p class="small dim">Panel yerel bir sertifika yetkilisiyle (CA) imzalı. Tarayıcı uyarısını kaldırmak için CA sertifikasını cihaza yükleyebilirsin.</p><p class="tiny mono wrap">' + esc(S.settings.ca_fingerprint) +
      '</p><a class="btn sm" href="/ca.crt">CA sertifikasını indir</a></div><div class="card c6"><h2>Açık oturumlar</h2><table class="t">' + S.settings.sessions.map(function (x) { return '<tr><td class="small">' + esc(x.ua.slice(0, 60)) + '</td><td class="small mono">' + esc(x.ip) + '</td><td class="small">' + esc(ago(x.last_seen)) + "</td></tr>"; }).join("") +
      '</table><button class="btn danger" data-act="logout">Çıkış yap</button><p class="tiny dim">Sürüm ' + esc(S.version) + "</p></div></div>";
  }

  var VIEW_FN = { overview: overview, devices: devicesView, audio: audioView, displays: displaysView, performance: performanceView, media: mediaView,
    profiles: profilesView, apps: appsView, integrations: integrationsView, activity: activityView, settings: settingsView };

  // ================= giriş / kurulum =================
  function loginView() {
    return '<div class="auth"><h1>APEX</h1><div class="dim">Control Center</div><form class="card" id="loginform"><label class="field"><span>Kullanıcı adı</span><input type="text" id="lg_user" autocomplete="username" autocapitalize="off"></label>' +
      '<label class="field"><span>Parola</span><input type="password" id="lg_pw" autocomplete="current-password"></label><div class="err" id="lg_err"></div><button class="btn pri" type="submit">Giriş yap</button></form></div>';
  }
  function setupView() {
    return '<div class="auth"><h1>APEX</h1><div class="dim">İlk kurulum</div><form class="card" id="setupform"><p class="small dim">Kurulum kodu sunucuda <span class="mono">data/setup-code.txt</span> dosyasında (docs/SERVER_DEPLOYMENT.md).</p>' +
      '<label class="field"><span>Kurulum kodu</span><input type="text" id="su_code" autocomplete="off" autocapitalize="characters"></label><label class="field"><span>Kullanıcı adı</span><input type="text" id="su_user" autocomplete="username" autocapitalize="off"></label>' +
      '<label class="field"><span>Parola (en az 10 karakter)</span><input type="password" id="su_pw" autocomplete="new-password"></label><label class="field"><span>Parola tekrar</span><input type="password" id="su_pw2" autocomplete="new-password"></label><div class="err" id="su_err"></div><button class="btn pri" type="submit">Hesabı oluştur</button></form></div>';
  }

  // ================= olaylar =================
  function closest(el, sel) { while (el && el !== document) { if (el.matches ? el.matches(sel) : el.webkitMatchesSelector(sel)) return el; el = el.parentNode; } return null; }
  function renderModal() {
    var m = S.modal, box = $("modal");
    if (!m) { if (box) box.parentNode.removeChild(box); return; }
    if (!box) { box = document.createElement("div"); box.id = "modal"; document.body.appendChild(box); }
    box.innerHTML = '<div class="modal-bg"><div class="modal"><h3>' + esc(m.title) + '</h3><p class="dim">' + esc(m.text) + "</p>" + (m.input !== undefined ? '<label class="field"><input type="text" id="modal_in" maxlength="60" value="' + esc(m.input) + '"></label>' : "") +
      '<button class="btn ' + (m.danger ? "danger" : "pri") + '" data-modal="ok">' + esc(m.ok || "Tamam") + '</button><button class="btn" data-modal="cancel">Vazgeç</button></div></div>';
  }
  document.addEventListener("click", function (e) {
    var el;
    if ((el = closest(e.target, "[data-modal]"))) {
      var m = S.modal; S.modal = null;
      if (el.getAttribute("data-modal") === "ok" && m) { var v = $("modal_in") ? $("modal_in").value : null; renderModal(); m.run(v); } else renderModal();
      return;
    }
    if ((el = closest(e.target, "[data-view]"))) {
      e.preventDefault(); S.view = el.getAttribute("data-view"); S.profileForm = null;
      if (S.view === "activity") S.activity = null; if (S.view === "settings") S.settings = null;
      if (S.view === "overview" || S.view === "integrations") refreshFinance();
      render(); return;
    }
    if ((el = closest(e.target, "[data-cmd]"))) {
      if (el.disabled) return;
      var p = {}; try { p = JSON.parse(el.getAttribute("data-params") || "{}"); } catch (x) { }
      send(el.getAttribute("data-cmd"), p); return;
    }
    if ((el = closest(e.target, "[data-range-h]"))) { S.histRange = +el.getAttribute("data-range-h"); loadHist(); renderMain(); return; }
    if ((el = closest(e.target, "[data-qmove]"))) {
      var i = +el.getAttribute("data-qmove"), j = i + (+el.getAttribute("data-dir"));
      if (j >= 0 && j < S.quick.length) { var t = S.quick[i]; S.quick[i] = S.quick[j]; S.quick[j] = t; saveQuick(); } return;
    }
    if ((el = closest(e.target, "[data-qdel]"))) { S.quick.splice(+el.getAttribute("data-qdel"), 1); saveQuick(); return; }
    if ((el = closest(e.target, "[data-pedit]"))) { S.profileForm = JSON.parse(JSON.stringify(S.profiles[+el.getAttribute("data-pedit")])); renderMain(); return; }
    if ((el = closest(e.target, "[data-pdel]"))) {
      var k = +el.getAttribute("data-pdel");
      S.modal = { title: "Profili sil", text: S.profiles[k].title + " silinecek.", ok: "Sil", danger: true, run: function () { var l = S.profiles.slice(); l.splice(k, 1); saveProfiles(l); } };
      renderModal(); return;
    }
    if ((el = closest(e.target, "[data-dev]"))) { deviceAction(el.getAttribute("data-dev"), el.getAttribute("data-id")); return; }
    if ((el = closest(e.target, "[data-act]"))) { action(el.getAttribute("data-act")); }
  });
  function deviceAction(act, id) {
    var d = S.devices.filter(function (x) { return x.id === id; })[0];
    if (!d) return;
    var done = function (r) { if (!r.ok) toast(r.error, "failed"); refresh(); };
    if (act === "rename") { S.modal = { title: "Cihaz adı", text: "", input: d.name, ok: "Kaydet", run: function (v) { api("POST", "/api/devices/" + id + "/rename", { name: v }).then(done); } }; return renderModal(); }
    if (act === "finance") return api("POST", "/api/devices/" + id + "/settings", { finance: d.perms.finance === false }).then(done);
    if (act === "rotate") { S.modal = { title: "Jetonu yenile", text: "Ajan bağlantısı kısa süre kesilir ve yeni bir jetonla bağlanır.", ok: "Yenile", run: function () { api("POST", "/api/devices/" + id + "/rotate", {}).then(done); } }; return renderModal(); }
    if (act === "revoke") { S.modal = { title: "Erişimi kaldır", text: d.name + " bir daha bağlanamaz; yeniden eşleştirmek gerekir. Diğer cihazlar etkilenmez.", ok: "Erişimi kaldır", danger: true, run: function () { api("POST", "/api/devices/" + id + "/revoke", {}).then(done); } }; return renderModal(); }
    if (act === "delete") { S.modal = { title: "Cihazı sil", text: d.name + " ve telemetri geçmişi silinecek. Etkinlik kaydı kalır.", ok: "Sil", danger: true, run: function () { api("POST", "/api/devices/" + id + "/delete", {}).then(done); } }; return renderModal(); }
  }
  function action(a) {
    if (a === "edit-quick") { S.editQuick = !S.editQuick; renderMain(); }
    else if (a === "quick-add") { var p = presets()[+$("qadd").value]; if (p) { S.quick.push(p); saveQuick(); } }
    else if (a === "pair") api("POST", "/api/pairing", {}).then(function (r) { if (r.ok) { S.pairing = r; renderMain(); } else toast(r.error, "failed"); });
    else if (a === "copykey") { copy(S.pairing && S.pairing.key); }
    else if (a === "profile-new") { S.profileForm = { title: "" }; renderMain(); }
    else if (a === "profile-cancel") { S.profileForm = null; renderMain(); }
    else if (a === "profile-save") {
      var f = readProfileForm(), list = S.profiles.slice(), found = false;
      for (var i = 0; i < list.length; i++) if (f.id && list[i].id === f.id) { list[i] = f; found = true; }
      if (!found) list.push(f);
      saveProfiles(list, function () { S.profileForm = null; });
    }
    else if (a === "wol-save") api("POST", "/api/devices/" + S.dev + "/settings", { wol_mac: $("wol_mac").value.trim(), wol_broadcast: $("wol_bc").value.trim() }).then(function (r) { toast(r.ok ? "Kaydedildi" : r.error, r.ok ? "completed" : "failed"); refresh(); });
    else if (a === "activity-more") { var last = S.activity[S.activity.length - 1]; if (last) loadActivity(last.ts); }
    else if (a === "activity-reload") { S.activity = null; renderMain(); }
    else if (a === "settings-save") {
      var body = {}; ["retention_days", "history_every", "live_interval", "idle_interval", "audit_retention_days", "command_retention_days"].forEach(function (k) { body[k] = +$("set_" + k).value; });
      api("POST", "/api/settings", body).then(function (r) { toast(r.ok ? "Ayarlar kaydedildi" : r.error, r.ok ? "completed" : "failed"); S.settings = null; renderMain(); });
    }
    else if (a === "pw-save") api("POST", "/api/password", { old: $("pw_old").value, "new": $("pw_new").value }).then(function (r) { if (r.ok) { toast("Parola değişti", "completed"); S.settings = null; renderMain(); } else $("pw_err").textContent = r.error; });
    else if (a === "logout") api("POST", "/api/logout", {}).then(function () { S.user = null; S.csrf = null; closeEvents(); render(); });
  }
  function copy(text) {
    if (!text) return;
    if (navigator.clipboard && window.isSecureContext) { navigator.clipboard.writeText(text).then(function () { toast("Kopyalandı", "completed"); }); return; }
    var r = document.createRange(), el = $("pairkey"); if (!el) return; r.selectNodeContents(el); var s = window.getSelection(); s.removeAllRanges(); s.addRange(r);
    try { document.execCommand("copy"); toast("Kopyalandı", "completed"); } catch (x) { toast("Seçili; elle kopyala", ""); }
  }
  document.addEventListener("change", function (e) {
    var el = e.target, k = el.getAttribute && el.getAttribute("data-range");
    if (el.id === "devsel") { S.dev = el.value; renderMain(); return; }
    if (!k) return;
    S.dragging = false;
    var v = parseInt(el.value, 10);
    if (k === "audio.volume") send("audio.volume", { level: v });
    else if (k === "audio.volume.in") send("audio.volume", { level: v, direction: "in" });
    else if (k === "audio.app_volume") send("audio.app_volume", { app: el.getAttribute("data-app"), level: v });
  });
  ["mousedown", "touchstart"].forEach(function (t) { document.addEventListener(t, function (e) { if (e.target.type === "range") S.dragging = true; }, true); });
  ["mouseup", "touchend", "touchcancel"].forEach(function (t) { document.addEventListener(t, function () { setTimeout(function () { S.dragging = false; }, 400); }, true); });
  document.addEventListener("submit", function (e) {
    e.preventDefault();
    if (e.target.id === "loginform") {
      api("POST", "/api/login", { username: $("lg_user").value.trim(), password: $("lg_pw").value }).then(function (r) {
        if (r.ok) { S.user = r.user; S.csrf = r.csrf; start(); } else $("lg_err").textContent = r.error || "Giriş başarısız";
      });
    } else if (e.target.id === "setupform") {
      if ($("su_pw").value !== $("su_pw2").value) { $("su_err").textContent = "Parolalar aynı değil"; return; }
      api("POST", "/api/setup", { code: $("su_code").value.trim(), username: $("su_user").value.trim(), password: $("su_pw").value }).then(function (r) {
        if (r.ok) { S.user = r.user; S.csrf = r.csrf; S.setup = false; start(); } else $("su_err").textContent = r.error;
      });
    }
  });

  // ================= açılış =================
  function refreshFinance() { api("GET", "/api/finance").then(function (r) { if (r.ok) { S.finance = r.finance; schedule(); } }); }
  function refresh() {
    return api("GET", "/api/overview").then(function (r) {
      if (!r.ok) return;
      S.offset = now() - r.server_time;
      S.devices = r.devices; S.finance = r.finance; S.quick = r.quick_actions; S.profiles = r.profiles;
      if (!dev()) S.dev = (S.devices.filter(function (x) { return x.online && !x.mock; })[0] || S.devices[0] || {}).id || null;
      renderMain();
    });
  }
  function start() {
    api("GET", "/api/catalog").then(function (c) { S.catalog = c; render(); refresh(); openEvents(); });
  }
  setInterval(function () {
    if (!S.user) return;
    if (S.displayUntil && now() < S.displayUntil + 2) schedule();
    if (S.pairing && S.view === "devices") schedule();
    toasts();
  }, 1000);
  setInterval(function () { if (S.user) { refreshFinance(); if (!es) refresh(); } }, 60000);
  api("GET", "/api/session").then(function (r) {
    S.version = r.version || ""; S.setup = !!r.setup_required;
    if (r.user) { S.user = r.user; S.csrf = r.csrf; start(); } else render();
  });
})();
