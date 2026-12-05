"""
Merkez: ajan bağlantıları, cihaz eşleştirme, komut yaşam döngüsü, telemetri, olay yayını (SSE), Wake-on-LAN, Finance.

Komut kuralları (docs/AGENT_PROTOCOL.md):
- Komut sadece cihaz çevrimiçiyken gönderilir. Çevrimdışı cihaza komut → Rejected (kuyruğa ALINMAZ; PC açılınca
  eski güç/sistem komutları kendiliğinden çalışmaz).
- Her komut tek bir command_id ile bir kez gönderilir, yeniden gönderilmez. Bağlantı koparsa sonuç "bilinmiyor" (Failed).
- Ack süresi ACK_TIMEOUT, sonuç süresi katalogdaki 'timeout'. Süre dolunca Timeout. Sonradan gelen sonuç yok sayılır.
- Komut sadece ajan gerçek sonucu bildirince Completed olur.
"""
import hmac, json, queue, secrets, socket, threading, time, traceback

from merkez import protocol as P
from merkez import VERSION
from merkez.server import auth

ACK_TIMEOUT = 10
HELLO_TIMEOUT = 10
HEARTBEAT_DEAD = 45          # bu kadar sn heartbeat gelmezse bağlantı ölü sayılır
TOKEN_ROTATE_DAYS = 30
PAIRING_TTL = 600            # eşleştirme kodu 10 dk
CODE_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"   # karışan karakterler (0/O, 1/I) yok


def log(*a):
    print(time.strftime("%Y-%m-%d %H:%M:%S"), *a, flush=True)


def _j(v):
    return json.loads(v) if v else None


