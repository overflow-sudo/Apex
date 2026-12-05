"""
Ajan bağlantı katmanı: merkeze TLS WebSocket ile kendisi bağlanır (Windows'ta port açmaz).

- Yeniden bağlanma: üstel bekleme 1, 2, 4 … 60 sn (+ rastgele sapma). 'unauthorized' / 'revoked' gelirse durur,
  agent.json değişene (yeniden eşleştirme) kadar bekler.
- Heartbeat 15 sn. Telemetri aralığı merkezden gelir (panel açıkken 2 sn, kapalıyken 10 sn).
- Komutlar: katalogda olmalı, parametreleri yeniden doğrulanır, süresi dolmuşsa (expires_at, merkez saatine göre)
  reddedilir, aynı command_id ikinci kez çalışmaz (son 24 saatin kimlikleri diske yazılır).
- Çalıştırma ayrı iş parçacığında: uzun bir mod geçişi medya komutlarını ve telemetriyi bekletmez.
- 'active' fonksiyonu False dönerken (Windows oturumu ekranda değil) bağlanılmaz, açık bağlantı kapatılır.
"""
import hashlib, json, random, socket, ssl, threading, time, traceback

from merkez import VERSION, ws
from merkez import protocol as P

HEARTBEAT = 15
MAX_PARALLEL = 4


class Fatal(Exception):
    """Yeniden denemenin anlamı olmayan hata (jeton geçersiz, cihaz kaldırıldı)."""


class CommandFailed(Exception):
    def __init__(self, message, result=None):
        Exception.__init__(self, message)
        self.result = result


