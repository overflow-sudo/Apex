# Kur.bat, otomatik başlatma, tek örnek, otomatik yeniden başlatma, log

(CLAUDE.md'den taşındı, 2026-10-31. Genel kurallar CLAUDE.md'de.)

## Otomatik başlatma (tüm kullanıcılar)
- `Kur.bat` → yönetici izni ister → `kurulum/kur.ps1`:
  - Python'u `sys.executable` ile bulur. Python `C:\Users\...` altında ya da Store'dan kurulmuşsa diğer
    kullanıcılar çalıştıramaz; bu durumda `winget ... --scope machine` ile Python 3.12'yi herkes için kurmayı önerir.
  - `C:\PC_Kumanda`'ya robocopy yapar (`__pycache__`, `logs`, `yerel`, `cache`, `*.csv`, `pc_kumanda_eski.py` hariç).
    Users grubuna (SID `S-1-5-32-545`, Türkçe adı farklı olduğu için SID kullanılıyor) değiştirme izni verir.
  - "PC Kumanda" zamanlanmış görevi: tetikleyici AtLogOn (10 sn gecikmeli), principal GroupId Users, Limited,
    süre sınırı yok, çökerse 5 kez yeniden dener. Her kullanıcı kendi oturumunda çalıştırır. Bu gerekli,
    çünkü varsayılan ses aygıtı kullanıcıya göre değişir.
  - Güvenlik duvarı: "PC Kumanda" kuralı, TCP `config.PORT`, `RemoteAddress LocalSubnet`, tüm profiller.
    Python için eski bir engelleme kuralı varsa uyarır.
  - Python yolunu `kurulum/python_yolu.txt` dosyasına yazar. Kur.bat bu dosyayı okuyup kumandayı bu
    oturum için yönetici olmadan başlatır.
- **Tek örnek (oturum başına):** `Local\PC_Kumanda` mutex'i (`core/server.py _tek_ornek`). Aynı oturumda ikinci kumanda
  log'a "zaten çalışıyor" yazıp çıkar; kendini yeniden başlatan kumanda (`PCK_RESTART`) eski süreç çıkana kadar 10 sn bekler.
- **Birden çok kullanıcı (2026-11-04):** Portu **ekrandaki** (konsol) oturumun kumandası tutar (`_ekranda`:
  `ProcessIdToSessionId` == `WTSGetActiveConsoleSessionId`). Arka plana geçen oturumun kumandası 2 sn içinde portu bırakır
  ("Oturum arka plana geçti"), ekrana gelen oturumunki boşalınca alır. Eskiden ilk oturum açan kazanıyordu: egeak'ın arka
  plandaki oturumu portu tuttu, modlar (ses/ekran kullanıcıya göre) Emir'in değil onun oturumunda değişti, "mod tuşları
  çalışmıyor" gibi göründü. Arka plandaki kumandanın `@on_start` işleri yine çalışır, sadece telefon ona bağlanmaz.
  Doğrulanan: aynı oturumda ikinci örnek çıkıyor, port alınıyor. Doğrulanmayan: gerçek kullanıcı değiştirmede devir.
- **Otomatik yeniden başlatma (`core/reloader.py`, `config.AUTO_RELOAD`):** Kökteki, `core/` ve `modules/` içindeki
  `.py` dosyaları (`_` ile başlayanlar ve `pc_kumanda_eski.py` hariç) 2 sn'de bir izlenir. Değişiklik 2 sn sabit kalınca
  hepsi derlenir; sözdizimi hatası varsa yeniden başlatılmaz (log: "yeniden başlatılmadı"). Yoksa `@on_stop` kancaları
  çalışır (media.ps1 sürecini öldürür), aynı Python ile yeni süreç açılır (`PCK_RESTART=1` → `serve()` portu 10 sn
  boyunca tekrar dener), eski süreç soketi kapatıp `os._exit` ile çıkar. Sadece kendi klasörünü izler.
  Windows'ta test edildi (2026-10-31).
- **Kendiliğinden güncelleme (`core/guncelle.py`, `config.AUTO_UPDATE`, 2026-11-07):** Kur.bat her güncellemede
  çalıştırılmasın diye. Kaynak: `kurulum/kaynak.txt` (kur.ps1 yazar; git'e girmez) ya da `config.UPDATE_SOURCE`.
  3 sn'de bir kaynağın boyut+mtime listesine bakar, 2 sn sabit kalınca değişenleri `shutil.copy2` ile kopyalar
  (mtime da taşınır, sonraki turda aynı görünür). Kapsam robocopy ile aynı: `yerel/ cache/ logs/ .git .claude __pycache__`,
  `*.csv *.cfg`, `pc_kumanda_eski.py`, `monitor_adlari.json`, `kurulum/python_yolu.txt|kaynak.txt` hariç; kaynakta olmayan
  `modules/*.py` ve `eklentiler/<ad>/` silinir. .py değiştiyse yeniden başlatmayı reloader yapar (sözdizimi hatasında başlatmaz),
  sadece web/xml değiştiyse guncelle `reloader.restart` çağırır (server.VERSION açılışta hesaplanıyor).
  Kaynağı okuyamayan kullanıcının kumandası (başka hesabın Masaüstü'ne izin yok) bir şey yapmaz. Users grubunun
  C:\PC_Kumanda'ya değiştirme izni olduğu için yönetici gerekmez. Kur.bat artık sadece ilk kurulum ve `kurulum/` değişince.
  Doğrulanan: geçici kopyalarda eşitleme, silme, hariç tutulanlar. Doğrulanmayan: çalışan kumandada uçtan uca.
- **Log:** pythonw'da konsol yok. Çıktı `%LOCALAPPDATA%\PC_Kumanda\kumanda.log` dosyasına gider (1 MB'ı geçince sıfırlanır).
  Sorun giderirken önce bu dosyayı iste.
