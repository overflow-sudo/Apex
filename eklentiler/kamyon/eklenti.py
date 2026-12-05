"""
Kamyon eklentisi — Euro Truck Simulator 2 / American Truck Simulator gösterge paneli (hız, sınır, vites, yakıt, hasar,
iş, teslim süresi, mola) + oyun olayları (ceza, otoyol ücreti, teslimat) odak adasında.

Veri: native/pck_telemetri.dll (SCS Telemetry SDK ile kendi derlediğimiz eklenti; kaynak native/pck_telemetri.cpp).
Oyun bu DLL'i <oyun>\\bin\\win_x64\\plugins\\ klasöründen yükler; DLL değerleri "Local\\PCK_Telemetri" paylaşımlı
belleğine yazar, burada ctypes ile okunur. Kumanda açılışta DLL'i iki oyunun klasörüne de kendiliğinden kopyalar
(oyun kapalıyken; Steam kütüphaneleri libraryfolders.vdf'den bulunur). Oyun her açılışta "SDK özellikleri" uyarısı
gösterir: Tamam'a basmak yeterli. Sekme sadece oyun açıkken görünür. Ayrıntılar: eklentiler/kamyon/NOTLAR.md
"""
import ctypes, hashlib, json, os, re, shutil, threading, time

from core.plugin import settings
from core.registry import action, focus, on_start, stream, tab
from core.system import log
from core.procs import IS_WIN

AYAR = settings("KAMYON", {
    "otomatik_kur": True,          # DLL'i oyun klasörlerine kendiliğinden kopyala
    "steam": r"C:\Program Files (x86)\Steam",
})
KLASOR = os.path.dirname(os.path.abspath(__file__))
DLL = os.path.join(KLASOR, "native", "pck_telemetri.dll")
OYUNLAR = {"eurotrucks2.exe": ("Euro Truck Simulator 2", 227300), "amtrucks.exe": ("American Truck Simulator", 270880)}
BAYRAK = {"motor": 1, "elektrik": 2, "park": 4, "kisa": 8, "uzun": 16, "sol": 32, "sag": 64, "dortlu": 128,
          "yakit_uyari": 256, "is_var": 512, "yuk_yuklu": 1024}
GUNLER = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"]


class Tele(ctypes.Structure):
    """native/pck_telemetri.cpp'deki struct Tele ile birebir (pack 1, 704 bayt)."""
    _pack_ = 1
    _fields_ = [("surum", ctypes.c_uint32), ("sayac", ctypes.c_uint32), ("oyun", ctypes.c_uint32),
                ("duraklatildi", ctypes.c_uint32), ("x", ctypes.c_double), ("z", ctypes.c_double),
                ("yon", ctypes.c_float), ("hiz", ctypes.c_float), ("devir", ctypes.c_float),
                ("devir_siniri", ctypes.c_float), ("vites", ctypes.c_int32), ("vites_sayisi", ctypes.c_int32),
                ("yakit", ctypes.c_float), ("yakit_kap", ctypes.c_float), ("yakit_ort", ctypes.c_float),
                ("menzil", ctypes.c_float), ("hiz_siniri", ctypes.c_float), ("nav_mesafe", ctypes.c_float),
                ("nav_sure", ctypes.c_float), ("cruise", ctypes.c_float), ("asinma", ctypes.c_float * 5),
                ("yuk_hasar", ctypes.c_float), ("bayrak", ctypes.c_uint32), ("oyun_zamani", ctypes.c_uint32),
                ("dinlenme", ctypes.c_int32), ("teslim_zamani", ctypes.c_uint32), ("km", ctypes.c_float),
                ("yuk_kutle", ctypes.c_float), ("plan_km", ctypes.c_uint32), ("_bos", ctypes.c_uint32),
                ("gelir", ctypes.c_uint64), ("yuk", ctypes.c_char * 64), ("kaynak_sehir", ctypes.c_char * 64),
                ("kaynak_sirket", ctypes.c_char * 64), ("hedef_sehir", ctypes.c_char * 64),
                ("hedef_sirket", ctypes.c_char * 64), ("marka", ctypes.c_char * 32), ("model", ctypes.c_char * 64),
                ("olay", ctypes.c_char * 128), ("olay_sayac", ctypes.c_uint32), ("_bos2", ctypes.c_uint32)]


assert ctypes.sizeof(Tele) == 704

_kilit = threading.Lock()
_d = {"oyun": None, "veri": None, "canli": False, "olay": None, "olay_ts": 0.0, "kurulum": ""}
_harita = [None, None]          # (tutamaç, adres): oyun kapansa da açık tutulur, oyun yeniden açılınca aynı bellek


