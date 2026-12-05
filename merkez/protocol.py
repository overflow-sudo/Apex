"""
Ajan protokolü (sürüm 1) — sunucu ve ajan bu dosyayı birlikte kullanır. Python 3.8 uyumlu, sadece stdlib.

Her mesaj tek bir JSON nesnesidir: {"type": <MESSAGE_TYPES>, ...}. Ayrıntılar: docs/AGENT_PROTOCOL.md

Komut kataloğu (COMMANDS) komutların TEK beyaz listesidir:
  - sunucu sadece burada olan ve ajanın 'capabilities' ile bildirdiği komutları gönderir,
  - ajan sadece burada olan komutları çalıştırır (adapter.py) ve parametreleri yeniden doğrular.
Yeni bir komut eklemek = buraya bir satır + merkez/agent/adapter.py'de bir fonksiyon.
"""
import re, time, uuid

PROTOCOL = 1
MAX_MESSAGE = 1024 * 1024           # 1 MB (kapak resmi dahil)

MESSAGE_TYPES = (
    "hello", "authenticate", "authenticated", "pair", "paired", "heartbeat", "capabilities", "device_state",
    "telemetry", "command", "command_ack", "command_result", "error", "config", "finance",
)

# Komut durumları (sunucu veritabanında tutulur)
PENDING, SENT, ACKNOWLEDGED, RUNNING, COMPLETED, FAILED, TIMEOUT, REJECTED = (
    "pending", "sent", "acknowledged", "running", "completed", "failed", "timeout", "rejected")
FINAL_STATES = (COMPLETED, FAILED, TIMEOUT, REJECTED)
STATE_LABELS = {PENDING: "Bekliyor", SENT: "Gönderildi", ACKNOWLEDGED: "Alındı", RUNNING: "Çalışıyor",
                COMPLETED: "Tamamlandı", FAILED: "Başarısız", TIMEOUT: "Zaman aşımı", REJECTED: "Reddedildi"}


class ProtocolError(ValueError):
    def __init__(self, code, message):
        ValueError.__init__(self, message)
        self.code = code
        self.message = message


# ---------------- parametre şemaları ----------------
# ("str", max_uzunluk) | ("int", min, max) | ("bool",) | ("enum", [değerler]) | ("id",) = [A-Za-z0-9_.:-]{1,64}
# ("profile",) = özel profil sözlüğü (aşağıda)
_ID = re.compile(r"^[A-Za-z0-9_.:\- ]{1,64}$")

# risk: "safe" (medya, tema), "system" (ekran/ses/mod: state.lock altında), "power" (güç)
# confirm: panelde kullanıcı onayı zorunlu (sunucu 'confirm': true olmadan göndermez)
# timeout: sonuç için en fazla bekleme (sn). Süre dolunca komut Timeout olur, yeniden gönderilmez.
COMMANDS = {
    # --- ses ---
    "audio.set_default": {"title": "Varsayılan ses aygıtı", "params": {"id": ("str", 400)}, "risk": "system", "timeout": 20},
    "audio.volume": {"title": "Ses seviyesi", "params": {"level": ("int", 0, 100), "direction": ("enum", ["out", "in"])},
                     "optional": ["direction"], "risk": "safe", "timeout": 10},
    "audio.mute": {"title": "Sesi kapat/aç", "params": {"on": ("bool",)}, "risk": "safe", "timeout": 10},
    "audio.mic_mute": {"title": "Mikrofonu kapat/aç", "params": {"on": ("bool",)}, "risk": "safe", "timeout": 10},
    "audio.app_volume": {"title": "Uygulama ses seviyesi", "params": {"app": ("str", 260), "level": ("int", 0, 100)},
                         "risk": "safe", "timeout": 10},
    "voicemeeter.load": {"title": "Voicemeeter profili", "params": {"name": ("str", 120)}, "risk": "system", "timeout": 40},
    # --- ekran ---
    "display.only": {"title": "Tek ekrana geç", "params": {"name": ("str", 120)}, "risk": "system", "timeout": 40},
    "display.all": {"title": "Bütün ekranları aç", "params": {}, "risk": "system", "timeout": 40},
    "display.primary": {"title": "Ana ekran", "params": {"name": ("str", 120)}, "risk": "system", "timeout": 40},
    "display.confirm": {"title": "Ekran değişikliğini onayla", "params": {}, "risk": "safe", "timeout": 10},
    "display.revert": {"title": "Ekran değişikliğini geri al", "params": {}, "risk": "system", "timeout": 40},
    "display.sleep": {"title": "Ekranları uyut", "params": {}, "risk": "safe", "timeout": 10},
    # --- modlar ve profiller ---
    "mode.apply": {"title": "Mod uygula", "params": {"name": ("id",)}, "risk": "system", "timeout": 90},
    "profile.apply": {"title": "Özel profil uygula", "params": {"profile": ("profile",)}, "risk": "system", "timeout": 120},
    "theme.set": {"title": "Tema", "params": {"id": ("str", 64)}, "optional": ["id"], "risk": "safe", "timeout": 10},
    "lighting.set": {"title": "Klavye ışığı", "params": {"on": ("bool",)}, "risk": "safe", "timeout": 10},
    # --- medya ---
    "media.toggle": {"title": "Oynat / duraklat", "params": {}, "risk": "safe", "timeout": 10},
    "media.next": {"title": "Sonraki", "params": {}, "risk": "safe", "timeout": 10},
    "media.prev": {"title": "Önceki", "params": {}, "risk": "safe", "timeout": 10},
    # --- uygulamalar (sadece PC'deki config.MERKEZ["uygulamalar"] beyaz listesi) ---
    "app.launch": {"title": "Uygulama başlat", "params": {"id": ("id",)}, "risk": "safe", "timeout": 20},
    "app.close": {"title": "Uygulama kapat", "params": {"id": ("id",)}, "risk": "system", "timeout": 20, "confirm": True},
    # --- güç ---
    "power.lock": {"title": "Bilgisayarı kilitle", "params": {}, "risk": "power", "timeout": 10},
    "power.sleep": {"title": "Uyku modu", "params": {}, "risk": "power", "timeout": 15, "confirm": True},
    "power.restart": {"title": "Yeniden başlat", "params": {}, "risk": "power", "timeout": 15, "confirm": True},
    "power.shutdown": {"title": "Bilgisayarı kapat", "params": {}, "risk": "power", "timeout": 15, "confirm": True},
    # --- eklentiler (ajan, eklenti yüklüyse bildirir) ---
    "discord.mute": {"title": "Discord mikrofonu", "params": {}, "risk": "safe", "timeout": 10},
    "discord.deafen": {"title": "Discord kulaklığı", "params": {}, "risk": "safe", "timeout": 10},
}

