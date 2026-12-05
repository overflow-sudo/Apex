"""
APEX Control Center sunucusu.

    python -m merkez.server                 sunucuyu başlat (ortam değişkenleri: deploy/.env.example)
    python -m merkez.server setup-code      ilk kurulum kodu üret (dosyaya yazılır, ekrana YAZILMAZ)
    python -m merkez.server reset-password <kullanıcı>   yeni parola stdin'den (iki kez)
    python -m merkez.server backup [klasör]  tutarlı veritabanı yedeği (sunucu çalışırken de olur)
    python -m merkez.server restore <dosya>  yedeği geri yükle (sunucu DURMUŞKEN)
"""
import getpass, glob, hashlib, os, secrets, shutil, signal, sqlite3, ssl, sys, time

from merkez import VERSION


def env(k, default=""):
    return os.environ.get(k, default).strip()


DATA = env("ACC_DATA", "/data")
DB_PATH = os.path.join(DATA, "control-center.db")
SETUP_CODE = os.path.join(DATA, "setup-code.txt")
BACKUPS = os.path.join(DATA, "backups")


def _db():
    from merkez.server.db import DB
    os.makedirs(DATA, mode=0o700, exist_ok=True)
    return DB(DB_PATH)


def ca_fingerprint(path):
    try:
        with open(path, encoding="ascii") as f:
            der = ssl.PEM_cert_to_DER_cert(f.read())
        return hashlib.sha256(der).hexdigest()
    except (OSError, ValueError):
        return ""


def write_setup_code():
    code = "-".join(secrets.token_hex(3).upper() for _ in range(3))
    fd = os.open(SETUP_CODE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(code + "\n")
    return SETUP_CODE


def serve():
    from merkez.server.app import App, serve as http_serve, ssl_context
    from merkez.server.finance import Finance
    from merkez.server.hub import Hub, log
    db = _db()
    tls = os.path.join(DATA, "tls")
    cert, key = env("ACC_TLS_CERT", os.path.join(tls, "server.crt")), env("ACC_TLS_KEY", os.path.join(tls, "server.key"))
    ca = env("ACC_CA_CERT", os.path.join(tls, "ca.crt"))
    insecure = env("ACC_INSECURE_HTTP") == "1"
    ctx = None if insecure else ssl_context(cert, key)
    if insecure:
        log("UYARI: ACC_INSECURE_HTTP=1, TLS kapalı (sadece geliştirme)")
    allow_mock = env("ACC_ALLOW_MOCK") == "1"
    if allow_mock:
        log("UYARI: geliştirme (mock) ajanlarına izin veriliyor")
    finance = Finance(env("ACC_FINANCE_FILE", os.path.join(DATA, "finance", "summary.json")))
    hub = Hub(db, finance=finance, allow_mock=allow_mock, ca_fingerprint=ca_fingerprint(ca))
    binds = [b.strip() for b in env("ACC_BIND", "127.0.0.1").split(",") if b.strip()]
    hosts = [h.strip() for h in env("ACC_ALLOWED_HOSTS").split(",") if h.strip()] + binds + ["localhost", "127.0.0.1"]
    app = App(db, hub, hosts, setup_code_path=SETUP_CODE, ca_path=ca, secure=not insecure)
    if app.needs_setup() and not os.path.exists(SETUP_CODE):
        write_setup_code()
        log("İlk kurulum gerekli. Kurulum kodu dosyada (ekrana yazılmaz): %s" % SETUP_CODE)
    app.sessions.cleanup()
    hub.cleanup()
    hub.run_background()
    http_serve(app, binds, int(env("ACC_PORT", "8771")), ctx)
    log("APEX Control Center %s hazır" % VERSION)
    stop = []
    signal.signal(signal.SIGTERM, lambda *a: stop.append(1))
    try:
        while not stop:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    log("kapanıyor")
    hub.stop.set()
    db.close()


def backup(dest=None):
    dest = dest or BACKUPS
    os.makedirs(dest, mode=0o700, exist_ok=True)
    out = os.path.join(dest, "control-center-%s.db" % time.strftime("%Y%m%d-%H%M%S"))
    db = _db()
    db.backup(out)
    db.close()
    con = sqlite3.connect(out)
    ok = con.execute("PRAGMA integrity_check").fetchone()[0]
    con.close()
    if ok != "ok":
        raise SystemExit("yedek bozuk: %s" % ok)
    keep = int(env("ACC_BACKUP_KEEP", "14"))
    old = sorted(glob.glob(os.path.join(dest, "control-center-*.db")))[:-keep]
    for p in old:
        os.remove(p)
    print(out)


def restore(src):
    con = sqlite3.connect("file:%s?mode=ro" % src, uri=True)
    try:
        if con.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise SystemExit("yedek bozuk, geri yüklenmedi")
        con.execute("SELECT COUNT(*) FROM devices").fetchone()
    finally:
        con.close()
    if os.path.exists(DB_PATH):
        keep = DB_PATH + ".pre-restore-%s" % time.strftime("%Y%m%d-%H%M%S")
        shutil.copy2(DB_PATH, keep)
        print("mevcut veritabanı saklandı:", keep)
    for ext in ("-wal", "-shm"):
        if os.path.exists(DB_PATH + ext):
            os.remove(DB_PATH + ext)
    shutil.copy2(src, DB_PATH)
    os.chmod(DB_PATH, 0o600)
    print("geri yüklendi:", src)


def reset_password(username):
    from merkez.server import auth
    db = _db()
    u = db.one("SELECT id FROM users WHERE username=?", (username,))
    if not u:
        raise SystemExit("kullanıcı yok")
    pw = getpass.getpass("Yeni parola: ")
    if pw != getpass.getpass("Tekrar: "):
        raise SystemExit("parolalar aynı değil")
    problem = auth.password_problem(pw, username)
    if problem:
        raise SystemExit(problem)
    db.x("UPDATE users SET pw=?, disabled=0 WHERE id=?", (auth.hash_password(pw), u["id"]))
    db.x("DELETE FROM sessions WHERE user_id=?", (u["id"],))
    db.audit("password.reset_cli", user={"id": u["id"], "username": username})
    print("parola değişti, açık oturumlar kapatıldı")


def main(argv):
    cmd = argv[1] if len(argv) > 1 else "serve"
    if cmd == "serve":
        serve()
    elif cmd == "setup-code":
        db = _db()
        if db.one("SELECT COUNT(*) n FROM users")["n"]:
            raise SystemExit("kurulum zaten tamamlanmış")
        print("kurulum kodu yazıldı:", write_setup_code())
    elif cmd == "backup":
        backup(argv[2] if len(argv) > 2 else None)
    elif cmd == "restore" and len(argv) > 2:
        restore(argv[2])
    elif cmd == "reset-password" and len(argv) > 2:
        reset_password(argv[2])
    elif cmd in ("-v", "--version", "version"):
        print(VERSION)
    else:
        print(__doc__)
        raise SystemExit(2)


if __name__ == "__main__":
    main(sys.argv)