class AgentClient:
    def __init__(self, store, adapter, log=print, active=None, on_finance=None):
        self.store = store
        self.adapter = adapter
        self.log = log
        self.active = active or (lambda: True)
        self.on_finance = on_finance
        self.stop_event = threading.Event()
        self.status = {"state": "başlıyor", "since": time.time(), "error": "", "server": "", "device": ""}
        self.conn = None
        self.offset = 0.0                       # merkez saati - yerel saat
        self.interval = 10
        self.seen = store.load_seen()
        self.seen_lock = threading.Lock()
        self.slots = threading.BoundedSemaphore(MAX_PARALLEL)
        self.state_dirty = threading.Event()
        self._last_state = None
        self._fatal_mtime = None

    # ---------- dış arayüz ----------
    def start(self):
        threading.Thread(target=self.run, name="merkez-ajan", daemon=True).start()

    def stop(self):
        self.stop_event.set()
        self._drop()

    def _set(self, state, error=""):
        if self.status["state"] != state or self.status["error"] != error:
            self.status.update(state=state, error=error, since=time.time())
            self.log("merkez: %s%s" % (state, (" · " + error) if error else ""))

    def _drop(self):
        c = self.conn
        self.conn = None
        if c:
            c.close()

    # ---------- ana döngü ----------
    def run(self):
        backoff = 1.0
        while not self.stop_event.is_set():
            if not self.store.exists():
                self._set("eşleşmemiş")
                self.stop_event.wait(10)
                continue
            if self.store.paused():
                self._set("kullanıcı durdurdu")
                self.stop_event.wait(3)
                continue
            if self._fatal_mtime is not None:
                if self.store.mtime() == self._fatal_mtime:
                    self.stop_event.wait(10)
                    continue
                self._fatal_mtime = None            # yeniden eşleştirildi
            if self.active() is not True:
                self._set("beklemede", "Windows oturumu ekranda değil")
                self.stop_event.wait(2)
                continue
            started = time.time()
            try:
                self._session()
                backoff = 1.0
            except Fatal as e:
                self._set("erişim yok", str(e))
                self._fatal_mtime = self.store.mtime()
                continue
            except Exception as e:
                self._set("bağlantı yok", _short(e))
            finally:
                self._drop()
            if self.stop_event.is_set():
                break
            if time.time() - started > 60:
                backoff = 1.0
            wait = backoff * (0.8 + random.random() * 0.4)
            backoff = min(backoff * 2, 60.0)
            self.stop_event.wait(wait)

    def _ctx(self, cfg):
        ctx = ssl.create_default_context(cadata=cfg["ca_pem"])     # sadece eşleşmede sabitlenen CA'ya güven
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        return ctx

    def _session(self):
        cfg = self.store.load()
        host, port = cfg["server_host"], int(cfg["server_port"])
        self.status.update(server="%s:%d" % (host, port), device=cfg.get("device_name", ""))
        self._set("bağlanıyor")
        conn = ws.connect(host, port, "/agent", ssl_context=self._ctx(cfg), timeout=15)
        self.conn = conn
        conn.set_timeout(20)
        conn.send_json(hello_message(self.adapter, cfg.get("mock", False)))
        h = conn.recv_json()
        if h.get("type") == "error":
            raise Fatal(h.get("message")) if h.get("code") in ("mock_disabled", "bad_protocol") else IOError(h.get("message"))
        conn.send_json({"type": "authenticate", "device_id": cfg["device_id"], "token": self.store.token()})
        a = conn.recv_json()
        if a.get("type") == "error":
            if a.get("code") in ("unauthorized", "revoked"):
                raise Fatal(a.get("message") or "yetkisiz")
            raise IOError(a.get("message") or a.get("code"))
        if a.get("type") != "authenticated":
            raise IOError("beklenmeyen cevap")
        self.offset = float(a.get("server_time") or time.time()) - time.time()
        if a.get("rotate_token"):
            self.store.set_token(a["rotate_token"])          # önce diske, sonra yeni jetonla yeniden bağlan
            self.log("merkez: jeton yenilendi")
            return
        conn.set_timeout(HEARTBEAT * 3 + 10)
        self._set("bağlı")
        conn.send_json(self._capabilities())
        self._last_state = None
        self.state_dirty.set()
        alive = threading.Event()
        for target in (self._heartbeat_loop, self._telemetry_loop, self._state_loop):
            threading.Thread(target=target, args=(conn, alive), daemon=True).start()
        try:
            while not self.stop_event.is_set():
                if self.active() is not True or self.store.paused():
                    raise IOError("oturum ekrandan çıktı ya da kullanıcı durdurdu")
                msg = conn.recv_json()
                self._on_message(conn, msg)
        finally:
            alive.set()

    def _capabilities(self):
        caps = self.adapter.capabilities()
        return {"type": "capabilities", "commands": [c for c in caps.get("commands", []) if c in P.COMMANDS],
                "features": caps.get("features", {})}

    # ---------- arka plan gönderimleri ----------
    def _heartbeat_loop(self, conn, alive):
        seq = 0
        while not alive.wait(HEARTBEAT):
            seq += 1
            try:
                conn.send_json({"type": "heartbeat", "seq": seq, "ts": time.time()})
            except Exception:
                return

    def _telemetry_loop(self, conn, alive):
        while not alive.is_set():
            try:
                sample, unavailable = self.adapter.telemetry()
                conn.send_json({"type": "telemetry", "ts": time.time(), "sample": sample, "unavailable": unavailable})
            except ws.Closed:
                return
            except Exception as e:
                self.log("merkez: telemetri hatası: %s" % _short(e))
            alive.wait(max(1, self.interval))

    def _state_loop(self, conn, alive):
        while not alive.is_set():
            self.state_dirty.wait(5 if self.interval <= 3 else 10)
            self.state_dirty.clear()
            if alive.is_set():
                return
            try:
                st = self.adapter.state()
                key = hashlib.sha1(json.dumps(st, sort_keys=True, default=str).encode("utf-8")).hexdigest()
                if key != self._last_state:
                    cover = self.adapter.cover_b64() if hasattr(self.adapter, "cover_b64") else None
                    if cover:
                        st["cover_b64"] = cover
                    conn.send_json({"type": "device_state", "state": st})
                    self._last_state = key
            except ws.Closed:
                return
            except Exception as e:
                self.log("merkez: durum okunamadı: %s" % _short(e))

    # ---------- gelen mesajlar ----------
    def _on_message(self, conn, msg):
        t = msg.get("type")
        if t == "command":
            self._on_command(conn, msg)
        elif t == "config":
            iv = msg.get("telemetry_interval")
            if isinstance(iv, (int, float)) and 1 <= iv <= 300:
                self.interval = iv
        elif t == "finance":
            if self.on_finance:
                try:
                    self.on_finance(msg.get("data"), msg.get("generated_at"), msg.get("stale"))
                except Exception:
                    traceback.print_exc()
        elif t == "error":
            if msg.get("code") in ("revoked", "unauthorized"):
                raise Fatal(msg.get("message") or "erişim kaldırıldı")
            self.log("merkez hatası: %s" % msg.get("message"))

    def _reply(self, conn, msg):
        try:
            conn.send_json(msg)
        except Exception:
            pass

    def _on_command(self, conn, msg):
        cid = msg.get("command_id")
        if not isinstance(cid, str) or not 8 <= len(cid) <= 64:
            return
        def reject(why):
            self._reply(conn, {"type": "command_ack", "command_id": cid, "accepted": False, "error": why})
        with self.seen_lock:
            if cid in self.seen:
                return reject("Bu komut zaten alındı (tekrar)")
            self.seen[cid] = time.time()
            if len(self.seen) > 2000:
                for k in sorted(self.seen, key=self.seen.get)[:1000]:
                    del self.seen[k]
            self.store.save_seen(self.seen)
        now = time.time() + self.offset
        try:
            expires = float(msg.get("expires_at"))
        except (TypeError, ValueError):
            return reject("Komutun süresi belirtilmemiş")
        if now > expires:
            return reject("Komutun süresi dolmuş")
        name = msg.get("name")
        try:
            params = P.validate_params(name, msg.get("params"))
        except P.ProtocolError as e:
            return reject(e.message)
        if name not in self.adapter.capabilities().get("commands", []):
            return reject("Bu cihaz komutu desteklemiyor")
        if not self.slots.acquire(blocking=False):
            return reject("Ajan meşgul, biraz sonra tekrar dene")
        self._reply(conn, {"type": "command_ack", "command_id": cid, "accepted": True})
        threading.Thread(target=self._execute, args=(conn, cid, name, params), name="komut:" + name, daemon=True).start()

    def _execute(self, conn, cid, name, params):
        try:
            self._reply(conn, {"type": "command_result", "command_id": cid, "status": P.RUNNING})
            self.log("merkez komutu: %s %s" % (name, json.dumps(params, ensure_ascii=False)[:200]))
            try:
                result = self.adapter.execute(name, params)
                out = {"type": "command_result", "command_id": cid, "status": P.COMPLETED, "result": result}
            except CommandFailed as e:
                out = {"type": "command_result", "command_id": cid, "status": P.FAILED, "error": str(e), "result": e.result}
            except Exception as e:
                traceback.print_exc()
                out = {"type": "command_result", "command_id": cid, "status": P.FAILED, "error": _short(e)}
            self._reply(conn, out)
        finally:
            self.slots.release()
            self.state_dirty.set()


