# OBS eklentisi — notlar

OBS sekmesi (order 38, sadece `obs64.exe` açıkken görünür): kayıt başlat/durdur, duraklat, yayın, replay kaydet
(replay buffer açıksa), sahne listesi, masaüstü sesi / mikrofon kapatma. Kayıt ya da yayın sürerken odak adasında süre
(öncelik 80, `alert`).

## Bağlantı
- OBS 28+ içindeki obs-websocket v5, `ws://127.0.0.1:4455`. Port ve şifre OBS'nin kendi ayarından okunur:
  `%APPDATA%\obs-studio\plugin_config\obs-websocket\config.json` (`server_port`, `server_password`, `auth_required`).
  `config.py`'de `OBS = {"port": ..., "sifre": ...}` ile ezilebilir.
- Sunucu kapalıysa sekmede yol tarifi çıkar: OBS → Araçlar → WebSocket Sunucusu Ayarları → etkinleştir.
  2026-11-15'te bu PC'de `server_enabled` ayar dosyasından açıldı (yedek: `config.json.pck_yedek`).
- Kimlik: `base64(sha256(base64(sha256(şifre + salt)) + challenge))`. Kendi küçük websocket istemcisi (stdlib).
- Olay aboneliği yok (`eventSubscriptions: 0`); durum 2 sn'de bir (kayıt/yayın sürerken 1 sn) yoklanır:
  `GetRecordStatus`, `GetStreamStatus`, `GetReplayBufferStatus` (yoksa hata → gizli), `GetSceneList` (liste alttan üste,
  ters çevrilir), `GetSpecialInputs` + `GetInputMute`.
- Eylemler: `ToggleRecord`, `ToggleRecordPause`, `ToggleStream`, `SaveReplayBuffer`, `SetCurrentProgramScene`, `ToggleInputMute`.

## Doğrulananlar
- 2026-11-15: OBS 32.2.2 / websocket 5.7.4 ile bağlantı + kimlik, durum okuma, mikrofon kapat/aç, hatalı sahne adı hatası.
  Arayüz 780×360'ta kontrol edildi.
- **Doğrulanmadı:** kayıt/yayın/duraklat/replay düğmeleri (dosya oluşturmamak için denenmedi).
