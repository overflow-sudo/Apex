"""
APEX Control Center testleri: gerçek TLS sunucusu + Mock Agent'lar aynı süreçte (sadece stdlib + openssl komutu).
Windows'ta ya da openssl yoksa atlanır. Çalıştır:  python -m unittest tests.test_merkez -v
"""
import http.client, json, os, shutil, socket, ssl, subprocess, sys, tempfile, threading, time, unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

HAVE = shutil.which("openssl") and os.name != "nt" and hasattr(__import__("hashlib"), "scrypt")


def gen_certs(d):
    subprocess.run(["bash", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "deploy", "tls.sh"),
                    d, "127.0.0.1", "localhost"], check=True, capture_output=True)


def wait(cond, timeout=10.0, step=0.05):
    end = time.time() + timeout
    while time.time() < end:
        v = cond()
        if v:
            return v
        time.sleep(step)
    return None


@unittest.skipUnless(HAVE, "openssl/scrypt yok ya da Windows")
class ControlCenterTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from merkez import protocol as P
        from merkez.server.app import App, Server, ssl_context
        from merkez.server.db import DB
        from merkez.server.finance import Finance
        from merkez.server.hub import Hub
        from merkez.server import __main__ as srvmain
        cls.P = P
        cls.tmp = tempfile.mkdtemp(prefix="acc-test-")
        tls = os.path.join(cls.tmp, "tls")
        gen_certs(tls)
        cls.ca_pem = open(os.path.join(tls, "ca.crt")).read()
        cls.fin_path = os.path.join(cls.tmp, "finance.json")
        cls.db = DB(os.path.join(cls.tmp, "acc.db"))
        cls.db.set_setting("history_every", 0)
        cls.hub = Hub(cls.db, finance=Finance(cls.fin_path), allow_mock=True,
                      ca_fingerprint=srvmain.ca_fingerprint(os.path.join(tls, "ca.crt")))
        cls.setup_code = os.path.join(cls.tmp, "setup-code.txt")
        with open(cls.setup_code, "w") as f:
            f.write("ABC-123-XYZ\n")
        cls.app = App(cls.db, cls.hub, ["127.0.0.1", "localhost"], setup_code_path=cls.setup_code,
                      ca_path=os.path.join(tls, "ca.crt"))
        cls.srv = Server(("127.0.0.1", 0), cls.app, ssl_context(os.path.join(tls, "server.crt"), os.path.join(tls, "server.key")))
        cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.hub.run_background()
        cls.ctx = ssl.create_default_context(cadata=cls.ca_pem)
        cls.clients = []
        # ilk kurulum + giriş
        st, d, h = cls.req("POST", "/api/setup", {"code": "ABC-123-XYZ", "username": "emir", "password": "dogru-parola-123"})
        assert st == 200, d
        cls.cookie = h["set-cookie"].split(";")[0]
        cls.csrf = d["csrf"]

    @classmethod
    def tearDownClass(cls):
        for c in cls.clients:
            c.stop()
        cls.hub.stop.set()
        cls.srv.shutdown()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    # ---------- yardımcılar ----------
    @classmethod
    def req(cls, method, path, body=None, cookie=None, csrf=None, headers=None, raw=False):
        c = http.client.HTTPSConnection("127.0.0.1", cls.port, context=cls.ctx, timeout=10)
        hd = {"Host": "127.0.0.1:%d" % cls.port}
        if body is not None:
            hd["Content-Type"] = "application/json"
        if cookie:
            hd["Cookie"] = cookie
        if csrf:
            hd["X-CSRF-Token"] = csrf
        hd.update(headers or {})
        c.request(method, path, body=json.dumps(body) if body is not None and not isinstance(body, bytes) else body, headers=hd)
        r = c.getresponse()
        data = r.read()
        hdrs = {k.lower(): v for k, v in r.getheaders()}
        c.close()
        if raw:
            return r.status, data, hdrs
        try:
            return r.status, json.loads(data.decode() or "{}"), hdrs
        except ValueError:
            return r.status, {}, hdrs

    def api(self, method, path, body=None):
        return self.req(method, path, body if body is not None else ({} if method == "POST" else None),
                        cookie=self.cookie, csrf=self.csrf)

    def pair_mock(self, name="Mock", adapter=None, start=True):
        from merkez.agent.client import AgentClient, pair
        from merkez.agent.mock import MockAdapter
        from merkez.agent.store import Store
        st, d, _ = self.api("POST", "/api/pairing")
        self.assertEqual(st, 200, d)
        store = Store(tempfile.mkdtemp(dir=self.tmp))
        adapter = adapter or MockAdapter()
        did, _, _ = pair(store, adapter, d["key"], name=name, mock=True)
        fin = []
        client = AgentClient(store, adapter, log=lambda *a: None, on_finance=lambda *a: fin.append(a))
        client.finance_calls = fin
        self.clients.append(client)
        if start:
            client.start()
            self.assertTrue(wait(lambda: self.hub.online(did) and self.hub.agents[did].capabilities), "ajan bağlanmadı")
        return did, client, store, adapter

    def command(self, did, name, params=None, confirm=False):
        return self.api("POST", "/api/devices/%s/commands" % did, {"name": name, "params": params or {}, "confirm": confirm})

    def final(self, cid, timeout=10):
        P = self.P
        return wait(lambda: (lambda r: r if r and r["status"] in P.FINAL_STATES else None)(self.hub.command_row(cid)), timeout)

    # ---------- kimlik doğrulama ----------
    def test_01_health_and_static(self):
        st, d, _ = self.req("GET", "/api/health")
        self.assertEqual((st, d["ok"]), (200, True))
        st, body, h = self.req("GET", "/", raw=True)
        self.assertEqual(st, 200)
        self.assertIn(b"APEX Control Center", body)
        self.assertIn("frame-ancestors 'none'", h["content-security-policy"])
        self.assertEqual(h["x-content-type-options"], "nosniff")
        st, body, _ = self.req("GET", "/ca.crt", raw=True)
        self.assertIn(b"BEGIN CERTIFICATE", body)

    def test_02_setup_only_once(self):
        st, d, _ = self.req("POST", "/api/setup", {"code": "ABC-123-XYZ", "username": "x2", "password": "baska-parola-12"})
        self.assertEqual(st, 409)
        self.assertFalse(os.path.exists(self.setup_code), "kurulum kodu kullanıldıktan sonra silinmeli")

    def test_03_login_and_cookie_flags(self):
        st, d, _ = self.req("POST", "/api/login", {"username": "emir", "password": "yanlis-parola-1"})
        self.assertEqual(st, 401)
        st, d, h = self.req("POST", "/api/login", {"username": "emir", "password": "dogru-parola-123"})
        self.assertEqual(st, 200)
        ck = h["set-cookie"]
        for flag in ("HttpOnly", "Secure", "SameSite=Strict"):
            self.assertIn(flag, ck)
        self.assertNotIn("dogru-parola", json.dumps(self.db.q("SELECT * FROM users")))

    def test_04_login_rate_limit(self):
        for _ in range(5):
            self.req("POST", "/api/login", {"username": "kaba", "password": "x" * 12})
        st, _, _ = self.req("POST", "/api/login", {"username": "kaba", "password": "x" * 12})
        self.assertEqual(st, 429)
        self.app.login_ip.reset("127.0.0.1")

    def test_05_api_security(self):
        self.assertEqual(self.req("GET", "/api/devices")[0], 401)                                   # oturum yok
        self.assertEqual(self.req("POST", "/api/pairing", {}, cookie=self.cookie)[0], 403)          # CSRF yok
        self.assertEqual(self.req("POST", "/api/pairing", {}, cookie=self.cookie, csrf="yanlis")[0], 403)
        st, _, _ = self.req("POST", "/api/pairing", b"{}", cookie=self.cookie, csrf=self.csrf, headers={"Content-Type": "text/plain"})
        self.assertEqual(st, 415)                                                                    # basit form/metin POST
        st, _, _ = self.req("POST", "/api/pairing", {}, cookie=self.cookie, csrf=self.csrf, headers={"Origin": "https://kotu.example"})
        self.assertEqual(st, 403)                                                                    # başka site
        self.assertEqual(self.req("GET", "/api/health", headers={"Host": "kotu.example"})[0], 421)  # DNS rebinding
        st, _, _ = self.req("GET", "/agent", headers={"Origin": "https://kotu.example", "Upgrade": "websocket",
                                                       "Connection": "Upgrade", "Sec-WebSocket-Key": "dGhlIHNhbXBsZSBub25jZQ==",
                                                       "Sec-WebSocket-Version": "13"})
        self.assertEqual(st, 403)                                                                    # WebSocket origin

    # ---------- eşleştirme ----------
    def test_10_pairing_single_use_and_fingerprint(self):
        from merkez.agent.client import pair
        from merkez.agent.mock import MockAdapter
        from merkez.agent.store import Store
        st, d, _ = self.api("POST", "/api/pairing")
        store = Store(tempfile.mkdtemp(dir=self.tmp))
        bad = d["key"][:-16] + "0" * 16
        with self.assertRaises(IOError):                                # sahte sunucu / yanlış parmak izi
            pair(store, MockAdapter(), bad, mock=True)
        did, _, _ = pair(store, MockAdapter(), d["key"], name="Tek", mock=True)
        self.assertTrue(did.startswith("dev_"))
        self.assertEqual(store.load()["token"].keys(), {"plain"})
        with self.assertRaises(IOError):                                # aynı kod ikinci kez
            pair(Store(tempfile.mkdtemp(dir=self.tmp)), MockAdapter(), d["key"], mock=True)
        st, d2, _ = self.api("POST", "/api/pairing")
        self.db.x("UPDATE pairing_codes SET expires=? WHERE used IS NULL", (time.time() - 1,))
        with self.assertRaises(IOError):                                # süresi dolmuş
            pair(Store(tempfile.mkdtemp(dir=self.tmp)), MockAdapter(), d2["key"], mock=True)
        self.assertNotIn(d2["code"].replace("-", ""), json.dumps(self.db.q("SELECT * FROM pairing_codes")))
        self.hub.pair_limit.reset("127.0.0.1")

    # ---------- bağlantı, telemetri, komutlar ----------
    def test_20_connect_state_telemetry(self):
        did, client, _, _ = self.pair_mock("Telemetri")
        self.assertTrue(wait(lambda: self.hub.latest.get(did)), "telemetri gelmedi")
        self.assertTrue(wait(lambda: (self.hub.device_summary(did, True)["state"] or {}).get("audio")), "durum gelmedi")
        st, d, _ = self.api("GET", "/api/devices/" + did)
        dv = d["device"]
        self.assertTrue(dv["online"] and dv["mock"])
        self.assertIn("audio.volume", dv["commands"])
        self.assertTrue(dv["telemetry"]["mock"])                         # sahte veri işaretli
        self.assertIn("fans", dv["telemetry"]["unavailable"])           # okunamayan sıfır değil, nedenli
        self.assertTrue(wait(lambda: self.api("GET", "/api/devices/%s/telemetry?minutes=5" % did)[1]["points"]))
        self.assertEqual(client.status["state"], "bağlı")

    def test_21_command_lifecycle(self):
        did, client, _, adapter = self.pair_mock("Komut")
        st, d, _ = self.command(did, "audio.volume", {"level": 55})
        self.assertEqual(st, 200, d)
        row = self.final(d["command"]["id"])
        self.assertEqual(row["status"], "completed")
        self.assertEqual(adapter.s["volume"], 55)
        self.assertIsNotNone(row["acked"])
        st, d, _ = self.api("GET", "/api/commands?device=" + did)
        self.assertEqual(d["commands"][0]["status"], "completed")
        ev = [e["event"] for e in self.db.q("SELECT event FROM audit WHERE device_id=?", (did,))]
        self.assertIn("command.sent", ev)
        self.assertIn("command.completed", ev)

    def test_22_validation_and_capabilities(self):
        did, _, _, adapter = self.pair_mock("Doğrulama")
        st, d, _ = self.command(did, "audio.volume", {"level": 150})
        self.assertEqual((st, d["command"]["status"]), (400, "rejected"))
        st, d, _ = self.command(did, "shell.run", {"cmd": "rm -rf /"})
        self.assertEqual(d["error_code"], "unknown_command")
        st, d, _ = self.command(did, "app.launch", {"id": "notepad"})          # mock bildirmedi
        self.assertEqual(d["error_code"], "unsupported")
        st, d, _ = self.command(did, "power.shutdown")
        self.assertEqual((st, d["error_code"]), (409, "needs_confirm"))
        self.assertEqual(adapter.executed, [])
        st, d, _ = self.command(did, "power.shutdown", confirm=True)
        self.assertEqual(self.final(d["command"]["id"])["status"], "completed")

    def test_23_failed_command_reports_error(self):
        from merkez.agent.mock import MockAdapter
        did, _, _, _ = self.pair_mock("Hata", adapter=MockAdapter(fail=["mode.apply"]))
        st, d, _ = self.command(did, "mode.apply", {"name": "tv"})
        row = self.final(d["command"]["id"])
        self.assertEqual(row["status"], "failed")
        self.assertEqual(row["error"], "sahte hata")
        self.assertFalse(row["result"]["checks"][0]["ok"])

    def test_24_timeout_and_late_result_ignored(self):
        from merkez.agent.mock import MockAdapter
        old = self.P.COMMANDS["media.next"]["timeout"]
        self.P.COMMANDS["media.next"]["timeout"] = 1
        try:
            did, _, _, adapter = self.pair_mock("Yavaş", adapter=MockAdapter(slow={"media.next": 2.5}))
            st, d, _ = self.command(did, "media.next")
            row = self.final(d["command"]["id"], 6)
            self.assertEqual(row["status"], "timeout")
            time.sleep(2)                                                  # geç gelen sonuç durumu değiştirmez
            self.assertEqual(self.hub.command_row(row["id"])["status"], "timeout")
        finally:
            self.P.COMMANDS["media.next"]["timeout"] = old

    def test_25_duplicate_and_expired_commands(self):
        from merkez.agent.client import AgentClient
        from merkez.agent.mock import MockAdapter
        from merkez.agent.store import Store
        adapter, sent = MockAdapter(), []

        class Conn:
            def send_json(self, m):
                sent.append(m)
        c = AgentClient(Store(tempfile.mkdtemp(dir=self.tmp)), adapter, log=lambda *a: None)
        msg = self.P.new_command("audio.mute", {"on": True})
        c._on_command(Conn(), msg)
        c._on_command(Conn(), msg)                                         # aynı command_id tekrar
        self.assertTrue(wait(lambda: len(adapter.executed) == 1))
        time.sleep(0.3)
        self.assertEqual(len(adapter.executed), 1)
        acks = [m for m in sent if m["type"] == "command_ack"]
        self.assertEqual([a["accepted"] for a in acks], [True, False])
        old = self.P.new_command("audio.mute", {"on": False}, ttl=-1)     # süresi dolmuş
        c._on_command(Conn(), old)
        self.assertFalse(sent[-1]["accepted"])
        self.assertIn("süresi", sent[-1]["error"])
        bad = dict(self.P.new_command("audio.mute", {"on": True}), params={"on": "evet"})
        c._on_command(Conn(), bad)                                         # ajan parametreyi yeniden doğrular
        self.assertFalse(sent[-1]["accepted"])
        # yeniden başlatma sonrası da tekrar engellenir (kimlikler diske yazılır)
        c2 = AgentClient(c.store, adapter, log=lambda *a: None)
        c2._on_command(Conn(), msg)
        self.assertFalse(sent[-1]["accepted"])

    def test_26_offline_no_queue(self):
        did, client, _, adapter = self.pair_mock("Çevrimdışı")
        client.stop()
        self.assertTrue(wait(lambda: not self.hub.online(did)))
        st, d, _ = self.command(did, "power.lock")
        self.assertEqual((st, d["error_code"]), (409, "offline"))
        self.assertFalse(self.api("GET", "/api/devices/" + did)[1]["device"]["online"])
        from merkez.agent.client import AgentClient
        c2 = AgentClient(client.store, adapter, log=lambda *a: None)
        self.clients.append(c2)
        c2.start()
        self.assertTrue(wait(lambda: self.hub.online(did)))
        time.sleep(1)
        self.assertEqual(adapter.executed, [], "çevrimdışıyken gönderilen komut sonradan çalışmamalı")

    def test_27_reconnect_after_drop(self):
        did, client, _, _ = self.pair_mock("Yeniden")
        sess = self.hub.agents[did]
        sess.close("test: bağlantı koptu")
        self.assertTrue(wait(lambda: self.hub.online(did) and self.hub.agents[did] is not sess, 8), "yeniden bağlanmadı")

    def test_28_heartbeat(self):
        did, client, _, _ = self.pair_mock("Heartbeat")
        sess = self.hub.agents[did]
        sess.last_heartbeat = time.time() - 1000                            # ölü bağlantı → sunucu kapatır
        self.assertTrue(wait(lambda: self.hub.agents.get(did) is not sess, 5))
        self.assertTrue(wait(lambda: self.hub.online(did), 8))

    def test_30_revoke_isolated(self):
        a, ca, sa, _ = self.pair_mock("Kaldırılacak")
        b, cb, _, _ = self.pair_mock("Kalacak")
        st, _, _ = self.api("POST", "/api/devices/%s/revoke" % a)
        self.assertEqual(st, 200)
        self.assertTrue(wait(lambda: ca.status["state"] == "erişim yok"))
        self.assertFalse(self.hub.online(a))
        self.assertTrue(self.hub.online(b), "diğer cihaz etkilenmemeli")
        from merkez.agent.client import test_connection
        from merkez.agent.mock import MockAdapter
        with self.assertRaises(IOError):
            test_connection(sa, MockAdapter())
        self.assertEqual(self.api("POST", "/api/devices/%s/delete" % b)[0], 409)   # önce erişim kaldırılmalı
        self.assertEqual(self.api("POST", "/api/devices/%s/delete" % a)[0], 200)

    def test_31_token_rotation(self):
        did, client, store, _ = self.pair_mock("Rotasyon")
        old = store.token()
        old_hash = self.hub.device_row(did)["token_hash"]
        self.assertEqual(self.api("POST", "/api/devices/%s/rotate" % did)[0], 200)
        self.assertTrue(wait(lambda: self.hub.device_row(did)["token_hash"] != old_hash and self.hub.online(did), 10))
        self.assertNotEqual(store.token(), old)
        self.assertIsNone(self.hub.device_row(did)["token_new_hash"])
        from merkez.agent.client import test_connection
        from merkez.agent.mock import MockAdapter
        tmp = type(store)(tempfile.mkdtemp(dir=self.tmp))
        cfg = store.load()
        tmp.save(cfg["server_host"], cfg["server_port"], did, "x", cfg["ca_pem"], old, mock=True)
        with self.assertRaises(IOError):                                    # eski jeton artık geçersiz
            test_connection(tmp, MockAdapter())

    def test_40_finance(self):
        if os.path.exists(self.fin_path):
            os.remove(self.fin_path)
        st, d, _ = self.api("GET", "/api/finance")
        self.assertFalse(d["finance"]["ok"])                                # Finance yokken panel çalışır
        data = {"ok": True, "hata": "", "ts": time.time(), "portfoyler": [{"id": "p1", "ad": "Test", "para": "TRY", "toplam": None,
                                                                            "fiyatli": 1000.0, "fiyatsiz": 1, "varliklar": []}]}
        with open(self.fin_path, "w") as f:
            json.dump(data, f)
        st, d, _ = self.api("GET", "/api/finance")
        self.assertTrue(d["finance"]["ok"] and not d["finance"]["stale"])
        self.assertIsNone(d["finance"]["data"]["portfoyler"][0]["toplam"])  # hesaplanamayan değer 0'a çevrilmez
        did, client, _, _ = self.pair_mock("Finance")
        self.assertTrue(wait(lambda: client.finance_calls), "ajana finance özeti gitmedi")
        os.utime(self.fin_path, (time.time() - 3600, time.time() - 3600))
        self.assertTrue(self.api("GET", "/api/finance")[1]["finance"]["stale"])
        self.api("POST", "/api/devices/%s/settings" % did, {"finance": False})
        self.assertFalse(self.hub.agents[did].perms["finance"])

    def test_41_mock_rejected_in_production(self):
        from merkez.server.hub import AgentSession
        self.hub.allow_mock = False
        try:
            from merkez.agent.client import AgentClient
            did, client, store, adapter = self.pair_mock("Prod", start=False)
        except IOError as e:
            self.assertIn("Geliştirme", str(e))
        else:
            self.fail("mock ajan üretimde eşleşmemeli")
        finally:
            self.hub.allow_mock = True

    def test_50_sse_events(self):
        did, _, _, _ = self.pair_mock("SSE")
        c = http.client.HTTPSConnection("127.0.0.1", self.port, context=self.ctx, timeout=10)
        c.request("GET", "/api/events", headers={"Host": "127.0.0.1:%d" % self.port, "Cookie": self.cookie})
        r = c.getresponse()
        self.assertEqual(r.status, 200)
        st, d, _ = self.command(did, "media.toggle")
        got = None
        end = time.time() + 8
        while time.time() < end and not got:
            line = r.fp.readline().decode()
            if line.startswith("data: "):
                ev = json.loads(line[6:])
                if ev["kind"] == "command" and ev["data"]["id"] == d["command"]["id"] and ev["data"]["status"] == "completed":
                    got = ev
        c.close()
        self.assertTrue(got, "SSE komut olayı gelmedi")

    def test_60_quick_actions_and_profiles(self):
        st, d, _ = self.api("POST", "/api/quick-actions", {"items": [{"title": "Sessiz", "icon": "mute", "command": "audio.mute", "params": {"on": True}}]})
        self.assertEqual(st, 200)
        st, d, _ = self.api("POST", "/api/quick-actions", {"items": [{"title": "Kötü", "command": "audio.volume", "params": {"level": 999}}]})
        self.assertEqual(st, 400)
        st, d, _ = self.api("POST", "/api/profiles", {"items": [{"title": "Film", "monitors": ["TV"], "volume": 70, "mic_muted": True}]})
        self.assertEqual(st, 200)
        self.assertTrue(d["items"][0]["id"].startswith("p_"))
        st, d, _ = self.api("POST", "/api/profiles", {"items": [{"title": "Kötü", "komut": "calc.exe"}]})
        self.assertEqual(st, 400)

    def test_70_backup_restore(self):
        from merkez.server import __main__ as m
        old = (m.DATA, m.DB_PATH)
        try:
            m.DATA = self.tmp
            m.DB_PATH = os.path.join(self.tmp, "acc.db")
            bdir = os.path.join(self.tmp, "yedek")
            m.backup(bdir)
            files = os.listdir(bdir)
            self.assertEqual(len(files), 1)
            new = os.path.join(self.tmp, "restore")
            os.makedirs(new)
            m.DATA, m.DB_PATH = new, os.path.join(new, "control-center.db")
            m.restore(os.path.join(bdir, files[0]))
            import sqlite3
            con = sqlite3.connect(m.DB_PATH)
            self.assertEqual(con.execute("SELECT username FROM users").fetchone()[0], "emir")
            con.close()
        finally:
            m.DATA, m.DB_PATH = old

    def test_80_password_change_logs_out_others(self):
        st, d, h = self.req("POST", "/api/login", {"username": "emir", "password": "dogru-parola-123"})
        other = h["set-cookie"].split(";")[0]
        st, _, _ = self.api("POST", "/api/password", {"old": "yanlis", "new": "yeni-parola-12345"})
        self.assertEqual(st, 403)
        st, _, _ = self.api("POST", "/api/password", {"old": "dogru-parola-123", "new": "kisa"})
        self.assertEqual(st, 400)
        st, _, _ = self.api("POST", "/api/password", {"old": "dogru-parola-123", "new": "yeni-parola-12345"})
        self.assertEqual(st, 200)
        self.assertEqual(self.req("GET", "/api/devices", cookie=other)[0], 401)
        self.assertEqual(self.api("GET", "/api/devices")[0], 200)
        self.api("POST", "/api/password", {"old": "yeni-parola-12345", "new": "dogru-parola-123"})


