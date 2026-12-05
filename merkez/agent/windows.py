"""
Windows adaptörü — merkezden gelen beyaz listeli komutları mevcut PC Kumanda altyapısına bağlar.

Kurallar:
- Komutlar mümkün olduğunda registry.call ile çalışır: state.lock ve önbellek eskitme (invalidate) kuralları korunur.
  registry'de karşılığı olmayanlar (ses seviyesi, sessiz, kilitle, ekran uyut...) burada, aynı kurallarla yazıldı.
- Sistem/güç komutları sadece ajan ekrandaki (konsol) Windows oturumunda çalışırken kabul edilir.
- Ekran değişikliği (tek ekran / ana ekran) ROLLBACK_SECONDS içinde panelden onaylanmazsa eski düzene döner,
  merkez bağlantısı kopsa bile (yerel zamanlayıcı). Böylece bütün ekranlar yanlışlıkla kullanılamaz hale gelmez.
- Okunamayan değerler None + 'unavailable' nedeni; asla 0 gösterilmez.
- Uygulama başlatma/kapatma sadece bu PC'deki config.MERKEZ["uygulamalar"] listesinden. Kabuk komutu yok.
"""
import base64, ctypes, hashlib, os, re, shutil, socket, subprocess, threading, time, uuid

from merkez.agent.client import CommandFailed

ROLLBACK_SECONDS = 20
CREATE_NO_WINDOW = 0x08000000
SKIP_APPS = {"textinputhost.exe", "applicationframehost.exe", "shellexperiencehost.exe", "searchhost.exe",
             "startmenuexperiencehost.exe", "lockapp.exe", "systemsettings.exe", "pythonw.exe", "python.exe"}


def _num(v):
    try:
        return float(str(v).split()[0].replace(",", ".").rstrip("%"))
    except (ValueError, IndexError):
        return None


