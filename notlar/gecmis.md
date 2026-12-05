# Değişiklik geçmişi ve henüz yapılmamış fikirler

(CLAUDE.md'den taşındı, 2026-10-31. Genel kurallar CLAUDE.md'de.)

## Değişiklik geçmişi
- 2026-12-05: APEX Control Center (dal `feature/centralized-control-center`): Ubuntu'da merkezi sunucu + web paneli, kumandada `merkez` ajan eklentisi (eşleştirme, komut kataloğu, telemetri, WoL, profiller, hızlı işlemler). Finance eklentisi varsayılan olarak veriyi merkezden alır, Windows'ta ikinci Node başlatmaz (`otomatik_ac` kapalı). Yerel sunucu sertleştirmesi: `/api/action` JSON zorunlu, Host denetimi, PIN sabit zamanlı karşılaştırma. Belgeler `docs/`.
- 2026-11-15: Yeni eklentiler: OBS (kayıt/yayın/sahne/ses, odak adasında süre), Discord (Ses sekmesinde sustur/sağırlaştır, kurulum bekliyor), Kamyon (ETS2/ATS gösterge paneli, kendi SCS telemetri DLL'imiz, oyunlara kendiliğinden kurulur).
- 2026-11-15: Hata avı (log analizi). Önbellek yeniden yazıldı: invalidate değer silmez, bekleme okuma başına en fazla 3 sn, başarısız okuma 10 sn tekrar denenmez (takılı SVV/MMT'de /api/ui 356 sn → ms; `tests/`). `@action(..., sistem=False)`: müzik/tema/harita eylemleri global kilidi ve önbelleği beklemez. APEX bekçisi yavaş sunucuyu kapalı sanıp yeni node başlatmıyor (port kontrolü). EAMusic bekçisi pencere varken ikinci pencere açmıyor. Sadece .md değişince kumanda yeniden başlamıyor.
- 2026-11-14: Zemin tam siyah (`--bg #000000`, eskiden #0b0b0c); kartlar aynı.
- 2026-11-09: Voicemeeter kapalıysa 64-bit sürüm açılır (32-bit, müzik.xml'de çöküyordu). Çöken NirSoft aracı hata penceresi açmaz, okuma hata sayılır. 120 Hz kilidi tam ekranda beklemede.
- 2026-11-08: EI242QR P hep 120 Hz (`config.MONITOR_HZ`, `modules/screens.py`).
- 2026-11-08: Gamepad'e basınca otomatik Oyun moduna geçiş kaldırıldı (`AUTO_GAMEPAD`, XInput izleyici).
- 2026-11-07: Masaüstü dock'u (`modules/dock.py`): fare PC ekranının en sağ kenarına gelince sekme paneli açılır,
  tıklanan sekme telefonda açılır.
- 2026-11-07: Kendiliğinden güncelleme (`core/guncelle.py`): çalışan kopya geliştirme kopyasını izleyip değişeni alıyor,
  Kur.bat sadece ilk kurulum için.
- 2026-11-07: Modlar sekmesinde basılan mod seçili görünüyor: `current()` önce son basılan modu dener (`state.mode`,
  yeniden başlatınca `yerel/bu_pc.json` → `son_mod`). Modlar sadece Voicemeeter XML'iyle ayrılınca ve Müzik ekranlara
  dokunmayınca hep Oyun/Masaüstü seçili görünüyordu. Önbellek: invalidate'ten önce başlamış okuma eski durumu yazmıyor.
- 2026-11-07: Önbellekte aynı anda tek okuma; takılan NirSoft aracı /api/ui'yi dakikalarca bekletmiyor, başarısız okuma
  (boş liste) iyi değerin üstüne yazılmıyor. 2026-11-04 gecesi log: SoundVolumeView 30 sn zaman aşımı, /api/ui 100–234 sn.
- 2026-11-04: Slayt gösterisi sadece ana ekranda (Modlar sekmesi) başlar (APEX `sekmeler`).
- 2026-11-04: Birden çok kullanıcı açıkken portu ekrandaki oturumun kumandası tutar (mod tuşları başka kullanıcının
  arka plandaki oturumuna gidiyordu). Aynı oturumda tek örnek mutex ile.
- 2026-11-02: Sayfalı sekme (section `"page"`, kaydırarak geçiş). Antrenman ayrı sekme değil, Sağlık sekmesinin 2. sayfası;
  takvim renkleri sade temaya uydu (ağırlık vurgu rengi, kardiyo gri, diğer koyu gri).
- 2026-11-02: Sekme grupları (`config.TAB_GROUPS`): rayda Kontrol / Müzik / Durum, grubun sekmeleri üst çubukta yazı olarak.
  Slayt gösterisine Sağlık slaytı; Sistem ve Müzik sekmesinde ve medya paneli açıkken slayt başlamaz. "Şu an çalıyor"
  tam ekran değil ortada kart. Üst çubuktaki nabız rozeti kaldırıldı.
- 2026-11-01: APEX ve EAMusic hep açık: eklentilerde 30 sn'lik bekçi, kapanırsa yeniden başlatır; "Aç" düğmeleri kaldırıldı.
- 2026-11-01: Müzik sekmesinde canlı spektrum (32 çubuk, kapağın altında): EAMusic sayfası çalan sesi Web Audio `AnalyserNode` ile
  ölçüp `/api/remote/spectrum`'a 25/sn gönderir, eklenti `@stream("/applemusic/spektrum")` ile telefona aktarır. Ayrıntı
  `eklentiler/applemusic/NOTLAR.md` → "Spektrum".
- 2026-11-01: APEX FINANCE eklentisi (`eklentiler/apex/`): Portföy sekmesi (değer, K/Z, bugün, değer/yatırılan grafiği, varlıklar,
  dağılım), 120 sn boşta kalınca tam ekran slaytlar: portföy özeti + sistem durumu (dokununca kapanır), odak adasında portföy rozeti,
  APEX kapalıysa "Aç".
- 2026-11-01: Modlar Voicemeeter ayarı yüklüyor (Oyun+Masaüstü → masaüstü-oyun.xml, Müzik → müzik.xml, `core/voicemeeter.py`).
  Giriş her modda Voicemeeter Out 6; çıkış Oyun/Masaüstü HyperX, Müzik Voicemeeter In 6. 8 aynı adlı VAIO çıkışı ayırt ediliyor.
- 2026-11-01: Apple Music eklentisi (`eklentiler/applemusic/`): Müzik sekmesi (order 32) EAMusic istemcisini yerel köprü
  (`127.0.0.1:3000/api/remote`) üzerinden yönetir: oynat/duraklat, önceki/sonraki, karışık, tekrar, ses, çalma listesi seçme, "EAMusic'i aç".
- 2026-10-31: Medya kapağı hiç görünmüyordu: `media.ps1` küçük resmi okuyamıyordu (AsStreamForRead aşırı yükleme hatası, sessizce
  yutuluyordu). Yansıma ile çağrılıyor; Firefox'taki YouTube videosunun kapağı okundu.
- 2026-10-31: Sade tema 3. adım: Ekran/Ses/Sistem/Tema aynı dilde. Aç/kapa düğmeleri anahtar oldu (`"on"`), Tema'da
  oyun efekti anahtarı (`theme.fx`), çoklu aktif kartlar sakin (`multi`), sistem kartında ayrıntı etiket satırında, büyük harfli metinler kalktı.
- 2026-10-31: Sade tema 2. adım: Modlar = solda ana kart (`hero`: çalan şarkı / oyun / kritik pil, yoksa saat + tarih),
  sağda tek sütun mod düğmeleri (`layout: "stack"`, `side: true`). Mod kartlarındaki EKRAN/ÇIKIŞ/GİRİŞ satırları gizli.
- 2026-10-31: Sade tema 1. adım (Tesla tarzı): genel stil baştan yazıldı (koyu zemin, yuvarlak kenarlıksız kartlar, normal yazı,
  sadece ikonlu ray, saat solda). Oyun sadece vurgu rengini değiştiriyor; `THEME_FX` ve `WALLPAPER` varsayılan kapalı.
  Sıradaki: 2. Modlar ana kartı + mod düğmeleri, 3. diğer sekmeler (Tema'ya efekt aç/kapa).
- 2026-10-31: Odak arayüzü: `@focus` kancası + üst çubukta odak adası (kritik pil > oyun > çalan şarkı), odakta marka ve
  ikincil etiketler çekiliyor, aktif olmayan kart/satırlar soluk, yumuşak sekme/panel geçişleri, 90 sn dokunulmazsa "şu an çalıyor" ekranı.
  Ayrı medya ve pil kutuları kaldırıldı (adaya taşındı). Üst çubukta flex `gap` margin'e çevrildi.
- 2026-10-31: Eklenti sistemi (`eklentiler/`, `window.PCK`, `core/plugin.py`). Minecraft haritası ilk eklenti oldu; önce/sonra
  ekran görüntüleri birebir aynı. Kur.bat artık kaldırılan modül/eklenti dosyalarını çalışan kopyadan siliyor.
- 2026-10-31: Taşınabilirlik: bu PC'ye özel ayarlar `yerel/bu_pc.json`'a taşındı (monitor_adlari.json dahil), Modlar sekmesinde
  kurulum sihirbazı, yeni PC'de Kur.bat kurulum sayfasını açıyor.
- 2026-10-31: PC klavyesinden telefonun sekmelerini değiştirme (Ctrl+Alt+Shift + 1–9 / ←→). Attack Shark pili 0–10 seviye (×10).
- 2026-10-31: Sistem sekmesine fare/klavye/kulaklık pil kartları (Attack Shark + G HUB websocket + HyperX HID),
  kritik pilde üst çubukta yanıp sönen ikon.
- 2026-10-31: .py dosyaları değişince kumanda kendini yeniden başlatıyor (`core/reloader.py`).
- 2026-10-25: İlk sürüm tek dosyaydı (`pc_kumanda_eski.py`). Mod ayarları boş olduğu için Oyun ve Masaüstü modları çalışmıyordu.
- 2026-10-25: Aygıt adlarıyla modlar dolduruldu, Müzik modu eklendi.
- 2026-10-31: CurseForge desteği: mod 1.0.1 oyun klasörünü bildiriyor, Horizon instance'ına kuruldu.
- 2026-10-31: Masaüstü tarayıcı desteği (orantılı zoom, fare tekerleği/sağ tık, klavye kısayolları). Biyom yüksekliğe göre.
- 2026-10-31: Güç paneli (kapat / yeniden başlat / uyku, basılı tutarak). Harita sekmesi sadece oyun açıkken.
- 2026-10-31: Harita: kayıtlı yerler, biyom adları, tüm yapı türleri + katman menüsü, kaleler seed başına bir kez.
- 2026-10-31: Harita: 1:256 zum, hedef + kuş uçuşu rota, X/Z arama, SSE (~0,1 sn), mod 1.0.2 (10 Hz).
- 2026-10-31: Minecraft canlı konum + seed haritası (Fabric köprü modu, cubiomes DLL, otomatik seed).
- 2026-10-26: Oyun yokken masaüstü duvar kağıdı kumanda arka planı oluyor. Oyun teması gelince gizleniyor.
- 2026-10-26: Şu an çalan medya kutusu ve kontrol paneli eklendi (SMTC, PowerShell). `@route` kancası eklendi.
- 2026-10-25: Otomatik oyun teması eklendi (logodan renk, SteamSpy etiketlerinden efekt ve tuşlar, önbellekli).
  Riot, Ubisoft, EA, GOG, Rockstar ve Amazon klasörleri de tanınıyor.
- 2026-10-25: Sağ üstte canlı maç skoru (Süper Lig + ŞL, ESPN, takım logolarıyla) ve maç listesi eklendi.
  Oyun logoları eklendi (kartlarda ve filigran olarak). Klavyede tuş başına renk düzeltmesi yapıldı (doğrulanmadı).
- 2026-10-25: Logitech G915 klavye ışığı oyun temasını takip ediyor (LIGHTSYNC SDK, ctypes). `@section` kancası eklendi.
- 2026-10-25: Ara sıra çıkan "kapalı" ekranı düzeltildi: bayat-ama-hızlı önbellek, 3 hata kuralı,
  önbellek ön ısıtma, BrokenPipe susturma, oyun teması 15 sn tutma, CamelCase klasör adları ("The Long Dark").
- 2026-10-25: Oyuna göre tema eklendi (8 oyun + bilinmeyen Steam/Epic/Xbox oyunları), arka plan efektleri,
  Tema sekmesi, `@extra` kayıt kancası, durum etiketlerinde `{text,value,lang}` desteği.
- 2026-10-25: PC kapalıyken anime gözlü bekleme ekranı, otomatik yeniden bağlanma ("BAĞLANTI YOK"
  etiketinin geri gelince silinmemesi hatası düzeltildi), sürüm değişince sayfanın kendiliğinden yenilenmesi eklendi.
- 2026-10-25: Tüm kullanıcılar için otomatik başlatma (Kur.bat/Kaldir.bat, C:\PC_Kumanda) ve Sistem sekmesi eklendi.
  `/api/ui` artık sekme bazlı çalışıyor, sekmeye göre `poll` süresi verilebiliyor, `stats` widget'ı eklendi.
- 2026-10-25: Modüler yapıya geçildi (core/ + modules/ + web/). Yatay siyah-beyaz arayüz yapıldı,
  ses girişi listesi eklendi, aktif mod artık sistem durumundan hesaplanıyor.

## Fikirler (henüz yapılmadı)
- Kulaklık şarj oluyor bilgisi (bkz. `notlar/pil.md`).
- Ses seviyesi kaydırıcısı: SVV `/SetVolume`, `/Mute`. Bunun için yeni bir `slider` widget türü gerekir.
- Medya tuşları (oynat/duraklat/ileri): `ctypes` ile `keybd_event` VK_MEDIA_*.
- Bilgisayarı uyku/kapat: `shutdown /s /t 0`, `rundll32 powrprof.dll,SetSuspendState`. Onay iste.
- Oyun başlatıcı sekmesi: Steam `steam://rungameid/<id>` bağlantıları.
- Smart M70F'yi ağ üzerinden açıp kapatma (Samsung Tizen WebSocket / SmartThings).
- Müzik modu için akort aleti + metronom.
- Uygulama/oyun başlatıcı, ekran koruyucu (saat + mod).
