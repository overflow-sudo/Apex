# Ajan Protokolü (sürüm 1)

Taşıma: `wss://<sunucu>:8771/agent`, metin çerçevelerinde JSON. En büyük mesaj 1 MB. Origin başlığı gönderen
(tarayıcı) bağlantılar reddedilir. TLS: ajan sadece eşleşmede sabitlediği CA'ya güvenir.

## Akış

```
ajan → hello {protocol, agent_version, device{hostname, os, mac}, [dev_mock]}
sunucu → hello {protocol, server_time}
  (ilk kez)  ajan → pair {code, name}            sunucu → paired {device_id, name, token}   ← bağlantı kapanır
  (normal)   ajan → authenticate {device_id, token}
             sunucu → authenticated {device_id, name, server_time, [rotate_token]}
ajan → capabilities {commands[], features{}}
sunucu → config {telemetry_interval, perms}
… ajan → heartbeat {seq, ts} (15 sn) · telemetry {ts, sample, unavailable} · device_state {state}
… sunucu → command {command_id, name, params, issued_at, expires_at, timeout}
     ajan → command_ack {command_id, accepted, [error]} → command_result {command_id, status: running|completed|failed, result, [error]}
… sunucu → finance {data} (cihazın Finance izni varsa) · error {code, message}
```

## Kurallar

| Kural | Ayrıntı |
|---|---|
| `command_id` | 128 bit rastgele (hex). Ajan gördüklerini 24 saat diske yazar; tekrar gelirse `accepted:false`. |
| Süre | `expires_at` = gönderim + 15 sn. Ajan, sunucu saat farkını düzelterek kontrol eder; geçmişse reddeder. |
| ACK | Sunucu 10 sn içinde ACK görmezse **Timeout**. Sonuç `timeout` (katalogda komut başına) içinde gelmezse **Timeout**; geç gelen sonuç yok sayılır. |
| Doğrulama | Ajan parametreleri katalogla tekrar doğrular; fazla/eksik/yanlış tür → reddeder. Bildirmediği komutu çalıştırmaz. |
| Eşzamanlılık | Ajan en fazla 4 komutu aynı anda yürütür; kumanda çekirdeğinin kilidi (`registry.call`) ayrıca sıralar. |
| Heartbeat | Ajan 15 sn'de bir; sunucu 45 sn duymazsa bağlantıyı kapatır. |
| Yeniden bağlanma | 1 sn'den 60 sn'ye üstel, ±%20 rastgele. 60 sn'den uzun süren oturumdan sonra sıfırlanır. `unauthorized`/`revoked` hatasında ajan **yeniden eşleşene kadar** denemez. |
| Jeton yenileme | 30 günde bir ya da panelden istekle: sunucu `rotate_token` gönderir, ajan önce diske yazar, yeniden bağlanır; yeni jetonla ilk girişte eskisi geçersiz olur. |
| Oturum | Windows oturumu ekranda değilse (kilit ekranı, başka kullanıcı) ajan bağlanmaz/bağlantıyı bırakır. |
| Telemetri | Okunamayan değer `null` + `unavailable{alan: "unsupported: …" | "unavailable: …"}`. Asla 0 yazılmaz. |
| Mock | `dev_mock:true` bildiren ajan, sunucu `ACC_ALLOW_MOCK=1` değilse reddedilir; panelde “GELİŞTİRME · SAHTE VERİ” bandı. |

## Komut kataloğu

Tam liste ve parametre şemaları: `merkez/protocol.py` (`COMMANDS`). Risk sınıfları: `safe`, `system`, `power`.
Onay isteyenler (`confirm`): `power.shutdown`, `power.restart`, `power.sleep`, `app.close`. Sunucu tarafında çalışan: `power.wake` (WoL).
Ekran komutları (`display.only`, `display.primary`) 20 sn içinde `display.confirm` gelmezse ajan tarafında eski düzene döner.
