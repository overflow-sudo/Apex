# HTTP API

Taban: `https://<sunucu>:8771`. Bütün yanıtlar JSON (`{"ok": true, …}` ya da `{"ok": false, "error": "…", "error_code": "…"}`).

**Kimlik:** `acc_sid` çerezi (HttpOnly, Secure, SameSite=Strict). **POST** istekleri ayrıca:
`Content-Type: application/json`, `X-CSRF-Token: <oturumdaki csrf>`, Origin varsa sunucunun kendisi olmalı.
`Host` başlığı izin listesinde değilse **421**.

| Yöntem | Yol | Kimlik | Açıklama |
|---|---|---|---|
| GET | `/api/health` | – | `{ok, version}` (healthcheck) |
| GET | `/api/session` | – | Oturum, `csrf`, `setup_required` |
| POST | `/api/setup` | – | İlk hesap: `{code, username, password}` (kod sunucuda dosyada; bir kez) |
| POST | `/api/login` | – | `{username, password}`; IP başına 10/15 dk, kullanıcı başına 5/15 dk |
| POST | `/api/logout` · `/api/password` | ✓ | Parola değişince diğer oturumlar kapanır |
| GET | `/api/events` | ✓ | SSE: `device`, `device_deleted`, `state`, `telemetry`, `command` |
| GET | `/api/catalog` | ✓ | Komut kataloğu, durum etiketleri |
| GET | `/api/overview` | ✓ | Cihazlar + Finance + hızlı işlemler + profiller + sunucu saati |
| GET | `/api/devices` · `/api/devices/<id>` | ✓ | Cihaz özeti (çevrimiçi, yetenekler, son durum, son telemetri) |
| GET | `/api/devices/<id>/telemetry?minutes=60` | ✓ | Geçmiş noktaları |
| GET | `/api/devices/<id>/cover` | ✓ | Çalan medya kapağı |
| POST | `/api/devices/<id>/commands` | ✓ | `{name, params, confirm}` → `command`; 400 doğrulama, 409 `offline`/`needs_confirm`/`unsupported`, 429 (60/dk) |
| POST | `/api/devices/<id>/rename` · `/revoke` · `/rotate` · `/delete` | ✓ | Silme sadece erişimi kaldırılmış cihazda |
| POST | `/api/devices/<id>/settings` | ✓ | `{finance: bool, wol_mac, wol_broadcast}` |
| POST | `/api/pairing` | ✓ | `{code, key, fingerprint, expires}` (10 dk, tek kullanım) |
| GET | `/api/commands?device=` · `/api/commands/<id>` | ✓ | Komut geçmişi |
| GET | `/api/finance` | ✓ | `{ok, data, mtime, age, stale}` |
| GET | `/api/activity?limit=&before=` | ✓ | Etkinlik kaydı |
| GET/POST | `/api/settings` | ✓ | Saklama süreleri ve aralıklar (sınırlar doğrulanır) |
| POST | `/api/quick-actions` · `/api/profiles` | ✓ | `{items: […]}`; her öğe katalogla doğrulanır |
| GET | `/ca.crt` | – | Yerel CA sertifikası (cihaza güven eklemek ve eşleşme için) |
| WS | `/agent` | jeton | Ajan protokolü (AGENT_PROTOCOL.md) |