# ---------------- paylaşımlı bellek ----------------
if IS_WIN:
    _k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _k32.OpenFileMappingW.restype = ctypes.c_void_p
    _k32.OpenFileMappingW.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_wchar_p]
    _k32.MapViewOfFile.restype = ctypes.c_void_p
    _k32.MapViewOfFile.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_size_t]


def _oku():
    """Paylaşımlı bellekteki son değerlerin kopyası ya da None (DLL hiç yüklenmedi)."""
    if not _harita[1]:
        h = _k32.OpenFileMappingW(0x0004, False, "Local\\PCK_Telemetri")       # FILE_MAP_READ
        if not h:
            return None
        adr = _k32.MapViewOfFile(h, 0x0004, 0, 0, ctypes.sizeof(Tele))
        if not adr:
            _k32.CloseHandle(ctypes.c_void_p(h))
            return None
        _harita[0], _harita[1] = h, adr
    t = Tele()
    ctypes.memmove(ctypes.byref(t), _harita[1], ctypes.sizeof(Tele))
    return t if t.surum == 1 else None


def _metin(b):
    return b.decode("utf-8", "replace")


def _ozet(t):
    d = {k: getattr(t, k) for k, _ in Tele._fields_ if not k.startswith("_") and k != "asinma"}
    for k in ("yuk", "kaynak_sehir", "kaynak_sirket", "hedef_sehir", "hedef_sirket", "marka", "model", "olay"):
        d[k] = _metin(d[k])
    d["asinma"] = list(t.asinma)
    d["bayraklar"] = {ad: bool(t.bayrak & m) for ad, m in BAYRAK.items()}
    return d


# ---------------- DLL kurulumu ----------------
def _kutuphaneler():
    yollar = [AYAR["steam"]]
    try:
        with open(os.path.join(AYAR["steam"], "steamapps", "libraryfolders.vdf"), encoding="utf-8", errors="replace") as f:
            yollar += [p.replace("\\\\", "\\") for p in re.findall(r'"path"\s+"([^"]+)"', f.read())]
    except OSError:
        pass
    out = []
    for y in yollar:
        if os.path.normcase(y) not in [os.path.normcase(x) for x in out]:
            out.append(y)
    return out


def oyun_klasorleri():
    """{exe: oyun klasörü} — kurulu olanlar."""
    out = {}
    for exe, (ad, _) in OYUNLAR.items():
        for k in _kutuphaneler():
            yol = os.path.join(k, "steamapps", "common", ad)
            if os.path.isfile(os.path.join(yol, "bin", "win_x64", exe)):
                out[exe] = yol
                break
    return out


def _ozet_hash(yol):
    try:
        with open(yol, "rb") as f:
            return hashlib.sha1(f.read()).hexdigest()
    except OSError:
        return None


def kur(acik=()):
    """DLL'i kurulu oyunların plugins klasörüne kopyalar (açık oyuna dokunmaz: DLL kilitli). → durum metni."""
    if not os.path.isfile(DLL):
        return "DLL yok: " + DLL
    kaynak = _ozet_hash(DLL)
    sonuc = []
    for exe, yol in oyun_klasorleri().items():
        hedef = os.path.join(yol, "bin", "win_x64", "plugins", "pck_telemetri.dll")
        ad = OYUNLAR[exe][0]
        if _ozet_hash(hedef) == kaynak:
            sonuc.append("%s: hazır" % ad)
            continue
        if exe in acik:
            sonuc.append("%s: oyun açık, kapanınca kurulacak" % ad)
            continue
        try:
            os.makedirs(os.path.dirname(hedef), exist_ok=True)
            shutil.copy2(DLL, hedef)
            log("kamyon: telemetri eklentisi kuruldu →", hedef)
            sonuc.append("%s: kuruldu" % ad)
        except OSError as e:
            log("kamyon: kurulamadı", hedef, e)
            sonuc.append("%s: kurulamadı (%s)" % (ad, e))
    return " · ".join(sonuc) or "ETS2/ATS bulunamadı"


# ---------------- arka plan ----------------
def _acik_oyun():
    from core.procs import processes
    adlar = set(n.lower() for n in processes().values())
    for exe in OYUNLAR:
        if exe in adlar:
            return exe
    return None


