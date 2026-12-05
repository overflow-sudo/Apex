# Repository & Infrastructure Audit (Phase 1)

Tarih: 2026-12-05 · Dal: `feature/centralized-control-center` · Taban commit: `9a39c5a` (main)

Bu belge APEX Control Center geliştirmesine başlamadan önceki durumu kaydeder. Kişisel ağ bilgileri (IP, MAC) burada
yer tutucuyla yazılır (`<sunucu-ip>`, `<pc-ip>`), çünkü depo herkese açık.

## Checklist

| # | Adım | Durum |
|---|------|-------|
| 1 | Sunucu kimliği doğrulandı (hostname `emir`, Ubuntu 24.04, LAN `<sunucu-ip>`) | ✅ |
| 2 | Repo ayrı geliştirme dizinine klonlandı, yeni dal açıldı | ✅ |
| 3 | CLAUDE.md, README, çekirdek, modüller, eklentiler, kurulum, testler incelendi | ✅ |
| 4 | Baseline testler: `python -m unittest discover -s tests` → **9/9 OK** (Linux, Python 3.12, sahte araçlar) | ✅ |
| 5 | Sunucu altyapısı (Docker, portlar, ağlar, disk, RAM, güvenlik duvarı) envanteri | ✅ |
| 6 | Apex Finance'in taşıma sonrası gerçek konumu doğrulandı | ✅ |
| 7 | Windows PC ağda bulundu (`<pc-ip>:8765` TCP açık) | ✅ |
| 8 | Windows'ta çalışan sürüm ile GitHub sürümünün karşılaştırılması | ⛔ **Blocked**: kumanda TCP bağlantısını kabul ediyor ama 20 sn içinde HTTP cevabı vermiyor; PC'de SSH/RDP/WinRM yok |
| 9 | Windows donanım testleri | ⛔ **Blocked**: Windows'a erişim yok (bkz. TEST_REPORT.md) |

### Fazlar

| Faz | İş | Durum |
|---|---|---|
| 1 | Depo ve altyapı denetimi (bu belge) | ✅ |
| 2 | Protokol + sunucu (oturum, eşleştirme, cihazlar, komut yönlendirme, telemetri, etkinlik, WoL, Finance) | ✅ |
| 3 | Masaüstü ajanı (kumanda eklentisi, yeniden bağlanma, tekrar/süre koruması, DPAPI) | ✅ kod · ⛔ Windows'ta doğrulama **Blocked** |
| 4 | Yerel kumanda sertleştirmesi + Finance'in sunucuya taşınması | ✅ |
| 5 | Web paneli (11 görünüm, hızlı işlemler, profiller, duyarlı/kiosk) | ✅ · gerçek eski Android cihaz **Blocked** |
| 6 | Docker dağıtımı (`/opt/apex-control-center`), TLS, Finance zamanlayıcısı, yedek/geri yükleme | ✅ LAN'da çalışıyor |
| 7 | Windows kurulum araçları (`Merkez_Esle.bat`, `Merkez_Durdur.bat`) | ✅ hazır · ⛔ kurulum **Blocked** |
| 8 | Testler (36, Python 3.12 + 3.8) | ✅ · donanım testleri **Blocked** |
| 9 | Belgeler | ✅ |
| – | `main`e birleştirme, GitHub'a gönderme, Windows'taki sürümü güncelleme, internet erişimi | ⏸ kullanıcı onayı bekliyor |

## 1. Mevcut mimari (PC Kumanda / "Apex" deposu)

```
telefon (eski Android Chrome) ──HTTP :8765──▶ pc_kumanda.py (pythonw, her Windows oturumunda bir tane)
                                             ├─ core/server.py   ThreadingHTTPServer 0.0.0.0:8765
                                             ├─ core/registry.py @tab/@action/@status/@section/@extra/@focus/@route/@stream/@post
                                             ├─ modules/*.py     özellikler (modlar, ekran, ses, güç, sistem, pil, medya…)
                                             └─ eklentiler/*/    büyük özellikler (apex, applemusic, discord, kamyon, minecraft, obs, saglik)
Windows kontrolü: MultiMonitorTool.exe (ekran), SoundVolumeView.exe (ses), ctypes (PDH, HID, SMTC/PowerShell, LED SDK),
                  Voicemeeter Remote DLL, LibreHardwareMonitor web sunucusu (127.0.0.1:8085), G HUB websocket (127.0.0.1:9010)
```

