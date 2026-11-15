"""
Masaüstü dock'u: fare PC ekranının en sağ kenarına (dikeyde orta bant) gelince sağdan bir panel açılır, kumandanın
sekmeleri telefondaki gibi gruplu listelenir (config.TAB_GROUPS); tıklanan sekme telefonda açılır
(modules/hotkeys /nav/stream akışı, olay {"id": sekme}). Telefonda açık sekme vurgulu (registry.CURRENT_TAB).
- Görünmez şerit yok: imleç konumu 80 ms'de bir okunur, en sağ kenarda 150 ms durunca açılır. Köşeler boş kalır
  (büyütülmüş pencerenin kapat düğmesi rahat tıklansın). Fare panelden uzaklaşınca kapanır.
- Tam ekran pencere (oyun, video) öndeyken açılmaz. Panel odak çalmaz (WS_EX_NOACTIVATE), görev çubuğunda görünmez.
- tkinter (stdlib) kendi iş parçacığında; bütün tk çağrıları o iş parçacığında. config.DOCK = False kapatır.
"""
import ctypes, threading
import config
from core import registry
from core.procs import IS_WIN
from core.registry import on_start
from core.system import log

# web/style.css'teki tema renkleriyle aynı (tk CSS değişkeni okuyamıyor)
BG, PANEL, PANEL2, FG, DIM, ON_AC = "#000000", "#18181a", "#232326", "#f2f2f2", "#8e8e93", "#000000"
WIDTH = 230              # px (96 dpi; ekran ölçeğine göre büyür)
POLL = 80                # ms: imleç kontrolü
OPEN_MS, CLOSE_MS = 150, 400
BAND = (0.2, 0.8)        # kenarın dikeyde hangi bölümü açar (köşeler boş)

if IS_WIN:
    import ctypes.wintypes as W

    class _MI(ctypes.Structure):
        _fields_ = [("cbSize", W.DWORD), ("rcMonitor", W.RECT), ("rcWork", W.RECT), ("dwFlags", W.DWORD)]

    u32 = ctypes.WinDLL("user32")          # kendi örneği: diğer modüllerin argtypes ayarlarına karışmasın
    for _n in ("GetForegroundWindow", "GetShellWindow", "GetDesktopWindow", "GetParent"):
        getattr(u32, _n).restype = W.HWND
    u32.GetParent.argtypes = [W.HWND]
    u32.MonitorFromWindow.restype = W.HANDLE
    u32.MonitorFromWindow.argtypes = [W.HWND, W.DWORD]
    u32.GetMonitorInfoW.argtypes = [W.HANDLE, ctypes.POINTER(_MI)]
    u32.GetWindowRect.argtypes = [W.HWND, ctypes.POINTER(W.RECT)]
    u32.GetClassNameW.argtypes = [W.HWND, W.LPWSTR, ctypes.c_int]
    _LONGPTR = ctypes.c_ssize_t
    u32.GetWindowLongPtrW.restype = _LONGPTR
    u32.GetWindowLongPtrW.argtypes = [W.HWND, ctypes.c_int]
    u32.SetWindowLongPtrW.restype = _LONGPTR
    u32.SetWindowLongPtrW.argtypes = [W.HWND, ctypes.c_int, _LONGPTR]
    _ENUM = ctypes.WINFUNCTYPE(ctypes.c_int, W.HANDLE, W.HDC, ctypes.POINTER(W.RECT), W.LPARAM)


def _edge():
    """En sağdaki ekran → (ekran dikdörtgeni, çalışma alanı)."""
    found = []

    def cb(h, hdc, r, lp):
        mi = _MI()
        mi.cbSize = ctypes.sizeof(_MI)
        if u32.GetMonitorInfoW(h, ctypes.byref(mi)):
            found.append((mi.rcMonitor, mi.rcWork))
        return 1
    u32.EnumDisplayMonitors(None, None, _ENUM(cb), 0)
    return max(found, key=lambda m: m[0].right) if found else None


