# Test Raporu — 2026-12-05

Ortam: Ubuntu 24.04 sunucu. `python -m unittest discover -s tests` → **36/36 OK** (Python 3.12) ve **36/36 OK**
(Python 3.8, geçici `python:3.8-slim` konteyneri; Windows ajanının en düşük hedefi). Kararlılık: Control Center paketi
art arda 5 kez çalıştırıldı, 5/5 geçti.

Testler gerçek TLS sunucusu ve **Mock Agent** ile çalışır (`tests/test_merkez.py`). Mock Agent sadece geliştirme içindir:
sunucu `ACC_ALLOW_MOCK=1` olmadan kabul etmez, verisi `mock: true` işaretlidir, panelde “GELİŞTİRME · SAHTE VERİ” bandı çıkar.
**Mock sonuçları Windows donanımında doğrulama yerine geçmez.**

## Otomatik testler

| Alan | Test | Sonuç |
|---|---|---|
| Sağlık, statik, güvenlik başlıkları, CA indirme | test_01 | ✅ |
| İlk kurulum tek sefer, kod dosyası silinir | test_02 | ✅ |
| Giriş, çerez bayrakları, parola düz metin saklanmaz | test_03 | ✅ |
| Giriş hız sınırı (429) | test_04 | ✅ |
| API güvenliği: oturumsuz 401, CSRF yok/yanlış 403, text/plain 415, yabancı Origin 403, DNS rebinding 421, WebSocket Origin 403 | test_05 | ✅ |
| Eşleştirme: yanlış parmak izi reddi, tek kullanım, süre dolması, kod özet saklanır | test_10 | ✅ |
| Bağlantı, durum, telemetri (mock işaretli, okunamayan alan nedenli), geçmiş | test_20 | ✅ |
| Komut yaşam döngüsü: Sent→Acknowledged→Completed, etkinlik kaydı | test_21 | ✅ |
| Doğrulama: aralık dışı 400, katalog dışı (`shell.run`) red, bildirilmemiş yetenek red, güç komutu onaysız 409 | test_22 | ✅ |
| Başarısız komut hata ve kontrol listesi döndürür | test_23 | ✅ |
| Zaman aşımı; geç gelen sonuç durumu değiştirmez | test_24 | ✅ |
| Tekrar eden `command_id` (yeniden başlatma sonrası da), süresi dolmuş komut, ajan tarafı parametre doğrulaması | test_25 | ✅ |
| Çevrimdışı: komut 409, kuyruk yok, yeniden bağlanınca hiçbir şey çalışmaz | test_26 | ✅ |
| Kopma sonrası yeniden bağlanma | test_27 | ✅ |
| Heartbeat kesilince sunucu bağlantıyı kapatır, ajan geri gelir | test_28 | ✅ |
| Erişim kaldırma sadece o cihazı etkiler; kaldırılmadan silinemez | test_30 | ✅ |
| Jeton yenileme; eski jeton geçersiz | test_31 | ✅ |
| Finance: yokken panel çalışır, özet okunur, `null` 0'a çevrilmez, eskime, cihaz izni | test_40 | ✅ |
| Mock ajan üretim ayarında reddedilir | test_41 | ✅ |
| SSE ile komut olayı | test_50 | ✅ |
| Hızlı işlem / profil doğrulaması (geçersiz parametre ve bilinmeyen alan reddi) | test_60 | ✅ |
| Yedekleme + geri yükleme | test_70 | ✅ |
| Parola değişimi diğer oturumları kapatır | test_80 | ✅ |
| Katalog şemaları, güç komutları onaylı, WebSocket maskesi | ProtocolTest | ✅ |
| Yerel kumanda: Host denetimi, `/api/action` text/plain 415 | LocalServerHardeningTest | ✅ |
| Mevcut kumanda testleri (9) | test_*.py | ✅ |

## Bulunan ve düzeltilen hata

Testler aralıklı olarak başarısız oluyordu (bağlantı kopması → komut “Failed”). Kök neden: aynı TLS soketinde bir iş
parçacığı okurken diğerlerinin (heartbeat, telemetri, sonuç) yazması. Zaman aşımlı soketlerde OpenSSL `bad record mac`
/ `EOF in violation of protocol` ile bağlantıyı bozuyor; küçük bir stres testiyle 3/3 yeniden üretildi. `ws.Connection`
artık bütün TLS G/Ç'sini tek kilitle sıralıyor (okuma kilitsiz `select` + kilit altında kısa okuma). Stres testi 5/5, paket 5/5 temiz.

## Elle / ortam testleri (sunucu)

| Test | Sonuç |
|---|---|
| Docker imajı derlendi, konteyner `healthy` (HTTPS healthcheck) | ✅ |
| Yalnızca LAN IP + 127.0.0.1 dinleniyor; düz HTTP bağlantı kurmuyor; yabancı Host 421 | ✅ |
| Mevcut 15 konteyner değişmedi (önce/sonra listesi aynı + yeni konteyner), Finance 200 | ✅ |
| Finance özet zamanlayıcısı çalıştı, gerçek Finance verisi okundu | ✅ |
| Yedek: SQLite yedeği + `/mnt/backup` kopyası + TLS arşivi | ✅ |
| Geri yükleme: gerçek imajla geçici klasörde, bütünlük `ok` | ✅ |
| Panel (geçici geliştirme örneği + Mock Agent): giriş, Genel Bakış, Performans, Cihazlar, Ses, Entegrasyonlar, Profiller ekran görüntüleri | ✅ |
| Duyarlı düzen: 1440 (masaüstü), 390 (telefon, alt menü), 780×360 (yatay kiosk, simge menü); hiçbirinde yatay kaydırma yok | ✅ |
| Arayüzden komut: tıklama → sunucu → ajan → “Tamamlandı” bildirimi + etkinlik kaydı | ✅ |
| ES5 denetimi (ok fonksiyonu, template literal, `?.`, `??`, `let/const` yok) | ✅ (statik denetim) |

## Blocked

| Test | Neden |
|---|---|
| Gerçek eski Android cihazda panel | Cihaz yok; ES5 statik denetim + 390/780 px Firefox görüntüleri ile sınırlı |
| Windows ajanı: kurulum, eşleştirme, DPAPI, otomatik başlama | Windows'a yönetim erişimi yok (SSH/RDP/WinRM kapalı) |
| Ses (SVV sütun adları), ekran değiştirme + 20 sn geri dönüş, medya, modlar, uygulamalar, telemetri (LHM ayrıştırma) | Windows erişimi yok; kod mevcut modüllere dayanıyor ama gerçek donanımda çalıştırılmadı |
| Güç: kilitle/uyku/yeniden başlat/kapat, Wake-on-LAN ile açılış | Windows erişimi yok; ayrıca gerçek cihazı izinsiz kapatmamak için |
| Windows'ta çalışan sürümle karşılaştırma | Kumanda 8765'te TCP kabul ediyor ama HTTP cevabı vermiyor |
