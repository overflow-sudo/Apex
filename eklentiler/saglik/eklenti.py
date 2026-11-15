"""
Sağlık eklentisi — Emir'in Apple Sağlık verilerini (Atlas, https://api.emiraksu.me/atlas) kumandada gösterir.

- "Sağlık" sekmesi: son nabız, bugünkü nabız aralığı, dinlenik nabız, HRV; bugünkü adım / aktif enerji / egzersiz
  (hedefe göre doluluk çubuğu; "hot" kullanılmaz, kumandada uyarı anlamına gelir); son antrenman; varsa bugünkü beslenme.
- Sağlık sekmesinin 2. sayfası "Antrenman" (sola kaydırınca; kendi widget'ı, web/saglik.js): aylık takvim, antrenman yapılan günler türe göre renkli
  (ağırlık = Hevy + Apple Sağlık kuvvet antrenmanları, kardiyo, diğer); son Hevy antrenmanı, bu hafta, kas grupları.
- Boştaki slayt gösterisine (APEX eklentisi) "Sağlık" slaytı için kısa özet (@extra "saglik").

Veri iPhone'daki Atlas uygulamasından sunucuya gider; kumanda sadece özeti OKUR:
  GET <url>/v1/summary?tz=Europe/Istanbul           (Authorization: Bearer <anahtar.txt>)
  GET <url>/v1/training?month=YYYY-MM&tz=...         (takvim + Hevy; Hevy anahtarı sunucuda, kumandada değil)
Anahtar yalnızca okuma yetkili (veri yazamaz, hesap silemez). Sunucuda iptal: read-token.sh revoke kumanda
anahtar.txt bu klasörde durur ve .gitignore ile git'e girmez (depo herkese açık).

Ayar (config.py'de isteğe bağlı):  SAGLIK = {"yenile": 60, "adim_hedef": 10000, ...}
Ayrıntılar: eklentiler/saglik/NOTLAR.md
"""
import json, os, threading, time
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from core.plugin import settings
from core.registry import action, extra, on_start, tab
from core.system import log

AYAR = settings("SAGLIK", {
    "url": "https://api.emiraksu.me/atlas",   # Atlas API
    "saat_dilimi": "Europe/Istanbul",         # "bugün" bu saat dilimine göre hesaplanır
    "yenile": 60,                             # özet yenileme aralığı (sn)
    "sekme": True,                            # Sağlık sekmesi görünsün mü (False = sadece slayt)
    "slayt": True,                            # boştaki slayt gösterisinde Sağlık slaytı
    "adim_hedef": 10000,
    "kalori_hedef": 500,                      # aktif kcal (Apple Watch hareket halkası)
    "egzersiz_hedef": 30,                     # dk
    "antrenman_sekme": True,                  # Sağlık sekmesinin 2. sayfası: Antrenman (takvim + ağırlık)
    "antrenman_yenile": 300,                  # takvim/Hevy yenileme aralığı (sn); sunucu Hevy'yi 10 dk'da bir çeker
})

ANAHTAR_DOSYA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "anahtar.txt")

_kilit = threading.Lock()
_veri = {"ok": False, "hata": "Henüz bağlanılmadı", "ozet": None, "ts": 0}