def _fullscreen():
    """Öndeki pencere ekranını tamamen kaplıyor mu (oyun, tam ekran video)? Masaüstünün kendisi sayılmaz."""
    h = u32.GetForegroundWindow()
    if not h or h in (u32.GetShellWindow(), u32.GetDesktopWindow()):
        return False
    cls = ctypes.create_unicode_buffer(64)
    u32.GetClassNameW(h, cls, 64)
    if cls.value in ("Progman", "WorkerW"):
        return False
    r = W.RECT()
    mi = _MI()
    mi.cbSize = ctypes.sizeof(_MI)
    if not u32.GetWindowRect(h, ctypes.byref(r)) or not u32.GetMonitorInfoW(u32.MonitorFromWindow(h, 2), ctypes.byref(mi)):
        return False
    m = mi.rcMonitor
    return r.left <= m.left and r.top <= m.top and r.right >= m.right and r.bottom >= m.bottom


def _items():
    """Telefondaki ray gibi: [(grup başlığı ya da None, [sekme, ...])]. Grupta tek sekme kalırsa başlıksız."""
    by_tab = {}
    for g in getattr(config, "TAB_GROUPS", []):
        for tid in g.get("tabs", []):
            by_tab[tid] = g
    out, seen = [], {}
    for t in registry.visible_tabs():
        g = by_tab.get(t["id"])
        if not g:
            out.append([None, [t]])
            continue
        if g["id"] not in seen:
            seen[g["id"]] = [g["title"], []]
            out.append(seen[g["id"]])
        seen[g["id"]][1].append(t)
    return [[title if len(tabs) > 1 else None, tabs] for title, tabs in out]


def _accent():
    try:
        from modules import games
        t = games.current()
        return (t or {}).get("accent") or FG
    except Exception:
        return FG