class Hub:
    def __init__(self, db, finance=None, allow_mock=False, ca_fingerprint=""):
        self.db = db
        self.finance = finance
        self.allow_mock = allow_mock
        self.ca_fingerprint = ca_fingerprint
        self.lock = threading.RLock()
        self.agents = {}          # device_id -> AgentSession
        self.inflight = {}        # command_id -> {"device_id", "ack_by", "done_by"}
        self.latest = {}          # device_id -> son telemetri {"ts", "sample", "unavailable"}
        self.subscribers = []     # SSE kuyrukları
        self._hist_ts = {}
        self._finance_sent = {}
        self.pair_limit = auth.RateLimiter(5, 600, block=600)     # IP başına 10 dk'da 5 deneme
        self.stop = threading.Event()

    # ================= olay yayını (panel) =================
    def subscribe(self):
        q = queue.Queue(maxsize=200)
        with self.lock:
            self.subscribers.append(q)
        self._push_intervals()
        return q

    def unsubscribe(self, q):
        with self.lock:
            if q in self.subscribers:
                self.subscribers.remove(q)
        self._push_intervals()

    def emit(self, kind, data):
        msg = json.dumps({"kind": kind, "data": data}, ensure_ascii=False)
        with self.lock:
            subs = list(self.subscribers)
        for q in subs:
            try:
                q.put_nowait(msg)
            except queue.Full:
                pass              # yavaş istemci: olay düşer, panel bir sonraki tam yenilemede toparlar

    def telemetry_interval(self):
        with self.lock:
            watching = bool(self.subscribers)
        return int(self.db.setting("live_interval" if watching else "idle_interval"))

    def _push_intervals(self):
        iv = self.telemetry_interval()
        for s in self.sessions():
            s.send({"type": "config", "telemetry_interval": iv})

    def sessions(self):
        with self.lock:
            return list(self.agents.values())

    # ================= eşleştirme =================
    def create_pairing(self, user, ip=None):
        code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(8))
        now = time.time()
        self.db.x("DELETE FROM pairing_codes WHERE expires<? OR used IS NOT NULL", (now - 86400,))
        self.db.x("INSERT INTO pairing_codes(code_hash, created, expires, user_id) VALUES(?,?,?,?)",
                  (auth.token_hash(code), now, now + PAIRING_TTL, user["id"]))
        self.db.audit("pairing.create", {"expires_in": PAIRING_TTL}, user=user, ip=ip)
        return code, now + PAIRING_TTL

    def _redeem(self, code, ip):
        if not isinstance(code, str) or not 6 <= len(code) <= 16:
            return None
        code = code.upper().replace("-", "").strip()
        if not self.pair_limit.check(ip or "?"):
            raise P.ProtocolError("rate_limited", "Çok fazla deneme, 10 dk sonra tekrar dene")
        h = auth.token_hash(code)
        now = time.time()
        with self.db.lock:
            row = self.db.one("SELECT * FROM pairing_codes WHERE code_hash=?", (h,))
            if not row or row["used"] or row["expires"] < now:
                return None
            # tek kullanımlık: koşullu güncelleme, aynı kod iki kez kullanılamaz
            if self.db.x("UPDATE pairing_codes SET used=? WHERE code_hash=? AND used IS NULL", (now, h)) != 1:
                return None
        self.pair_limit.reset(ip or "?")
        return row

    # ================= ajan oturumu =================
    def handle_agent(self, conn, ip):
        AgentSession(self, conn, ip).run()

    def _register(self, sess):
        with self.lock:
            old = self.agents.get(sess.device_id)
            self.agents[sess.device_id] = sess
        if old and old is not sess:
            old.close("aynı cihaz yeniden bağlandı")
        self.emit("device", self.device_summary(sess.device_id))

    def _unregister(self, sess):
        with self.lock:
            if self.agents.get(sess.device_id) is not sess:
                return
            del self.agents[sess.device_id]
            lost = [cid for cid, f in self.inflight.items() if f["device_id"] == sess.device_id]
        for cid in lost:
            self._finish(cid, P.FAILED, error="Bağlantı koptu; komutun sonucu bilinmiyor")
        self.db.x("UPDATE devices SET last_seen=? WHERE id=?", (time.time(), sess.device_id))
        self.db.audit("agent.disconnect", {"reason": sess.reason}, device_id=sess.device_id, ip=sess.ip)
        log("ajan ayrıldı:", sess.device_id, sess.reason)
        self.emit("device", self.device_summary(sess.device_id))

    def online(self, device_id):
        with self.lock:
            return device_id in self.agents

    # ================= cihazlar =================
    def device_row(self, device_id):
        return self.db.one("SELECT * FROM devices WHERE id=?", (device_id,))

    def device_summary(self, device_id, full=False):
        d = self.device_row(device_id)
        if not d:
            return None
        sess = self.agents.get(device_id)
        caps = _j(d["capabilities"]) or {}
        out = {
            "id": d["id"], "name": d["name"], "hostname": d["hostname"], "os": d["os"],
            "agent_version": d["agent_version"], "ip": d["ip"], "online": sess is not None,
            "created": d["created"], "last_seen": time.time() if sess else d["last_seen"],
            "last_heartbeat": sess.last_heartbeat if sess else d["last_heartbeat"],
            "last_command": _j(d["last_command"]), "revoked": bool(d["revoked"]), "mock": bool(d["mock"]),
            "perms": _j(d["perms"]) or {}, "wol": {"mac": d["wol_mac"] or "", "broadcast": d["wol_broadcast"] or ""},
            "token_issued": d["token_issued"], "commands": caps.get("commands", []), "features": caps.get("features", {}),
        }
        if full:
            out["state"] = _j(d["state"]) or {}
            out["state_at"] = (out["state"] or {}).get("_at")
            out["telemetry"] = self.latest.get(device_id)
        return out

    def devices(self, full=False):
        rows = self.db.q("SELECT id FROM devices ORDER BY created")
        return [self.device_summary(r["id"], full) for r in rows]

    def revoke(self, device_id, user, ip=None):
        n = self.db.x("UPDATE devices SET revoked=1, token_hash=NULL, token_new_hash=NULL WHERE id=?", (device_id,))
        if n:
            self.db.audit("device.revoke", user=user, device_id=device_id, ip=ip)
            sess = self.agents.get(device_id)
            if sess:
                sess.send({"type": "error", "code": "revoked", "message": "Cihazın erişimi kaldırıldı"})
                sess.close("erişim kaldırıldı")
            self.emit("device", self.device_summary(device_id))
        return bool(n)

    def delete_device(self, device_id, user, ip=None):
        d = self.device_row(device_id)
        if not d or not d["revoked"]:
            return False
        self.db.x("DELETE FROM devices WHERE id=?", (device_id,))
        self.db.x("DELETE FROM telemetry WHERE device_id=?", (device_id,))
        self.latest.pop(device_id, None)
        self.db.audit("device.delete", {"name": d["name"]}, user=user, device_id=device_id, ip=ip)
        self.emit("device_deleted", {"id": device_id})
        return True

    def request_rotation(self, device_id, user, ip=None):
        n = self.db.x("UPDATE devices SET rotate=1 WHERE id=? AND revoked=0", (device_id,))
        if n:
            self.db.audit("device.rotate_requested", user=user, device_id=device_id, ip=ip)
            sess = self.agents.get(device_id)
            if sess:
                sess.close("jeton yenileniyor")     # ajan yeniden bağlanınca yeni jeton alır
        return bool(n)

    # ================= komutlar =================
    def command_row(self, cid):
        r = self.db.one("SELECT * FROM commands WHERE id=?", (cid,))
        if r:
            r["params"] = _j(r["params"])
            r["result"] = _j(r["result"])
            r["label"] = P.STATE_LABELS.get(r["status"], r["status"])
            spec = P.command_spec(r["name"]) or {}
            r["title"] = spec.get("title", r["name"])
        return r

    def _new_row(self, cid, device_id, user, name, params, status, expires=None, timeout=None, error=None):
        now = time.time()
        self.db.x("INSERT INTO commands(id, device_id, user_id, name, params, status, created, expires, timeout, error, finished)"
                  " VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                  (cid, device_id, (user or {}).get("id"), name, json.dumps(params, ensure_ascii=False), status, now,
                   expires, timeout, error, now if status in P.FINAL_STATES else None))
        return self.command_row(cid)

    def dispatch(self, user, device_id, name, params, confirm=False, ip=None):
        """Panelden gelen komut → komut satırı (dict). Reddedilen komut da kaydedilir (status=rejected)."""
        def reject(code, msg, clean=None):
            cid = secrets.token_hex(16)
            row = self._new_row(cid, device_id, user, name, clean if clean is not None else params, P.REJECTED, error=msg)
            row["error_code"] = code
            self.db.audit("command.rejected", {"name": name, "reason": code}, user=user, device_id=device_id, ip=ip)
            self.emit("command", row)
            return row

        try:
            clean = P.validate_params(name, params)
        except P.ProtocolError as e:
            return reject(e.code, e.message, {})
        spec = P.command_spec(name)
        d = self.device_row(device_id)
        if not d or d["revoked"]:
            return reject("no_device", "Cihaz bulunamadı ya da erişimi kaldırılmış", clean)
        if spec.get("confirm") and confirm is not True:
            return reject("needs_confirm", "Bu işlem için onay gerekiyor", clean)
        if name in P.SERVER_COMMANDS:
            return self._server_command(user, d, name, clean, ip)
        sess = self.agents.get(device_id)
        if not sess:
            return reject("offline", "Cihaz çevrimdışı; komut kuyruğa alınmaz", clean)
        if name not in (sess.capabilities.get("commands") or []):
            return reject("unsupported", "Cihaz bu komutu desteklemiyor", clean)
        msg = P.new_command(name, clean, ttl=ACK_TIMEOUT + 5)
        cid = msg["command_id"]
        now = time.time()
        row = self._new_row(cid, device_id, user, name, clean, P.PENDING, expires=msg["expires_at"], timeout=spec["timeout"])
        with self.lock:
            self.inflight[cid] = {"device_id": device_id, "ack_by": now + ACK_TIMEOUT, "done_by": now + spec["timeout"]}
        if not sess.send(msg):
            self._finish(cid, P.FAILED, error="Gönderilemedi (bağlantı koptu)")
            return self.command_row(cid)
        self.db.x("UPDATE commands SET status=?, sent=? WHERE id=? AND status=?", (P.SENT, time.time(), cid, P.PENDING))
        last = {"id": cid, "name": name, "title": spec["title"], "at": now}
        self.db.x("UPDATE devices SET last_command=? WHERE id=?", (json.dumps(last, ensure_ascii=False), device_id))
        self.db.audit("command.sent", {"id": cid, "name": name, "params": clean}, user=user, device_id=device_id, ip=ip)
        row = self.command_row(cid)
        self.emit("command", row)
        return row

    def _server_command(self, user, d, name, params, ip):
        cid = secrets.token_hex(16)
        row = self._new_row(cid, d["id"], user, name, params, P.RUNNING, timeout=5)
        if name == "power.wake":
            try:
                note = wake_on_lan(d["wol_mac"] or d["mac"], d["wol_broadcast"])
                self._finish(cid, P.COMPLETED, result={"message": note})
            except Exception as e:
                self._finish(cid, P.FAILED, error=str(e))
        self.db.audit("command.server", {"id": cid, "name": name}, user=user, device_id=d["id"], ip=ip)
        return self.command_row(cid)

    def _finish(self, cid, status, result=None, error=None):
        with self.lock:
            self.inflight.pop(cid, None)
        n = self.db.x("UPDATE commands SET status=?, finished=?, result=?, error=? WHERE id=? AND status NOT IN (?,?,?,?)",
                      (status, time.time(), json.dumps(result, ensure_ascii=False) if result is not None else None,
                       error, cid) + P.FINAL_STATES)
        if n:
            row = self.command_row(cid)
            self.db.audit("command." + status, {"id": cid, "name": row["name"], "error": error}, device_id=row["device_id"])
            self.emit("command", row)
        return n

    def _on_ack(self, sess, msg):
        cid = msg.get("command_id")
        with self.lock:
            f = self.inflight.get(cid)
            if not f or f["device_id"] != sess.device_id:
                return                                  # bilinmeyen / başka cihazın / bitmiş komut
            f["ack_by"] = None
        if msg.get("accepted") is False:
            self._finish(cid, P.REJECTED, error=str(msg.get("error") or "Ajan reddetti")[:300])
            return
        if self.db.x("UPDATE commands SET status=?, acked=? WHERE id=? AND status IN (?,?)",
                     (P.ACKNOWLEDGED, time.time(), cid, P.PENDING, P.SENT)):
            self.emit("command", self.command_row(cid))

    def _on_result(self, sess, msg):
        cid = msg.get("command_id")
        with self.lock:
            f = self.inflight.get(cid)
            if not f or f["device_id"] != sess.device_id:
                return
            f["ack_by"] = None
        status = msg.get("status")
        if status == P.RUNNING:
            if self.db.x("UPDATE commands SET status=? WHERE id=? AND status IN (?,?,?)",
                         (P.RUNNING, cid, P.PENDING, P.SENT, P.ACKNOWLEDGED)):
                self.emit("command", self.command_row(cid))
            return
        if status not in (P.COMPLETED, P.FAILED, P.REJECTED):
            status = P.FAILED
        result = msg.get("result")
        if result is not None and len(json.dumps(result)) > 20000:
            result = {"note": "sonuç çok büyük, kısaltıldı"}
        self._finish(cid, status, result=result, error=(str(msg.get("error"))[:500] if msg.get("error") else None))

    # ================= telemetri =================
    def _on_telemetry(self, sess, msg):
        sample = msg.get("sample")
        if not isinstance(sample, dict):
            return
        now = time.time()
        entry = {"ts": now, "sample": sample, "unavailable": msg.get("unavailable") or {}, "mock": sess.mock}
        self.latest[sess.device_id] = entry
        self.emit("telemetry", {"device_id": sess.device_id, "telemetry": entry})
        every = float(self.db.setting("history_every"))
        if now - self._hist_ts.get(sess.device_id, 0) >= every:
            self._hist_ts[sess.device_id] = now
            self.db.x("INSERT INTO telemetry(device_id, ts, data) VALUES(?,?,?)",
                      (sess.device_id, now, json.dumps(compact_sample(sample), separators=(",", ":"))))

    def history(self, device_id, minutes=60, points=240):
        since = time.time() - max(1, min(minutes, 60 * 24 * 31)) * 60
        rows = self.db.q("SELECT ts, data FROM telemetry WHERE device_id=? AND ts>=? ORDER BY ts", (device_id, since))
        if len(rows) > points:
            step = len(rows) / float(points)
            rows = [rows[int(i * step)] for i in range(points)]
        return [{"ts": r["ts"], **json.loads(r["data"])} for r in rows]

    # ================= durum =================
    def _on_state(self, sess, msg):
        st = msg.get("state")
        if not isinstance(st, dict):
            return
        cover = st.pop("cover_b64", None)
        if cover and isinstance(cover, str) and len(cover) < 700000:
            sess.cover = cover
        st["_at"] = time.time()
        self.db.x("UPDATE devices SET state=? WHERE id=?", (json.dumps(st, ensure_ascii=False), sess.device_id))
        self.emit("state", {"device_id": sess.device_id, "state": st})

    # ================= Finance =================
    def finance_snapshot(self):
        return self.finance.read() if self.finance else {"ok": False, "error": "Finance entegrasyonu kapalı"}

    def _push_finance(self, force=False):
        if not self.finance:
            return
        snap = self.finance.read()
        if not snap.get("ok"):
            return
        for s in self.sessions():
            if not s.perms.get("finance", True) or "finance" not in (s.capabilities.get("features") or {}):
                continue
            if force or self._finance_sent.get(s.device_id) != snap.get("mtime"):
                if s.send({"type": "finance", "data": snap.get("data"), "generated_at": snap.get("mtime"),
                           "stale": snap.get("stale")}):
                    self._finance_sent[s.device_id] = snap.get("mtime")

    # ================= arka plan =================
    def run_background(self):
        threading.Thread(target=self._loop, name="hub", daemon=True).start()

    def _loop(self):
        last_clean = last_fin = 0
        while not self.stop.wait(1.0):
            try:
                now = time.time()
                with self.lock:
                    items = list(self.inflight.items())
                for cid, f in items:
                    if f["ack_by"] and now > f["ack_by"]:
                        self._finish(cid, P.TIMEOUT, error="Ajan komutu %d sn içinde almadı" % ACK_TIMEOUT)
                    elif now > f["done_by"]:
                        self._finish(cid, P.TIMEOUT, error="Sonuç zamanında gelmedi")
                for s in self.sessions():
                    if now - s.last_heartbeat > HEARTBEAT_DEAD:
                        s.close("heartbeat zaman aşımı")
                if now - last_fin > 30:
                    last_fin = now
                    self._push_finance()
                if now - last_clean > 3600:
                    last_clean = now
                    self.cleanup()
            except Exception:
                traceback.print_exc()

    def cleanup(self):
        now = time.time()
        d = float(self.db.setting("retention_days"))
        self.db.x("DELETE FROM telemetry WHERE ts<?", (now - d * 86400,))
        self.db.x("DELETE FROM audit WHERE ts<?", (now - float(self.db.setting("audit_retention_days")) * 86400,))
        self.db.x("DELETE FROM commands WHERE created<?", (now - float(self.db.setting("command_retention_days")) * 86400,))
        self.db.x("DELETE FROM pairing_codes WHERE expires<?", (now - 86400,))
        # sınırsız birikme olmasın: cihaz başına en fazla 200k satır
        for r in self.db.q("SELECT device_id, COUNT(*) n FROM telemetry GROUP BY device_id"):
            if r["n"] > 200000:
                self.db.x("DELETE FROM telemetry WHERE device_id=? AND ts < (SELECT ts FROM telemetry WHERE device_id=? "
                          "ORDER BY ts DESC LIMIT 1 OFFSET 200000)", (r["device_id"], r["device_id"]))


