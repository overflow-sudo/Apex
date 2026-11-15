"""Ortak yardımcılar: komut çalıştırma, NirSoft CSV okuma, ad eşleştirme, kısa önbellek."""
import csv, functools, os, subprocess, tempfile, threading, time

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MMT = os.path.join(BASE, "MultiMonitorTool.exe")
SVV = os.path.join(BASE, "SoundVolumeView.exe")

_NO_WINDOW = 0x08000000 if os.name == "nt" else 0

if os.name == "nt":
    # Alt süreçler bu ayarı devralır: NirSoft aracı çökerse "Uygulama Hatası" penceresi açılmaz, süreç hemen biter.
    # Pencere açılınca araç "Tamam"a basılana kadar kapanmıyor, run() 30 sn zaman aşımını bekliyordu (2026-11-08).
    import ctypes
    ctypes.windll.kernel32.SetErrorMode(0x0001 | 0x0002 | 0x8000)   # FAILCRITICALERRORS | NOGPFAULTERRORBOX | NOOPENFILEERRORBOX


def run(args, timeout=30):
    """Konsol penceresi açmadan bir program çalıştırır."""
    try:
        return subprocess.run(args, capture_output=True, creationflags=_NO_WINDOW, timeout=timeout)
    except Exception as e:
        print("run hatası:", args, e)
        return None


def read_csv(tool, flag="/scomma"):
    """NirSoft aracını '/scomma <dosya>' ile çalıştırıp CSV satırlarını döndürür."""
    fd, path = tempfile.mkstemp(suffix=".csv")
    os.close(fd)
    try:
        r = run([tool, flag, path])
        if r is None or r.returncode >= 0xC0000000:      # zaman aşımı ya da çökme (Windows hata kodu, örn. 0xC0000005)
            # boş liste döndürmek "aygıt yok" demek olurdu ve önbellekteki iyi değerin üstüne yazılırdı
            raise RuntimeError("%s cevap vermedi" % os.path.basename(tool))
        with open(path, encoding="utf-8-sig", errors="replace", newline="") as f:
            return list(csv.DictReader(f))
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


def norm(s):
    """Küçük harf + fazla boşlukları teke indir ('USB AUDIO  CODEC' -> 'usb audio codec')."""
    return " ".join(str(s or "").lower().split())


def match(key, *texts):
    k = norm(key)
    return bool(k) and any(k in norm(t) for t in texts)


# ---- önbellek: "bayat ama hızlı" ----
# Süresi dolan değer hemen döndürülür, yenisi arka planda hesaplanır. Böylece /api/ui hiçbir zaman
# MultiMonitorTool/SoundVolumeView'ın bitmesini beklemez (oyun sırasında bunlar saniyeler sürebiliyor
# ve telefon zaman aşımına düşüp "kapalı" ekranını gösteriyordu). Değer max_stale'den eskiyse ya da
# invalidate() çağrıldıysa (bir eylem sistemi değiştirdi) beklenip taze değer alınır.
# Aynı anda tek okuma: araç takılırsa (2026-11-04: SoundVolumeView her seferinde 30 sn zaman aşımı) her istek
# kendi kopyasını açmasın, /api/ui dakikalarca beklemesin. Okuma sürerken eski değer varsa o döner; yoksa
# istekler süren okumayı bekler. Başarısız okuma iyi değerin üstüne yazılmaz.
_cache = {}
_refreshing = set()
_inflight = {}       # key -> Event: beklenen (eşzamanlı) okuma sürüyor
_cache_lock = threading.Lock()


_gen = [0]           # invalidate() her çağrıda artırır: ondan önce başlamış okuma eski durumu yazmasın


def _refresh(key, fn, args):
    with _cache_lock:
        gen = _gen[0]
    try:
        val = fn(*args)
        with _cache_lock:
            if gen == _gen[0]:      # bu arada bir eylem sistemi değiştirdiyse bu okuma eski: yazma
                _cache[key] = (time.time(), val)
    except Exception as e:
        print("önbellek yenileme hatası:", key[1], e)
    finally:
        with _cache_lock:
            _refreshing.discard(key)


def cached(ttl=2.0, max_stale=30.0):
    def deco(fn):
        @functools.wraps(fn)
        def wrapper(*args):
            key = (fn.__module__, fn.__name__, args)
            with _cache_lock:
                hit = _cache.get(key)
                busy = key in _refreshing or key in _inflight
                if hit:
                    age = time.time() - hit[0]
                    if age < ttl:
                        return hit[1]
                    if age < max_stale or busy:        # okuma zaten sürüyorsa bekleme, eski değeri ver
                        if not busy:
                            _refreshing.add(key)
                            threading.Thread(target=_refresh, args=(key, fn, args), daemon=True).start()
                        return hit[1]
                ev = _inflight.get(key)
                mine = ev is None
                if mine:
                    ev = _inflight[key] = threading.Event()
                gen = _gen[0]
            if not mine:                               # başka bir istek okuyor: onun sonucunu bekle
                ev.wait()
                with _cache_lock:
                    hit = _cache.get(key)
                    eskidi = gen != _gen[0]
                if hit:
                    return hit[1]
                if eskidi:                             # okurken bir eylem sistemi değiştirdi: yeniden oku
                    return wrapper(*args)
                raise RuntimeError("%s okunamadı" % fn.__name__)
            try:
                val = fn(*args)
                with _cache_lock:                      # bekleyenler uyanmadan önce değer yerinde olsun
                    if gen == _gen[0]:                 # okurken bir eylem sistemi değiştirdiyse bu değer eski
                        _cache[key] = (time.time(), val)
                return val
            except Exception:
                if hit:                                # araç takıldı/hata verdi: son iyi değer
                    return hit[1]
                raise
            finally:
                with _cache_lock:
                    _inflight.pop(key, None)
                ev.set()
        return wrapper
    return deco


def invalidate():
    """Bir eylem sistemi değiştirdiğinde çağrılır (registry.call bunu otomatik yapar)."""
    with _cache_lock:
        _cache.clear()
        _gen[0] += 1


def log(*a):
    print(time.strftime("%H:%M:%S"), *a)
