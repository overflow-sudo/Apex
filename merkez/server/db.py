"""SQLite erişimi: tek bağlantı + kilit (kişisel kullanım; yazma hızı düşük). Apex Finance veritabanından tamamen ayrı."""
import json, os, sqlite3, threading, time

SCHEMA_VERSION = 1
SCHEMA = """
CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, pw TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'admin',
  created REAL, last_login REAL, disabled INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS sessions(
  id TEXT PRIMARY KEY, user_id INTEGER NOT NULL, csrf TEXT NOT NULL, created REAL, last_seen REAL, ip TEXT, ua TEXT);
CREATE TABLE IF NOT EXISTS devices(
  id TEXT PRIMARY KEY, name TEXT, hostname TEXT, os TEXT, agent_version TEXT, mac TEXT, ip TEXT,
  created REAL, last_seen REAL, last_heartbeat REAL, last_command TEXT,
  token_hash TEXT, token_new_hash TEXT, token_issued REAL, rotate INTEGER NOT NULL DEFAULT 0,
  revoked INTEGER NOT NULL DEFAULT 0, mock INTEGER NOT NULL DEFAULT 0,
  perms TEXT, capabilities TEXT, state TEXT, wol_mac TEXT, wol_broadcast TEXT);
CREATE TABLE IF NOT EXISTS pairing_codes(
  code_hash TEXT PRIMARY KEY, created REAL, expires REAL, used REAL, user_id INTEGER, device_id TEXT);
CREATE TABLE IF NOT EXISTS commands(
  id TEXT PRIMARY KEY, device_id TEXT, user_id INTEGER, name TEXT, params TEXT, status TEXT,
  created REAL, sent REAL, acked REAL, finished REAL, expires REAL, timeout REAL, result TEXT, error TEXT);
CREATE INDEX IF NOT EXISTS commands_dev ON commands(device_id, created);
CREATE TABLE IF NOT EXISTS telemetry(device_id TEXT NOT NULL, ts REAL NOT NULL, data TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS telemetry_dev ON telemetry(device_id, ts);
CREATE TABLE IF NOT EXISTS audit(
  id INTEGER PRIMARY KEY, ts REAL, user_id INTEGER, username TEXT, device_id TEXT, ip TEXT, event TEXT, detail TEXT);
CREATE INDEX IF NOT EXISTS audit_ts ON audit(ts);
CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY, v TEXT);
"""

DEFAULT_SETTINGS = {
    "retention_days": 7,            # telemetri geçmişi
    "audit_retention_days": 180,    # etkinlik kaydı
    "command_retention_days": 90,
    "history_every": 30,            # geçmişe kaç sn'de bir örnek yazılır
    "live_interval": 2,             # panel açıkken ajan telemetrisi (sn)
    "idle_interval": 10,            # panel kapalıyken
    "quick_actions": [
        {"title": "Oyun", "icon": "gamepad", "command": "mode.apply", "params": {"name": "tv"}},
        {"title": "Masaüstü", "icon": "desktop", "command": "mode.apply", "params": {"name": "desk"}},
        {"title": "Müzik", "icon": "music", "command": "mode.apply", "params": {"name": "music"}},
        {"title": "Oynat / duraklat", "icon": "play", "command": "media.toggle", "params": {}},
        {"title": "Sesi kapat", "icon": "mute", "command": "audio.mute", "params": {"on": True}},
        {"title": "Kilitle", "icon": "lock", "command": "power.lock", "params": {}},
    ],
    "profiles": [],                 # kullanıcının özel profilleri
}


class DB:
    def __init__(self, path):
        self.path = path
        self.lock = threading.RLock()
        self.conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None, timeout=10)
        self.conn.row_factory = sqlite3.Row
        with self.lock:
            self.conn.execute("PRAGMA journal_mode=WAL")
            self.conn.execute("PRAGMA foreign_keys=ON")
            self.conn.executescript(SCHEMA)
            self.conn.execute("INSERT OR IGNORE INTO meta(k, v) VALUES('schema', ?)", (str(SCHEMA_VERSION),))
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass

    def q(self, sql, args=()):
        with self.lock:
            return [dict(r) for r in self.conn.execute(sql, args).fetchall()]

    def one(self, sql, args=()):
        r = self.q(sql, args)
        return r[0] if r else None

    def x(self, sql, args=()):
        with self.lock:
            cur = self.conn.execute(sql, args)
            return cur.rowcount

    # ---------- ayarlar ----------
    def setting(self, key):
        r = self.one("SELECT v FROM settings WHERE k=?", (key,))
        if r is None:
            return json.loads(json.dumps(DEFAULT_SETTINGS.get(key)))
        return json.loads(r["v"])

    def set_setting(self, key, value):
        self.x("INSERT INTO settings(k, v) VALUES(?, ?) ON CONFLICT(k) DO UPDATE SET v=excluded.v",
               (key, json.dumps(value, ensure_ascii=False)))

    # ---------- denetim kaydı ----------
    def audit(self, event, detail=None, user=None, device_id=None, ip=None):
        self.x("INSERT INTO audit(ts, user_id, username, device_id, ip, event, detail) VALUES(?,?,?,?,?,?,?)",
               (time.time(), (user or {}).get("id"), (user or {}).get("username"), device_id, ip, event,
                json.dumps(detail, ensure_ascii=False) if detail is not None else None))

    def backup(self, dest):
        """Tutarlı anlık kopya (sqlite3 backup API, sunucu çalışırken de güvenli)."""
        with self.lock:
            out = sqlite3.connect(dest)
            try:
                self.conn.backup(out)
            finally:
                out.close()
        os.chmod(dest, 0o600)

    def close(self):
        with self.lock:
            self.conn.close()
