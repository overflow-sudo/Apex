"""Ekran sekmesi: monitörleri tek tek seç veya hepsini aç."""
import threading, time
import config
from core import display, server, state
from core.registry import tab, action, on_start
from core.system import invalidate, log


@tab("screens", "Ekran", icon="monitor", order=20)
def view():
    mons = display.list_monitors()
    return [
        {
            "type": "tiles",
            "title": "Sadece bu ekran",
            "fill": True,
            "items": [{
                "title": m["label"],
                "sub": "%s · %s Hz%s%s" % (m["res"], m["hz"], " · ana ekran" if m["primary"] else "",
                                          "" if m["active"] else " · kapalı"),
                "icon": "monitor",
                "active": m["active"],
                "action": "screen.only",
                "params": {"name": m["name"]},
            } for m in mons],
        },
        {
            "type": "buttons",
            "items": [{"title": "Hepsini aç", "icon": "desktop", "action": "screen.all"}],
        },
    ]


@action("screen.only")
def only(name):
    display.only(name)


@action("screen.all")
def all_():
    display.enable_all()


# ---------- sabit yenileme hızı (config.MONITOR_HZ) ----------
# Mod değişimi, oyun ya da Windows hızı değiştirirse 10 sn içinde geri alınır. Olmazsa 5 dk'da bir tekrar denenir.
# Tam ekran pencere öndeyken dokunulmaz: oyun sürerken ekran modunu değiştirmek oyunu düşürebilir, çıkınca düzeltilir.
def _hz_loop():
    from modules import dock
    sonraki = {}
    while True:
        try:
            if server._ekranda():                    # arka plandaki kullanıcı oturumu ekranlara dokunmasın
                mons = display.list_monitors()
                for key, hz in config.MONITOR_HZ.items():
                    m = display.find(key, mons)
                    if m and m["hz"] == str(hz):
                        sonraki.pop(key, None)
                    elif m and m["active"] and time.time() >= sonraki.get(key, 0) and not dock._fullscreen():
                        sonraki[key] = time.time() + 300
                        log("ekran hızı: %s %s Hz -> %d Hz" % (m["label"], m["hz"], hz))
                        with state.lock:
                            display.set_hz(m, hz)
                        invalidate()
        except Exception as e:
            log("ekran hızı ayarlanamadı:", e)
        time.sleep(10)


@on_start
def hz_start():
    if getattr(config, "MONITOR_HZ", None):
        threading.Thread(target=_hz_loop, name="monitor-hz", daemon=True).start()