# Sunucunun kendisinin çalıştırdığı komutlar (cihaz çevrimdışıyken de)
SERVER_COMMANDS = {
    "power.wake": {"title": "Wake-on-LAN ile aç", "params": {}, "risk": "power", "timeout": 5},
}

PROFILE_FIELDS = {
    # özel profil: hepsi isteğe bağlı; olmayan alan = "değiştirme"
    "monitors": "list|keep|all", "primary": ("str", 120), "out": ("str", 400), "inp": ("str", 400),
    "volume": ("int", 0, 100), "mic_muted": ("bool",), "voicemeeter": ("str", 120), "theme": ("str", 64),
    "lighting": ("bool",),
}


def command_spec(name):
    return COMMANDS.get(name) or SERVER_COMMANDS.get(name)


def _check(kind, value, where):
    t = kind[0]
    if t == "str":
        if not isinstance(value, str) or not value or len(value) > kind[1] or "\x00" in value:
            raise ProtocolError("bad_param", "%s: metin olmalı (1-%d karakter)" % (where, kind[1]))
        return value
    if t == "int":
        if isinstance(value, bool) or not isinstance(value, int) or not kind[1] <= value <= kind[2]:
            raise ProtocolError("bad_param", "%s: %d-%d arası tam sayı olmalı" % (where, kind[1], kind[2]))
        return value
    if t == "bool":
        if not isinstance(value, bool):
            raise ProtocolError("bad_param", "%s: true/false olmalı" % where)
        return value
    if t == "enum":
        if value not in kind[1]:
            raise ProtocolError("bad_param", "%s: %s değerlerinden biri olmalı" % (where, ", ".join(kind[1])))
        return value
    if t == "id":
        if not isinstance(value, str) or not _ID.match(value):
            raise ProtocolError("bad_param", "%s: geçersiz kimlik" % where)
        return value
    if t == "profile":
        return validate_profile(value)
    raise ProtocolError("bad_param", "%s: bilinmeyen tip" % where)


def validate_profile(p):
    if not isinstance(p, dict):
        raise ProtocolError("bad_param", "profil sözlük olmalı")
    out = {}
    for k, v in p.items():
        if k in ("title", "id"):
            continue
        if k not in PROFILE_FIELDS:
            raise ProtocolError("bad_param", "profil: bilinmeyen alan %s" % k)
        if v is None:
            continue
        if k == "monitors":
            if v in ("keep", "all"):
                out[k] = v
            elif isinstance(v, list) and 0 < len(v) <= 8 and all(isinstance(x, str) and 0 < len(x) <= 120 for x in v):
                out[k] = list(v)
            else:
                raise ProtocolError("bad_param", "profil.monitors: 'keep', 'all' ya da ekran adları listesi")
        else:
            out[k] = _check(PROFILE_FIELDS[k], v, "profil." + k)
    if not out:
        raise ProtocolError("bad_param", "profil boş")
    return out


def validate_params(name, params):
    """Komut adı + parametreleri doğrular → temizlenmiş parametreler. Fazla ya da eksik parametre hatadır."""
    spec = command_spec(name)
    if not spec:
        raise ProtocolError("unknown_command", "bilinmeyen komut: %s" % name)
    params = params or {}
    if not isinstance(params, dict):
        raise ProtocolError("bad_param", "parametreler sözlük olmalı")
    extra = set(params) - set(spec["params"])
    if extra:
        raise ProtocolError("bad_param", "beklenmeyen parametre: %s" % ", ".join(sorted(extra)))
    out = {}
    optional = spec.get("optional", [])
    for key, kind in spec["params"].items():
        if key not in params or params[key] is None:
            if key in optional:
                continue
            raise ProtocolError("bad_param", "eksik parametre: %s" % key)
        out[key] = _check(kind, params[key], key)
    return out


def new_command(name, params, ttl=None, now=None):
    """Sunucu tarafı: gönderilecek komut mesajı. expires_at sonrası ajan komutu reddeder."""
    spec = command_spec(name)
    now = time.time() if now is None else now
    ttl = ttl if ttl is not None else 30
    return {"type": "command", "command_id": uuid.uuid4().hex, "name": name, "params": validate_params(name, params),
            "issued_at": round(now, 3), "expires_at": round(now + ttl, 3), "timeout": spec["timeout"]}


def check_message(msg):
    """Gelen ham mesajı temel olarak denetler (tip, boyut sınırları ws katmanında)."""
    if not isinstance(msg, dict) or msg.get("type") not in MESSAGE_TYPES:
        raise ProtocolError("bad_message", "geçersiz mesaj tipi")
    return msg