- **Dil/kural:** sadece Python standart kütüphanesi, Python 3.8+ uyumlu; web tarafı derlemesiz düz JS (eski Android:
  `?.`, `??`, `replaceAll`, flex `gap` yok). Arayüz Türkçe.
- **Çalışan kopya:** `C:\PC_Kumanda`. Geliştirme kopyası: `C:\Users\emir\Desktop\PC_Kumanda`.
- **Kendiliğinden güncelleme (`core/guncelle.py`):** çalışan kopya **Windows'taki geliştirme klasörünü** (`kurulum/kaynak.txt`)
  3 sn'de bir tarar ve değişeni kopyalar. **GitHub'ı izlemez.** Bu yüzden bu dalda yapılan değişiklikler, biri bu dalı
  Windows'taki geliştirme klasörüne çekmedikçe üretime gitmez. (Risk ve öneri: §5 G7.)
- **Oturum yönetimi (`server._ekranda`)**: hızlı kullanıcı değiştirmede arka plandaki oturumun kumandası portu bırakır;
  `modules/screens.py` hız döngüsü de sadece ekrandaki oturumda çalışır. Merkez ajanı bu mantığı aynen kullanır.

### API sözleşmesi (mevcut)

| Uç | Kimlik | Açıklama |
|----|--------|----------|
| `GET /` , `GET /<web dosyası>` | yok | index.html (+ eklenti CSS/JS), statik dosyalar |
| `GET /eklenti/<ad>/<dosya>` | yok | eklenti web dosyaları |
| `GET /api/ui?tab=&light=` | PIN (X-Pin) | sekme tanımları + seçili sekme içeriği + `@extra` alanları (tema, medya, pil, **apex portföyü**…) |
| `POST /api/action {name, params}` | PIN | `registry.call` → herhangi bir kayıtlı eylem, parametre doğrulaması eylemin kendisinde |
| `@route` GET (`/media/cover`, `/wallpaper`, `/mc/tile`, `/mc/route`, `/mc/biome`, `/mc/structs`) | **yok** | resim/harita içeriği |
| `@stream` SSE (`/nav/stream`, `/mc/stream`, `/kamyon/canli`, `/applemusic/spektrum`) | **yok** | anlık veri |
| `@post` (`/api/mc`) | sadece 127.0.0.1 | Minecraft modu |

### Kayıtlı eylemler (registry.ACTIONS)

