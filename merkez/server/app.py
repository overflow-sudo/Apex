"""
HTTPS sunucusu: web paneli, panel API'si (/api/...), SSE olay akışı (/api/events) ve ajan WebSocket'i (/agent).

Güvenlik (docs/SECURITY.md):
- TLS 1.2+ (yerel CA). Oturum çerezi HttpOnly + Secure + SameSite=Strict, sunucuda sadece hash'i durur.
- Durum değiştiren her istek: JSON Content-Type + X-CSRF-Token (oturuma bağlı) + Origin denetimi.
- Host başlığı beyaz listesi (DNS rebinding). Giriş/eşleştirme/komut hız sınırları. Her olay denetim kaydına yazılır.
"""
import base64, hmac, json, mimetypes, os, re, socket, ssl, threading, time, traceback
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from merkez import VERSION, ws
from merkez import protocol as P
from merkez.server import auth
from merkez.server.hub import log

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
COOKIE = "acc_sid"
MAX_BODY = 64 * 1024
CSP = ("default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; connect-src 'self'; "
       "frame-ancestors 'none'; base-uri 'none'; form-action 'self'")


class App:
    def __init__(self, db, hub, allowed_hosts, setup_code_path=None, ca_path=None, secure=True):
        self.db, self.hub = db, hub
        self.allowed_hosts = set(h.lower() for h in allowed_hosts)
        self.setup_code_path = setup_code_path
        self.ca_path = ca_path
        self.secure = secure
        self.sessions = auth.Sessions(db)
        self.login_ip = auth.RateLimiter(10, 900, block=900)
        self.login_user = auth.RateLimiter(5, 900, block=900)
        self.cmd_limit = auth.RateLimiter(60, 60)
        self.api_limit = auth.RateLimiter(600, 60)

    def needs_setup(self):
        return self.db.one("SELECT COUNT(*) n FROM users")["n"] == 0


ROUTES = []


def route(method, pattern, auth_required=True):
    rx = re.compile("^" + pattern + "$")

    def deco(fn):
        ROUTES.append((method, rx, auth_required, fn))
        return fn
    return deco


class HttpError(Exception):
    def __init__(self, code, message, extra=None):
        Exception.__init__(self, message)
        self.code, self.message, self.extra = code, message, extra or {}


