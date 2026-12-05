"""Parola hashleme (scrypt), oturumlar, CSRF, hız sınırlama. Gizli değerler veritabanında sadece hash olarak durur."""
import base64, collections, hashlib, hmac, secrets, threading, time

SESSION_IDLE = 7 * 86400          # 7 gün işlem yoksa oturum biter
SESSION_MAX = 30 * 86400          # en fazla 30 gün
SCRYPT = (2 ** 14, 8, 1)          # n, r, p (~16 MB, ~50 ms)
MIN_PASSWORD = 10


def _b64(b):
    return base64.urlsafe_b64encode(b).decode("ascii").rstrip("=")


def _unb64(s):
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def hash_password(pw):
    salt = secrets.token_bytes(16)
    n, r, p = SCRYPT
    dk = hashlib.scrypt(pw.encode("utf-8"), salt=salt, n=n, r=r, p=p, dklen=32)
    return "scrypt$%d$%d$%d$%s$%s" % (n, r, p, _b64(salt), _b64(dk))


def verify_password(pw, stored):
    try:
        alg, n, r, p, salt, dk = stored.split("$")
        if alg != "scrypt":
            return False
        got = hashlib.scrypt(pw.encode("utf-8"), salt=_unb64(salt), n=int(n), r=int(r), p=int(p), dklen=32)
        return hmac.compare_digest(got, _unb64(dk))
    except Exception:
        return False


DUMMY_HASH = hash_password(secrets.token_hex(8))   # olmayan kullanıcıda da aynı süre harcansın


def password_problem(pw, username=""):
    if not isinstance(pw, str) or len(pw) < MIN_PASSWORD:
        return "Parola en az %d karakter olmalı" % MIN_PASSWORD
    if len(pw) > 256:
        return "Parola çok uzun"
    if username and pw.lower() == username.lower():
        return "Parola kullanıcı adıyla aynı olamaz"
    return None


def token_hash(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def new_token(nbytes=32):
    return secrets.token_urlsafe(nbytes)


class RateLimiter:
    """Anahtar başına kayan pencere: 'limit' olay / 'window' sn. Aşılırsa 'block' sn engel."""

    def __init__(self, limit, window, block=0):
        self.limit, self.window, self.block = limit, window, block
        self.hits = collections.defaultdict(collections.deque)
        self.blocked = {}
        self.lock = threading.Lock()

    def check(self, key):
        """True = izin var (olayı da sayar)."""
        now = time.time()
        with self.lock:
            if self.blocked.get(key, 0) > now:
                return False
            q = self.hits[key]
            while q and q[0] < now - self.window:
                q.popleft()
            if len(q) >= self.limit:
                if self.block:
                    self.blocked[key] = now + self.block
                return False
            q.append(now)
            if len(self.hits) > 10000:           # bellek sınırı
                for k in [k for k, v in self.hits.items() if not v][:5000]:
                    del self.hits[k]
            return True

    def reset(self, key):
        with self.lock:
            self.hits.pop(key, None)
            self.blocked.pop(key, None)


class Sessions:
    def __init__(self, db):
        self.db = db

    def create(self, user_id, ip, ua):
        sid = new_token(32)
        csrf = new_token(24)
        now = time.time()
        self.db.x("INSERT INTO sessions(id, user_id, csrf, created, last_seen, ip, ua) VALUES(?,?,?,?,?,?,?)",
                  (token_hash(sid), user_id, csrf, now, now, ip, (ua or "")[:200]))
        return sid, csrf

    def get(self, sid):
        """→ (session, user) ya da (None, None). Süresi dolanı siler."""
        if not sid or len(sid) > 100:
            return None, None
        h = token_hash(sid)
        s = self.db.one("SELECT * FROM sessions WHERE id=?", (h,))
        if not s:
            return None, None
        now = time.time()
        if now - s["last_seen"] > SESSION_IDLE or now - s["created"] > SESSION_MAX:
            self.db.x("DELETE FROM sessions WHERE id=?", (h,))
            return None, None
        u = self.db.one("SELECT id, username, role, disabled FROM users WHERE id=?", (s["user_id"],))
        if not u or u["disabled"]:
            return None, None
        if now - s["last_seen"] > 60:
            self.db.x("UPDATE sessions SET last_seen=? WHERE id=?", (now, h))
        return s, u

    def delete(self, sid):
        if sid:
            self.db.x("DELETE FROM sessions WHERE id=?", (token_hash(sid),))

    def delete_user(self, user_id, except_sid=None):
        keep = token_hash(except_sid) if except_sid else ""
        self.db.x("DELETE FROM sessions WHERE user_id=? AND id<>?", (user_id, keep))

    def cleanup(self):
        now = time.time()
        self.db.x("DELETE FROM sessions WHERE last_seen<? OR created<?", (now - SESSION_IDLE, now - SESSION_MAX))
