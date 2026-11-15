"""core.system.cached testleri: araç (SoundVolumeView/MultiMonitorTool) takılınca /api/ui uzun süre beklememeli.

Çalıştırma (proje kökünde):  python -m unittest discover -s tests -v
2026-11-15 hatası: her eylemden sonra invalidate() önbelleği boşaltıyordu; araç takılınca her durum etiketi ve her
modun _matches() çağrısı ayrı ayrı 30 sn bekliyordu → tek /api/ui 300+ sn, iş parçacıkları birikti ("can't start new thread").
"""
import os, sys, threading, time, unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import system  # noqa: E402


class Arac:
    """Sahte NirSoft aracı: gecikme ve hata ayarlanabilir, kaç kez çalıştığını sayar."""
    def __init__(self):
        self.gecikme = 0.0
        self.hata = False
        self.deger = "v1"
        self.sayi = 0
        self.kilit = threading.Lock()

    def __call__(self):
        with self.kilit:
            self.sayi += 1
        time.sleep(self.gecikme)
        if self.hata:
            raise RuntimeError("araç cevap vermedi")
        return self.deger


class CachedTest(unittest.TestCase):
    def setUp(self):
        self._eski = (system.WAIT, system.RETRY)
        system.WAIT, system.RETRY = 0.3, 1.0
        self.arac = Arac()
        # her testte yeni anahtar: önbellek modül düzeyinde
        arac = self.arac

        def oku():
            return arac()
        oku.__name__ = self.id()                    # önbellek anahtarı (modül, ad): her test ayrı
        self.oku = system.cached(ttl=0.2, max_stale=5.0)(oku)
        system.invalidate()

    def tearDown(self):
        system.WAIT, system.RETRY = self._eski
        self.arac.gecikme = 0
        time.sleep(0.05)

    def test_normal_okuma_ve_ttl(self):
        self.assertEqual(self.oku(), "v1")
        self.assertEqual(self.oku(), "v1")
        self.assertEqual(self.arac.sayi, 1)          # ttl içinde araç tekrar çalışmaz

    def test_invalidate_sonrasi_taze_deger(self):
        self.oku()
        self.arac.deger = "v2"
        system.invalidate()
        self.assertEqual(self.oku(), "v2")          # araç hızlıysa eylemden sonra taze değer beklenir

    def test_arac_takilinca_istek_kisa_surer(self):
        self.oku()
        self.arac.gecikme = 0.5                     # araç takıldı: gerçekte 30 sn zaman aşımı, sonra hata
        self.arac.hata = True
        system.invalidate()                        # bir eylem (örn. müzik sesi) önbelleği geçersiz kıldı
        t0 = time.time()
        sonuclar = [self.oku() for _ in range(11)]  # bir /api/ui: durum etiketleri + 3 modun _matches()'ı
        sure = time.time() - t0
        self.assertEqual(sonuclar, ["v1"] * 11)     # son iyi değer
        self.assertLess(sure, system.WAIT + 0.3, "tek istek %.1f sn sürdü" % sure)
        self.assertEqual(self.arac.sayi, 2)          # takılı araç için tek okuma

    def test_soguk_baslangicta_hata_tekrar_denenmez(self):
        self.arac.hata = True
        with self.assertRaises(RuntimeError):
            self.oku()
        t0 = time.time()
        for _ in range(10):
            with self.assertRaises(RuntimeError):
                self.oku()
        self.assertLess(time.time() - t0, 0.1)      # az önce başarısız oldu: hemen hata, bekleme yok
        self.assertEqual(self.arac.sayi, 1)
        time.sleep(system.RETRY + 0.05)
        self.arac.hata = False
        self.assertEqual(self.oku(), "v1")          # RETRY sonra tekrar denenir

    def test_soguk_baslangicta_takili_arac_beklemeyi_sinirlar(self):
        self.arac.gecikme = 2.0
        t0 = time.time()
        for _ in range(5):
            with self.assertRaises(RuntimeError):
                self.oku()
        self.assertLess(time.time() - t0, system.WAIT + 0.3)   # hepsi aynı okumayı bekler, sıra sıra değil
        self.assertEqual(self.arac.sayi, 1)

    def test_bayat_deger_arka_planda_yenilenir(self):
        self.oku()
        time.sleep(0.25)                            # ttl doldu, max_stale dolmadı
        self.arac.deger = "v2"
        self.arac.gecikme = 0.5
        t0 = time.time()
        self.assertEqual(self.oku(), "v1")          # beklemeden eski değer
        self.assertLess(time.time() - t0, 0.1)
        time.sleep(0.7)
        self.assertEqual(self.oku(), "v2")

    def test_eszamanli_istekler_tek_okuma(self):
        self.arac.gecikme = 0.2
        ths = [threading.Thread(target=self.oku) for _ in range(8)]
        for t in ths:
            t.start()
        for t in ths:
            t.join()
        self.assertEqual(self.arac.sayi, 1)


if __name__ == "__main__":
    unittest.main()
