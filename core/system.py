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
# NirSoft araçları normalde yüzlerce ms, oyun sırasında saniyeler sürüyor, bazen takılıp 30 sn zaman aşımına düşüyor.
# Kurallar (tests/test_cache.py):
# - ttl içindeki değer hemen döner. ttl dolmuş ama max_stale'den genç değer de hemen döner, yenisi arka planda okunur.
# - Bir anahtar için aynı anda TEK okuma (kendi iş parçacığında). Bekleyen herkes aynı okumayı bekler.
# - Taze değer gerekince (ilk okuma, max_stale aşıldı, invalidate() sonrası) en fazla WAIT sn beklenir: okuma
#   başladıktan WAIT sn sonra herkes son iyi değeri alır (yoksa hata). Bekleme okuma başına, istek başına değil.
# - invalidate() değerleri SİLMEZ, sadece eskimiş sayar: araç takılırsa son iyi değer gösterilmeye devam eder.
# - Başarısız okumadan sonra RETRY sn tekrar denenmez (her istek aracı yeniden açmasın).
# 2026-11-15 hatası: invalidate() önbelleği boşaltıyordu ve her okuma sınırsız bekleniyordu. Araç takılınca tek
# /api/ui'de durum etiketleri + 3 modun _matches()'ı ~11 kez 30 sn bekledi (log: 356 sn), istekler birikti,
# sonunda "can't start new thread".
WAIT = 3.0           # telefonun GET zaman aşımı 5 sn (web/app.js api()); SVV + MMT ardışık beklenebilir
RETRY = 10.0
_cache = {}          # key -> (zaman, değer, gen)
_jobs = {}           # key -> (Event, başlangıç): süren okuma
_fail = {}           # key -> son başarısız okumanın zamanı
_cache_lock = threading.Lock()
_gen = [0]           # invalidate() her çağrıda artırır: değer hangi "kuşaktan"


def _start(key, fn, args):
    """Okumayı arka planda başlatır (_cache_lock altında çağrılır) → (Event, başlangıç)."""
    ev, t0, gen = threading.Event(), time.time(), _gen[0]

    def job():
        try:
            val = fn(*args)
            with _cache_lock:
                _cache[key] = (time.time(), val, gen)
                _fail.pop(key, None)
        except Exception as e:
            with _cache_lock:
                _fail[key] = time.time()
            print("önbellek okuma hatası:", key[1], e)
        finally:
            with _cache_lock:
                _jobs.pop(key, None)
            ev.set()
    _jobs[key] = (ev, t0)
    threading.Thread(target=job, name="oku:" + key[1], daemon=True).start()
    return ev, t0


def cached(ttl=2.0, max_stale=30.0):
    def deco(fn):
        @functools.wraps(fn)
        def wrapper(*args):
            key = (fn.__module__, fn.__name__, args)
            while True:
                with _cache_lock:
                    now = time.time()
                    hit = _cache.get(key)
                    taze = hit is not None and hit[2] == _gen[0]
                    if taze and now - hit[0] < ttl:
                        return hit[1]
                    job = _jobs.get(key)
                    if job is None:
                        if now - _fail.get(key, 0) < RETRY:      # araç az önce takıldı/hata verdi
                            if hit:
                                return hit[1]
                            raise RuntimeError("%s okunamadı" % fn.__name__)
                        job = _start(key, fn, args)
                    if taze and now - hit[0] < max_stale:        # bayat ama kabul edilir: arka planda yenileniyor
                        return hit[1]
                ev, t0 = job
                if not ev.wait(max(0.0, t0 + WAIT - time.time())):
                    with _cache_lock:                            # araç yavaş: beklemeyi bırak, son iyi değer
                        hit = _cache.get(key)
                    if hit:
                        return hit[1]
                    raise RuntimeError("%s cevap vermedi" % fn.__name__)
                # okuma bitti: döngü başa döner (başarılıysa taze değer, başarısızsa RETRY kuralı;
                # okuma sürerken invalidate() geldiyse WAIT içinde bir kez daha okunur)
        return wrapper
    return deco


def invalidate():
    """Bir eylem sistemi değiştirdiğinde çağrılır (registry.call bunu otomatik yapar). Değerler silinmez,
    eskimiş sayılır: sonraki çağrı taze değeri en fazla WAIT sn bekler."""
    with _cache_lock:
        _gen[0] += 1
        _fail.clear()


def log(*a):
    print(time.strftime("%H:%M:%S"), *a)
