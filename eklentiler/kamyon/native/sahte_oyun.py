"""Sahte ETS2: pck_telemetri.dll'i oyunun yaptığı gibi yükler, kanallara değer verir, olay yollar.
Sonra eklentinin okuyucusuyla (eklenti.Tele) aynı değerlerin geldiğini doğrular. Oyun açmadan C/Python düzen testi.
Kullanım: python sahte_oyun.py <eklenti.py> <dll>"""
import ctypes, importlib.util, json, sys
from ctypes import c_uint32, c_char_p, c_void_p, c_float, c_double, c_int32, c_uint64, POINTER, CFUNCTYPE

sys.path.insert(0, r"C:\Users\emir\Desktop\PC_Kumanda")
spec = importlib.util.spec_from_file_location("kamyon", sys.argv[1]); K = importlib.util.module_from_spec(spec); spec.loader.exec_module(K)


class DPlacement(ctypes.Structure):
    _fields_ = [("x", c_double), ("y", c_double), ("z", c_double), ("heading", c_float), ("pitch", c_float), ("roll", c_float), ("_p", c_float)]


class Union(ctypes.Union):
    _fields_ = [("b", ctypes.c_uint8), ("s32", c_int32), ("u32", c_uint32), ("u64", c_uint64), ("f", c_float),
                ("d", c_double), ("dp", DPlacement), ("s", c_char_p)]


class Value(ctypes.Structure):
    _fields_ = [("type", c_uint32), ("_pad", c_uint32), ("u", Union)]


class Named(ctypes.Structure):
    _fields_ = [("name", c_char_p), ("index", c_uint32), ("_pad", c_uint32), ("value", Value)]


assert ctypes.sizeof(Value) == 48 and ctypes.sizeof(Named) == 64

LOG = CFUNCTYPE(None, c_uint32, c_char_p)
EVCB = CFUNCTYPE(None, c_uint32, c_void_p, c_void_p)
CHCB = CFUNCTYPE(None, c_char_p, c_uint32, POINTER(Value), c_void_p)
REGEV = CFUNCTYPE(c_uint32, c_uint32, EVCB, c_void_p)
UNEV = CFUNCTYPE(c_uint32, c_uint32)
REGCH = CFUNCTYPE(c_uint32, c_char_p, c_uint32, c_uint32, c_uint32, CHCB, c_void_p)
UNCH = CFUNCTYPE(c_uint32, c_char_p, c_uint32, c_uint32)


class Params(ctypes.Structure):
    _fields_ = [("game_name", c_char_p), ("game_id", c_char_p), ("game_version", c_uint32), ("_pad", c_uint32),
                ("log", LOG), ("register_for_event", REGEV), ("unregister_from_event", UNEV),
                ("register_for_channel", REGCH), ("unregister_from_channel", UNCH)]


assert ctypes.sizeof(Params) == 64
olaylar, kanallar, loglar = {}, {}, []
p = Params(b"Euro Truck Simulator 2", b"eut2", 0x00010012, 0,
           LOG(lambda t, m: loglar.append(m.decode())),
           REGEV(lambda e, cb, ctx: olaylar.__setitem__(e, (cb, ctx)) or 0), UNEV(lambda e: 0),
           REGCH(lambda n, i, t, f, cb, ctx: kanallar.__setitem__(n.decode(), (t, cb, ctx)) or 0), UNCH(lambda n, i, t: 0))
dll = ctypes.WinDLL(sys.argv[2])
dll.scs_telemetry_init.argtypes = [c_uint32, c_void_p]
sonuc = dll.scs_telemetry_init(0x00010001, ctypes.byref(p))
print("init:", sonuc, "| log:", loglar, "| %d kanal, olaylar %s" % (len(kanallar), sorted(olaylar)))


def kanal(ad, **deger):
    t, cb, ctx = kanallar[ad]
    v = Value(t)
    for k, x in deger.items():
        setattr(v.u, k, x)
    cb(ad.encode(), 0xFFFFFFFF, ctypes.byref(v), ctx)


def nv(ad, tur, **deger):
    n = Named(ad.encode(), 0xFFFFFFFF, 0, Value(tur))
    for k, x in deger.items():
        setattr(n.value.u, k, x)
    return n