class ProtocolTest(unittest.TestCase):
    def test_catalog_validation(self):
        from merkez import protocol as P
        self.assertEqual(P.validate_params("audio.volume", {"level": 10}), {"level": 10})
        for bad in ({"level": True}, {"level": "10"}, {"level": -1}, {}, {"level": 5, "x": 1}):
            with self.assertRaises(P.ProtocolError):
                P.validate_params("audio.volume", bad)
        with self.assertRaises(P.ProtocolError):
            P.validate_params("display.only", {"name": "a\x00b"})
        with self.assertRaises(P.ProtocolError):
            P.validate_profile({"monitors": "hepsi"})
        for name, spec in P.COMMANDS.items():
            self.assertIn(spec["risk"], ("safe", "system", "power"), name)
        for n in ("power.shutdown", "power.restart", "power.sleep"):
            self.assertTrue(P.COMMANDS[n].get("confirm"), n)

    def test_ws_mask_roundtrip(self):
        from merkez import ws
        data = os.urandom(70000)
        m = b"\x01\x02\x03\x04"
        self.assertEqual(ws._mask(ws._mask(data, m), m), data)


class LocalServerHardeningTest(unittest.TestCase):
    """core/server.py: Host denetimi ve JSON zorunluluğu (CSRF)."""

    def test_host_ok(self):
        from core import server
        for h in ("192.168.1.5:8765", "127.0.0.1", "[::1]:8765", "localhost:8765"):
            self.assertTrue(server._host_ok(h), h)
        for h in ("kotu.example", "kotu.example:8765", ""):
            self.assertFalse(server._host_ok(h), h)

    def test_action_requires_json(self):
        from core import registry, server
        calls = []
        registry.ACTIONS["test.csrf"] = lambda **p: calls.append(p)
        registry.SISTEM_DISI.add("test.csrf")
        httpd = server.Server(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        try:
            port = httpd.server_address[1]

            def post(ctype, host="127.0.0.1"):
                c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                c.request("POST", "/api/action", body=json.dumps({"name": "test.csrf"}),
                          headers={"Content-Type": ctype, "Host": host})
                r = c.getresponse()
                r.read()
                c.close()
                return r.status
            self.assertEqual(post("text/plain"), 415)
            self.assertEqual(post("application/json", "kotu.example"), 403)
            self.assertEqual(calls, [])
            self.assertEqual(post("application/json"), 200)
            self.assertEqual(len(calls), 1)
        finally:
            httpd.shutdown()
            httpd.server_close()
            registry.ACTIONS.pop("test.csrf", None)


if __name__ == "__main__":
    unittest.main()