def _dongu():
    son_sayac, son_degisim, son_olay, son_kur = None, 0.0, None, 0.0
    while True:
        try:
            exe = _acik_oyun()
            if AYAR["otomatik_kur"] and time.time() - son_kur > 60:
                durum = kur(acik=(exe,) if exe else ())
                with _kilit:
                    _d["kurulum"] = durum
                son_kur = time.time()
            t = _oku() if exe else None
            veri = _ozet(t) if t else None
            if t and t.sayac != son_sayac:
                son_sayac, son_degisim = t.sayac, time.time()
            canli = bool(t and t.oyun and time.time() - son_degisim < 3)
            with _kilit:
                _d.update(oyun=exe, veri=veri, canli=canli)
                if t and t.olay_sayac != son_olay:
                    if son_olay is not None and t.olay:
                        _d["olay"], _d["olay_ts"] = _metin(t.olay), time.time()
                        log("kamyon: olay", _d["olay"])
                    son_olay = t.olay_sayac
            time.sleep(0.5 if exe else 3)
        except Exception as e:
            log("kamyon: döngü hatası:", e)
            time.sleep(5)


@on_start
def basla():
    if IS_WIN:
        threading.Thread(target=_dongu, name="kamyon", daemon=True).start()


def _anlik():
    with _kilit:
        return json.loads(json.dumps(_d))


# ---------------- biçim ----------------
def _abd(d):
    return d.get("oyun") == 2


def _hiz(ms, d):
    return ms * (2.23694 if _abd(d) else 3.6)


def _mesafe(m, d):
    return "%d %s" % (round(m / (1609.34 if _abd(d) else 1000.0)), "mi" if _abd(d) else "km")


