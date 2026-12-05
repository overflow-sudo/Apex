# APEX Control Center — Mimari

```
 Telefon / tablet / eski Android / kiosk          Ubuntu sunucu (LAN)                    Windows PC
 ┌──────────────────────────┐   HTTPS (çerez,   ┌───────────────────────────────┐  WSS   ┌───────────────────────────┐
 │ Web paneli (Türkçe, ES5) │──CSRF, SSE)──────▶│ Control Server  :8771          │◀──────│ PC Kumanda (pythonw)       │
 └──────────────────────────┘                   │  App (HTTP API + statik)       │ TLS,  │  └ eklentiler/merkez       │
                                                │  Hub (ajan oturumları, komut   │ sabit │     AgentClient            │
                                                │       yönlendirme, telemetri)  │ CA    │     WindowsAdapter ─▶ mevcut│
                                                │  SQLite (control-center.db)    │       │       modüller (registry)  │
                                                └──────────────┬────────────────┘       └───────────────────────────┘
                                                               │ dosya okur (salt okunur)
                                       systemd zamanlayıcı ───▶ data/finance/summary.json ◀── docker exec apex-finance (salt okunur sorgu)
```

## Bileşenler

| Bileşen | Kod | Görev |
|---|---|---|
| Protokol | `merkez/protocol.py` | Mesaj türleri, komut kataloğu (27 komut), parametre şemaları, durum sabitleri. Sunucu ve ajan **aynı dosyayı** kullanır. |
| WebSocket | `merkez/ws.py` | RFC 6455, sadece stdlib. TLS G/Ç'si tek kilitle sıralanır (OpenSSL nesnesi iş parçacıkları arasında paylaşılamaz). |
| Sunucu | `merkez/server/` | `app.py` HTTP API + statik dosya + güvenlik başlıkları; `hub.py` ajan oturumları, komut yaşam döngüsü, telemetri, Finance; `db.py` SQLite; `auth.py` scrypt, oturum, hız sınırı. |
| Panel | `merkez/web/` | Derleme adımı yok. ES5 (eski Android Chrome), SSE ile canlı güncelleme. |
| Ajan | `merkez/agent/` | `client.py` bağlantı, yeniden bağlanma, tekrar/süre koruması; `windows.py` mevcut kumanda modüllerine köprü; `store.py` DPAPI ile jeton; `mock.py` sadece geliştirme. |
| Kumanda eklentisi | `eklentiler/merkez/` | Ajanı kumanda başlarken başlatır; yerel arayüzde durum + aç/kapat anahtarı. |
| Finance | `deploy/finance/` | Finance konteyneri içinde salt okunur sorgu, özet JSON'u atomik yazılır. |

## Temel kararlar

- **Tek dil, sıfır bağımlılık:** sunucu ve ajan Python stdlib. Sunucu ~25 MB RAM. Redis/kuyruk yok; SQLite (WAL).
- **Ajan dışarı bağlanır:** Windows'ta yeni port açılmaz. Komutlar kalıcı WebSocket üzerinden iner.
- **Komut kuyruğu yok:** çevrimdışı cihaza komut **Rejected**; bağlantı koparsa sürmekte olan komut **Failed (sonuç bilinmiyor)**. Hiçbir güç/sistem komutu sonradan çalışmaz.
- **Ajan ayrıca doğrular:** sunucudan gelen her komut ajan tarafında katalogla yeniden doğrulanır; tekrar eden `command_id` ve süresi dolmuş komut reddedilir.
- **Kabuk yok:** katalog dışı komut, yol ya da serbest metin çalıştırma yolu yok. Uygulama başlatma Windows'taki `config.py` izin listesinden kimlikle.
- **Finance ayrık:** Control Center Finance veritabanına bağlanmaz; sadece özet dosyasını okur. Finance kapalıysa panel “özet eski / yok” gösterir, gerisi çalışır.
- **Mevcut kumanda korunur:** yerel arayüz (8765) olduğu gibi çalışır; merkez eklentisi kapatılırsa (`eklentiler/_merkez`) davranış eskisiyle aynıdır.

## Veri modeli (SQLite)

`users`, `sessions` (sha256 oturum kimliği), `devices` (jeton özetleri, yetkiler, yetenekler, son durum, WoL), `pairing_codes`
(özet, tek kullanım), `commands` (yaşam döngüsü), `telemetry` (sıkıştırılmış örnekler, saklama süresi ayarlı),
`audit` (etkinlik kaydı), `settings`, `meta`.

## Komut yaşam döngüsü

```
Pending ─▶ Sent ─▶ Acknowledged ─▶ Running ─▶ Completed
   │         │           │             └────▶ Failed
   │         │           └ (sonuç süresi) ──▶ Timeout
   │         └ (ACK 10 sn içinde yok) ──────▶ Timeout
   └ doğrulama / yetki / çevrimdışı ────────▶ Rejected
 Bağlantı koparsa uçuştaki komutlar ────────▶ Failed ("sonuç bilinmiyor")
```