class Dock:
    def __init__(self):
        import tkinter as tk
        self.tk = tk
        r = self.root = tk.Tk()
        r.withdraw()
        r.overrideredirect(True)
        r.attributes("-topmost", True)
        r.attributes("-alpha", 0.0)
        r.configure(bg=PANEL)
        self.s = r.winfo_fpixels("1i") / 96.0          # ekran ölçeği (125 %, 150 % ...)
        r.update_idletasks()
        self.hwnd = u32.GetParent(r.winfo_id()) or r.winfo_id()
        ex = u32.GetWindowLongPtrW(self.hwnd, -20)     # GWL_EXSTYLE
        u32.SetWindowLongPtrW(self.hwnd, -20, ex | 0x08000000 | 0x80)   # NOACTIVATE | TOOLWINDOW
        try:                                            # Windows 11: yuvarlak köşe
            ctypes.windll.dwmapi.DwmSetWindowAttribute(W.HWND(self.hwnd), 33, ctypes.byref(ctypes.c_int(2)), 4)
        except Exception:
            pass
        self.shown = False
        self.dwell = self.away = 0
        self.geo, self.geo_age = None, 0
        self.rows = {}
        self.shown_tab = None
        self.err = False
        r.after(POLL, self.tick)

    def px(self, v):
        return int(round(v * self.s))

    # ---------- çizim ----------
    def build(self):
        tk, r = self.tk, self.root
        for w in r.winfo_children():
            w.destroy()
        self.rows = {}
        box = tk.Frame(r, bg=PANEL, padx=self.px(8), pady=self.px(10))
        box.pack(fill="both", expand=True)
        tk.Label(box, text="Kumanda", bg=PANEL, fg=DIM, font=("Segoe UI", 9), anchor="w",
                 padx=self.px(10)).pack(fill="x", pady=(0, self.px(4)))
        for i, (title, tabs) in enumerate(_items()):
            if title:
                tk.Label(box, text=title, bg=PANEL, fg=DIM, font=("Segoe UI", 9), anchor="w",
                         padx=self.px(10)).pack(fill="x", pady=(self.px(8 if i else 2), self.px(2)))
            elif i:
                tk.Frame(box, bg=PANEL, height=self.px(6)).pack(fill="x")
            for t in tabs:
                row = tk.Label(box, text=t["title"], font=("Segoe UI", 11), anchor="w", cursor="hand2",
                               padx=self.px(12), pady=self.px(6))
                row.pack(fill="x", pady=self.px(1))
                row.bind("<Button-1>", lambda e, tid=t["id"]: self.pick(tid))
                row.bind("<Enter>", lambda e, tid=t["id"]: self.paint(tid, hover=True))
                row.bind("<Leave>", lambda e, tid=t["id"]: self.paint(tid))
                self.rows[t["id"]] = row
        self.shown_tab = registry.CURRENT_TAB
        self.ac = _accent()
        for tid in self.rows:
            self.paint(tid)

    def paint(self, tid, hover=False):
        row = self.rows.get(tid)
        if not row:
            return
        if tid == self.shown_tab:
            row.configure(bg=self.ac, fg=ON_AC)
        else:
            row.configure(bg=PANEL2 if hover else PANEL, fg=FG)

    def pick(self, tid):
        from modules import hotkeys
        hotkeys._push({"id": tid})
        self.shown_tab = tid
        for k in self.rows:
            self.paint(k)
        self.root.after(220, self.hide)

    # ---------- aç / kapa ----------
    def show(self, y):
        mon, work = self.geo
        self.build()
        r = self.root
        r.update_idletasks()
        w, h = self.px(WIDTH), r.winfo_reqheight()
        y = max(work.top + self.px(8), min(y - h // 2, work.bottom - h - self.px(8)))
        self.x = mon.right - w - self.px(8)
        self.rect = (self.x, y, w, h)
        r.geometry("%dx%d+%d+%d" % (w, h, self.x + self.px(24), y))
        r.deiconify()
        r.attributes("-topmost", True)
        self.shown = True
        self.away = 0
        self.anim(0)

    def anim(self, i):
        """Sağdan kayarak ve solarak gelir (~120 ms)."""
        if not self.shown:
            return
        n = 6
        k = (i + 1) / float(n)
        x, y, w, h = self.rect
        self.root.geometry("%dx%d+%d+%d" % (w, h, x + int(self.px(24) * (1 - k) ** 2), y))
        self.root.attributes("-alpha", 0.97 * k)
        if i + 1 < n:
            self.root.after(20, self.anim, i + 1)

    def hide(self):
        if not self.shown:
            return
        self.shown = False
        self.root.attributes("-alpha", 0.0)
        self.root.withdraw()

    # ---------- imleç ----------
    def tick(self):
        try:
            self.step()
            self.err = False
        except Exception as e:
            if not self.err:
                log("dock hatası:", e)
                self.err = True
        self.root.after(POLL, self.tick)

    def step(self):
        pt = W.POINT()
        if not u32.GetCursorPos(ctypes.byref(pt)):       # kilit ekranı / başka oturum
            return
        self.geo_age += 1
        if self.geo is None or self.geo_age >= 25:       # 2 sn'de bir: mod değişince ekran düzeni değişir
            self.geo, self.geo_age = _edge(), 0
        if not self.geo:
            return
        mon, work = self.geo
        if not self.shown:
            hh = work.bottom - work.top
            at_edge = (mon.right - 2 <= pt.x < mon.right and mon.top <= pt.y < mon.bottom
                       and work.top + hh * BAND[0] <= pt.y <= work.top + hh * BAND[1])
            self.dwell = self.dwell + POLL if at_edge else 0
            if self.dwell >= OPEN_MS and not _fullscreen():
                self.dwell = 0
                self.show(pt.y)
            return
        x, y, w, h = self.rect
        m = self.px(16)
        inside = x - m <= pt.x <= mon.right and y - m <= pt.y <= y + h + m
        self.away = 0 if inside else self.away + POLL
        if self.away >= CLOSE_MS:
            self.hide()
        elif registry.CURRENT_TAB != self.shown_tab and registry.CURRENT_TAB in self.rows:
            self.shown_tab = registry.CURRENT_TAB       # telefonda sekme değişti (kısayol, dokunma)
            for k in self.rows:
                self.paint(k)


def _run():
    try:
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)   # yüksek DPI'da bulanık olmasın
        except Exception:
            pass
        Dock().root.mainloop()
    except Exception as e:
        log("dock başlatılamadı:", e)


@on_start
def start():
    if IS_WIN and getattr(config, "DOCK", True):
        threading.Thread(target=_run, name="dock", daemon=True).start()
