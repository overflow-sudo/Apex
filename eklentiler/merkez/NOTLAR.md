# Merkez eklentisi — notlar

APEX Control Center ajanını kumandanın içinde çalıştırır. Asıl kod `merkez/agent/` (istemci, Windows bağdaştırıcısı, DPAPI deposu).

## Ne yapıyor
- `@on_start`: `AgentClient` + `WindowsAdapter` başlatır. `active` = `server._ekranda() is True`: Windows oturumu ekranda değilse
  (kilit ekranı, başka kullanıcı) bağlanmaz. `@on_stop` durdurur.
- `@status(90)` "Merkez · bağlı" etiketi; `@section("system", 90)` durum + aç/kapat; `@action("merkez.anahtar", sistem=False)`
  bağlanmayı durdurur/açar (`%LOCALAPPDATA%\PC_Kumanda\merkez\durdur` dosyası).
- Finance özetini `merkez.agent.shared.finance`'a yazar; `apex` eklentisi buradan okur.

## Ayarlar
`config.py` → `MERKEZ = {"etkin": True, "uygulamalar": {kimlik: {"ad", "yol", "argumanlar", "kapat"}}, "voicemeeter": [...]}`.
Eşleşme bilgisi ve jeton: `%LOCALAPPDATA%\PC_Kumanda\merkez\agent.json` (jeton DPAPI ile şifreli). Yerel arayüzü sadece
127.0.0.1'e kapatma: `yerel/bu_pc.json` → `"merkez": {"yerel_arayuz": false}` (kumanda yeniden başlayınca).

## Dikkat
- Komutlar `registry.call` üzerinden (çekirdek kilidi). Uzun sürecek işi `sistem=False` olmadan ekleme.
- Ekran komutları 20 sn içinde `display.confirm` gelmezse geri döner (`ROLLBACK_SECONDS`).
- Doğrulanmadı (Windows erişimi yok): SVV CSV sütun adları (`Volume Percent`, `Muted`), LHM ayrıştırma. Bkz. `docs/TEST_REPORT.md`.
