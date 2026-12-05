# Discord eklentisi — notlar

Ses sekmesinin altında (`@section("sound", 60)`): Discord mikrofonu (sustur) ve kulaklığı (sağırlaştır), bulunduğun ses
kanalı ve kanaldakiler. Susturulunca üst çubukta "Discord · Sessiz", ses kanalındayken odak adasında kanal adı.
Discord kapalıyken hiçbir şey görünmez.

## Kurulum (bir kez, ~2 dk)
Discord ses kontrolünü sadece kayıtlı bir "uygulama"ya verir (RPC). Kendi uygulamanı oluştur:
1. https://discord.com/developers/applications → **New Application** → ad: `PC Kumanda`.
2. Sol menü **OAuth2** → **Client ID**'yi kopyala, **Reset Secret** → **Client Secret**'ı kopyala.
3. Aynı sayfada **Redirects** → **Add Redirect** → `http://localhost` → **Save Changes**.
4. Geliştirme kopyasında `eklentiler/discord/uygulama.json` dosyasını oluştur (git'e girmez, `.gitignore`):
   ```json
   {"client_id": "123...", "client_secret": "abc..."}
   ```
5. Telefonda Ses sekmesi → **Discord'a bağlan** → PC'de Discord bir izin penceresi açar → **Yetkilendir**.
   Anahtar `C:\PC_Kumanda\cache\discord\token.json`'da saklanır, bir daha sorulmaz (süresi dolunca kendiliğinden yenilenir).

Uygulamanın sahibi olduğun için Discord'un RPC onayına gerek yok (RPC ses yetkisi sadece sahip/test kullanıcılarına açık).

## Teknik
- Yerel boru `\\.\pipe\discord-ipc-0..9`, çerçeve: `<op uint32 LE><uzunluk uint32 LE><json>`. op 0 HANDSHAKE, 1 FRAME, 2 CLOSE.
- Komutlar: `AUTHORIZE` (izin penceresi → code), `AUTHENTICATE` (access_token), `GET_VOICE_SETTINGS`,
  `SET_VOICE_SETTINGS {mute|deaf}`, `GET_SELECTED_VOICE_CHANNEL`.
- code → token: `POST https://discord.com/api/oauth2/token` (önce redirect_uri'siz, olmazsa `http://localhost` ile).
  Python-urllib kullanıcı ajanı Cloudflare'e takılıyor, `DiscordBot (...)` gönderiliyor.
- **Okuyan iş parçacığı yok:** Windows'ta senkron açılmış borunun okuması sürerken aynı tutamaçta yazma bloklanır.
  Her istek tek kilit altında yaz → cevabı (nonce eşleşene kadar) oku. Olay aboneliği yok, 1,5 sn'de bir yoklanır.
  Bu yüzden "konuşuyor" göstergesi yok (SPEAKING_START olayları gerekir).

## Doğrulananlar / doğrulanmayanlar
- 2026-11-15: kod yazıldı, sözdizimi + arayüz (Discord kapalıyken bölüm gizli) test edildi.
- **Doğrulanmadı:** gerçek Discord'la izin akışı ve sustur/sağırlaştır (uygulama kimliği henüz yok). İlk kurulumda log'a bak:
  `discord: izin alındı`, `discord: bağlandı`.
