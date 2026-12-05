"""
OBS eklentisi — OBS Studio'yu telefondan yönetir: kayıt, yayın, duraklat, replay, sahne, ses kapatma.

OBS 28+ içindeki obs-websocket (v5) ile konuşur (ws://127.0.0.1:4455). Şifre ve port OBS'nin kendi ayarından okunur:
%APPDATA%\\obs-studio\\plugin_config\\obs-websocket\\config.json — config.py'de ayrıca bir şey yazmaya gerek yok.
Sekme sadece OBS açıkken görünür. Kayıt/yayın sürerken odak adasında süre görünür.
Ayrıntılar: eklentiler/obs/NOTLAR.md
"""
import base64, hashlib, json, os, socket, struct, subprocess, threading, time

from core.plugin import settings
from core.registry import action, focus, on_start, status, tab
from core.system import log
from core.procs import IS_WIN

AYAR = settings("OBS", {
    "host": "127.0.0.1",
    "port": None,           # None = OBS ayarından
    "sifre": None,          # None = OBS ayarından
    "exe": r"C:\Program Files\obs-studio\bin\64bit\obs64.exe",
})
OBS_AYAR = os.path.join(os.environ.get("APPDATA", ""), "obs-studio", "plugin_config", "obs-websocket", "config.json")

_kilit = threading.Lock()
_d = {"acik": False, "bagli": False, "hata": "", "sahne": None, "sahneler": [], "kayit": False, "duraklat": False,
      "kayit_sure": "", "yayin": False, "yayin_sure": "", "replay": None, "sesler": [], "ts": 0.0}


