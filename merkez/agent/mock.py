"""
GELİŞTİRME AMAÇLI sahte ajan (Mock Agent) — Ubuntu'da test için. Gerçek bir cihaz DEĞİLDİR.

- Merkeze kendini 'dev_mock' olarak tanıtır. Sunucu ACC_ALLOW_MOCK=1 değilse bağlantıyı reddeder (üretim).
- Panel mock cihazı "GELİŞTİRME · SAHTE VERİ" şeridiyle gösterir; telemetrisi gerçekmiş gibi sunulmaz.
- Komutlar bellekteki sahte duruma uygulanır, hiçbir sisteme dokunmaz.

    ACC_AGENT_DIR=/tmp/mock python -m merkez.agent.mock pair "acc1:..."     eşleştir
    ACC_AGENT_DIR=/tmp/mock python -m merkez.agent.mock run                  çalıştır
"""
import math, random, sys, threading, time

from merkez.agent.client import AgentClient, CommandFailed, pair
from merkez.agent.store import Store
from merkez import protocol as P


class MockAdapter:
    def __init__(self, fail=None, slow=None):
        self.fail = set(fail or [])          # testler: bu komutlar hata versin
        self.slow = dict(slow or {})         # testler: komut -> saniye bekleme
        self.executed = []                   # testler: çalışan komutlar (tekrar koruması)
        self.lock = threading.Lock()
        self.t0 = time.time()
        self.s = {
            "mode": "desk",
            "profiles": [{"key": "tv", "title": "Oyun", "sub": "TV", "icon": "gamepad"},
                         {"key": "desk", "title": "Masaüstü", "sub": "Çalışma", "icon": "desktop"},
                         {"key": "music", "title": "Müzik", "sub": "Gitar", "icon": "music"}],
            "outputs": [{"id": "mock-out-1", "name": "Sahte Kulaklık", "device": "MOCK", "default": True},
                        {"id": "mock-out-2", "name": "Sahte Hoparlör", "device": "MOCK", "default": False}],
            "inputs": [{"id": "mock-in-1", "name": "Sahte Mikrofon", "device": "MOCK", "default": True}],
            "volume": 40, "muted": False, "mic_muted": False,
            "displays": [{"name": "\\\\.\\DISPLAY1", "label": "Sahte Monitör A", "res": "1920×1080", "hz": "120", "active": True, "primary": True},
                         {"name": "\\\\.\\DISPLAY2", "label": "Sahte Monitör B", "res": "3840×2160", "hz": "60", "active": True, "primary": False}],
            "playing": True,
        }

    def device_info(self):
        return {"hostname": "MOCK-PC", "os": "Mock (geliştirme)", "mac": ""}

    def capabilities(self):
        cmds = ["audio.set_default", "audio.volume", "audio.mute", "audio.mic_mute", "display.only", "display.all",
                "display.confirm", "mode.apply", "media.toggle", "media.next", "media.prev", "power.lock",
                "power.sleep", "power.restart", "power.shutdown"]
        return {"commands": cmds, "features": {"mock": True, "finance": True, "brightness": False}}

    def state(self):
        s = self.s
        with self.lock:
            return {
                "mock": True,
                "session": {"user": "mock", "console": True},
                "mode": {"current": s["mode"], "profiles": s["profiles"]},
                "audio": {"outputs": s["outputs"], "inputs": s["inputs"],
                          "out": {"volume": s["volume"], "muted": s["muted"]}, "in": {"volume": 70, "muted": s["mic_muted"]},
                          "apps": []},
                "displays": s["displays"],
                "media": {"title": "Sahte Şarkı", "artist": "Mock Sanatçı", "app": "Mock", "playing": s["playing"],
                          "pos": round((time.time() - self.t0) % 200, 1), "dur": 200.0, "cover": None},
                "apps": {"foreground": "mock.exe", "running": ["mock.exe"], "launchable": []},
                "uptime": time.time() - self.t0,
            }

    def telemetry(self):
        t = time.time() - self.t0
        w = lambda base, amp, per: round(base + amp * math.sin(t / per) + random.uniform(-2, 2), 1)
        sample = {
            "mock": True,
            "cpu": {"util": w(25, 15, 20), "temp": w(55, 8, 40), "freq_mhz": None, "name": "Mock CPU"},
            "gpu": {"util": w(30, 25, 15), "temp": w(50, 10, 30), "freq_mhz": None, "vram_used": 3.1e9, "vram_total": 8e9, "name": "Mock GPU"},
            "ram": {"used": 9.5e9 + random.uniform(-2e8, 2e8), "total": 32e9},
            "disks": [{"mount": "C:", "total": 1e12, "used": 4.2e11}],
            "disk_io": {"read_bps": w(5e6, 4e6, 7), "write_bps": w(2e6, 1e6, 9)},
            "net": {"rx_bps": w(2e5, 1e5, 5), "tx_bps": w(5e4, 3e4, 6)},
            "uptime": t, "fans": [], "power": {},
            "batteries": {"mouse": {"name": "Sahte Fare", "pct": 64, "charging": False}},
        }
        unavailable = {"cpu.freq_mhz": "unsupported", "gpu.freq_mhz": "unsupported", "fans": "unsupported",
                       "power": "unsupported", "batteries.keyboard": "unavailable", "batteries.headset": "unavailable"}
        return sample, unavailable

    def execute(self, name, params):
        with self.lock:
            self.executed.append((name, params))
        if name in self.slow:
            time.sleep(self.slow[name])
        if name in self.fail:
            raise CommandFailed("sahte hata", {"checks": [{"item": name, "ok": False}]})
        s = self.s
        with self.lock:
            if name == "audio.volume":
                s["volume"] = params["level"]
            elif name == "audio.mute":
                s["muted"] = params["on"]
            elif name == "audio.mic_mute":
                s["mic_muted"] = params["on"]
            elif name == "audio.set_default":
                found = [d for d in s["outputs"] + s["inputs"] if d["id"] == params["id"]]
                if not found:
                    raise CommandFailed("aygıt yok")
                for lst in (s["outputs"], s["inputs"]):
                    if found[0] in lst:
                        for d in lst:
                            d["default"] = d is found[0]
            elif name == "mode.apply":
                if params["name"] not in [p["key"] for p in s["profiles"]]:
                    raise CommandFailed("bilinmeyen mod")
                s["mode"] = params["name"]
            elif name == "media.toggle":
                s["playing"] = not s["playing"]
            elif name == "display.only":
                if not any(d["name"] == params["name"] for d in s["displays"]):
                    raise CommandFailed("ekran yok")
                for d in s["displays"]:
                    d["active"] = d["name"] == params["name"]
                return {"needs_confirm": True, "revert_in": 20, "note": "sahte ekran değişikliği"}
            elif name == "display.all":
                for d in s["displays"]:
                    d["active"] = True
        return {"ok": True, "mock": True}


def main(argv):
    store = Store()
    if len(argv) >= 3 and argv[1] == "pair":
        did, name, fp = pair(store, MockAdapter(), argv[2], name=argv[3] if len(argv) > 3 else "Mock PC", mock=True)
        print("eşleşti:", did, name, "CA", fp[:16])
    elif len(argv) >= 2 and argv[1] == "run":
        c = AgentClient(store, MockAdapter())
        c.start()
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            c.stop()
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv)