`mode.apply`, `screen.only`, `screen.all`, `audio.set`, `power.shutdown|restart|sleep`, `media.toggle|next|prev`,
`theme.set`, `theme.fx`, `lighting.toggle`, `wallpaper.toggle`, `football.list`, `wizard.*` (6),
`apex.ac`, `apex.yenile`, `applemusic.ac`, `applemusic.komut` (serbest komut adı EAMusic'e iletilir),
`discord.izin|sustur|sagir`, `kamyon.kur`, `mc.target`, `mc.wp.add|del`, `obs.ac|kayit|duraklat|yayin|replay|sahne|ses`, `saglik.ay`.

### Eşzamanlılık

- `registry.call` sistem eylemlerini `state.lock` (RLock) altında çalıştırır, sonra `invalidate()` ile NirSoft önbelleğini
  eskitir. `sistem=False` eylemler kilit beklemez (12 sn'lik mod geçişi medya düğmelerini kilitlemez).
- `@cached(ttl, max_stale)` "bayat ama hızlı" önbellek: takılan NirSoft aracı `/api/ui`'yi kilitlemez (testli). **Değiştirilmedi.**

## 2. Özellik ve eklenti durumu (koddan ve NOTLAR.md'lerden; Windows'ta doğrulanamadı)

| Özellik | Kaynak | Veri yolu | Repo notlarına göre durum |
|---|---|---|---|
| Oyun/Masaüstü/Müzik modları | `modules/modes.py`, `config.PROFILES`, `yerel/bu_pc.json` | MMT + SVV + Voicemeeter XML | çalışıyor |
| Ekran profilleri / ana ekran | `core/display.py`, `modules/screens.py` | MMT `/enable /SetPrimary /disable` | çalışıyor; sıra kuralı: aç → ana ekran → kapat |
| Ses aygıtları | `core/audio.py`, `modules/sound.py` | SVV `/SetDefault` | çalışıyor. **Ses seviyesi / sessiz / mikrofon sessiz arayüzde yok** (SVV destekliyor) |
| Voicemeeter | `core/voicemeeter.py` | VoicemeeterRemote64.dll | sadece mod geçişinde XML yükleme |
| CPU/GPU/RAM/VRAM | `modules/system.py`, `core/winstats.py` | PDH + GlobalMemoryStatusEx | çalışıyor |
| Sıcaklık | `core/hwmon.py` | LHM `127.0.0.1:8085` | LHM açıksa; değilse "—" |
| Fan, güç, frekans, disk/ağ hızı | — | — | **yok** (LHM ve PDH ile eklenebilir) |
| Pil (fare/klavye/kulaklık) | `modules/battery.py` | HID + G HUB websocket | çalışıyor (Attack Shark, G915, HyperX) |
| RGB / klavye ışığı | `modules/lighting.py`, `core/logiled.py` | Logitech LED SDK | oyun temasına bağlı |
| Medya | `modules/media.py`, `core/media.ps1` | SMTC (PowerShell) + medya tuşları | çalışıyor |
| Oyun algılama / otomatik tema | `modules/games.py`, `core/autotheme.py` | Toolhelp32 + ön pencere | çalışıyor |
| Klavye kısayolları / dock | `modules/hotkeys.py`, `modules/dock.py` | RegisterHotKey, tkinter | çalışıyor |
| Kurulum sihirbazı | `modules/wizard.py` | — | çalışıyor |
| Apple Music | `eklentiler/applemusic` | EAMusic köprüsü `127.0.0.1:3000` | gerçek MusicKit kontrolü notlarda "doğrulanmadı" |
| Discord | `eklentiler/discord` | yerel RPC, `uygulama.json` (git dışı) | kurulum gerektirir |
| OBS | `eklentiler/obs` | obs-websocket v5 `127.0.0.1:4455` | OBS açıkken |
| Kamyon (ETS2/ATS) | `eklentiler/kamyon` | kendi telemetri DLL'i | oyun açıkken |
| Minecraft | `eklentiler/minecraft` | Fabric modu → `@post /api/mc`, cubiomes DLL | oyun açıkken |
| Sağlık | `eklentiler/saglik` | `api.emiraksu.me/atlas` (salt okunur) | gerçek PC'de doğrulanmadı |
| **Apex Finance** | `eklentiler/apex` | `127.0.0.1:8787` (Windows'ta) | **Bozuk:** Finance artık Ubuntu'da; bkz. §4 |

## 3. Sunucu altyapısı

| Konu | Bulgu |
|---|---|
| OS / kaynak | Ubuntu 24.04, ~4 GB RAM |
| Docker | **snap** paketi: `/srv`, `/tmp` ve `/opt` konteynere bağlanamaz → kalıcı veri `/home/...` altında olmalı |
| Mevcut servisler | Birkaç Docker konteyneri (ayrıntı depoda tutulmuyor); hiçbirine dokunulmadı |
| Seçilen port | **8771/TCP** (boş), sadece LAN arayüzüne bağlanır |
| Apex Finance | Ayrı konteyner (`apex-finance`, `127.0.0.1:8787`, kimlik doğrulamalı). Control Center ona sadece salt okunur özet için `docker exec` ile erişir |
| Önerilen dizin | `/opt/apex-control-center` → snap Docker göremediği için gerçek dizin `/home/<kullanıcı>/apex-control-center`, `/opt/apex-control-center` sembolik bağ |

## 4. Apex Finance eklentisinin durumu

- Eklenti varsayılan olarak `http://127.0.0.1:8787` (Windows) adresini kimliksiz okur ve `otomatik_ac=True` ile
  `C:\Users\emir\Desktop\EABorsa` klasöründe **kendi Node sürecini başlatır** (`_bekci`, 30 sn'de bir).
- Finance Ubuntu'ya taşındığı için: (a) Windows'ta Finance klasörü duruyorsa **ikinci bir Node instance** başlatılır ve
  eski veriyle çalışır; (b) taşınan Finance kimlik doğrulaması istediği için eklenti onu doğrudan okuyamaz.
- Çözüm (Phase 6): Finance özeti sunucuda, Finance API'si üzerinden salt okunur olarak üretilir; Control Center bunu
  yetkili kullanıcılara ve eşleşmiş ajana iletir. Eklentide `otomatik_ac` varsayılanı kapatılır, `kaynak: "merkez"` eklenir.

## 5. Güvenlik bulguları (mevcut PC Kumanda)

| # | Bulgu | Etki | Önem |
|---|---|---|---|
| G1 | `config.PIN = ""` varsayılan; `authed()` PIN boşsa her isteği kabul eder | Yerel ağdaki herkes `/api/action` ile PC'yi **kapatabilir**, ekranları/sesi değiştirebilir | Yüksek |
| G2 | **CSRF:** `/api/action` gövdeyi Content-Type'a bakmadan JSON olarak okur | Ağdaki bir tarayıcının açtığı herhangi bir web sayfası `text/plain` POST ile (CORS ön kontrolü olmadan) `power.shutdown` çalıştırabilir | Yüksek |
| G3 | DNS rebinding: `Host` başlığı denetlenmiyor | Dış site, kendi alan adını PC IP'sine çevirerek okuma da yapabilir (PIN yoksa) | Orta |
| G4 | PIN düz HTTP'de başlıkta gider, `==` ile karşılaştırılır, deneme sınırı yok | Ağ dinleme / kaba kuvvet | Orta |
| G5 | `@route` ve `@stream` PIN istemez (`/media/cover`, `/mc/stream` konum, `/kamyon/canli`, `/applemusic/spektrum`, `/nav/stream`) | Bilgi sızıntısı (çalan kapak, oyun içi konum) | Düşük |
| G6 | `0.0.0.0:8765` + güvenlik duvarı kuralı `Profile Any, RemoteAddress LocalSubnet` | Kamusal Wi-Fi'de de alt ağa açık | Orta |
| G7 | `C:\PC_Kumanda`'ya **Users grubuna Değiştirme izni** + kendiliğinden güncelleme Masaüstü'ndeki geliştirme klasöründen | Bilgisayardaki herhangi bir yerel kullanıcı ya da geliştirme klasörüne yazabilen süreç, diğer kullanıcıların oturumunda çalışacak kodu değiştirebilir | Orta (tek kullanıcılı ev PC'sinde düşük) |
| G8 | `applemusic.komut` serbest komut adını iletir (EAMusic tarafında beyaz liste var) | Kontrol EAMusic'e bağlı | Düşük |
| G9 | `@post` sadece 127.0.0.1 kontrolü, kimlik yok | Yerel her süreç Minecraft konumunu taklit edebilir | Düşük |

Bu dalda yapılanlar (geri uyumlu): G2 (JSON Content-Type zorunlu), G3 (Host denetimi: IP, localhost, `EK_HOSTLAR`),
G4 (sabit zamanlı karşılaştırma). G1, G6 ve G7 için öneriler `docs/SECURITY.md`'de; merkezi panel PIN yerine oturum,
TLS ve cihaz jetonu kullanır.

## 6. Kararlar

1. Merkezi sunucu **Python standart kütüphanesi** ile yazılır (ajanla aynı dil, protokol kodu ortak, ~25 MB RAM,
   bağımlılık yok). Veritabanı **SQLite** (tek kullanıcı, düşük yazma hızı). Redis, kuyruk veya ek servis yok.
2. İletişim: ajan → sunucu **WebSocket over TLS** (stdlib ile yazılmış küçük RFC 6455 katmanı). Windows'ta yeni port yok.
3. TLS: yerel CA + sunucu sertifikası. Ajan eşleşmede CA parmak izini doğrular ve sabitler (pinning).
4. Ajan, mevcut kumandanın içinde bir **eklenti** olarak çalışır (`eklentiler/merkez/`). Çekirdeğe dokunmadan kapatılabilir
   (klasör adını `_merkez` yap). Komutlar beyaz listeli ve parametreleri doğrulanmış; `registry.call` üzerinden.
5. Bu dal, onay verilmeden main'e birleştirilmez ve GitHub'a gönderilmez (depo herkese açık).
