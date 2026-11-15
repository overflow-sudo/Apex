"""Uçtan uca: SoundVolumeView ve MultiMonitorTool takılınca tam /api/ui (durum etiketleri + mod algılama) kısa sürmeli.

Gerçek modes/sound/wizard modülleri yüklenir, araçlar sahte read_csv ile değiştirilir (CLAUDE.md "Test").
Çalıştırma:  python -m unittest discover -s tests -v
"""
import os, sys, time, unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import audio, display, registry, system  # noqa: E402
import modules.modes, modules.sound, modules.wizard  # noqa: E402,F401  (sekme + durum etiketlerini kaydeder)

SES = [{"Type": "Device", "Direction": d, "Default": d, "Name": n, "Device Name": n, "Device State": "Active",
        "Command-Line Friendly ID": n, "Item ID": n} for d, n in (("Render", "HyperX"), ("Capture", "Mikrofon"))]
EKRAN = [{"Name": r"\\.\DISPLAY1", "Monitor Name": "EI242QR P", "Active": "Yes", "Primary": "Yes", "Disconnected": "No"}]

durum = {"takili": False, "sayi": 0}


def sahte(veri):
    def read_csv(tool, flag="/scomma"):
        durum["sayi"] += 1
        if durum["takili"]:
            time.sleep(1.0)                 # gerçekte 30 sn zaman aşımı
            raise RuntimeError("%s cevap vermedi" % os.path.basename(tool))
        return [dict(r) for r in veri]
    return read_csv


class UiTakilmaTest(unittest.TestCase):
    def setUp(self):
        self._eski = (audio.read_csv, display.read_csv, system.WAIT, display.local.put)
        audio.read_csv, display.read_csv = sahte(SES), sahte(EKRAN)
        display.local.put = lambda *a: None   # gerçek yerel/bu_pc.json'a yazma
        system.WAIT = 0.4
        durum.update(takili=False, sayi=0)
        system.invalidate()

    def tearDown(self):
        audio.read_csv, display.read_csv, system.WAIT, display.local.put = self._eski
        durum["takili"] = False
        time.sleep(1.1)                       # arka plandaki sahte okumalar bitsin

    def test_araclar_takilinca_ui_kisa_surer(self):
        ilk = registry.ui("modes")
        self.assertIn("Çıkış · HyperX", ilk["status"])
        durum.update(takili=True, sayi=0)
        system.invalidate()                   # bir eylem (müzik komutu, mod...) sonrası
        t0 = time.time()
        for _ in range(3):                    # telefon art arda yokluyor
            data = registry.ui("modes")
        sure = time.time() - t0
        self.assertLess(sure, 2 * system.WAIT + 0.5, "3 tam /api/ui %.1f sn sürdü" % sure)
        self.assertIn("Çıkış · HyperX", data["status"])   # son iyi değer gösterilmeye devam eder
        self.assertLessEqual(durum["sayi"], 2)             # her araç için tek okuma

    def test_sistem_disi_eylem_onbellegi_eskitmez(self):
        registry.ui("modes")
        n = durum["sayi"]
        registry.ACTIONS["test.muzik"] = lambda: "ok"
        registry.SISTEM_DISI.add("test.muzik")
        try:
            registry.call("test.muzik", {})
            registry.ui("modes")
            self.assertEqual(durum["sayi"], n)  # araçlar yeniden çalışmadı
        finally:
            registry.ACTIONS.pop("test.muzik")
            registry.SISTEM_DISI.discard("test.muzik")


if __name__ == "__main__":
    unittest.main()
