# Sağlık eklentisi — notlar

Emir'in Apple Sağlık verilerini kumandada gösterir. Veri iPhone'daki **Atlas** uygulamasından (HealthKit) Emir'in sunucusuna
(`https://api.emiraksu.me/atlas`) gider; kumanda yalnızca günlük özeti **okur**.

```
iPhone (Atlas, HealthKit) ──POST /v1/health-data──▶ api.emiraksu.me/atlas ◀──GET /v1/summary (60 sn)── eklenti.py
Hevy ◀──GET /v1/workouts/events (10 dk, sunucuda)── atlas-hevy.timer     ◀──GET /v1/training (5 dk)───┘
```
Hevy anahtarı yalnızca sunucuda (`/etc/apps/atlas.env` → `HEVY_API_KEY`); kumanda Hevy'ye hiç bağlanmaz.

## Ne yapıyor
- **Sağlık sekmesi** (`saglik`, order 44, ikon `saglik`, 60 sn'de bir yenilenir):
  - Kalp: son nabız (ne zaman ölçüldü), bugünkü ortalama ve aralık, dinlenik nabız, HRV (+7 gün ortalaması).
  - Bugün: adım (km), aktif enerji, egzersiz dakikası; çubuklar hedefe göre dolar (kırmızı "hot" vurgusu bilerek yok: kumandada uyarı demek).
  - Son antrenman (tür, süre, mesafe, enerji, ortalama nabız) ve varsa bugünkü beslenme.
  - Son senkron zamanı Kalp başlığında; bağlantı koparsa son iyi veri kalır, başlığa "bağlantı yok" eklenir.
- **Antrenman** = Sağlık sekmesinin 2. sayfası (sola kaydır; bölümler `"page": 1`, çekirdeğin sayfalı sekmesi). Ayrı sekme değil
  (2026-11-02, Emir: rayda/üstte iki menü olmasın). Kendi widget'ı `saglik_antrenman`:
  - Solda aylık takvim (pazartesi başlar, 6 hafta). Gün rengi = o gün yapılan antrenmanın türü: vurgu rengi ağırlık
    (Hevy + Apple Sağlık kuvvet/core), gri kardiyo (yürüyüş, koşu, bisiklet...), ikisi birden çapraz yarı yarıya, koyu gri diğer
    (yoga, esneme...). Güne dokun = o günün antrenmanları (toast). Oklar = önceki/sonraki ay, ay adına dokun = bu aya dön.
    Altta renk açıklaması + bu ayki ağırlık/kardiyo gün sayısı.
  - Sağda bu hafta (antrenman, hacim, set; geçen haftayla), son Hevy antrenmanı (hareketler, en iyi set, kas grubu),
    son 30 günde kas grubu başına set ve Hevy senkron durumu.
- **Slayt** (`@extra("saglik")`): boştaki slayt gösterisi (APEX eklentisi, `apex.js` → `saglikSlayti`) için kısa özet: adım, aktif
  enerji, egzersiz (hedefe göre çubuk), son nabız + dinlenik + HRV. Özet yoksa None, slayt atlanır.
- Üst çubuktaki nabız rozeti (`@focus`) 2026-11-02'de Emir'in isteğiyle kaldırıldı. Geri ekleme.
- Sağlık sekmesi rayda **Durum** grubunda (`config.TAB_GROUPS`: Sistem · Sağlık · Portföy).

## Kurulum
1. `saglik` klasörünü **geliştirme kopyasının** `eklentiler/` klasörüne koy (`C:\Users\emir\Desktop\PC_Kumanda\eklentiler\saglik`).
2. `Kur.bat`'ı çalıştır. (Doğrudan `C:\PC_Kumanda\eklentiler\` altına koyarsan bir sonraki Kur.bat onu siler:
   Kur.bat kaynakta olmayan eklentileri çalışan kopyadan kaldırır.)
3. Log'da `eklenti yüklendi: saglik` ve `saglik: bağlandı` görünmeli.

## Anahtar
- `anahtar.txt`: yalnızca okuma yetkili (scope=read) Atlas anahtarı. Veri yazamaz, hesap silemez (sunucu 403 döner).
- `.gitignore` sayesinde git'e girmez. **Depo herkese açık: anahtarı commit'e ekleme.**
- Sunucuda (root): `bash /root/server/apps/atlas/read-token.sh list | revoke kumanda | create kumanda`.
  Yeni anahtar üretince bu dosyanın içeriğini değiştir; eklenti her istekte dosyayı yeniden okur, yeniden başlatma gerekmez.