def _anahtar():
    try:
        with open(ANAHTAR_DOSYA, encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def _cek(yol="/v1/summary", **sorgu):
    """Atlas API'den GET → (json, "") ya da (None, hata metni)."""
    anahtar = _anahtar()
    if not anahtar:
        return None, "anahtar.txt bulunamadı"
    sorgu["tz"] = AYAR["saat_dilimi"]
    url = "%s%s?%s" % (AYAR["url"].rstrip("/"), yol, "&".join("%s=%s" % (k, quote(str(v))) for k, v in sorgu.items()))
    istek = Request(url, headers={"Authorization": "Bearer " + anahtar, "User-Agent": "PC-Kumanda-saglik"})
    try:
        with urlopen(istek, timeout=15) as r:
            return json.loads(r.read().decode("utf-8")), ""
    except HTTPError as e:
        if e.code in (401, 403):
            return None, "Anahtar geçersiz ya da iptal edilmiş"
        return None, "Sunucu hatası (HTTP %s)" % e.code
    except (URLError, OSError, ValueError):
        return None, "Sunucuya ulaşılamadı"


def _dongu():
    son_hata = None
    while True:
        try:
            ozet, hata = _cek()
        except Exception as e:
            ozet, hata = None, "Okuma hatası: %s" % e
        with _kilit:
            if ozet:
                _veri.update({"ok": True, "hata": "", "ozet": ozet, "ts": time.time()})
            else:
                # bağlantı koparsa son iyi özeti göstermeye devam et, sadece hatayı ekle
                _veri.update({"ok": False, "hata": hata})
        if hata != son_hata:
            log("saglik: %s" % (hata or "bağlandı"))
            son_hata = hata
        time.sleep(AYAR["yenile"] if ozet else 30)


@on_start
def basla():
    threading.Thread(target=_dongu, name="saglik", daemon=True).start()


def _anlik():
    with _kilit:
        return json.loads(json.dumps(_veri))


# ---------- biçimlendirme ----------

def _sayi(v, ondalik=0):
    """Türkçe sayı: 9.619 / 6,9. Değer yoksa "—"."""
    if v is None:
        return "—"
    s = "{:,.{}f}".format(v, ondalik)
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def _once(ts):
    if not ts:
        return ""
    fark = max(0, time.time() - ts)
    if fark < 90:
        return "az önce"
    if fark < 3600:
        return "%d dk önce" % (fark // 60)
    if fark < 86400:
        return "%d sa önce" % (fark // 3600)
    return "%d gün önce" % (fark // 86400)


def _yuzde(deger, hedef):
    if deger is None or not hedef:
        return None
    return min(100, round(deger * 100.0 / hedef))


def _deger(d, anahtar):
    x = d.get(anahtar) if d else None
    return x.get("value") if x else None


# ---------- arayüz ----------

def _kalp(o, baslik):
    h = o.get("heart") or {}
    son = h.get("latest") or {}
    bugun = h.get("today") or {}
    aralik = ("bugün %s–%s" % (_sayi(bugun.get("min")), _sayi(bugun.get("max")))) if bugun.get("samples") else ""
    hrv7 = h.get("hrv7dAvg")
    # Kart ızgarası en fazla 3 sütun: 4. kart alt satıra taşar ve "Bugün" bölümüne yer kalmaz.
    return {"type": "stats", "compact": True, "title": baslik, "items": [
        {"label": "Nabız · %s" % (_once(son.get("ts")) or "—"), "value": _sayi(son.get("value")), "unit": "bpm",
         "pct": None, "sub": aralik},
        {"label": "Dinlenik", "value": _sayi(_deger(h, "resting")), "unit": "bpm", "pct": None,
         "sub": _once((h.get("resting") or {}).get("ts"))},
        {"label": "HRV", "value": _sayi(_deger(h, "hrv")), "unit": "ms", "pct": None,
         "sub": ("7 gün ort. %s" % _sayi(hrv7)) if hrv7 is not None else ""},
    ]}


def _aktivite(o):
    a = o.get("activityToday") or {}
    adim, kcal, dk = a.get("steps"), a.get("activeKcal"), a.get("exerciseMin")
    km = a.get("distanceM")
    return {"type": "stats", "title": "Bugün", "fill": True, "items": [
        {"label": "Adım", "value": _sayi(adim), "pct": _yuzde(adim, AYAR["adim_hedef"]),
         "sub": ("%s km" % _sayi(km / 1000.0, 1)) if km is not None else ""},
        {"label": "Aktif enerji", "value": _sayi(kcal), "unit": "kcal", "pct": _yuzde(kcal, AYAR["kalori_hedef"]),
         "sub": "hedef %s" % _sayi(AYAR["kalori_hedef"])},
        {"label": "Egzersiz", "value": _sayi(dk), "unit": "dk", "pct": _yuzde(dk, AYAR["egzersiz_hedef"]),
         "sub": "hedef %s" % _sayi(AYAR["egzersiz_hedef"])},
    ]}


def _antrenman(o):
    w = o.get("lastWorkout")
    if not w:
        return None
    km = w.get("distanceM")
    baslik = "Son antrenman · %s · %s" % (w.get("name"), _once(w.get("end")))
    if w.get("avgHeartRate") is not None:
        baslik += " · ort. %s bpm" % _sayi(w.get("avgHeartRate"))
    return {"type": "stats", "compact": True, "title": baslik, "items": [
        {"label": "Süre", "value": _sayi(w.get("durationMin")), "unit": "dk", "pct": None},
        {"label": "Mesafe", "value": _sayi(km / 1000.0, 2) if km else "—", "unit": "km" if km else "", "pct": None},
        {"label": "Enerji", "value": _sayi(w.get("activeKcal")), "unit": "kcal", "pct": None},
    ]}


def _beslenme(o):
    b = o.get("nutritionToday") or {}
    if all(v is None for v in b.values()):
        return None
    makro = "K %s g · Y %s g" % (_sayi(b.get("carbsG")), _sayi(b.get("fatG")))
    return {"type": "stats", "compact": True, "title": "Beslenme · bugün", "items": [
        {"label": "Kalori", "value": _sayi(b.get("kcal")), "unit": "kcal", "pct": None, "sub": makro},
        {"label": "Protein", "value": _sayi(b.get("proteinG")), "unit": "g", "pct": None},
        {"label": "Su", "value": _sayi(b.get("waterMl")), "unit": "ml", "pct": None},
    ]}


@tab("saglik", "Sağlık", icon="saglik", order=43, poll=60, visible=lambda: AYAR["sekme"])
def view():
    d = _anlik()
    o = d.get("ozet")
    if not o:
        return [{"type": "text", "title": "Sağlık", "text": "Veri yok: %s" % d.get("hata")}] + _antrenman_sayfasi()
    # 780×360'a sığsın diye: kalp ve antrenman tek satırlık küçük kartlar, sadece "Bugün" büyük ve boşluğu doldurur.
    baslik = "Kalp · senkron %s" % (_once(o.get("lastSyncAt")) or "—")
    if not d.get("ok"):
        baslik += " · bağlantı yok"
    bolumler = [_kalp(o, baslik), _aktivite(o), _beslenme(o) or _antrenman(o)]
    return [b for b in bolumler if b] + _antrenman_sayfasi()


@extra("saglik")
def slayt():
    """APEX slayt gösterisi için kısa özet (apex.js → saglikSlayti). Veri yoksa None, slayt atlanır."""
    if not AYAR["slayt"]:
        return None
    o = _anlik().get("ozet")
    if not o:
        return None
    h = o.get("heart") or {}
    son = h.get("latest") or {}
    a = o.get("activityToday") or {}
    return {
        "nabiz": son.get("value"), "nabiz_once": _once(son.get("ts")),
        "dinlenik": _deger(h, "resting"), "hrv": _deger(h, "hrv"),
        "adim": a.get("steps"), "km": a.get("distanceM"), "kcal": a.get("activeKcal"), "dk": a.get("exerciseMin"),
        "adim_hedef": AYAR["adim_hedef"], "kalori_hedef": AYAR["kalori_hedef"], "egzersiz_hedef": AYAR["egzersiz_hedef"],
        "senkron": _once(o.get("lastSyncAt")),
    }


# ---------- Antrenman sekmesi: takvim + ağırlık (Hevy) ----------

AYLAR = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]
GUNLER = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"]

_ant_kilit = threading.Lock()
_ant = {"ok": False, "hata": "Henüz bağlanılmadı", "veri": None, "istenen": None}   # istenen: "YYYY-MM" ya da None (bu ay)
_ant_tetik = threading.Event()


def _ant_dongu():
    son_hata = None
    while True:
        with _ant_kilit:
            istenen = _ant["istenen"]
        try:
            veri, hata = _cek("/v1/training", **({"month": istenen} if istenen else {}))
        except Exception as e:
            veri, hata = None, "Okuma hatası: %s" % e
        with _ant_kilit:
            if veri and _ant["istenen"] == istenen:
                _ant.update({"ok": True, "hata": "", "veri": veri})
            elif not veri:
                _ant.update({"ok": False, "hata": hata})
        if hata != son_hata:
            log("saglik/antrenman: %s" % (hata or "bağlandı"))
            son_hata = hata
        _ant_tetik.wait(AYAR["antrenman_yenile"] if veri else 30)
        _ant_tetik.clear()


@on_start
def antrenman_basla():
    if AYAR["antrenman_sekme"]:
        threading.Thread(target=_ant_dongu, name="saglik-antrenman", daemon=True).start()


@action("saglik.ay", sistem=False)
def ay_degistir(fark=0):
    """Takvimde ay değiştir: fark=-1 önceki, 1 sonraki, 0 bu ay. Veriyi arka plan iş parçacığı çeker."""
    fark = int(fark)
    with _ant_kilit:
        simdiki = _ant["istenen"] or ((_ant["veri"] or {}).get("today") or time.strftime("%Y-%m"))[:7]
        if fark == 0:
            yeni = None
        else:
            yil, ay = int(simdiki[:4]), int(simdiki[5:7]) + fark
            yil, ay = yil + (ay - 1) // 12, (ay - 1) % 12 + 1
            yeni = "%04d-%02d" % (yil, ay)
            bugun = ((_ant["veri"] or {}).get("today") or time.strftime("%Y-%m-%d"))[:7]
            if yeni == bugun:
                yeni = None
        _ant["istenen"] = yeni
    _ant_tetik.set()
    return yeni or "bu ay"


def _ton(kg):
    return ("%s t" % _sayi(kg / 1000.0, 1)) if kg >= 1000 else ("%s kg" % _sayi(kg))


def _gun_adi(ts):
    t = time.localtime(ts)
    return "%s %d %s" % (GUNLER[t.tm_wday], t.tm_mday, AYLAR[t.tm_mon - 1][:3])


def _takvim(v):
    """42 hücre: {g, ay, bugun, renk, bilgi}. renk: guc / kardiyo / guc-kardiyo / diger / ''."""
    import datetime
    bas = datetime.date(*map(int, v["gridStart"].split("-")))
    gunler = v.get("days") or {}
    out = []
    for i in range(42):
        g = bas + datetime.timedelta(days=i)
        d = gunler.get(g.isoformat())
        renk, bilgi = "", ""
        if d:
            if d["strength"] and d["cardio"]:
                renk = "guc-kardiyo"
            elif d["strength"]:
                renk = "guc"
            elif d["cardio"]:
                renk = "kardiyo"
            else:
                renk = "diger"
            bilgi = "%d %s · %s · %d dk" % (g.day, AYLAR[g.month - 1], ", ".join(d["titles"]), d["minutes"])
        out.append({"g": g.day, "ay": g.isoformat()[:7] == v["month"], "bugun": g.isoformat() == v["today"],
                    "renk": renk, "bilgi": bilgi})
    return out


def _agirlik(v):
    s = v.get("strength") or {}
    h = v.get("hevy") or {}
    bu, gecen = s.get("thisWeek") or {}, s.get("lastWeek") or {}
    son = s.get("lastWorkout")
    if not h.get("configured"):
        durum = "Hevy bağlı değil"
    elif h.get("lastError"):
        durum = "Hevy: %s" % h["lastError"]
    else:
        durum = "Hevy senkron %s" % (_once(h.get("lastOkAt")) or "—")
    out = {
        "durum": durum,
        "hafta": [
            {"l": "Bu hafta", "v": _sayi(bu.get("workouts") or 0), "s": "antrenman"},
            {"l": "Hacim", "v": _ton(bu.get("volumeKg") or 0), "s": "geçen hf. %s" % _ton(gecen.get("volumeKg") or 0)},
            {"l": "Set", "v": _sayi(bu.get("sets") or 0), "s": "geçen hf. %s" % _sayi(gecen.get("sets") or 0)},
        ],
        "kaslar": " · ".join("%s %d" % (m["group"], m["sets"]) for m in (s.get("muscleSets30d") or [])[:5]),
        "son": None,
    }
    if son:
        out["son"] = {
            "baslik": son.get("title") or "Antrenman",
            "alt": "%s · %d dk · %s · %d set" % (_gun_adi(son["start"]), son.get("durationMin") or 0,
                                                 _ton(son.get("volumeKg") or 0), son.get("sets") or 0),
            "hareketler": [{"ad": e.get("title") or "", "set": e.get("sets") or 0, "en_iyi": e.get("best") or "",
                            "kas": e.get("muscle") or ""} for e in son.get("exercises") or []],
        }
    return out


def _antrenman_sayfasi():
    """Sağlık sekmesinin 2. sayfası ("page": 1, çekirdek sayfaları kaydırarak gösterir). Kapalıysa boş liste."""
    if not AYAR["antrenman_sekme"]:
        return []
    with _ant_kilit:
        d = json.loads(json.dumps(_ant))
    v = d.get("veri")
    if not v:
        return [{"type": "text", "title": "Antrenman", "page": 1, "text": "Veri yok: %s" % d.get("hata")}]
    yil, ay = int(v["month"][:4]), int(v["month"][5:7])
    t = v.get("monthTotals") or {}
    return [{"type": "saglik_antrenman", "fill": True, "page": 1, "data": {
        "ay_adi": "%s %d" % (AYLAR[ay - 1], yil),
        "yukleniyor": (d.get("istenen") or v["today"][:7]) != v["month"],
        "gunler": GUNLER,
        "takvim": _takvim(v),
        "sayilar": {"guc": t.get("strengthDays") or 0, "kardiyo": t.get("cardioDays") or 0},   # bu ayki gün sayıları
        "agirlik": _agirlik(v),
        "baglanti": "" if d.get("ok") else "Bağlantı yok: %s" % d.get("hata"),
    }}]
