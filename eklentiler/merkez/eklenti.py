"""
APEX Control Center ajanı — bu PC'yi Ubuntu'daki merkezi panele bağlar (merkez/agent/, docs/WINDOWS_INSTALLATION.md).

- Ajan sadece eşleştirilmişse çalışır (Merkez_Esle.bat → %LOCALAPPDATA%\\PC_Kumanda\\merkez\\agent.json, jeton DPAPI ile).
- Bağlantıyı PC kurar (giden TLS WebSocket); Windows'ta yeni port açılmaz. Kumandanın yerel arayüzü (8765) aynen çalışır;
  merkez kapalıyken kumanda etkilenmez.
- Sadece ekrandaki Windows oturumunun kumandası bağlanır (core/server._ekranda). Arka plandaki oturum ekran/ses değiştirmez.
- Görünür ve durdurulabilir: Sistem sekmesinin altında durum + "Merkez bağlantısı" anahtarı, üst çubukta etiket,
  kumanda.log'da her bağlantı ve komut. PC'den durdurmak: Merkez_Durdur.bat (ya da 'durdur' dosyası).
- Kapatmak için klasörü _merkez yap.

Ayarlar (config.py, isteğe bağlı):
    MERKEZ = {"etkin": True,
              "uygulamalar": {"spotify": {"ad": "Spotify", "yol": r"C:\\...\\Spotify.exe", "argumanlar": [], "kapat": "Spotify.exe"}},
              "voicemeeter": ["masaüstü-oyun.xml"]}       # config.PROFILES'takilere ek izinli XML'ler
"""
import time

from core.plugin import settings
from core.registry import action, on_start, on_stop, section, status
from core.system import log

AYAR = settings("MERKEZ", {"etkin": True, "uygulamalar": {}, "voicemeeter": []})
_client = [None]
_store = [None]


def _finance(data, generated_at, stale):
    from merkez.agent import shared
    with shared.lock:
        shared.finance.update(data=data, generated_at=generated_at, stale=stale, received=time.time())


@on_start
def basla():
    from merkez.agent.store import Store
    _store[0] = Store()
    if not AYAR["etkin"]:
        log("merkez: config.MERKEZ['etkin'] = False, ajan kapalı")
        return
    from core import server
    from merkez.agent.client import AgentClient
    from merkez.agent.windows import WindowsAdapter
    c = AgentClient(_store[0], WindowsAdapter(AYAR), log=log, active=lambda: server._ekranda() is True,
                    on_finance=_finance)
    _client[0] = c
    c.start()


@on_stop
def dur():
    if _client[0]:
        _client[0].stop()


def _durum():
    c, s = _client[0], _store[0]
    if not s or not s.exists():
        return "eşleşmemiş", ""
    if not c:
        return "kapalı", "config.MERKEZ['etkin'] = False"
    return c.status["state"], c.status.get("error") or ""


@status(order=90)
def etiket():
    st, _ = _durum()
    if st == "eşleşmemiş" or st == "kapalı":
        return None
    return {"text": "Merkez", "value": "bağlı" if st == "bağlı" else st}


@section("system", order=90)
def bolum():
    st, hata = _durum()
    s = _store[0]
    if st == "eşleşmemiş":
        return {"type": "text", "title": "APEX Control Center",
                "text": "Bu PC merkeze bağlı değil. Eşleştirmek için PC'de Merkez_Esle.bat'ı çalıştır ve paneldeki kurulum anahtarını yapıştır."}
    durduruldu = bool(s and s.paused())
    sunucu = (_client[0].status.get("server") if _client[0] else "") or ""
    return {"type": "buttons", "title": "Merkez · %s%s%s" % (st, (" · " + hata) if hata else "", (" · " + sunucu) if sunucu else ""),
            "items": [{"title": "Merkez bağlantısı", "icon": "pulse", "on": not durduruldu, "action": "merkez.anahtar"}]}


@action("merkez.anahtar", sistem=False)
def anahtar():
    s = _store[0]
    if not s or not s.exists():
        raise RuntimeError("Eşleştirilmemiş")
    s.set_paused(not s.paused())
    log("merkez: kullanıcı bağlantıyı %s" % ("durdurdu" if s.paused() else "açtı"))
    return not s.paused()