# ---------------- küçük websocket istemcisi (RFC 6455, sadece metin çerçeveleri) ----------------
class _WS(object):
    def __init__(self, host, port, timeout=3.0):
        self.s = socket.create_connection((host, port), timeout=timeout)
        anahtar = base64.b64encode(os.urandom(16)).decode()
        self.s.sendall(("GET / HTTP/1.1\r\nHost: %s:%d\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                        "Sec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n"
                        "Sec-WebSocket-Protocol: obswebsocket.json\r\n\r\n" % (host, port, anahtar)).encode())
        bas = b""
        while b"\r\n\r\n" not in bas:
            c = self.s.recv(1)
            if not c:
                raise IOError("OBS bağlantıyı kapattı")
            bas += c
        if b" 101 " not in bas.split(b"\r\n")[0]:
            raise IOError("websocket reddedildi")
        self.yaz_kilit = threading.Lock()

    def _oku(self, n):
        b = b""
        while len(b) < n:
            c = self.s.recv(n - len(b))
            if not c:
                raise IOError("OBS bağlantıyı kapattı")
            b += c
        return b

    def al(self):
        veri = b""
        while True:
            b1, b2 = self._oku(2)
            n = b2 & 0x7F
            if n == 126:
                n = struct.unpack(">H", self._oku(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self._oku(8))[0]
            parca = self._oku(n)
            op = b1 & 0x0F
            if op == 8:
                raise IOError("OBS bağlantıyı kapattı")
            if op == 9:                                  # ping → pong
                self._gonder(parca, 0xA)
                continue
            if op == 0xA:
                continue
            veri += parca
            if b1 & 0x80:
                return json.loads(veri.decode("utf-8"))

    def _gonder(self, veri, op=0x1):
        maske = os.urandom(4)
        n = len(veri)
        bas = bytes([0x80 | op])
        if n < 126:
            bas += bytes([0x80 | n])
        elif n < 65536:
            bas += bytes([0x80 | 126]) + struct.pack(">H", n)
        else:
            bas += bytes([0x80 | 127]) + struct.pack(">Q", n)
        govde = bytes(b ^ maske[i % 4] for i, b in enumerate(veri))
        with self.yaz_kilit:
            self.s.sendall(bas + maske + govde)

    def gonder(self, obj):
        self._gonder(json.dumps(obj).encode("utf-8"))

    def kapat(self):
        try:
            self.s.close()
        except OSError:
            pass


# ---------------- obs-websocket v5 ----------------
_ws = [None]
_bekleyen = {}           # requestId -> [Event, cevap]
_sayac = [0]


def _obs_ayari():
    """(port, şifre, sunucu_açık) — OBS'nin kendi ayar dosyasından; config.py'deki OBS = {...} önceliklidir."""
    port, sifre, acik = 4455, "", None
    try:
        with open(OBS_AYAR, encoding="utf-8-sig") as f:
            d = json.load(f)
        port = d.get("server_port") or port
        sifre = d.get("server_password", "") if d.get("auth_required", True) else ""
        acik = bool(d.get("server_enabled"))
    except (OSError, ValueError):
        pass
    return AYAR["port"] or port, AYAR["sifre"] if AYAR["sifre"] is not None else sifre, acik


def _kimlik(sifre, auth):
    gizli = base64.b64encode(hashlib.sha256((sifre + auth["salt"]).encode()).digest()).decode()
    return base64.b64encode(hashlib.sha256((gizli + auth["challenge"]).encode()).digest()).decode()


def _baglan():
    port, sifre, _ = _obs_ayari()
    ws = _WS(AYAR["host"], port)
    merhaba = ws.al()                                   # op 0 Hello
    d = {"rpcVersion": 1, "eventSubscriptions": 0}      # olay yok: durum yoklanıyor (basit ve sağlam)
    if merhaba.get("d", {}).get("authentication"):
        d["authentication"] = _kimlik(sifre, merhaba["d"]["authentication"])
    ws.gonder({"op": 1, "d": d})
    ws.s.settimeout(5)
    cevap = ws.al()
    if cevap.get("op") != 2:
        ws.kapat()
        raise IOError("kimlik doğrulanamadı (şifre?)")
    ws.s.settimeout(None)
    return ws


def _okuyucu(ws):
    try:
        while True:
            m = ws.al()
            if m.get("op") == 7:                         # RequestResponse
                b = _bekleyen.get(m["d"].get("requestId"))
                if b:
                    b[1] = m["d"]
                    b[0].set()
    except (IOError, OSError, ValueError):
        pass
    finally:
        ws.kapat()
        if _ws[0] is ws:
            _ws[0] = None
        for b in list(_bekleyen.values()):
            b[0].set()


def istek(tur, veri=None, timeout=3.0):
    """OBS isteği → responseData (dict). Hata → RuntimeError."""
    ws = _ws[0]
    if ws is None:
        raise RuntimeError("OBS'ye bağlı değil")
    with _kilit:
        _sayac[0] += 1
        rid = "pck%d" % _sayac[0]
    b = _bekleyen[rid] = [threading.Event(), None]
    try:
        d = {"requestType": tur, "requestId": rid}
        if veri:
            d["requestData"] = veri
        ws.gonder({"op": 6, "d": d})
        if not b[0].wait(timeout) or b[1] is None:
            raise RuntimeError("OBS cevap vermedi")
        st = b[1].get("requestStatus") or {}
        if not st.get("result"):
            raise RuntimeError(st.get("comment") or "OBS hatası %s" % st.get("code"))
        return b[1].get("responseData") or {}
    finally:
        _bekleyen.pop(rid, None)


def _sure(tc):
    """'01:02:03.456' → '1:02:03' / '02:03'"""
    if not tc:
        return ""
    tc = tc.split(".")[0]
    s, d, n = (tc.split(":") + ["0", "0"])[:3]
    return tc if s not in ("00", "0") else "%s:%s" % (d, n)


def _yokla():
    yeni = {}
    k = istek("GetRecordStatus")
    yeni.update(kayit=bool(k.get("outputActive")), duraklat=bool(k.get("outputPaused")),
                kayit_sure=_sure(k.get("outputTimecode")))
    y = istek("GetStreamStatus")
    yeni.update(yayin=bool(y.get("outputActive")), yayin_sure=_sure(y.get("outputTimecode")))
    try:
        yeni["replay"] = bool(istek("GetReplayBufferStatus").get("outputActive"))
    except RuntimeError:
        yeni["replay"] = None                            # replay buffer ayarlı değil
    s = istek("GetSceneList")
    yeni["sahne"] = s.get("currentProgramSceneName")
    yeni["sahneler"] = [x.get("sceneName") for x in reversed(s.get("scenes") or [])]   # OBS listesi alttan üste
    sesler = []
    ozel = istek("GetSpecialInputs")
    for anahtar, etiket in (("desktop1", "Masaüstü sesi"), ("mic1", "Mikrofon"), ("desktop2", "Masaüstü 2"), ("mic2", "Mikrofon 2")):
        ad = ozel.get(anahtar)
        if ad:
            try:
                sesler.append({"ad": ad, "etiket": etiket, "kapali": bool(istek("GetInputMute", {"inputName": ad}).get("inputMuted"))})
            except RuntimeError:
                pass
    yeni["sesler"] = sesler
    with _kilit:
        _d.update(yeni)
        _d["ts"] = time.time()


def _obs_acik():
    if not IS_WIN:
        return False
    from core.procs import processes
    return any(n.lower() == "obs64.exe" for n in processes().values())


def _dongu():
    son_hata = None
    while True:
        try:
            acik = _obs_acik()
            with _kilit:
                _d["acik"] = acik
            if not acik:
                with _kilit:
                    _d.update(bagli=False, hata="", kayit=False, yayin=False)
                time.sleep(3)
                continue
            if _ws[0] is None:
                ws = _baglan()
                _ws[0] = ws
                threading.Thread(target=_okuyucu, args=(ws,), name="obs-oku", daemon=True).start()
                log("obs: bağlandı")
                son_hata = None
            _yokla()
            with _kilit:
                _d.update(bagli=True, hata="")
            time.sleep(1 if (_d["kayit"] or _d["yayin"]) else 2)
        except Exception as e:
            hata = str(e)
            if isinstance(e, (ConnectionRefusedError, socket.timeout)) or "10061" in hata:
                hata = "OBS websocket sunucusu kapalı" if not _obs_ayari()[2] else "OBS'ye bağlanılamadı"
            with _kilit:
                _d.update(bagli=False, hata=hata)
            if hata != son_hata:
                log("obs:", hata)
                son_hata = hata
            ws = _ws[0]
            if ws:
                ws.kapat()
            _ws[0] = None
            time.sleep(3)


@on_start
def basla():
    threading.Thread(target=_dongu, name="obs", daemon=True).start()


def _anlik():
    with _kilit:
        return json.loads(json.dumps(_d))


# ---------------- arayüz ----------------
@tab("obs", "OBS", icon="obs", order=38, poll=2, visible=lambda: _d["acik"])
def view():
    d = _anlik()
    if not d["bagli"]:
        metin = d["hata"] or "Bağlanıyor…"
        if "kapalı" in metin:
            metin += ". OBS → Araçlar → WebSocket Sunucusu Ayarları → \"WebSocket sunucusunu etkinleştir\"."
        return [{"type": "text", "title": "OBS", "text": metin}]
    kontrol = [{"title": ("Kaydı durdur · " + d["kayit_sure"]) if d["kayit"] else "Kaydı başlat", "icon": "obsrec",
                "action": "obs.kayit", "on": d["kayit"]}]
    if d["kayit"]:
        kontrol.append({"title": "Devam et" if d["duraklat"] else "Duraklat", "icon": "play" if d["duraklat"] else "pause",
                        "action": "obs.duraklat", "on": d["duraklat"]})
    kontrol.append({"title": ("Yayını bitir · " + d["yayin_sure"]) if d["yayin"] else "Yayını başlat", "icon": "obslive",
                    "action": "obs.yayin", "on": d["yayin"]})
    if d["replay"]:
        kontrol.append({"title": "Son anı kaydet", "icon": "star", "action": "obs.replay"})
    bolumler = [{"type": "buttons", "items": kontrol}]
    if d["sahneler"]:
        bolumler.append({"type": "list", "title": "Sahneler", "items": [
            {"title": s, "icon": "layers", "active": s == d["sahne"], "action": "obs.sahne", "params": {"ad": s}}
            for s in d["sahneler"]]})
    if d["sesler"]:
        bolumler.append({"type": "buttons", "items": [
            {"title": x["etiket"] + (" · kapalı" if x["kapali"] else ""), "icon": "mic" if "Mikrofon" in x["etiket"] else "volume",
             "action": "obs.ses", "params": {"ad": x["ad"]}, "on": not x["kapali"]} for x in d["sesler"]]})
    return bolumler


@focus(priority=80)
def odak():
    with _kilit:
        kayit, yayin = _d["kayit"], _d["yayin"]
        ks, ys, dur = _d["kayit_sure"], _d["yayin_sure"], _d["duraklat"]
    if not (kayit or yayin):
        return None
    if yayin:
        baslik, alt = "Yayında · " + ys, ("Kayıt da açık · " + ks) if kayit else "OBS"
    else:
        baslik, alt = ("Kayıt duraklatıldı · " if dur else "Kaydediliyor · ") + ks, "OBS"
    return {"kind": "obs", "title": baslik, "sub": alt, "icon": "obslive" if yayin else "obsrec",
            "badge": ys if yayin else ks, "live": not dur, "alert": True, "tab": "obs"}


# ---------------- eylemler ----------------
def _sonra():
    try:
        _yokla()
    except Exception:
        pass
    return _anlik()


@action("obs.kayit", sistem=False)
def kayit():
    istek("ToggleRecord")
    time.sleep(0.4)
    return _sonra()["kayit"] and "Kayıt başladı" or "Kayıt durdu"


@action("obs.duraklat", sistem=False)
def duraklat():
    istek("ToggleRecordPause")
    _sonra()
    return "Tamam"


@action("obs.yayin", sistem=False)
def yayin():
    istek("ToggleStream")
    time.sleep(0.6)
    return _sonra()["yayin"] and "Yayın başladı" or "Yayın bitti"


@action("obs.replay", sistem=False)
def replay():
    istek("SaveReplayBuffer")
    return "Kaydedildi"


@action("obs.sahne", sistem=False)
def sahne(ad=""):
    istek("SetCurrentProgramScene", {"sceneName": ad})
    _sonra()
    return ad


@action("obs.ses", sistem=False)
def ses(ad=""):
    istek("ToggleInputMute", {"inputName": ad})
    _sonra()
    return "Tamam"


@action("obs.ac", sistem=False)
def ac():
    if not os.path.isfile(AYAR["exe"]):
        raise RuntimeError("OBS bulunamadı: " + AYAR["exe"])
    # OBS kendi klasöründen başlatılmazsa dil dosyalarını bulamıyor
    subprocess.Popen([AYAR["exe"], "--minimize-to-tray", "--disable-shutdown-check"], cwd=os.path.dirname(AYAR["exe"]),
                     creationflags=0x00000200 if IS_WIN else 0)
    return "OBS açılıyor"
