"""
Windows ajanı kurulum aracı (Merkez_Esle.bat çağırır). Yönetici izni GEREKMEZ, mevcut kullanıcı adına çalışır.

  python -m merkez.agent.pair            → sorularla eşleştir (anahtar, cihaz adı, otomatik bağlanma, yerel arayüz)
  python -m merkez.agent.pair --durum    → kayıtlı bağlantıyı göster ve test et
  python -m merkez.agent.pair --durdur   → merkeze bağlanmayı durdur (kayıt silinmez)
  python -m merkez.agent.pair --baslat   → tekrar bağlan
  python -m merkez.agent.pair --unut     → bu bilgisayarın merkez kaydını sil (yerel kumanda ayarlarına dokunmaz)

Yerel ayarlar (yerel/bu_pc.json, config.py) asla silinmez; sadece "merkez" anahtarı yazılır.
"""
import os, socket, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from merkez.agent.client import pair, parse_key, test_connection   # noqa: E402
from merkez.agent.store import Store                                # noqa: E402


def adapter():
    if os.name == "nt":
        from merkez.agent.windows import WindowsAdapter
        try:
            import config
            ayar = getattr(config, "MERKEZ", {}) or {}
        except Exception:
            ayar = {}
        return WindowsAdapter(ayar)
    from merkez.agent.mock import MockAdapter                       # Windows dışı: sadece geliştirme
    return MockAdapter()


def ask(q, default=None):
    s = input("  %s%s: " % (q, " [%s]" % default if default else "")).strip()
    return s or (default or "")


def yes(q, default=True):
    s = input("  %s [%s]: " % (q, "E/h" if default else "e/H")).strip().lower()
    return default if not s else s in ("e", "evet", "y", "yes")


def local_ui(value=None):
    """Yerel arayüz (telefondan http://PC:8765) tercihi. Kumanda yeniden başlayınca uygulanır."""
    try:
        from core import local
    except Exception:
        return None
    cur = dict(local.get("merkez") or {})
    if value is None:
        return cur.get("yerel_arayuz", True)
    cur["yerel_arayuz"] = bool(value)
    local.put("merkez", cur)
    return value


def durum(store):
    if not store.exists():
        print("  Bu bilgisayar merkeze eşleşmemiş.")
        return 1
    cfg = store.load()
    print("  Sunucu     : %s:%s" % (cfg["server_host"], cfg["server_port"]))
    print("  Cihaz      : %s (%s)" % (cfg.get("device_name") or "-", cfg["device_id"]))
    print("  Bağlantı   : %s" % ("DURDURULDU (Merkez_Esle.bat --baslat)" if store.paused() else "otomatik"))
    print("  Yerel arayüz: %s" % ("açık" if local_ui() is not False else "sadece bu bilgisayar (127.0.0.1)"))
    try:
        name = test_connection(store, adapter())
        print("  Test       : BAŞARILI, merkez bu cihazı '%s' olarak tanıyor" % name)
        return 0
    except Exception as e:
        print("  Test       : BAŞARISIZ · %s" % e)
        return 2


def main(argv):
    store = Store()
    if "--durum" in argv:
        return durum(store)
    if "--durdur" in argv:
        store.set_paused(True)
        print("  Merkeze bağlanma durduruldu. Kumanda yerelde çalışmaya devam eder.")
        return 0
    if "--baslat" in argv:
        store.set_paused(False)
        print("  Merkeze bağlanma açıldı (birkaç saniye içinde bağlanır).")
        return 0
    if "--unut" in argv:
        if yes("Bu bilgisayarın merkez kaydı silinsin mi? Panelden de 'Erişimi kaldır' yapmalısın", False):
            store.forget()
            print("  Silindi.")
        return 0

    print()
    print("  APEX CONTROL CENTER // cihaz eşleştirme")
    print("  ---------------------------------------")
    if store.exists():
        print("  Bu bilgisayar zaten eşleşmiş:")
        durum(store)
        if not yes("Yeniden eşleştirilsin mi? (eski kayıt değiştirilir)", False):
            return 0
    print("  Panelde Cihazlar > 'Kurulum anahtarı oluştur' ile aldığın anahtarı yapıştır.")
    key = ask("Kurulum anahtarı")
    try:
        host, port, _, _ = parse_key(key)
    except ValueError as e:
        print("  HATA: %s" % e)
        return 2
    name = ask("Cihaz adı", socket.gethostname())
    auto = yes("Oturum açınca merkeze otomatik bağlansın mı?", True)
    yerel = yes("Yerel arayüz telefondan da açılabilsin mi? (Hayır: sadece bu bilgisayardan, merkez üzerinden kullanılır)", True)
    print("  %s:%d adresine bağlanılıyor, sertifika parmak izi doğrulanıyor..." % (host, port))
    try:
        did, srv_name, fp = pair(store, adapter(), key, name=name)
    except Exception as e:
        print("  EŞLEŞTİRME BAŞARISIZ: %s" % e)
        return 2
    store.set_paused(not auto)
    local_ui(yerel)
    print("  Eşleşti: %s (%s)" % (srv_name or name, did))
    print("  Sunucu sertifikası: %s" % fp)
    print("  Bağlantı testi...")
    rc = durum(store)
    print()
    print("  Kumanda zaten çalışıyorsa en geç 10 sn içinde bağlanır. Yerel arayüz tercihi kumanda yeniden başlayınca uygulanır.")
    print("  Durdurmak için: Merkez_Durdur.bat · Kayıtlar: %%LOCALAPPDATA%%\\PC_Kumanda\\kumanda.log")
    return rc


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (KeyboardInterrupt, EOFError):
        print()
        sys.exit(1)
