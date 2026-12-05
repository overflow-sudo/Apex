# Yol Haritası

## Önce (Windows başında, sırayla)

1. Windows'ta sürüm karşılaştırması ve mevcut kurulumun yedeği.
2. Ajan eşleştirme + bağlantı testi; ses, ekran (geri dönüş dahil), medya, modlar, telemetri doğrulaması → TEST_REPORT.md.
3. SVV CSV sütun adları ve LibreHardwareMonitor alanlarının gerçek çıktıyla karşılaştırılması.
4. Wake-on-LAN: BIOS + ağ kartı ayarları, kapalıyken açma denemesi (kullanıcı başındayken).
5. Güç komutlarının (kilitle/uyku) kullanıcı başındayken denenmesi.

## Sonra

- Rol/izin: salt izleyici hesap (kiosk), cihaz başına komut izinleri.
- Parlaklık (DDC/CI) — şu an “desteklenmiyor” olarak bildiriliyor.
- Panelden cihaz başına uygulama izin listesi yönetimi (yine yol/komut girişi olmadan, PC'de onaylı).
- Telemetri geçmişi için saatlik özetleme (uzun aralıklar daha hafif).
- Yerel CA'yı cihazlara dağıtmak için QR kodlu sayfa.
- Yerel kumandanın G1/G6/G7 önerilerinin kurulum betiğine eklenmesi (kullanıcı onayıyla).

## Onay gerektirenler (yapılmadı)

- `main`e birleştirme ve GitHub'a gönderme (depo herkese açık).
- İnternet erişimi / alan adı / Cloudflare Tunnel.
- Windows'taki çalışan sürümün güncellenmesi.