class WindowsAdapter:
    def __init__(self, settings=None):
        self.cfg = settings or {}
        self._pending = None              # ekran geri alma: {"prev_active", "prev_primary", "timer", "revert_at"}
        self._pend_lock = threading.Lock()
        self._pdh = None
        self._pdh_lock = threading.Lock()
        self._lhm_err = ""
        self._cover_sent = None

    # ================= kimlik =================
    def device_info(self):
        return {"hostname": socket.gethostname()[:63], "os": _os_name(), "mac": _mac()}

    def _on_console(self):
        from core import server
        return server._ekranda() is True

    # ================= yetenekler =================
    def capabilities(self):
        from core import registry
        from core.system import MMT, SVV
        cmds = ["mode.apply", "profile.apply", "theme.set", "media.toggle", "media.next", "media.prev",
                "power.lock", "power.sleep", "power.restart", "power.shutdown", "display.sleep"]
        has_svv, has_mmt = os.path.exists(SVV), os.path.exists(MMT)
        if has_svv:
            cmds += ["audio.set_default", "audio.volume", "audio.mute", "audio.mic_mute", "audio.app_volume"]
        if has_mmt:
            cmds += ["display.only", "display.all", "display.primary", "display.confirm", "display.revert"]
        if self._voicemeeter_files():
            cmds.append("voicemeeter.load")
        if "lighting.toggle" in registry.ACTIONS:
            cmds.append("lighting.set")
        if self._apps():
            cmds += ["app.launch", "app.close"]
        if "discord.sustur" in registry.ACTIONS:
            cmds += ["discord.mute", "discord.deafen"]
        plugins = [p["id"] for p in registry.PLUGINS]
        features = {"display_rollback": ROLLBACK_SECONDS, "per_app_volume": has_svv, "brightness": False,
                    "plugins": plugins, "local_ui_port": _local_port()}
        if "apex" in plugins:
            features["finance"] = True
        return {"commands": cmds, "features": features}

    # ================= durum =================
    def state(self):
        from core import audio, display, local, server, state as kstate
        errors = {}
        out = {"session": {"user": os.environ.get("USERNAME", ""), "console": server._ekranda()}}
        try:
            from modules import modes
            cur = modes.current()
        except Exception as e:
            cur, errors["mode"] = None, _short(e)
        out["mode"] = {"current": cur, "last": kstate.mode if kstate.mode != "?" else local.get("son_mod"),
                       "profiles": [{"key": k, "title": p.get("title"), "sub": p.get("sub", ""), "icon": p.get("icon", "bolt")}
                                    for k, p in local.profiles().items()]}
        try:
            out["audio"] = self._audio_state()
        except Exception as e:
            out["audio"], errors["audio"] = None, _short(e)
        try:
            out["displays"] = [dict(m) for m in display.list_monitors()]
        except Exception as e:
            out["displays"], errors["displays"] = None, _short(e)
        with self._pend_lock:
            p = self._pending
            out["display_pending"] = {"revert_at": p["revert_at"]} if p else None
        try:
            from modules import media
            m = media.current()
            if m:
                m = dict(m)
                m["cover"] = bool(m.get("cover"))
            out["media"] = m
        except Exception as e:
            out["media"], errors["media"] = None, _short(e)
        try:
            import config
            from modules import games
            t = games.current()
            out["theme"] = {"id": (t or {}).get("id"), "name": (t or {}).get("short") or (t or {}).get("name"),
                            "accent": (t or {}).get("accent"),
                            "choices": [{"id": k, "title": v.get("short") or v["name"]} for k, v in config.GAME_THEMES.items()
                                        if v.get("preview") is not False]}
        except Exception as e:
            errors["theme"] = _short(e)
        try:
            from modules import lighting
            out["lighting"] = {"on": bool(lighting._enabled), "status": lighting._status}
        except Exception:
            out["lighting"] = None
        out["voicemeeter"] = {"profiles": sorted(self._voicemeeter_files())}
        try:
            out["apps"] = self._apps_state()
        except Exception as e:
            errors["apps"] = _short(e)
        out["local_ui"] = "http://%s:%d" % (_lan_ip(), _local_port())
        out["errors"] = errors
        return out

    def _audio_state(self):
        from core import audio
        rows = audio._all_rows()
        def dev_rows(direction):
            out = []
            for d in audio.list_devices(direction):
                r = next((x for x in rows if x.get("Type") == "Device" and x.get("Direction") == direction and
                          (x.get("Command-Line Friendly ID") == d["id"] or x.get("Item ID") == d["id"])), {})
                d = dict(d)
                d["volume"] = _num(r.get("Volume Percent"))
                d["muted"] = (r.get("Muted") or "").strip().lower() == "yes" if r.get("Muted") else None
                d["name"] = re.sub(r"^\d+\s*-\s*", "", d["name"])
                out.append(d)
            return out
        outs, ins = dev_rows(audio.RENDER), dev_rows(audio.CAPTURE)
        cur = lambda lst: next(({"volume": d["volume"], "muted": d["muted"], "name": d["name"]} for d in lst if d["default"]), None)
        apps = []
        for r in rows:
            if r.get("Type") == "Application" and r.get("Direction") == audio.RENDER and r.get("Process Path"):
                exe = os.path.basename(r["Process Path"])
                if exe.lower() not in [a["app"].lower() for a in apps]:
                    apps.append({"app": exe, "name": r.get("Name") or exe, "volume": _num(r.get("Volume Percent")),
                                 "muted": (r.get("Muted") or "").lower() == "yes"})
        return {"outputs": outs, "inputs": ins, "out": cur(outs), "in": cur(ins), "apps": apps[:30]}

    def _apps(self):
        apps = self.cfg.get("uygulamalar") or {}
        return {k: v for k, v in apps.items() if isinstance(v, dict) and re.match(r"^[A-Za-z0-9_.:-]{1,64}$", k)}

    def _apps_state(self):
        from core import procs
        plist = procs.processes()
        fg = procs.foreground_pid()
        running = sorted(set(n for pid, n in plist.items() if pid in _window_pids() and n.lower() not in SKIP_APPS),
                         key=str.lower)
        names = set(n.lower() for n in plist.values())
        launch = [{"id": k, "title": v.get("ad") or k, "running": (v.get("kapat") or "").lower() in names,
                   "closable": bool(v.get("kapat"))} for k, v in self._apps().items()]
        return {"foreground": plist.get(fg) if fg else None, "running": running[:60], "launchable": launch}

    def cover_b64(self):
        from modules import media
        try:
            with open(media.COVER, "rb") as f:
                data = f.read()
        except OSError:
            return None
        h = hashlib.sha1(data).hexdigest()
        if h == self._cover_sent or len(data) > 450000:
            return None
        self._cover_sent = h
        return base64.b64encode(data).decode("ascii")

    # ================= telemetri =================
    def telemetry(self):
        from modules import system as sysmod
        unav = {}
        d = dict(sysmod.latest)
        info = dict(getattr(sysmod, "_info", {}) or {})
        temps = d.get("temps")
        if temps is None:
            unav["cpu.temp"] = unav["gpu.temp"] = "unavailable: LibreHardwareMonitor kapalı"
            temps = {}
        lhm = self._lhm()
        if lhm is None:
            for k in ("cpu.freq_mhz", "gpu.freq_mhz", "fans", "power"):
                unav.setdefault(k, "unavailable: LibreHardwareMonitor kapalı")
            lhm = {}
        x = self._pdh_extra()
        sample = {
            "cpu": {"util": _r(d.get("cpu")), "temp": _r(temps.get("cpu")), "name": info.get("cpu"),
                    "freq_mhz": _r(lhm.get("cpu_clock") or x.get("cpu_freq"))},
            "gpu": {"util": _r(d.get("gpu")), "temp": _r(temps.get("gpu")), "name": info.get("gpu"),
                    "freq_mhz": _r(lhm.get("gpu_clock")), "vram_used": d.get("vram"), "vram_total": info.get("vram_total") or None},
            "ram": {"used": d.get("ram_used"), "total": d.get("ram_total")},
            "disks": _disks(),
            "disk_io": {"read_bps": x.get("disk_r"), "write_bps": x.get("disk_w")},
            "net": {"rx_bps": x.get("net_rx"), "tx_bps": x.get("net_tx")},
            "uptime": d.get("uptime"),
            "fans": lhm.get("fans", []),
            "power": {k: v for k, v in (("cpu_w", lhm.get("cpu_power")), ("gpu_w", lhm.get("gpu_power"))) if v is not None},
            "batteries": self._batteries(unav),
        }
        if not d:
            unav["cpu.util"] = unav["gpu.util"] = unav["ram"] = "unavailable: ölçüm başlamadı"
        if sample["gpu"]["freq_mhz"] is None and lhm:
            unav["gpu.freq_mhz"] = "unsupported"
        if lhm and not sample["fans"]:
            unav["fans"] = "unsupported: anakart fan sensörü görünmüyor"
        if lhm and not sample["power"]:
            unav["power"] = "unsupported"
        if x.get("disk_r") is None:
            unav["disk_io"] = "unavailable"
        if x.get("net_rx") is None:
            unav["net"] = "unavailable"
        return sample, unav

    def _batteries(self, unav):
        try:
            from modules import battery
        except Exception:
            unav["batteries"] = "unsupported"
            return {}
        out = {}
        for kind in ("mouse", "keyboard", "headset"):
            b = battery.latest.get(kind)
            if not b:
                unav["batteries." + kind] = "unavailable"
                continue
            out[kind] = {"name": b.get("name"), "pct": b.get("pct"), "charging": bool(b.get("charging")),
                         "state": b.get("state"), "at": b.get("at"), "last": b.get("last"), "last_at": b.get("last_at")}
        return out

    def _pdh_extra(self):
        """Disk/ağ hızı ve CPU frekansı (PDH). Kumandanın Sistem sekmesi örnekleyicisinden bağımsız."""
        from core import winstats
        with self._pdh_lock:
            if self._pdh is None:
                try:
                    p = winstats.Pdh()
                    p.add("disk_r", r"\PhysicalDisk(_Total)\Disk Read Bytes/sec")
                    p.add("disk_w", r"\PhysicalDisk(_Total)\Disk Write Bytes/sec")
                    p.add("net_rx", r"\Network Interface(*)\Bytes Received/sec")
                    p.add("net_tx", r"\Network Interface(*)\Bytes Sent/sec")
                    p.add("freq", r"\Processor Information(_Total)\Processor Frequency")
                    p.add("perf", r"\Processor Information(_Total)\% Processor Performance")
                    p.collect()
                    self._pdh = p
                except Exception:
                    self._pdh = False
                return {}
            if not self._pdh:
                return {}
            p = self._pdh
            p.collect()
            rx, tx = p.array("net_rx"), p.array("net_tx")
            freq, perf = p.value("freq"), p.value("perf")
            return {"disk_r": _r(p.value("disk_r")), "disk_w": _r(p.value("disk_w")),
                    "net_rx": _r(sum(v for _, v in rx)) if rx else None, "net_tx": _r(sum(v for _, v in tx)) if tx else None,
                    "cpu_freq": _r(freq * perf / 100.0) if freq and perf else None}

    def _lhm(self):
        """LibreHardwareMonitor: saat hızları, fanlar, güç. Kapalıysa None."""
        import json, urllib.request
        import config
        try:
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with opener.open(getattr(config, "LHM_URL", "http://127.0.0.1:8085/data.json"), timeout=0.7) as r:
                data = json.loads(r.read().decode("utf-8", "replace"))
        except Exception:
            return None
        from core import hwmon
        found = {"cpu_clocks": [], "gpu_clock": None, "fans": [], "cpu_power": None, "gpu_power": None}

        def walk(node, kind):
            kind = hwmon._kind(node) or kind
            kids = node.get("Children") or []
            val, text = node.get("Value") or "", (node.get("Text") or "")
            if not kids and val:
                n = _num(val)
                low = text.lower()
                if n is not None:
                    if val.endswith("RPM") and n > 0:
                        found["fans"].append({"name": text[:40], "rpm": round(n)})
                    elif val.endswith("MHz") and kind == "cpu" and "core" in low and "bus" not in low:
                        found["cpu_clocks"].append(n)
                    elif val.endswith("MHz") and kind == "gpu" and "core" in low and found["gpu_clock"] is None:
                        found["gpu_clock"] = n
                    elif val.endswith(" W") and kind == "cpu" and "package" in low and found["cpu_power"] is None:
                        found["cpu_power"] = n
                    elif val.endswith(" W") and kind == "gpu" and found["gpu_power"] is None and ("package" in low or "total" in low or "power" in low):
                        found["gpu_power"] = n
            for c in kids:
                walk(c, kind)
        walk(data, None)
        cl = found.pop("cpu_clocks")
        found["cpu_clock"] = sum(cl) / len(cl) if cl else None
        found["fans"] = found["fans"][:12]
        return found

    # ================= komutlar =================
    def execute(self, name, params):
        if name.split(".")[0] in ("audio", "display", "mode", "profile", "voicemeeter", "power", "app") and \
                name not in ("display.confirm",) and not self._on_console():
            raise CommandFailed("Bu Windows oturumu şu an ekranda değil; komut çalıştırılmadı")
        fn = getattr(self, "cmd_" + name.replace(".", "_"), None)
        if not fn:
            raise CommandFailed("Bu sürümde uygulanmadı: %s" % name)
        return fn(**params)

    # ---- ses ----
    def _svv(self, *args):
        from core.system import SVV, run, invalidate
        r = run([SVV] + list(args), timeout=15)
        invalidate()
        if r is None or r.returncode >= 0xC0000000:
            raise CommandFailed("SoundVolumeView cevap vermedi")

    def _audio_now(self):
        from core.system import invalidate
        invalidate()
        return self._audio_state()

    def cmd_audio_set_default(self, id):
        from core import audio, registry
        known = [d for dr in (audio.RENDER, audio.CAPTURE) for d in audio.list_devices(dr) if d["id"] == id]
        if not known:
            raise CommandFailed("Bu aygıt bulunamadı (takılı mı?)")
        registry.call("audio.set", {"id": id})
        st = self._audio_now()
        ok = any(d["id"] == id and d["default"] for d in st["outputs"] + st["inputs"])
        if not ok:
            raise CommandFailed("Aygıt seçildi ama Windows varsayılanı değişmedi", {"audio": st})
        return {"default": known[0]["name"]}

    def cmd_audio_volume(self, level, direction="out"):
        self._svv("/SetVolume", "DefaultRenderDevice" if direction == "out" else "DefaultCaptureDevice", str(level))
        cur = (self._audio_now().get(direction) or {})
        if cur.get("volume") is not None and abs(cur["volume"] - level) > 2:
            raise CommandFailed("Ses seviyesi doğrulanamadı (şu an %%%d)" % cur["volume"])
        return {"volume": cur.get("volume"), "verified": cur.get("volume") is not None}

    def cmd_audio_mute(self, on):
        self._svv("/Mute" if on else "/Unmute", "DefaultRenderDevice")
        cur = self._audio_now().get("out") or {}
        if cur.get("muted") is not None and cur["muted"] != on:
            raise CommandFailed("Sessiz durumu doğrulanamadı")
        return {"muted": cur.get("muted"), "verified": cur.get("muted") is not None}

    def cmd_audio_mic_mute(self, on):
        self._svv("/Mute" if on else "/Unmute", "DefaultCaptureDevice")
        cur = self._audio_now().get("in") or {}
        if cur.get("muted") is not None and cur["muted"] != on:
            raise CommandFailed("Mikrofon durumu doğrulanamadı")
        return {"muted": cur.get("muted"), "verified": cur.get("muted") is not None}

    def cmd_audio_app_volume(self, app, level):
        apps = [a["app"] for a in self._audio_state()["apps"]]
        if app not in apps:
            raise CommandFailed("Bu uygulamanın açık bir ses oturumu yok")
        self._svv("/SetVolume", app, str(level))
        return {"app": app, "volume": level}

    def _voicemeeter_files(self):
        import config
        from core.system import BASE
        names = set(p.get("voicemeeter") for p in config.PROFILES.values() if p.get("voicemeeter"))
        names |= set(self.cfg.get("voicemeeter") or [])
        return set(n for n in names if isinstance(n, str) and not os.path.isabs(n) and ".." not in n
                   and os.path.isfile(os.path.join(BASE, n)))

    def cmd_voicemeeter_load(self, name):
        from core import state, voicemeeter
        if name not in self._voicemeeter_files():
            raise CommandFailed("Bu Voicemeeter profili izinli listede yok")
        with state.lock:
            ok = voicemeeter.load(name)
        if not ok:
            raise CommandFailed("Voicemeeter ayarı yüklenemedi (Voicemeeter açık mı? kumanda.log)")
        return {"loaded": name}

    # ---- ekran ----
    def _snapshot(self):
        from core import display
        mons = display.list_monitors()
        return ([m["name"] for m in mons if m["active"]], next((m["name"] for m in mons if m["primary"]), None), mons)

    def _arm_rollback(self, prev_active, prev_primary):
        with self._pend_lock:
            if self._pending:
                self._pending["timer"].cancel()
                prev_active, prev_primary = self._pending["prev_active"], self._pending["prev_primary"]   # ilk düzene dön
            t = threading.Timer(ROLLBACK_SECONDS, self._auto_revert)
            t.daemon = True
            self._pending = {"prev_active": prev_active, "prev_primary": prev_primary, "timer": t,
                             "revert_at": time.time() + ROLLBACK_SECONDS}
            t.start()

    def _auto_revert(self):
        from core.system import log
        try:
            self.cmd_display_revert()
            log("merkez: ekran değişikliği onaylanmadı, eski düzene dönüldü")
        except Exception as e:
            log("merkez: ekran geri alma başarısız: %s" % e)

    def _verify_active(self, want_names, want_primary=None):
        from core.system import invalidate
        invalidate()
        active, primary, mons = self._snapshot()
        ok = set(active) == set(want_names) and (want_primary is None or primary == want_primary)
        return ok, {"active": [m["label"] for m in mons if m["active"]], "primary": primary}

    def cmd_display_only(self, name):
        from core import display, registry
        prev_active, prev_primary, mons = self._snapshot()
        m = next((x for x in mons if x["name"] == name), None)
        if not m:
            raise CommandFailed("Bu ekran bağlı değil")
        registry.call("screen.only", {"name": name})
        ok, now = self._verify_active([name])
        self._arm_rollback(prev_active, prev_primary)
        if not ok:
            raise CommandFailed("Ekran değişti ama sonuç beklenenden farklı; %d sn içinde geri alınacak" % ROLLBACK_SECONDS,
                                dict(now, needs_confirm=True, revert_in=ROLLBACK_SECONDS))
        return dict(now, needs_confirm=True, revert_in=ROLLBACK_SECONDS)

    def cmd_display_primary(self, name):
        from core import display, state
        from core.system import invalidate
        prev_active, prev_primary, mons = self._snapshot()
        if not any(x["name"] == name for x in mons):
            raise CommandFailed("Bu ekran bağlı değil")
        keys = sorted(set(prev_active) | {name})
        with state.lock:
            display.apply(keys, name)
        invalidate()
        ok, now = self._verify_active(keys, name)
        self._arm_rollback(prev_active, prev_primary)
        if not ok:
            raise CommandFailed("Ana ekran doğrulanamadı; %d sn içinde geri alınacak" % ROLLBACK_SECONDS, now)
        return dict(now, needs_confirm=True, revert_in=ROLLBACK_SECONDS)

    def cmd_display_all(self):
        from core import registry
        with self._pend_lock:
            if self._pending:
                self._pending["timer"].cancel()
                self._pending = None
        registry.call("screen.all", {})
        _, _, mons = self._snapshot()
        ok, now = self._verify_active([m["name"] for m in mons])
        if not ok:
            raise CommandFailed("Bütün ekranlar açılamadı", now)
        return now

    def cmd_display_confirm(self):
        with self._pend_lock:
            p, self._pending = self._pending, None
        if not p:
            return {"confirmed": False, "note": "Onay bekleyen ekran değişikliği yok"}
        p["timer"].cancel()
        return {"confirmed": True}

    def cmd_display_revert(self):
        from core import display, state
        from core.system import invalidate
        with self._pend_lock:
            p, self._pending = self._pending, None
        if not p:
            return {"reverted": False, "note": "Geri alınacak değişiklik yok"}
        p["timer"].cancel()
        with state.lock:
            display.apply(p["prev_active"] or "all", p["prev_primary"])
        invalidate()
        ok, now = self._verify_active(p["prev_active"])
        return dict(now, reverted=True, verified=ok)

    def cmd_display_sleep(self):
        # HWND_BROADCAST, WM_SYSCOMMAND, SC_MONITORPOWER, 2 = kapat. PostMessage: takılan pencere beklenmez.
        ctypes.windll.user32.PostMessageW(0xFFFF, 0x0112, 0xF170, 2)
        return {"sleep": True}

    # ---- mod / profil / tema ----
    def cmd_mode_apply(self, name):
        from core import local, registry
        from modules import modes
        profiles = local.profiles()
        if name not in profiles:
            raise CommandFailed("Bu mod tanımlı değil")
        registry.call("mode.apply", {"name": name})
        from core.system import invalidate
        invalidate()
        cur = modes.current()
        if cur != name:
            raise CommandFailed("Mod uygulandı ama sistem durumu beklenenle uyuşmuyor", {"current": cur})
        return {"mode": name, "title": profiles[name].get("title"), "verified": True}

    def cmd_profile_apply(self, profile):
        from core import audio, display, state, voicemeeter
        from core.system import invalidate, match
        p = profile
        checks = []
        with state.lock:
            if p.get("voicemeeter"):
                if p["voicemeeter"] not in self._voicemeeter_files():
                    raise CommandFailed("Voicemeeter profili izinli listede yok")
                checks.append({"item": "Voicemeeter", "ok": bool(voicemeeter.load(p["voicemeeter"]))})
            if p.get("monitors") and p["monitors"] != "keep":
                display.apply(p["monitors"], p.get("primary"))
            elif p.get("primary"):
                active = [m["name"] for m in display.list_monitors() if m["active"]]
                display.apply(sorted(set(active) | {p["primary"]}), p["primary"])
            changed = bool(p.get("monitors")) and p["monitors"] != "keep"
            if p.get("out"):
                audio.set_by_key(p["out"], audio.RENDER, wait=12 if changed else 0)
            if p.get("inp"):
                audio.set_by_key(p["inp"], audio.CAPTURE)
        invalidate()
        if p.get("volume") is not None:
            self._svv("/SetVolume", "DefaultRenderDevice", str(p["volume"]))
        if p.get("mic_muted") is not None:
            self._svv("/Mute" if p["mic_muted"] else "/Unmute", "DefaultCaptureDevice")
        if p.get("theme") is not None:
            self.cmd_theme_set(p["theme"] or None)
        if p.get("lighting") is not None:
            self.cmd_lighting_set(p["lighting"])
        # doğrulama
        invalidate()
        mons = display.list_monitors()
        if p.get("monitors") and p["monitors"] != "keep":
            want = set(m["name"] for m in mons) if p["monitors"] == "all" else \
                set(x["name"] for k in p["monitors"] for x in [display.find(k, mons)] if x)
            checks.append({"item": "Ekranlar", "ok": set(m["name"] for m in mons if m["active"]) == want})
        if p.get("primary"):
            pm = display.find(p["primary"], mons)
            checks.append({"item": "Ana ekran", "ok": bool(pm and pm["primary"])})
        st = self._audio_state()
        if p.get("out"):
            d = st.get("out") or {}
            checks.append({"item": "Ses çıkışı", "ok": bool(d) and match(p["out"], d.get("name", ""))})
        if p.get("inp"):
            d = st.get("in") or {}
            checks.append({"item": "Ses girişi", "ok": bool(d) and match(p["inp"], d.get("name", ""))})
        if p.get("volume") is not None:
            v = (st.get("out") or {}).get("volume")
            checks.append({"item": "Ses seviyesi", "ok": v is not None and abs(v - p["volume"]) <= 2})
        if p.get("mic_muted") is not None:
            checks.append({"item": "Mikrofon", "ok": (st.get("in") or {}).get("muted") == p["mic_muted"]})
        failed = [c["item"] for c in checks if not c["ok"]]
        if failed:
            raise CommandFailed("Doğrulanamayan: " + ", ".join(failed), {"checks": checks})
        return {"checks": checks}

    def cmd_theme_set(self, id=None):
        import config
        from core import registry
        if id not in (None, "") and id not in config.GAME_THEMES:
            raise CommandFailed("Bilinmeyen tema")
        registry.call("theme.set", {"id": id})
        return {"theme": id}

    def cmd_lighting_set(self, on):
        from core import registry
        from modules import lighting
        if bool(lighting._enabled) != on:
            registry.call("lighting.toggle", {})
        return {"on": bool(lighting._enabled)}

    # ---- medya ----
    def _media(self, action):
        from core import registry
        registry.call(action, {})
        time.sleep(0.4)
        from modules import media
        m = media.current()
        return {"playing": m["playing"], "title": m["title"]} if m else {"note": "Çalan medya görünmüyor"}

    def cmd_media_toggle(self):
        return self._media("media.toggle")

    def cmd_media_next(self):
        return self._media("media.next")

    def cmd_media_prev(self):
        return self._media("media.prev")

    # ---- uygulamalar ----
    def cmd_app_launch(self, id):
        app = self._apps().get(id)
        if not app:
            raise CommandFailed("Bu uygulama izinli listede yok")
        path = app.get("yol") or ""
        if not os.path.isabs(path) or not os.path.isfile(path):
            raise CommandFailed("Uygulama bulunamadı: %s" % os.path.basename(path))
        args = [str(a) for a in (app.get("argumanlar") or [])]
        subprocess.Popen([path] + args, cwd=os.path.dirname(path), close_fds=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return {"started": app.get("ad") or id}

    def cmd_app_close(self, id):
        from core import procs
        app = self._apps().get(id)
        exe = (app or {}).get("kapat")
        if not exe:
            raise CommandFailed("Bu uygulamanın kapatılması izinli değil")
        pids = [pid for pid, n in procs.processes().items() if n.lower() == exe.lower()]
        if not pids:
            return {"closed": 0, "note": "Uygulama zaten kapalı"}
        # /F yok: uygulamaya normal kapanma isteği gider (kaydedilmemiş iş varsa uygulama sorabilir)
        subprocess.run(["taskkill"] + sum((["/PID", str(p)] for p in pids), []), capture_output=True,
                       creationflags=CREATE_NO_WINDOW, timeout=10)
        time.sleep(2)
        left = [pid for pid, n in procs.processes().items() if n.lower() == exe.lower()]
        if left:
            raise CommandFailed("Kapatma isteği gönderildi ama uygulama hâlâ açık (kaydedilmemiş iş olabilir)")
        return {"closed": len(pids)}

    # ---- güç ----
    def cmd_power_lock(self):
        if not ctypes.windll.user32.LockWorkStation():
            raise CommandFailed("Bilgisayar kilitlenemedi")
        return {"locked": True}

    def _power(self, action, note):
        from core import registry
        registry.call(action, {})          # modules/power.py 1 sn gecikmeyle çalıştırır: sonuç önce merkeze ulaşır
        return {"scheduled": True, "note": note}

    def cmd_power_sleep(self):
        return self._power("power.sleep", "1 sn içinde uyku moduna geçiyor")

    def cmd_power_restart(self):
        return self._power("power.restart", "1 sn içinde yeniden başlıyor")

    def cmd_power_shutdown(self):
        return self._power("power.shutdown", "1 sn içinde kapanıyor")

    # ---- eklentiler ----
    def cmd_discord_mute(self):
        from core import registry
        return {"result": registry.call("discord.sustur", {})}

    def cmd_discord_deafen(self):
        from core import registry
        return {"result": registry.call("discord.sagir", {})}


# ================= yardımcılar =================
def _r(v):
    return round(v, 1) if isinstance(v, float) else v


def _short(e):
    return (str(e) or e.__class__.__name__)[:160]


def _os_name():
    import platform
    try:
        return ("Windows %s (build %s)" % (platform.release(), platform.version().split(".")[-1]))[:60]
    except Exception:
        return "Windows"


def _mac():
    n = uuid.getnode()
    if (n >> 40) & 1:                     # rastgele üretilmiş (multicast bitli) adres: gerçek değil
        return ""
    return ":".join("%02X" % ((n >> s) & 0xFF) for s in range(40, -1, -8))


def _lan_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return "127.0.0.1"


def _local_port():
    try:
        import config
        return int(config.PORT)
    except Exception:
        return 8765


def _disks():
    out = []
    if os.name != "nt":
        return out
    k = ctypes.windll.kernel32
    mask = k.GetLogicalDrives()
    for i in range(26):
        if mask & (1 << i):
            root = "%s:\\" % chr(65 + i)
            if k.GetDriveTypeW(root) == 3:          # DRIVE_FIXED
                try:
                    u = shutil.disk_usage(root)
                    out.append({"mount": root[:2], "total": u.total, "used": u.used})
                except OSError:
                    pass
    return out


def _window_pids():
    """Görünür, başlıklı üst düzey penceresi olan süreçler (başlıklar GÖNDERİLMEZ, sadece süreç kimliği)."""
    pids = set()
    if os.name != "nt":
        return pids
    from ctypes import wintypes
    u = ctypes.windll.user32
    proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def cb(hwnd, _):
        if u.IsWindowVisible(hwnd) and u.GetWindowTextLengthW(hwnd) > 0 and not u.GetWindow(hwnd, 4):   # GW_OWNER
            pid = wintypes.DWORD()
            u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            pids.add(pid.value)
        return True
    u.EnumWindows(proto(cb), 0)
    return pids
