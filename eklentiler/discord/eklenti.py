"""
Discord eklentisi — Ses sekmesinin altında Discord mikrofonu/kulaklığı (sustur, sağırlaştır) ve bulunduğun ses kanalı.

Discord'un yerel RPC'si (\\\\.\\pipe\\discord-ipc-N) ile konuşur. Ses kontrolü için bir kez Discord uygulaması kurulur
(NOTLAR.md "Kurulum"): client_id + client_secret eklentiler/discord/uygulama.json dosyasına yazılır (git'e girmez).
İlk bağlantıda Discord bir izin penceresi açar; alınan anahtar cache/discord/token.json'da saklanır, sonra sormaz.

Not: Windows'ta aynı borunun okuması sürerken yazma bloklanır; bu yüzden okuyan iş parçacığı yok, her istek
yaz → cevabı oku şeklinde tek kilit altında yapılır, durum yoklanır (olay aboneliği yok).
"""
import json, os, struct, threading, time, uuid
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from core.plugin import data_dir, settings
from core.registry import action, focus, on_start, section, status
from core.system import log
from core.procs import IS_WIN

AYAR = settings("DISCORD", {"yenile": 1.5, "durum_etiketi": True})
KLASOR = os.path.dirname(os.path.abspath(__file__))
UYGULAMA = os.path.join(KLASOR, "uygulama.json")
KAPSAM = ["rpc", "rpc.voice.read", "rpc.voice.write"]
UA = "DiscordBot (https://github.com/pc-kumanda, 1.0)"   # discord.com, Python-urllib kullanıcı ajanını reddediyor

_kilit = threading.RLock()        # boru erişimi
_dk = threading.Lock()            # _d erişimi
_d = {"acik": False, "durum": "kapali", "hata": "", "mute": False, "deaf": False, "kanal": None, "kisiler": []}
_boru = [None]


def _uygulama():
    try:
        with open(UYGULAMA, encoding="utf-8-sig") as f:
            d = json.load(f)
        if d.get("client_id") and d.get("client_secret"):
            return d
    except (OSError, ValueError):
        pass
    return None


def _token_yolu():
    return os.path.join(data_dir("discord"), "token.json")