def hello_message(adapter, mock=False):
    info = adapter.device_info()
    msg = {"type": "hello", "protocol": P.PROTOCOL, "agent_version": VERSION, "device": info}
    if mock:
        msg["dev_mock"] = True
    return msg


def _short(e):
    s = str(e) or e.__class__.__name__
    return s[:200]


def parse_key(key):
    """'acc1:<host>:<port>:<KOD>:<parmak izi 16 hex>' → (host, port, code, fp)."""
    parts = (key or "").strip().split(":")
    if len(parts) != 5 or parts[0] != "acc1":
        raise ValueError("Kurulum anahtarı biçimi tanınmadı (acc1:... ile başlamalı)")
    _, host, port, code, fp = parts
    if not port.isdigit() or len(fp) != 16:
        raise ValueError("Kurulum anahtarı eksik ya da bozuk")
    return host, int(port), code, fp.lower()


def fetch_ca(host, port, fp_prefix, timeout=10):
    """Sunucunun CA sertifikasını indirir ve kurulum anahtarındaki parmak iziyle doğrular → PEM."""
    import hmac
    import http.client
    insecure = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    insecure.check_hostname = False
    insecure.verify_mode = ssl.CERT_NONE         # bu tek istek parmak iziyle doğrulanıyor
    c = http.client.HTTPSConnection(host, port, timeout=timeout, context=insecure)
    try:
        c.request("GET", "/ca.crt", headers={"Host": "%s:%d" % (host, port)})
        r = c.getresponse()
        if r.status != 200:
            raise IOError("CA sertifikası alınamadı (HTTP %d)" % r.status)
        pem = r.read().decode("ascii")
    finally:
        c.close()
    fp = hashlib.sha256(ssl.PEM_cert_to_DER_cert(pem)).hexdigest()
    if not hmac.compare_digest(fp[:16], fp_prefix):
        raise IOError("Sunucunun sertifika parmak izi kurulum anahtarıyla uyuşmuyor. Bağlantı durduruldu.")
    return pem, fp


def pair(store, adapter, key, name=None, mock=False, timeout=15):
    """Tek kullanımlık kurulum anahtarıyla eşleşir, jetonu depoya yazar → (device_id, ad, parmak izi)."""
    host, port, code, fp_prefix = parse_key(key)
    pem, fp = fetch_ca(host, port, fp_prefix, timeout)
    ctx = ssl.create_default_context(cadata=pem)
    conn = ws.connect(host, port, "/agent", ssl_context=ctx, timeout=timeout)
    try:
        conn.set_timeout(timeout)
        conn.send_json(hello_message(adapter, mock))
        h = conn.recv_json()
        if h.get("type") != "hello":
            raise IOError(h.get("message") or "sunucu reddetti")
        conn.send_json({"type": "pair", "code": code, "name": name or adapter.device_info().get("hostname")})
        r = conn.recv_json()
        if r.get("type") != "paired":
            raise IOError(r.get("message") or "eşleştirme reddedildi")
        store.save(host, port, r["device_id"], r.get("name") or name or "", pem, r["token"], mock=mock)
        return r["device_id"], r.get("name"), fp
    finally:
        conn.close()


def test_connection(store, adapter, timeout=15):
    """Kayıtlı ayarlarla bağlanıp kimlik doğrular (kurulumdaki bağlantı testi)."""
    cfg = store.load()
    ctx = ssl.create_default_context(cadata=cfg["ca_pem"])
    conn = ws.connect(cfg["server_host"], int(cfg["server_port"]), "/agent", ssl_context=ctx, timeout=timeout)
    try:
        conn.set_timeout(timeout)
        conn.send_json(hello_message(adapter, cfg.get("mock", False)))
        conn.recv_json()
        conn.send_json({"type": "authenticate", "device_id": cfg["device_id"], "token": store.token()})
        a = conn.recv_json()
        if a.get("type") != "authenticated":
            raise IOError(a.get("message") or "kimlik doğrulanamadı")
        if a.get("rotate_token"):
            store.set_token(a["rotate_token"])
        return a.get("name")
    finally:
        conn.close()
