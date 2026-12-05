# Kamyon eklentisi (ETS2 / ATS) — notlar

Kamyon sekmesi (order 36, sadece `eurotrucks2.exe` / `amtrucks.exe` açıkken), iki sayfa:
- **Sayfa 1 — gösterge panosu** (`web/kamyon.js` → `kamyon_pano`, SVG): oyundaki gibi ibreli hız saati (0–140 km/h /
  0–90 mph, hız sınırı kırmızı, hız sabitleyici vurgu renginde işaret) ve devir saati (×100, kırmızı bölge `devir_siniri`'nin
  %90'ından, yeşil ekonomi bandı %40–62), ortada hız sınırı tabelası + vites + sabitleyici, altta sinyal/el freni/far/yakıt
  lambaları, en altta menzil · iş özeti · kilometre. Değerler `@stream("/kamyon/canli")`'dan ~10 Hz gelir (değişmeyen kare
  yollanmaz), ibreler requestAnimationFrame ile yumuşar. Yoklama (1 sn) sadece akış yoksa kullanılır. Oyunun teması açıkken
  ibre vurgu rengi (ETS2: sarı).
- **Sayfa 2 — iş kartı**: kaynak → hedef, kalan yol/süre, teslim saati, gelir, hasar, mola, el freni/sinyal/far.
Odak adası: işte hedef şehir + kalan yol (öncelik 75); ceza / otoyol / teslimat / iptal olayı 20 sn (öncelik 85).
ATS'de mph, mil ve $ kullanılır.

## Telemetri DLL'i (`native/`)
- `pck_telemetri.cpp`: SCS Telemetry SDK 1.00/1.01 eklentisi (SDK başlıkları: github.com/RenCloud/scs-sdk-plugin
  `scs_sdk/include`, lisans `SCS_SDK_LICENSE.txt`). Değerleri **kendi sabit düzenimizle** `Local\PCK_Telemetri`
  paylaşımlı belleğine yazar (struct `Tele`, pack 1, 704 bayt). Python tarafında `eklenti.py` → `Tele` birebir aynı olmalı;
  alan eklerken ikisini birden değiştir, `surum`'u artır.
- Derleme (bu PC'de derleyici yok; geçici venv'de ziglang):
  ```
  python -m venv zigenv && zigenv\Scripts\python -m pip install ziglang
  zigenv\Scripts\python -m ziglang c++ -target x86_64-windows-gnu -O2 -shared -fno-exceptions -fno-rtti -I<sdk>\include -o pck_telemetri.dll pck_telemetri.cpp
  ```
  `-static` verme: DLL yerine arşiv üretiyor.
- Kurulum: kumanda açılışta ve dakikada bir DLL'i iki oyunun `bin\win_x64\plugins\` klasörüne kopyalar (Steam
  kütüphaneleri `libraryfolders.vdf`'den; açık oyuna dokunmaz, SHA1 aynıysa kopyalamaz). `KAMYON = {"otomatik_kur": False}` kapatır.
  Oyun her açılışta "SDK özellikleri" uyarısı gösterir, Tamam'a basılır.
- Kumanda eşlemeyi açık tutar: oyun kapanınca `oyun = 0` yazılır, yeniden açılınca aynı bellek kullanılır.
  Canlılık: `sayac` her kare sonunda artar; 3 sn değişmezse `canli = False`.
- Oyun olayları (`job.delivered`, `player.fined`...) `olay` alanına `"id;ad=değer;..."` metni olarak yazılır, `olay_sayac` artar.

## Test
`native/sahte_oyun.py <eklenti.py> <dll> [bekle_sn]`: DLL'i oyun gibi yükler (ctypes ile sahte SCS ana programı), kanallara
değer verir, iş/kamyon yapılandırması ve ceza olayı yollar, okunan değerleri karşılaştırır. Oyun açmadan C/Python düzen testi.

## Doğrulananlar
- 2026-11-15: sahte oyunla tüm alanlar, Türkçe metin (UTF-8), bayraklar, olay, kapanış doğru; arayüz 780×360 kontrol edildi.
  Gösterge panosu 2026-11-15 sahte oyunla 780×360'ta kontrol edildi (ilk sürüm düz stats kartlarıydı, "gerçekçi değil").
  DLL iki oyunun klasörüne kuruldu (ETS2: `G:\SteamLibrary`, ATS: `C:\Program Files (x86)\Steam`).
- **Doğrulanmadı:** gerçek oyunda yüklenme (oyun log'unda `PC Kumanda telemetri: hazir` satırı aranmalı:
  `Belgeler\Euro Truck Simulator 2\game.log.txt`), birim/para biçimi ATS'de.