def _token_oku():
    try:
        with open(_token_yolu(), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _token_yaz(t):
    t["alindi"] = time.time()
    with open(_token_yolu(), "w", encoding="utf-8") as f:
        json.dump(t, f)


def _oauth(veri):
    """discord.com/api/oauth2/token → dict."""
    istek = Request("https://discord.com/api/oauth2/token", data=urlencode(veri).encode(),
                    headers={"Content-Type": "application/x-www-form-urlencoded", "User-Agent": UA})
    try:
        with urlopen(istek, timeout=15) as r:
            return json.loads(r.read().decode("utf-8"))
    except HTTPError as e:
        raise RuntimeError("Discord anahtar hatası %s: %s" % (e.code, e.read()[:200].decode("utf-8", "replace")))


# ---------------- IPC ----------------
def _ac_boru():
    for i in range(10):
        try:
            return open(r"\\.\pipe\discord-ipc-%d" % i, "r+b", buffering=0)
        except OSError:
            continue
    return None


def _yaz(op, veri):
    b = json.dumps(veri).encode("utf-8")
    _boru[0].write(struct.pack("<II", op, len(b)) + b)


def _oku():
    bas = _boru[0].read(8)
    if len(bas) < 8:
        raise IOError("Discord bağlantıyı kapattı")
    op, n = struct.unpack("<II", bas)
    govde = b""
    while len(govde) < n:
        c = _boru[0].read(n - len(govde))
        if not c:
            raise IOError("Discord bağlantıyı kapattı")
        govde += c
    if op == 2:
        raise IOError("Discord bağlantıyı kapattı: %s" % govde[:200])
    return op, json.loads(govde.decode("utf-8"))


def _komut(cmd, args=None):
    """RPC komutu → data. Hata → RuntimeError. _kilit altında çağrılır."""
    nonce = str(uuid.uuid4())
    _yaz(1, {"cmd": cmd, "args": args or {}, "nonce": nonce})
    while True:
        op, m = _oku()
        if m.get("nonce") != nonce:
            continue                       # olay ya da eski cevap
        if m.get("evt") == "ERROR":
            raise RuntimeError((m.get("data") or {}).get("message") or "Discord hatası")
        return m.get("data") or {}


def _kapat():
    if _boru[0]:
        try:
            _boru[0].close()
        except OSError:
            pass
    _boru[0] = None


def _durum(**k):
    with _dk:
        _d.update(k)


def _yetkilendir(uyg, izin_iste):
    """Boru açık + HANDSHAKE yapılmış. Anahtarı yeniler ya da (izin_iste ise) Discord'da izin ister, AUTHENTICATE eder."""
    t = _token_oku()
    if t and time.time() > t.get("alindi", 0) + t.get("expires_in", 0) - 3600 and t.get("refresh_token"):
        try:
            yeni = _oauth({"client_id": uyg["client_id"], "client_secret": uyg["client_secret"],
                           "grant_type": "refresh_token", "refresh_token": t["refresh_token"]})
            _token_yaz(yeni)
            t = yeni
        except RuntimeError as e:
            log("discord: anahtar yenilenemedi:", e)
            t = None
    if not t:
        if not izin_iste:
            raise RuntimeError("izin gerekli")
        _durum(durum="izin", hata="")
        kod = _komut("AUTHORIZE", {"client_id": uyg["client_id"], "scopes": KAPSAM})["code"]
        veri = {"client_id": uyg["client_id"], "client_secret": uyg["client_secret"],
                "grant_type": "authorization_code", "code": kod}
        try:
            t = _oauth(veri)
        except RuntimeError:
            veri["redirect_uri"] = uyg.get("redirect_uri") or "http://localhost"
            t = _oauth(veri)
        _token_yaz(t)
        log("discord: izin alındı")
    _komut("AUTHENTICATE", {"access_token": t["access_token"]})


def _baglan(izin_iste=False):
    uyg = _uygulama()
    if not uyg:
        raise RuntimeError("kurulum")
    _boru[0] = _ac_boru()
    if not _boru[0]:
        raise RuntimeError("Discord kapalı")
    _yaz(0, {"v": 1, "client_id": uyg["client_id"]})
    op, m = _oku()
    if m.get("evt") != "READY":
        raise RuntimeError("Discord el sıkışması başarısız")
    _yetkilendir(uyg, izin_iste)


def _yokla():
    s = _komut("GET_VOICE_SETTINGS")
    kanal = _komut("GET_SELECTED_VOICE_CHANNEL") or None
    kisiler = []
    if kanal:
        for v in kanal.get("voice_states") or []:
            u = v.get("user") or {}
            vs = v.get("voice_state") or {}
            kisiler.append({"ad": v.get("nick") or u.get("global_name") or u.get("username") or "?",
                            "sessiz": bool(vs.get("mute") or vs.get("self_mute") or v.get("mute")),
                            "sagir": bool(vs.get("deaf") or vs.get("self_deaf"))})
    _durum(acik=True, durum="bagli", hata="", mute=bool(s.get("mute")), deaf=bool(s.get("deaf")),
           kanal=(kanal or {}).get("name"), kisiler=kisiler)


def _discord_acik():
    if not IS_WIN:
        return False
    from core.procs import processes
    return any(n.lower() == "discord.exe" for n in processes().values())


def _dongu():
    son = None
    while True:
        bekle = AYAR["yenile"]
        try:
            if not _discord_acik():
                with _kilit:
                    _kapat()
                _durum(acik=False, durum="kapali", hata="", kanal=None, kisiler=[])
                bekle = 5
            else:
                with _kilit:
                    if not _boru[0]:
                        _baglan(izin_iste=False)
                        log("discord: bağlandı")
                    _yokla()
                son = None
        except Exception as e:
            with _kilit:
                _kapat()
            hata = str(e)
            durum = "kurulum" if hata == "kurulum" else "izin_gerek" if hata == "izin gerekli" else "hata"
            _durum(acik=_discord_acik(), durum=durum, hata=hata if durum == "hata" else "")
            if hata != son and durum == "hata":
                log("discord:", hata)
            son = hata
            bekle = 10 if durum in ("kurulum", "izin_gerek") else 5
        time.sleep(bekle)


@on_start
def basla():
    if IS_WIN:
        threading.Thread(target=_dongu, name="discord", daemon=True).start()


def _anlik():
    with _dk:
        return json.loads(json.dumps(_d))


# ---------------- arayüz ----------------
@section("sound", order=60)
def bolum():
    d = _anlik()
    if not d["acik"]:
        return None
    if d["durum"] == "kurulum":
        return {"type": "text", "title": "Discord",
                "text": "Discord'u buradan susturmak için bir kez kurulum gerekiyor: eklentiler/discord/NOTLAR.md → Kurulum."}
    if d["durum"] == "izin_gerek":
        return {"type": "buttons", "title": "Discord", "items": [
            {"title": "Discord'a bağlan (PC'de izin penceresi açılır)", "icon": "discord", "action": "discord.izin"}]}
    if d["durum"] == "izin":
        return {"type": "text", "title": "Discord", "text": "PC'deki Discord penceresinde \"Yetkilendir\"e bas."}
    if d["durum"] != "bagli":
        return {"type": "text", "title": "Discord", "text": d["hata"] or "Bağlanıyor…"}
    out = [{"type": "buttons", "title": "Discord" + (" · " + d["kanal"] if d["kanal"] else ""), "items": [
        {"title": "Mikrofon kapalı" if d["mute"] else "Mikrofon açık", "icon": "mic", "action": "discord.sustur",
         "on": not d["mute"]},
        {"title": "Sağırlaştırıldı" if d["deaf"] else "Kulaklık açık", "icon": "headphones", "action": "discord.sagir",
         "on": not d["deaf"]}]}]
    if d["kisiler"]:
        out.append({"type": "list", "items": [
            {"title": k["ad"], "sub": "sağır" if k["sagir"] else "sessiz" if k["sessiz"] else "",
             "icon": "headphones" if k["sagir"] else "mic"} for k in d["kisiler"]]})
    return out


@status(order=35)
def etiket():
    d = _anlik()
    if not AYAR["durum_etiketi"] or d["durum"] != "bagli":
        return None
    if d["deaf"]:
        return "Discord · Sağır"
    if d["mute"]:
        return "Discord · Sessiz"
    return None


@focus(priority=40)
def odak():
    d = _anlik()
    if d["durum"] != "bagli" or not d["kanal"]:
        return None
    return {"kind": "discord", "title": d["kanal"], "icon": "discord", "tab": "sound",
            "sub": "%d kişi" % len(d["kisiler"]) + (" · mikrofonun kapalı" if d["mute"] else ""),
            "badge": "Sessiz" if d["mute"] or d["deaf"] else "%d" % len(d["kisiler"]),
            "alert": d["mute"] or d["deaf"], "priority": 40 if (d["mute"] or d["deaf"]) else 25}


# ---------------- eylemler ----------------
def _ayarla(**args):
    with _kilit:
        if not _boru[0]:
            raise RuntimeError("Discord'a bağlı değil")
        _komut("SET_VOICE_SETTINGS", args)
        _yokla()
    return _anlik()


@action("discord.sustur", sistem=False)
def sustur():
    return "Mikrofon kapalı" if _ayarla(mute=not _anlik()["mute"])["mute"] else "Mikrofon açık"


@action("discord.sagir", sistem=False)
def sagir():
    return "Sağırlaştırıldı" if _ayarla(deaf=not _anlik()["deaf"])["deaf"] else "Kulaklık açık"


@action("discord.izin", sistem=False)
def izin():
    def git():
        try:
            with _kilit:
                _kapat()
                _baglan(izin_iste=True)
                _yokla()
        except Exception as e:
            with _kilit:
                _kapat()
            _durum(durum="hata", hata="İzin alınamadı: %s" % e)
            log("discord: izin alınamadı:", e)
    threading.Thread(target=git, name="discord-izin", daemon=True).start()
    return "PC'deki Discord'da izin penceresi açılıyor"