def _sure(dk):
    dk = int(max(dk, 0))
    return "%d sa %02d dk" % (dk // 60, dk % 60) if dk >= 60 else "%d dk" % dk


def _saat(dk):
    return "%s %02d:%02d" % (GUNLER[(dk // 1440) % 7], (dk // 60) % 24, dk % 60)


def _vites(v):
    return "N" if v == 0 else ("R%d" % -v) if v < 0 else str(v)


def _para(x, d):
    s = "{:,}".format(int(x)).replace(",", ".")
    return ("$" + s) if _abd(d) else (s + " €")


_OLAYLAR = {"job.delivered": "Teslim edildi", "job.cancelled": "İş iptal", "player.fined": "Ceza",
            "player.tollgate.paid": "Otoyol ücreti", "player.use.ferry": "Feribot", "player.use.train": "Tren"}
_SUCLAR = {"crash": "kaza", "avoid_sleeping": "uykusuzluk", "wrong_way": "ters yön", "speeding_camera": "radar",
           "no_lights": "far kapalı", "red_signal": "kırmızı ışık", "speeding": "hız", "avoid_weighing": "kantar",
           "illegal_trailer": "yasak dorse", "avoid_inspection": "denetim", "illegal_border_crossing": "sınır",
           "hard_shoulder_violation": "emniyet şeridi", "damaged_vehicle_usage": "hasarlı araç", "generic": "genel"}


def _olay_metni(olay, d):
    parca = olay.split(";")
    ad = _OLAYLAR.get(parca[0], parca[0])
    a = dict(p.split("=", 1) for p in parca[1:] if "=" in p)
    if parca[0] == "player.fined":
        return "%s · %s" % (ad, _SUCLAR.get(a.get("fine.offence"), a.get("fine.offence", ""))), _para(float(a.get("fine.amount", 0)), d)
    if parca[0] == "job.delivered":
        return ad, "+" + _para(float(a.get("revenue", 0)), d)
    if parca[0] == "job.cancelled":
        return ad, "−" + _para(float(a.get("cancel.penalty", 0)), d)
    if "pay.amount" in a:
        return ad, _para(float(a["pay.amount"]), d)
    return ad, ""


# ---------------- arayüz ----------------
def _pano(d):
    """Gösterge panosu (web/kamyon.js → kamyon_pano) için ham değerler. Akış (/kamyon/canli) da bunu yollar."""
    b = d["bayraklar"]
    abd = _abd(d)
    pano = {"abd": abd, "birim": "mph" if abd else "km/h",
            "hiz": round(_hiz(d["hiz"], d), 1),
            "sinir": round(_hiz(d["hiz_siniri"], d)) if d["hiz_siniri"] > 0.5 else 0,
            "cruise": round(_hiz(d["cruise"], d)) if d["cruise"] > 0.5 else 0,
            "devir": round(d["devir"]), "devir_siniri": round(d["devir_siniri"] or 2500),
            "vites": _vites(d["vites"]),
            "yakit": round(d["yakit"] / d["yakit_kap"] * 100, 1) if d["yakit_kap"] else 0,
            "menzil": _mesafe(d["menzil"] * 1000, d),
            "km": _mesafe(d["km"] * 1000, d),
            "duraklatildi": bool(d["duraklatildi"]),
            "lamba": [k for k in ("sol", "sag", "dortlu", "park", "kisa", "uzun", "yakit_uyari", "motor", "elektrik") if b[k]]}
    if b["is_var"]:
        pano["is"] = "%s · %s" % (d["hedef_sehir"] or "Teslimat", _mesafe(d["nav_mesafe"], d))
        if d["teslim_zamani"]:
            kalan = d["teslim_zamani"] - d["oyun_zamani"]
            pano["is"] += " · " + (("teslim " + _sure(kalan)) if kalan > 0 else "gecikti")
    return pano


@stream("/kamyon/canli")
def canli_akis(q, send):
    """Saniyede ~10 kez pano değerleri (ibreler akıcı dönsün). Değişmeyen kare yollanmaz; 10 sn'de bir yine de yollanır."""
    son, son_ts = None, 0.0
    while True:
        t = _oku() if IS_WIN and _d["oyun"] else None
        metin = json.dumps(_pano(_ozet(t)) if t else None)
        if metin != son or time.time() - son_ts > 10:
            send(metin)
            son, son_ts = metin, time.time()
        time.sleep(0.1)


def _gorunur():
    return bool(_d["oyun"])


@tab("kamyon", "Kamyon", icon="truck", order=36, poll=1, visible=_gorunur)
def view():
    s = _anlik()
    d = s["veri"]
    if not d:
        return [{"type": "text", "title": "Kamyon", "text":
                 "Telemetri gelmiyor. Oyun açılırken \"SDK özellikleri\" uyarısında Tamam'a bastın mı? "
                 "Eklenti kurulumu: " + (s["kurulum"] or "bekleniyor")}]
    b = d["bayraklar"]
    hasar = max(d["asinma"] + [d["yuk_hasar"]]) * 100
    bolumler = [{"type": "kamyon_pano", "fill": True, "page": 0, "data": _pano(d)}]

    kalan_mola = d["dinlenme"]
    satirlar = []
    if b["is_var"]:
        if d["nav_mesafe"] > 50:
            satirlar.append(["KALAN", "%s · %s" % (_mesafe(d["nav_mesafe"], d), _sure(d["nav_sure"] / 60.0))])
        if d["teslim_zamani"]:
            kalan = d["teslim_zamani"] - d["oyun_zamani"]
            satirlar.append(["TESLİM", "%s · %s" % (_saat(d["teslim_zamani"]), ("kalan " + _sure(kalan)) if kalan > 0 else "gecikti")])
        satirlar.append(["GELİR", _para(d["gelir"], d)])
    satirlar.append(["HASAR", "%d%%" % round(hasar) + (" · yük %d%%" % round(d["yuk_hasar"] * 100) if b["is_var"] else "")])
    satirlar.append(["MOLA", ("%s sonra" % _sure(kalan_mola)) if kalan_mola > 0 else "şimdi dinlen"])
    if b["is_var"]:
        baslik = "%s → %s" % (d["kaynak_sehir"] or "?", d["hedef_sehir"] or "?")
        alt = "%s · %d t · %s" % (d["yuk"], round(d["yuk_kutle"] / 1000.0), d["hedef_sirket"])
    else:
        baslik, alt = "İş yok", "%s %s · %s" % (d["marka"], d["model"], _mesafe(d["km"] * 1000, d))
    durum = []
    if b["park"]:
        durum.append("el freni")
    if b["dortlu"]:
        durum.append("dörtlü")
    elif b["sol"] or b["sag"]:
        durum.append("sinyal " + ("sol" if b["sol"] else "sağ"))
    if b["uzun"]:
        durum.append("uzun far")
    elif b["kisa"]:
        durum.append("farlar")
    if d["duraklatildi"]:
        durum.append("duraklatıldı")
    if durum:
        satirlar.append(["DURUM", " · ".join(durum)])
    bolumler.append({"type": "tiles", "fill": True, "page": 1, "items": [{"title": baslik, "sub": alt, "icon": "truck", "lines": satirlar}]})
    return bolumler


@focus(priority=75)
def odak():
    s = _anlik()
    d = s["veri"]
    if not s["oyun"] or not d:
        return None
    if s["olay"] and time.time() - s["olay_ts"] < 20:
        baslik, tutar = _olay_metni(s["olay"], d)
        return {"kind": "kamyon", "title": baslik, "sub": tutar, "icon": "truck", "badge": tutar,
                "alert": "Ceza" in baslik or "iptal" in baslik, "tab": "kamyon", "priority": 85}
    if not d["bayraklar"]["is_var"]:
        return None
    return {"kind": "kamyon", "title": d["hedef_sehir"] or "Teslimat",
            "sub": "%s · %s" % (_mesafe(d["nav_mesafe"], d), d["yuk"]), "icon": "truck",
            "badge": _mesafe(d["nav_mesafe"], d), "live": s["canli"], "tab": "kamyon"}


@action("kamyon.kur", sistem=False)
def kur_eylem():
    return kur(acik=(_acik_oyun(),) if IS_WIN else ())
