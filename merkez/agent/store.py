"""
Ajan ayarları ve jeton deposu.

Windows: %LOCALAPPDATA%\\PC_Kumanda\\merkez\\agent.json. Jeton Windows DPAPI ile (CryptProtectData, kullanıcı kapsamı)
şifrelenir: sadece aynı Windows kullanıcısı çözebilir; dosya başka kullanıcıya ya da başka PC'ye kopyalanırsa işe yaramaz.
Linux (sadece geliştirme / mock ajan): dosya 0600, jeton düz metin (açıkça "plain" diye işaretli).
Bu klasördeki 'durdur' dosyası ajanı durdurur (Merkez_Durdur.bat / kumanda arayüzü).
"""
import base64, ctypes, json, os, time

IS_WIN = os.name == "nt"
ENTROPY = b"APEX-ControlCenter-agent-v1"


def default_dir():
    if os.environ.get("ACC_AGENT_DIR"):
        return os.environ["ACC_AGENT_DIR"]
    if IS_WIN:
        return os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "PC_Kumanda", "merkez")
    return os.path.join(os.path.expanduser("~"), ".config", "apex-control-agent")


if IS_WIN:
    from ctypes import wintypes

    class _BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    def _blob(b):
        buf = ctypes.create_string_buffer(b, len(b))
        return _BLOB(len(b), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf

    def _dpapi(data, protect):
        crypt32, kernel32 = ctypes.windll.crypt32, ctypes.windll.kernel32
        inp, _k1 = _blob(data)
        ent, _k2 = _blob(ENTROPY)
        out = _BLOB()
        fn = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
        # CRYPTPROTECT_UI_FORBIDDEN = 0x1
        ok = fn(ctypes.byref(inp), None, ctypes.byref(ent), None, None, 0x1, ctypes.byref(out))
        if not ok:
            raise OSError("DPAPI hatası %d" % ctypes.GetLastError())
        try:
            return ctypes.string_at(out.pbData, out.cbData)
        finally:
            kernel32.LocalFree(out.pbData)


class Store:
    def __init__(self, folder=None):
        self.dir = folder or default_dir()
        self.path = os.path.join(self.dir, "agent.json")
        self.seen_path = os.path.join(self.dir, "seen.json")
        self.pause_path = os.path.join(self.dir, "durdur")

    def exists(self):
        return os.path.isfile(self.path)

    def load(self):
        with open(self.path, encoding="utf-8") as f:
            return json.load(f)

    def mtime(self):
        try:
            return os.path.getmtime(self.path)
        except OSError:
            return 0

    def _write(self, path, obj):
        os.makedirs(self.dir, exist_ok=True)
        if not IS_WIN:
            os.chmod(self.dir, 0o700)
        tmp = path + ".tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=1)
        os.replace(tmp, path)

    @staticmethod
    def seal(token):
        if IS_WIN:
            return {"dpapi": base64.b64encode(_dpapi(token.encode("utf-8"), True)).decode("ascii")}
        return {"plain": token}

    @staticmethod
    def unseal(sealed):
        if "dpapi" in sealed:
            if not IS_WIN:
                raise OSError("DPAPI jetonu sadece Windows'ta çözülür")
            return _dpapi(base64.b64decode(sealed["dpapi"]), False).decode("utf-8")
        return sealed["plain"]

    def save(self, host, port, device_id, name, ca_pem, token, mock=False):
        self._write(self.path, {"server_host": host, "server_port": int(port), "device_id": device_id, "device_name": name,
                                "ca_pem": ca_pem, "token": self.seal(token), "paired_at": time.time(), "mock": bool(mock)})

    def token(self):
        return self.unseal(self.load()["token"])

    def set_token(self, token):
        d = self.load()
        d["token"] = self.seal(token)
        d["rotated_at"] = time.time()
        self._write(self.path, d)

    def forget(self):
        for p in (self.path, self.seen_path):
            try:
                os.remove(p)
            except OSError:
                pass

    # ---------- tekrar koruması: son komut kimlikleri ----------
    def load_seen(self):
        try:
            with open(self.seen_path, encoding="utf-8") as f:
                d = json.load(f)
            now = time.time()
            return {k: v for k, v in d.items() if now - v < 86400}
        except (OSError, ValueError):
            return {}

    def save_seen(self, seen):
        try:
            self._write(self.seen_path, seen)
        except OSError:
            pass

    # ---------- kullanıcının durdurma anahtarı ----------
    def paused(self):
        return os.path.exists(self.pause_path)

    def set_paused(self, on):
        if on:
            os.makedirs(self.dir, exist_ok=True)
            with open(self.pause_path, "w") as f:
                f.write("Bu dosya varken APEX Control Center ajanı merkeze bağlanmaz.\n")
        elif os.path.exists(self.pause_path):
            os.remove(self.pause_path)
