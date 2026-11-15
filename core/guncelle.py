"""
Kendiliğinden güncelleme (config.AUTO_UPDATE): çalışan kopya (C:\\PC_Kumanda) geliştirme kopyasını izler, değişen
dosyaları kendine kopyalar. Kur.bat sadece ilk kurulum içindir (zamanlanmış görev, güvenlik duvarı, Python).

- Kaynak klasör: kurulum/kaynak.txt (kur.ps1 yazar) ya da config.UPDATE_SOURCE. Yoksa ya da kaynak bu klasörse kapalı.
- 3 sn'de bir dosyaların boyut + değişme zamanına bakar; değişiklik 2 sn sabit kalınca (editör yazmayı bitirsin) kopyalar.
- Kur.bat gibi: yerel/, cache/, logs/, .git, *.csv ve bu PC'ye özel dosyalar kopyalanmaz; kaynaktan kaldırılan
  modules/*.py ve eklentiler/<ad>/ silinir (iki kez yüklenmesin diye). yerel/ hiç silinmez.
- .py değiştiyse core/reloader kendisi yeniden başlatır (sözdizimi hatası varsa başlatmaz). Sadece web/xml gibi
  dosyalar değiştiyse burada yeniden başlatılır: arayüz sürümü (server.VERSION) açılışta hesaplanıyor, telefon
  yeni sürümü görünce sayfayı kendiliğinden yeniler.
- Kaynağı okuyamayan kullanıcının kumandası (başka hesabın Masaüstü'ne erişim yok) sessizce bir şey yapmaz.
"""
import os, shutil, threading, time
import config
from core.system import BASE, log

CHECK = 3.0
SKIP_DIRS = {"__pycache__", ".git", ".claude", "yerel", "cache", "logs"}
SKIP_FILES = {"pc_kumanda_eski.py", "monitor_adlari.json", os.path.join("kurulum", "python_yolu.txt"),
              os.path.join("kurulum", "kaynak.txt")}
SKIP_EXT = (".csv", ".cfg", ".pyc")


def source():
    """Geliştirme kopyasının yolu ya da None."""
    yol = getattr(config, "UPDATE_SOURCE", None)
    try:
        with open(os.path.join(BASE, "kurulum", "kaynak.txt"), encoding="utf-8-sig") as f:
            yol = f.read().strip() or yol
    except OSError:
        pass
    if not yol or os.path.normcase(os.path.abspath(yol)) == os.path.normcase(BASE):
        return None
    return yol


def _scan(root):
    """{göreli yol: (boyut, mtime)} — kopyalanacak dosyalar."""
    out = {}
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
        for f in files:
            p = os.path.join(d, f)
            rel = os.path.relpath(p, root)
            if rel in SKIP_FILES or f.lower().endswith(SKIP_EXT):
                continue
            try:
                st = os.stat(p)
            except OSError:
                continue
            out[rel] = (st.st_size, int(st.st_mtime))
    return out


def _stale(src):
    """Kaynakta artık olmayan modül ve eklentiler (Kur.ps1'deki temizlikle aynı kapsam)."""
    out = []
    for f in os.listdir(os.path.join(BASE, "modules")):
        if f.endswith(".py") and not os.path.exists(os.path.join(src, "modules", f)):
            out.append(os.path.join("modules", f))
    ek = os.path.join(BASE, "eklentiler")
    for f in os.listdir(ek) if os.path.isdir(ek) else []:
        if os.path.isdir(os.path.join(ek, f)) and not os.path.exists(os.path.join(src, "eklentiler", f)):
            out.append(os.path.join("eklentiler", f))
    return out


def sync(src):
    """Değişenleri kopyalar, eskileri siler → değişen göreli yollar."""
    want, have = _scan(src), _scan(BASE)
    changed = []
    for rel, sig in sorted(want.items()):
        if have.get(rel) == sig:
            continue
        hedef = os.path.join(BASE, rel)
        try:
            os.makedirs(os.path.dirname(hedef), exist_ok=True)
            shutil.copy2(os.path.join(src, rel), hedef)        # copy2 değişme zamanını da taşır: bir sonraki turda aynı görünür
            changed.append(rel)
        except OSError as e:
            log("güncelleme: kopyalanamadı %s: %s" % (rel, e))
    for rel in _stale(src):
        p = os.path.join(BASE, rel)
        try:
            shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
            changed.append(rel)
        except OSError as e:
            log("güncelleme: silinemedi %s: %s" % (rel, e))
    return changed


def _watch(src):
    seen = None
    while True:
        time.sleep(CHECK)
        try:
            now = _scan(src)
        except OSError:
            continue
        if not now or now == seen:          # kaynak okunamıyor (başka kullanıcı) ya da değişiklik yok
            continue
        time.sleep(2)                        # yazma bitsin
        if _scan(src) != now:
            continue
        seen = now
        changed = sync(src)
        if not changed:
            continue
        log("güncelleme: %d dosya (%s)" % (len(changed), ", ".join(changed[:4]) + (" …" if len(changed) > 4 else "")))
        if all(c.lower().endswith(".md") for c in changed):
            continue                         # sadece notlar/belgeler: kumandayı (ve telefonu) yeniden başlatmaya gerek yok
        if not any(c.endswith(".py") for c in changed) or not getattr(config, "AUTO_RELOAD", True):
            from core import reloader
            reloader.restart(changed)


def start():
    if not getattr(config, "AUTO_UPDATE", True):
        return
    src = source()
    if src:
        threading.Thread(target=_watch, args=(src,), name="guncelle", daemon=True).start()