tutucu = []


def olay(e, id_, ozellikler):
    dizi = (Named * (len(ozellikler) + 1))(*ozellikler)       # son öğe boş (name=NULL) → liste sonu
    tutucu.append(dizi)
    bilgi = (c_void_p * 2)(ctypes.cast(c_char_p(id_.encode()), c_void_p), ctypes.cast(dizi, c_void_p))
    tutucu.append(bilgi)
    cb, ctx = olaylar[e]
    cb(e, ctypes.cast(bilgi, c_void_p), ctx)


STR, U32, U64, F, B, S64 = 12, 3, 4, 5, 1, 13
olay(5, "truck", [nv("brand", STR, s=b"Scania"), nv("name", STR, s=b"S"), nv("fuel.capacity", F, f=800.0),
                   nv("rpm.limit", F, f=2500.0), nv("gears.forward", U32, u32=12)])
olay(5, "job", [nv("cargo", STR, s="Elektronik".encode()), nv("source.city", STR, s="İstanbul".encode()),
                 nv("destination.city", STR, s=b"Berlin"), nv("destination.company", STR, s=b"Tradeaux"),
                 nv("income", U64, u64=24500), nv("delivery.time", U32, u32=3000), nv("cargo.mass", F, f=18000.0),
                 nv("cargo.loaded", B, b=1)])
kanal("truck.speed", f=25.0)                        # 90 km/h
kanal("truck.navigation.speed.limit", f=22.222)     # 80 km/h
kanal("truck.engine.rpm", f=1450.0)
kanal("truck.displayed.gear", s32=11)
kanal("truck.fuel.amount", f=200.0)
kanal("truck.fuel.range", f=430.0)
kanal("truck.navigation.distance", f=123400.0)
kanal("truck.navigation.time", f=5400.0)
kanal("truck.wear.chassis", f=0.12)
kanal("game.time", u32=2000)
kanal("rest.stop", s32=310)
kanal("truck.brake.parking", b=1)
kanal("truck.light.beam.low", b=1)
kanal("truck.world.placement", dp=DPlacement(1000.5, 50, -2000.25, 0.25, 0, 0, 0))
for e in (4, 2, 2):                                 # started, frame_end x2
    olaylar[e][0](e, None, olaylar[e][1])
olay(6, "player.fined", [nv("fine.offence", STR, s=b"speeding"), nv("fine.amount", S64, u64=350)])

t = K._oku()
d = K._ozet(t)
print("okunan:", json.dumps({k: d[k] for k in ("oyun", "sayac", "duraklatildi", "x", "z", "yon", "hiz", "vites", "devir_siniri",
                                                "yakit_kap", "hedef_sehir", "kaynak_sehir", "gelir", "teslim_zamani", "olay")}, ensure_ascii=False))
print("bayraklar:", [k for k, v in d["bayraklar"].items() if v])
beklenen = dict(oyun=1, sayac=2, duraklatildi=0, x=1000.5, z=-2000.25, vites=11, gelir=24500, teslim_zamani=3000,
                kaynak_sehir="İstanbul", hedef_sehir="Berlin", olay="player.fined;fine.offence=speeding;fine.amount=350")
hatalar = [(k, d[k], v) for k, v in beklenen.items() if d[k] != v]
hatalar += [("hiz", d["hiz"], 25.0)] if abs(d["hiz"] - 25.0) > 1e-4 else []
hatalar += [("bayrak", d["bayraklar"], "park+kisa+is_var+yuk_yuklu")] if [k for k, v in d["bayraklar"].items() if v] != ["park", "kisa", "is_var", "yuk_yuklu"] else []
print("HATALAR:", hatalar or "yok")
K._d.update(oyun="eurotrucks2.exe", veri=d, canli=True, olay=K._metin(t.olay), olay_ts=__import__("time").time())
print("view:", json.dumps(K.view(), ensure_ascii=False))
print("odak:", json.dumps(K.odak(), ensure_ascii=False))
if len(sys.argv) > 3:                                 # bellek açık kalsın (arayüz testi için)
    import time
    time.sleep(float(sys.argv[3]))
dll.scs_telemetry_shutdown()
print("kapanınca oyun =", K._oku().oyun if K._oku() else None)