def compact_sample(s):
    """Geçmiş için küçük satır: sadece grafiklerde kullanılan sayılar."""
    def g(*path):
        cur = s
        for p in path:
            if not isinstance(cur, dict):
                return None
            cur = cur.get(p)
        return cur if isinstance(cur, (int, float)) and not isinstance(cur, bool) else None
    ram_used, ram_total = g("ram", "used"), g("ram", "total")
    v_used, v_total = g("gpu", "vram_used"), g("gpu", "vram_total")
    out = {"cpu": g("cpu", "util"), "gpu": g("gpu", "util"), "cpu_t": g("cpu", "temp"), "gpu_t": g("gpu", "temp"),
           "ram": round(ram_used * 100.0 / ram_total, 1) if ram_used is not None and ram_total else None,
           "vram": round(v_used * 100.0 / v_total, 1) if v_used is not None and v_total else None,
           "rx": g("net", "rx_bps"), "tx": g("net", "tx_bps"), "dr": g("disk_io", "read_bps"), "dw": g("disk_io", "write_bps")}
    return {k: (round(v, 1) if isinstance(v, float) else v) for k, v in out.items() if v is not None}


def wake_on_lan(mac, broadcast=None):
    """Sihirli paket (UDP 9 ve 7). Paketin gittiği doğrulanır, PC'nin açıldığı DEĞİL (cihaz bağlanınca görülür)."""
    hexmac = "".join(c for c in (mac or "") if c in "0123456789abcdefABCDEF")
    if len(hexmac) != 12:
        raise ValueError("Cihazın MAC adresi bilinmiyor (Cihazlar → Wake-on-LAN ayarı)")
    payload = b"\xff" * 6 + bytes.fromhex(hexmac) * 16
    targets = [b for b in [broadcast, "255.255.255.255"] if b]
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        for t in targets:
            for port in (9, 7):
                s.sendto(payload, (t, port))
    finally:
        s.close()
    return "Sihirli paket gönderildi (%s). Açılış, cihaz bağlanınca doğrulanır." % ", ".join(targets)