class Handler(BaseHTTPRequestHandler):
    server_version = "APEX-ControlCenter"
    sys_version = ""
    protocol_version = "HTTP/1.1"

    # ---------- bağlantı ----------
    def setup(self):
        ctx = self.server.ssl_ctx
        self.request.settimeout(10)
        if ctx:
            self.request = ctx.wrap_socket(self.request, server_side=True)
        self.request.settimeout(60)
        BaseHTTPRequestHandler.setup(self)

    def log_message(self, *a):
        pass

    @property
    def app(self):
        return self.server.app

    @property
    def ip(self):
        return self.client_address[0]

    # ---------- cevap ----------
    def _headers(self, code, ctype, length=None, extra=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        if length is not None:
            self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", CSP)
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()

    def send_bytes(self, code, data, ctype, extra=None):
        self._headers(code, ctype, len(data), extra)
        if self.command != "HEAD":
            try:
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError, ssl.SSLError, OSError):
                self.close_connection = True

    def send_json(self, code, obj, extra=None):
        self.send_bytes(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8", extra)

    # ---------- istek yardımcıları ----------
    def host_ok(self):
        host = (self.headers.get("Host") or "").strip().lower()
        if host.startswith("["):
            name = host[1:host.find("]")] if "]" in host else host
        else:
            name = host.rsplit(":", 1)[0] if ":" in host else host
        return name in self.app.allowed_hosts

    def origin_ok(self):
        origin = self.headers.get("Origin")
        if origin is None:
            return True
        host = (self.headers.get("Host") or "").lower()
        return origin.lower() in ("https://" + host, ("http://" + host) if not self.app.secure else "")

    def cookie_sid(self):
        c = SimpleCookie()
        try:
            c.load(self.headers.get("Cookie") or "")
        except Exception:
            return None
        m = c.get(COOKIE)
        return m.value if m else None

    def body(self):
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if ctype != "application/json":
            raise HttpError(415, "Content-Type application/json olmalı")
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise HttpError(400, "Geçersiz uzunluk")
        if n > MAX_BODY:
            raise HttpError(413, "İstek çok büyük")
        raw = self.rfile.read(n) if n else b"{}"
        try:
            d = json.loads(raw.decode("utf-8") or "{}")
        except ValueError:
            raise HttpError(400, "Geçersiz JSON")
        if not isinstance(d, dict):
            raise HttpError(400, "JSON nesnesi bekleniyor")
        return d

    def set_cookie(self, sid, max_age=auth.SESSION_MAX):
        attrs = "Path=/; HttpOnly; SameSite=Strict; Max-Age=%d" % max_age
        if self.app.secure:
            attrs += "; Secure"
        return {"Set-Cookie": "%s=%s; %s" % (COOKIE, sid, attrs)}

    # ---------- yönlendirme ----------
    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        self._dispatch("GET")

    def do_POST(self):
        self._dispatch("POST")

    def _dispatch(self, method):
        try:
            if not self.host_ok():
                raise HttpError(421, "Bu adres bu sunucu için tanımlı değil")
            path = urlsplit(self.path).path
            if method == "GET" and path == "/agent":
                return self.agent()
            if method == "GET" and not path.startswith("/api/"):
                return self.static(path)
            if not self.app.api_limit.check(self.ip):
                raise HttpError(429, "Çok fazla istek")
            for m, rx, need_auth, fn in ROUTES:
                if m != method:
                    continue
                mt = rx.match(path)
                if not mt:
                    continue
                self.session = self.user = None
                if method == "POST" and not self.origin_ok():
                    raise HttpError(403, "Origin reddedildi")
                if method == "POST" and (self.headers.get("Content-Type") or "").split(";")[0].strip().lower() != "application/json":
                    raise HttpError(415, "Content-Type application/json olmalı")   # CSRF: basit form/metin POST'ları
                if need_auth:
                    self.session, self.user = self.app.sessions.get(self.cookie_sid())
                    if not self.user:
                        raise HttpError(401, "Oturum açman gerekiyor")
                    if method == "POST":
                        tok = self.headers.get("X-CSRF-Token") or ""
                        if not hmac.compare_digest(tok.encode(), self.session["csrf"].encode()):
                            raise HttpError(403, "CSRF doğrulaması başarısız")
                return fn(self, *mt.groups())
            raise HttpError(404, "Bulunamadı")
        except HttpError as e:
            out = {"ok": False, "error": e.message}
            out.update(e.extra)
            self.send_json(e.code, out)
        except (BrokenPipeError, ConnectionResetError, ssl.SSLError):
            self.close_connection = True
        except Exception:
            traceback.print_exc()
            try:
                self.send_json(500, {"ok": False, "error": "Sunucu hatası"})
            except Exception:
                pass

    # ---------- statik ----------
    def static(self, path):
        if path == "/ca.crt" and self.app.ca_path and os.path.exists(self.app.ca_path):
            with open(self.app.ca_path, "rb") as f:
                return self.send_bytes(200, f.read(), "application/x-x509-ca-cert",
                                       {"Content-Disposition": 'attachment; filename="apex-control-center-ca.crt"'})
        name = "index.html" if path in ("/", "/index.html") else path.lstrip("/")
        if "/" in name or name.startswith(".") or name not in os.listdir(WEB):
            name = "index.html"            # tek sayfalık uygulama: bilinmeyen yollar panele gider
        full = os.path.join(WEB, name)
        with open(full, "rb") as f:
            data = f.read()
        ctype = mimetypes.guess_type(name)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype.endswith("javascript"):
            ctype += "; charset=utf-8"
        self.send_bytes(200, data, ctype)

    # ---------- ajan ----------
    def agent(self):
        origin = self.headers.get("Origin")
        if origin is not None and not self.origin_ok():       # tarayıcıdan başka sitenin açtığı WebSocket
            raise HttpError(403, "Origin reddedildi")
        conn = ws.server_handshake(self)
        if not conn:
            raise HttpError(400, "WebSocket bekleniyor")
        self.app.hub.handle_agent(conn, self.ip)
        self.close_connection = True

    # ---------- SSE ----------
    def events(self):
        self._headers(200, "text/event-stream; charset=utf-8", extra={"Connection": "close"})
        self.close_connection = True
        q = self.app.hub.subscribe()
        sid = self.cookie_sid()
        last_check = time.time()
        try:
            self.wfile.write(b"retry: 3000\n\n")
            self.wfile.flush()
            while True:
                try:
                    msg = q.get(timeout=15)
                    self.wfile.write(("data: %s\n\n" % msg).encode("utf-8"))
                except Exception:
                    self.wfile.write(b": ping\n\n")
                self.wfile.flush()
                if time.time() - last_check > 60:          # çıkış yapıldıysa akışı kapat
                    last_check = time.time()
                    if not self.app.sessions.get(sid)[1]:
                        break
        except (BrokenPipeError, ConnectionResetError, ssl.SSLError, OSError):
            pass
        finally:
            self.app.hub.unsubscribe(q)


# ======================= API =======================
def _audit(h, event, detail=None, device_id=None):
    h.app.db.audit(event, detail, user=h.user, device_id=device_id, ip=h.ip)


@route("GET", "/api/health", auth_required=False)
def health(h):
    h.app.db.one("SELECT 1 x")
    h.send_json(200, {"ok": True, "version": VERSION})


@route("GET", "/api/session", auth_required=False)
def session_info(h):
    s, u = h.app.sessions.get(h.cookie_sid())
    h.send_json(200, {"ok": True, "user": {"username": u["username"], "role": u["role"]} if u else None,
                      "csrf": s["csrf"] if s else None, "setup_required": h.app.needs_setup(), "version": VERSION})


@route("POST", "/api/setup", auth_required=False)
def setup(h):
    app = h.app
    if not app.needs_setup():
        raise HttpError(409, "Kurulum zaten tamamlanmış")
    if not app.login_ip.check(h.ip):
        raise HttpError(429, "Çok fazla deneme, 15 dk sonra tekrar dene")
    d = h.body()
    try:
        with open(app.setup_code_path, encoding="utf-8") as f:
            code = f.read().strip()
    except (OSError, TypeError):
        raise HttpError(409, "Kurulum kodu dosyası yok. Sunucuda: python -m merkez.server setup-code")
    if not code or not hmac.compare_digest(str(d.get("code", "")).strip().encode(), code.encode()):
        app.db.audit("setup.failed", ip=h.ip)
        raise HttpError(403, "Kurulum kodu yanlış")
    username = str(d.get("username") or "").strip()
    if not re.match(r"^[A-Za-z0-9_.-]{3,32}$", username):
        raise HttpError(400, "Kullanıcı adı 3-32 karakter: harf, rakam, _ . -")
    problem = auth.password_problem(d.get("password"), username)
    if problem:
        raise HttpError(400, problem)
    with app.db.lock:
        if not app.needs_setup():
            raise HttpError(409, "Kurulum zaten tamamlanmış")
        app.db.x("INSERT INTO users(username, pw, role, created) VALUES(?,?,?,?)",
                 (username, auth.hash_password(d["password"]), "admin", time.time()))
    try:
        os.remove(app.setup_code_path)
    except OSError:
        pass
    u = app.db.one("SELECT id, username, role FROM users WHERE username=?", (username,))
    sid, csrf = app.sessions.create(u["id"], h.ip, h.headers.get("User-Agent"))
    app.db.audit("setup.done", {"username": username}, user=u, ip=h.ip)
    h.send_json(200, {"ok": True, "csrf": csrf, "user": {"username": username, "role": "admin"}}, h.set_cookie(sid))


@route("POST", "/api/login", auth_required=False)
def login(h):
    app = h.app
    d = h.body()
    username = str(d.get("username") or "")[:64].strip()
    pw = d.get("password")
    if not app.login_ip.check(h.ip) or not app.login_user.check(username.lower()):
        app.db.audit("login.rate_limited", {"username": username}, ip=h.ip)
        raise HttpError(429, "Çok fazla deneme, 15 dk sonra tekrar dene")
    u = app.db.one("SELECT * FROM users WHERE username=? AND disabled=0", (username,))
    ok = auth.verify_password(pw if isinstance(pw, str) else "", u["pw"] if u else auth.DUMMY_HASH) and u is not None
    if not ok:
        app.db.audit("login.failed", {"username": username}, ip=h.ip)
        raise HttpError(401, "Kullanıcı adı ya da parola yanlış")
    app.login_user.reset(username.lower())
    sid, csrf = app.sessions.create(u["id"], h.ip, h.headers.get("User-Agent"))
    app.db.x("UPDATE users SET last_login=? WHERE id=?", (time.time(), u["id"]))
    app.db.audit("login.success", user=u, ip=h.ip)
    h.send_json(200, {"ok": True, "csrf": csrf, "user": {"username": u["username"], "role": u["role"]}}, h.set_cookie(sid))


@route("POST", "/api/logout")
def logout(h):
    h.app.sessions.delete(h.cookie_sid())
    _audit(h, "logout")
    h.send_json(200, {"ok": True}, h.set_cookie("", 0))


@route("POST", "/api/password")
def change_password(h):
    d = h.body()
    u = h.app.db.one("SELECT * FROM users WHERE id=?", (h.user["id"],))
    if not auth.verify_password(str(d.get("old") or ""), u["pw"]):
        _audit(h, "password.failed")
        raise HttpError(403, "Mevcut parola yanlış")
    problem = auth.password_problem(d.get("new"), u["username"])
    if problem:
        raise HttpError(400, problem)
    h.app.db.x("UPDATE users SET pw=? WHERE id=?", (auth.hash_password(d["new"]), u["id"]))
    h.app.sessions.delete_user(u["id"], except_sid=h.cookie_sid())      # diğer oturumlar kapanır
    _audit(h, "password.changed")
    h.send_json(200, {"ok": True})


@route("GET", "/api/events")
def events(h):
    h.events()


@route("GET", "/api/catalog")
def catalog(h):
    cmds = {}
    for name, spec in list(P.COMMANDS.items()) + list(P.SERVER_COMMANDS.items()):
        cmds[name] = {"title": spec["title"], "risk": spec["risk"], "confirm": bool(spec.get("confirm")),
                      "params": {k: list(v) for k, v in spec["params"].items()}, "server": name in P.SERVER_COMMANDS}
    h.send_json(200, {"ok": True, "commands": cmds, "states": P.STATE_LABELS})


@route("GET", "/api/overview")
def overview(h):
    db = h.app.db
    h.send_json(200, {"ok": True, "devices": h.app.hub.devices(full=True), "finance": h.app.hub.finance_snapshot(),
                      "quick_actions": db.setting("quick_actions"), "profiles": db.setting("profiles"),
                      "server_time": time.time()})


@route("GET", "/api/devices")
def devices(h):
    h.send_json(200, {"ok": True, "devices": h.app.hub.devices(full=False)})


def _device(h, did):
    d = h.app.hub.device_summary(did, full=True)
    if not d:
        raise HttpError(404, "Cihaz yok")
    return d


@route("GET", "/api/devices/([A-Za-z0-9_]+)")
def device(h, did):
    d = _device(h, did)
    d["recent_commands"] = [h.app.hub.command_row(r["id"]) for r in
                            h.app.db.q("SELECT id FROM commands WHERE device_id=? ORDER BY created DESC LIMIT 20", (did,))]
    h.send_json(200, {"ok": True, "device": d})


@route("GET", "/api/devices/([A-Za-z0-9_]+)/telemetry")
def device_telemetry(h, did):
    _device(h, did)
    q = parse_qs(urlsplit(h.path).query)
    try:
        minutes = int((q.get("minutes") or ["60"])[0])
    except ValueError:
        minutes = 60
    h.send_json(200, {"ok": True, "points": h.app.hub.history(did, minutes), "latest": h.app.hub.latest.get(did)})


@route("GET", "/api/devices/([A-Za-z0-9_]+)/cover")
def device_cover(h, did):
    sess = h.app.hub.agents.get(did)
    if not sess or not sess.cover:
        raise HttpError(404, "Kapak yok")
    try:
        data = base64.b64decode(sess.cover)
    except Exception:
        raise HttpError(404, "Kapak yok")
    ctype = "image/png" if data[:4] == b"\x89PNG" else "image/jpeg"
    h.send_bytes(200, data, ctype)


@route("POST", "/api/devices/([A-Za-z0-9_]+)/commands")
def device_command(h, did):
    if not h.app.cmd_limit.check(h.user["id"]):
        raise HttpError(429, "Çok fazla komut, biraz bekle")
    d = h.body()
    name = d.get("name")
    if not isinstance(name, str):
        raise HttpError(400, "Komut adı eksik")
    row = h.app.hub.dispatch(h.user, did, name, d.get("params") or {}, confirm=d.get("confirm") is True, ip=h.ip)
    code = 200 if row["status"] != P.REJECTED else (409 if row.get("error_code") in ("offline", "needs_confirm") else 400)
    h.send_json(code, {"ok": row["status"] != P.REJECTED, "command": row, "error": row.get("error"),
                       "error_code": row.get("error_code")})


@route("POST", "/api/devices/([A-Za-z0-9_]+)/rename")
def device_rename(h, did):
    name = str(h.body().get("name") or "").strip()[:60]
    if not name:
        raise HttpError(400, "Ad boş olamaz")
    if not h.app.db.x("UPDATE devices SET name=? WHERE id=?", (name, did)):
        raise HttpError(404, "Cihaz yok")
    _audit(h, "device.rename", {"name": name}, did)
    h.app.hub.emit("device", h.app.hub.device_summary(did))
    h.send_json(200, {"ok": True})


@route("POST", "/api/devices/([A-Za-z0-9_]+)/revoke")
def device_revoke(h, did):
    if not h.app.hub.revoke(did, h.user, h.ip):
        raise HttpError(404, "Cihaz yok")
    h.send_json(200, {"ok": True})


@route("POST", "/api/devices/([A-Za-z0-9_]+)/delete")
def device_delete(h, did):
    if not h.app.hub.delete_device(did, h.user, h.ip):
        raise HttpError(409, "Önce cihazın erişimini kaldır")
    h.send_json(200, {"ok": True})


@route("POST", "/api/devices/([A-Za-z0-9_]+)/rotate")
def device_rotate(h, did):
    if not h.app.hub.request_rotation(did, h.user, h.ip):
        raise HttpError(404, "Cihaz yok")
    h.send_json(200, {"ok": True})


@route("POST", "/api/devices/([A-Za-z0-9_]+)/settings")
def device_settings(h, did):
    d = h.body()
    dev = h.app.hub.device_row(did)
    if not dev:
        raise HttpError(404, "Cihaz yok")
    perms = json.loads(dev["perms"] or "{}")
    if "finance" in d:
        perms["finance"] = d["finance"] is True
    mac = d.get("wol_mac", dev["wol_mac"]) or ""
    bc = d.get("wol_broadcast", dev["wol_broadcast"]) or ""
    if mac and not re.match(r"^([0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}$", mac):
        raise HttpError(400, "MAC adresi biçimi: AA:BB:CC:DD:EE:FF")
    if bc and not re.match(r"^\d{1,3}(\.\d{1,3}){3}$", bc):
        raise HttpError(400, "Yayın adresi biçimi: 192.168.1.255")
    h.app.db.x("UPDATE devices SET perms=?, wol_mac=?, wol_broadcast=? WHERE id=?", (json.dumps(perms), mac, bc, did))
    sess = h.app.hub.agents.get(did)
    if sess:
        sess.perms = perms
    _audit(h, "device.settings", {"perms": perms, "wol_mac": bool(mac), "wol_broadcast": bc}, did)
    h.app.hub.emit("device", h.app.hub.device_summary(did))
    h.send_json(200, {"ok": True})


@route("POST", "/api/pairing")
def pairing(h):
    code, expires = h.app.hub.create_pairing(h.user, h.ip)
    host = (h.headers.get("Host") or "").strip()
    fp = h.app.hub.ca_fingerprint[:16]
    key = "acc1:%s:%s:%s" % (host, code, fp)
    h.send_json(200, {"ok": True, "code": code[:4] + "-" + code[4:], "key": key, "expires": expires,
                      "fingerprint": h.app.hub.ca_fingerprint})


@route("GET", "/api/commands")
def commands(h):
    q = parse_qs(urlsplit(h.path).query)
    did = (q.get("device") or [None])[0]
    try:
        limit = max(1, min(int((q.get("limit") or ["50"])[0]), 200))
    except ValueError:
        limit = 50
    rows = h.app.db.q("SELECT id FROM commands %s ORDER BY created DESC LIMIT ?" % ("WHERE device_id=?" if did else ""),
                      ((did, limit) if did else (limit,)))
    h.send_json(200, {"ok": True, "commands": [h.app.hub.command_row(r["id"]) for r in rows]})


@route("GET", "/api/commands/([a-f0-9]{32})")
def command(h, cid):
    row = h.app.hub.command_row(cid)
    if not row:
        raise HttpError(404, "Komut yok")
    h.send_json(200, {"ok": True, "command": row})


@route("GET", "/api/finance")
def finance(h):
    h.send_json(200, {"ok": True, "finance": h.app.hub.finance_snapshot()})


@route("GET", "/api/activity")
def activity(h):
    q = parse_qs(urlsplit(h.path).query)
    try:
        before = float((q.get("before") or [time.time() + 1])[0])
        limit = max(1, min(int((q.get("limit") or ["100"])[0]), 500))
    except ValueError:
        before, limit = time.time() + 1, 100
    rows = h.app.db.q("SELECT a.*, d.name AS device_name FROM audit a LEFT JOIN devices d ON d.id=a.device_id "
                      "WHERE a.ts<? ORDER BY a.ts DESC LIMIT ?", (before, limit))
    for r in rows:
        r["detail"] = json.loads(r["detail"]) if r["detail"] else None
    h.send_json(200, {"ok": True, "events": rows})


SETTING_RULES = {
    "retention_days": (1, 365), "audit_retention_days": (7, 3650), "command_retention_days": (7, 3650),
    "history_every": (5, 600), "live_interval": (1, 30), "idle_interval": (5, 300),
}


@route("GET", "/api/settings")
def settings_get(h):
    db = h.app.db
    h.send_json(200, {"ok": True, "settings": {k: db.setting(k) for k in SETTING_RULES},
                      "sessions": db.q("SELECT created, last_seen, ip, ua FROM sessions WHERE user_id=? ORDER BY last_seen DESC",
                                       (h.user["id"],)),
                      "ca_fingerprint": h.app.hub.ca_fingerprint})


@route("POST", "/api/settings")
def settings_set(h):
    d = h.body()
    changed = {}
    for k, (lo, hi) in SETTING_RULES.items():
        if k in d:
            v = d[k]
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not lo <= v <= hi:
                raise HttpError(400, "%s: %s-%s arası olmalı" % (k, lo, hi))
            h.app.db.set_setting(k, v)
            changed[k] = v
    _audit(h, "settings.change", changed)
    h.app.hub._push_intervals()
    h.send_json(200, {"ok": True})


def _check_action(a):
    if not isinstance(a, dict):
        raise HttpError(400, "Geçersiz düğme")
    title = str(a.get("title") or "").strip()[:40]
    if not title:
        raise HttpError(400, "Düğme adı boş olamaz")
    try:
        params = P.validate_params(a.get("command"), a.get("params") or {})
    except P.ProtocolError as e:
        raise HttpError(400, "%s: %s" % (title, e.message))
    icon = str(a.get("icon") or "bolt")[:20]
    return {"title": title, "icon": icon if re.match(r"^[a-z_]+$", icon) else "bolt", "command": a["command"], "params": params}


@route("POST", "/api/quick-actions")
def quick_actions(h):
    items = h.body().get("items")
    if not isinstance(items, list) or len(items) > 24:
        raise HttpError(400, "En fazla 24 düğme")
    clean = [_check_action(a) for a in items]
    h.app.db.set_setting("quick_actions", clean)
    _audit(h, "quick_actions.change", {"count": len(clean)})
    h.send_json(200, {"ok": True, "items": clean})


@route("POST", "/api/profiles")
def profiles(h):
    items = h.body().get("items")
    if not isinstance(items, list) or len(items) > 24:
        raise HttpError(400, "En fazla 24 profil")
    clean = []
    for p in items:
        if not isinstance(p, dict) or not str(p.get("title") or "").strip():
            raise HttpError(400, "Profil adı boş olamaz")
        try:
            body = P.validate_profile({k: v for k, v in p.items() if k not in ("title", "id")})
        except P.ProtocolError as e:
            raise HttpError(400, "%s: %s" % (p.get("title"), e.message))
        pid = str(p.get("id") or "")
        clean.append({"id": pid if re.match(r"^p_[a-f0-9]{8}$", pid) else "p_" + os.urandom(4).hex(),
                      "title": str(p["title"]).strip()[:40], **body})
    h.app.db.set_setting("profiles", clean)
    _audit(h, "profiles.change", {"count": len(clean)})
    h.send_json(200, {"ok": True, "items": clean})


# ======================= sunucu =======================
class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 64

    def __init__(self, addr, app, ssl_ctx):
        self.app = app
        self.ssl_ctx = ssl_ctx
        family = socket.AF_INET6 if ":" in addr[0] else socket.AF_INET
        self.address_family = family
        ThreadingHTTPServer.__init__(self, addr, Handler)

    def handle_error(self, request, client_address):
        import sys
        e = sys.exc_info()[1]
        if isinstance(e, (ssl.SSLError, ConnectionError, socket.timeout, OSError)):
            return                  # tarayıcının sertifikayı reddetmesi, yarım bağlantılar vs.
        ThreadingHTTPServer.handle_error(self, request, client_address)


def ssl_context(cert, key):
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(cert, key)
    return ctx


def serve(app, binds, port, ssl_ctx):
    servers = []
    for host in binds:
        srv = Server((host, port), app, ssl_ctx)
        threading.Thread(target=srv.serve_forever, name="http-" + host, daemon=True).start()
        servers.append(srv)
        log("dinleniyor: %s://%s:%d" % ("https" if ssl_ctx else "http", host, port))
    return servers
