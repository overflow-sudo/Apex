# Güvenlik

## Tehdit modeli

Ev ağı, tek yönetici. Korunanlar: PC'nin kapatılması/kullanılamaz hale gelmesi, Finance verisi, oturum ve jetonlar.
Kapsam dışı (bu sürümde): internetten erişim (açılmadı), çok kullanıcılı rol yönetimi.

## Önlemler

| Alan | Uygulama |
|---|---|
| Parola | scrypt (N=2^14, r=8, p=1, 16 bayt tuz), en az 10 karakter; bilinmeyen kullanıcıda da aynı süre (sahte özet) |
| Oturum | 256 bit rastgele kimlik, veritabanında sha256; `HttpOnly; Secure; SameSite=Strict`; 7 gün hareketsizlik / 30 gün üst sınır; parola değişince diğer oturumlar kapanır |
| CSRF | Her POST: `application/json` + `X-CSRF-Token` + Origin denetimi |
| DNS rebinding | `Host` izin listesi (bind adresleri + `ACC_ALLOWED_HOSTS`), aksi 421 |
| Başlıklar | CSP (`default-src 'self'`, satır içi betik/stil yok, `frame-ancestors 'none'`), nosniff, no-referrer, HSTS yok (yerel CA) |
| Hız sınırı | Giriş: IP 10/15 dk, kullanıcı 5/15 dk; eşleştirme: IP 5/10 dk; komut: kullanıcı 60/dk |
| TLS | TLS 1.2+, yerel CA (P-256). CA anahtarı konteynerde yok. Ajan CA'yı eşleşmede parmak iziyle doğrulayıp sabitler |
| Eşleştirme | 8 karakter, 10 dk, tek kullanım (koşullu UPDATE), özet olarak saklanır; kullanıcı panelde kendisi oluşturur |
| Cihaz jetonu | 256 bit, sunucuda sha256; Windows'ta DPAPI (CurrentUser + ek entropi); 30 günde bir / istekle yenileme; erişim kaldırma anında bağlantıyı keser |
| Komut | Katalog dışı komut yok, parametre şeması iki tarafta doğrulanır, güç komutları açık onay ister, çevrimdışı komut kuyruğa alınmaz, tekrar/süresi dolmuş komut reddedilir |
| Kabuk | Panelden terminal/PowerShell/CMD/yol çalıştırma yok. Uygulamalar sadece PC'deki izin listesinden (kimlikle) |
| Ajan | Yönetici izni yok (görev `RunLevel Limited`), kullanıcı durdurabilir ve görebilir (yerel arayüz + bat dosyaları). Klavye kaydı, ekran görüntüsü, pencere başlığı toplama yok (uygulama listesinde sadece süreç adı) |
| Finance | Salt okunur özet dosyası; cihaz başına izin; Finance veritabanına yazma yolu yok |
| Etkinlik kaydı | Giriş, eşleştirme, bağlantı, her komut, ayar değişiklikleri (IP ile). Parola/jeton/kod asla kaydedilmez |
| Gizli bilgi | Depoda gizli anahtar yok. `.env` gizli değer içermez; kurulum kodu sadece dosyada (600) |
| Konteyner | uid 1000, salt okunur kök, `cap_drop: ALL`, bellek/pid sınırı |

## Bilinen sınırlar

- `no-new-privileges` bu sunucudaki snap Docker + AppArmor ile `exec: operation not permitted` verdiği için kapalı. `cap_drop: ALL` yetki sınırını boşalttığından setuid ile yetki yükseltme yine mümkün değil.
- Tek kullanıcı rolü: oturum açan herkes yönetici. Cihaz başına izin şimdilik sadece Finance için.
- Yerel CA tarayıcıya elle yüklenmezse sertifika uyarısı görülür.

## Mevcut yerel kumanda (8765)

Bu dalda: `/api/action` JSON Content-Type zorunlu (CSRF), Host denetimi, PIN sabit zamanlı karşılaştırma, yerel arayüzü
sadece 127.0.0.1'e kapatma seçeneği. **Öneriler** (kullanıcı kararı): PIN belirle (G1), güvenlik duvarı kuralını
`Profile Private` yap (G6), `C:\PC_Kumanda` için Users yazma iznini kaldır ve kendiliğinden güncellemeyi yalnızca yönetici
yazabilen bir klasörden yap (G7). Ayrıntı: REPOSITORY_AUDIT.md §5.