class AgentSession:
    def __init__(self, hub, conn, ip):
        self.hub, self.conn, self.ip = hub, conn, ip
        self.device_id = None
        self.capabilities = {}
        self.perms = {}
        self.mock = False
        self.cover = None
        self.last_heartbeat = time.time()
        self.closed = False
        self.reason = ""

    def send(self, msg):
        try:
            self.conn.send_json(msg)
            return True
        except Exception:
            self.close("gönderme hatası")
            return False

    def close(self, why=""):
        if not self.closed:
            self.closed = True
            self.reason = self.reason or why
            try:
                self.conn.close(1000, why)
            except Exception:
                pass

    def _err(self, code, message):
        self.send({"type": "error", "code": code, "message": message})
        self.close(code)

    def run(self):
        hub = self.hub
        try:
            self.conn.set_timeout(HELLO_TIMEOUT)
            hello = P.check_message(self.conn.recv_json())
            if hello.get("type") != "hello" or hello.get("protocol") != P.PROTOCOL:
                return self._err("bad_protocol", "Protokol sürümü desteklenmiyor")
            self.mock = bool(hello.get("dev_mock"))
            if self.mock and not hub.allow_mock:
                return self._err("mock_disabled", "Geliştirme ajanları bu sunucuda kapalı")
            self.send({"type": "hello", "protocol": P.PROTOCOL, "server_version": VERSION, "server_time": time.time()})
            msg = P.check_message(self.conn.recv_json())
            if msg.get("type") == "pair":
                if not self._pair(msg, hello):
                    return
            elif msg.get("type") == "authenticate":
                if not self._authenticate(msg, hello):
                    return
            else:
                return self._err("bad_message", "Önce kimlik doğrulama gerekli")
            hub._register(self)
            self.conn.set_timeout(HEARTBEAT_DEAD + 15)
            self.send({"type": "config", "telemetry_interval": hub.telemetry_interval()})
            while not self.closed:
                msg = P.check_message(self.conn.recv_json())
                t = msg["type"]
                if t == "heartbeat":
                    self.last_heartbeat = time.time()
                    self.send({"type": "heartbeat", "seq": msg.get("seq"), "server_time": time.time()})
                elif t == "capabilities":
                    self._on_caps(msg)
                elif t == "device_state":
                    hub._on_state(self, msg)
                elif t == "telemetry":
                    hub._on_telemetry(self, msg)
                elif t == "command_ack":
                    hub._on_ack(self, msg)
                elif t == "command_result":
                    hub._on_result(self, msg)
                elif t == "error":
                    log("ajan hatası", self.device_id, str(msg.get("code"))[:40], str(msg.get("message"))[:200])
        except P.ProtocolError as e:
            self._err(e.code, e.message)
        except Exception as e:
            if not self.closed:
                self.reason = "%s: %s" % (e.__class__.__name__, str(e)[:120])
                if not isinstance(e, OSError) and e.__class__.__name__ != "Closed":
                    traceback.print_exc()
        finally:
            self.close()
            if self.device_id:
                hub._unregister(self)

    def _device_info(self, hello):
        info = hello.get("device") or {}
        s = lambda k, n=120: str(info.get(k) or "")[:n]
        return {"hostname": s("hostname"), "os": s("os"), "agent_version": str(hello.get("agent_version") or "")[:32],
                "mac": s("mac", 17)}

    def _pair(self, msg, hello):
        hub = self.hub
        row = hub._redeem(msg.get("code"), self.ip)
        if not row:
            hub.db.audit("pairing.failed", {"reason": "geçersiz ya da süresi dolmuş kod"}, ip=self.ip)
            self._err("bad_code", "Eşleştirme kodu geçersiz, kullanılmış ya da süresi dolmuş")
            return False
        info = self._device_info(hello)
        name = str(msg.get("name") or info["hostname"] or "Bilgisayar")[:60]
        device_id = "dev_" + secrets.token_hex(8)
        token = auth.new_token()
        now = time.time()
        hub.db.x("INSERT INTO devices(id, name, hostname, os, agent_version, mac, ip, created, last_seen, last_heartbeat,"
                 " token_hash, token_issued, mock, perms, wol_mac) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                 (device_id, name, info["hostname"], info["os"], info["agent_version"], info["mac"], self.ip, now, now, now,
                  auth.token_hash(token), now, 1 if self.mock else 0, json.dumps({"finance": True}), info["mac"]))
        hub.db.x("UPDATE pairing_codes SET device_id=? WHERE code_hash=?", (device_id, row["code_hash"]))
        hub.db.audit("pairing.success", {"name": name, "hostname": info["hostname"], "mock": self.mock},
                     device_id=device_id, ip=self.ip)
        self.device_id = device_id
        self.perms = {"finance": True}
        self.send({"type": "paired", "device_id": device_id, "token": token, "name": name, "server_time": now})
        log("cihaz eşleşti:", device_id, name)
        return True

    def _authenticate(self, msg, hello):
        hub = self.hub
        did, token = msg.get("device_id"), msg.get("token")
        d = hub.device_row(did) if isinstance(did, str) and len(did) < 40 else None
        if not d or d["revoked"] or not isinstance(token, str) or len(token) > 200:
            hub.db.audit("agent.auth_failed", {"reason": "bilinmeyen ya da kaldırılmış cihaz"}, device_id=did if d else None, ip=self.ip)
            self._err("unauthorized", "Cihaz tanınmadı ya da erişimi kaldırılmış; yeniden eşleştir")
            return False
        h = auth.token_hash(token)
        new_ok = bool(d["token_new_hash"]) and hmac.compare_digest(h, d["token_new_hash"])
        old_ok = bool(d["token_hash"]) and hmac.compare_digest(h, d["token_hash"])
        if not (new_ok or old_ok):
            hub.db.audit("agent.auth_failed", {"reason": "yanlış jeton"}, device_id=did, ip=self.ip)
            self._err("unauthorized", "Jeton geçersiz")
            return False
        if bool(d["mock"]) != self.mock:
            self._err("unauthorized", "Cihaz türü uyuşmuyor")
            return False
        now = time.time()
        info = self._device_info(hello)
        if new_ok:      # ajan yeni jetonu kaydetmiş: eskisi artık geçersiz
            hub.db.x("UPDATE devices SET token_hash=token_new_hash, token_new_hash=NULL, token_issued=?, rotate=0 WHERE id=?",
                     (now, did))
            hub.db.audit("device.token_rotated", device_id=did, ip=self.ip)
        hub.db.x("UPDATE devices SET last_seen=?, last_heartbeat=?, ip=?, hostname=?, os=?, agent_version=?,"
                 " mac=COALESCE(NULLIF(?, ''), mac) WHERE id=?",
                 (now, now, self.ip, info["hostname"], info["os"], info["agent_version"], info["mac"], did))
        self.device_id = did
        self.perms = _j(d["perms"]) or {}
        reply = {"type": "authenticated", "device_id": did, "name": d["name"], "server_time": now}
        d = hub.device_row(did)
        if (d["rotate"] or now - (d["token_issued"] or 0) > TOKEN_ROTATE_DAYS * 86400) and not d["token_new_hash"]:
            new = auth.new_token()
            hub.db.x("UPDATE devices SET token_new_hash=? WHERE id=?", (auth.token_hash(new), did))
            reply["rotate_token"] = new     # eski jeton, ajan yenisiyle bağlanana kadar geçerli kalır
        self.send(reply)
        hub.db.audit("agent.connect", {"version": info["agent_version"]}, device_id=did, ip=self.ip)
        return True

    def _on_caps(self, msg):
        cmds = [c for c in (msg.get("commands") or []) if isinstance(c, str) and c in P.COMMANDS]
        feats = msg.get("features") if isinstance(msg.get("features"), dict) else {}
        self.capabilities = {"commands": cmds, "features": feats}
        self.hub.db.x("UPDATE devices SET capabilities=? WHERE id=?",
                      (json.dumps(self.capabilities, ensure_ascii=False), self.device_id))
        self.hub.emit("device", self.hub.device_summary(self.device_id))
        self.hub._push_finance(force=True)