## Ayarlar (`config.py` → `SAGLIK = {...}`, hepsi isteğe bağlı)
`url`, `saat_dilimi`, `yenile` (sn), `sekme` (False = sekme gizli, sadece slayt), `slayt` (False = slayt yok),
`adim_hedef` (10000), `kalori_hedef` (500 aktif kcal), `egzersiz_hedef` (30 dk),
`antrenman_sekme` (False = Antrenman sayfası yok), `antrenman_yenile` (300 sn).

## Sunucunun döndürdüğü özet (`GET /v1/summary`)
`heart{latest{value,ts}, today{avg,min,max,samples}, resting, walkingAvg, hrv, hrv7dAvg, hourly24h[24]}`,
`vitals{oxygenSaturation, respiratoryRate, bodyMass}`, `activityToday{steps, distanceM, activeKcal, exerciseMin}`,
`nutritionToday{kcal, proteinG, carbsG, fatG, waterMl}`, `lastWorkout{name, start, end, durationMin, distanceM, activeKcal, avgHeartRate, routePoints}`,
`lastSyncAt`. Zamanlar Unix epoch (sn). `hourly24h` şu an kullanılmıyor (ileride kendi widget'ıyla nabız grafiği).

`GET /v1/training?month=YYYY-MM`: `month, today, gridStart, days{"YYYY-MM-DD": {strength, cardio, other, minutes, titles}},
monthTotals{strengthDays, cardioDays, activeDays}, strength{lastWorkout{title, start, durationMin, volumeKg, sets,
exercises[{title, sets, best, muscle}]}, thisWeek, lastWeek, muscleSets30d[{group, sets}]}, hevy{configured, lastOkAt, lastError}`.
Hevy antrenmanı Apple Sağlık'a da yazılıyorsa (zaman çakışması ya da kaynak adı "Hevy") sunucu onu bir kez sayar.

## Takvim renkleri
Sade temaya uyar, sabit renk yok (2026-11-02, Emir: turuncu/yeşil temayla uyuşmuyordu): ağırlık `--ac` (oyunla değişir),
kardiyo `--dim`, diğer `--mute`, bugün çift halka (her dolguda görünür). Çekirdeğin `prev`/`next` ikonları medya "parça atla"
simgesi; takvim kendi `saglik_geri`/`saglik_ileri` oklarını kullanır.

## Yerleşim (780×360)
Kart ızgarası en fazla 3 sütun; her satır 3 kart. Kalp (küçük) → Bugün (büyük, `fill`) → beslenme varsa beslenme, yoksa son antrenman (küçük).
4. kart eklenirse alt satıra taşar ve "Bugün" bölümü sıfır yüksekliğe ezilir (2026-11-02'te görüldü).

## Doğrulananlar (2026-11-02, macOS'ta kumanda çekirdeği, port 8766, 780×360)
- Eklenti yükleniyor (`eklenti yüklendi: saglik`), canlı sunucuya bağlanıyor (`saglik: bağlandı`), değerler sunucu özetiyle aynı.
- Sekme 780×360'a taşmadan sığıyor.
- Okuma anahtarı veri yazamıyor / hesap silemiyor (403), anahtarsız istek 401.
- Antrenman sekmesi: sahte Hevy sunucusundan senkronlanan 12 antrenmanla takvim, ay değiştirme, güne dokununca toast,
  son antrenman listesi, kas grupları 780×360'ta doğru; Hevy bağlı değilken "Henüz ağırlık antrenmanı yok" görünümü doğru.

## Doğrulanmayanlar
- Windows'taki gerçek kumanda (C:\PC_Kumanda, pythonw) ve gerçek eski Android telefon.
- Windows Python'unun Let's Encrypt sertifikasını doğrulaması (Windows sertifika deposundan gelir, normalde sorun olmaz).
- Beslenme satırı (henüz beslenme verisi yok).
- Gerçek Hevy hesabıyla senkron (Hevy Pro anahtarı henüz eklenmedi). Gerçek veride uzun hareket adları ve çok hareketli
  antrenmanlar (liste kaydırılabilir) denenmedi.

## Tuzaklar
- Adım/mesafe: iPhone ve Watch aynı adımı ayrı kaydeder. Sunucu her metrik için en yüksek toplamlı kaynağı alır (çift sayım yok),
  bu yüzden Sağlık uygulamasındaki sayıyla birkaç yüz adım farklı olabilir.
- "Bugün" sunucuda `saat_dilimi`'ne göre hesaplanır; PC saati farklıysa "dk önce" metinleri biraz kayabilir.
