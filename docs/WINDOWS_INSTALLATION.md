# Windows Kurulumu (ajan)

> **Durum: Blocked (doğrulanmadı).** Bu dosyalar Windows'a erişim olmadan hazırlandı. Sunucudan PC'ye yönetim erişimi
> (SSH/RDP/WinRM) yok; aşağıdaki adımlar PC başında yapılmalı ve sonuçları TEST_REPORT.md'ye işlenmeli.

Ajan ayrı bir program değil: mevcut **PC Kumanda** içinde `eklentiler/merkez` eklentisi olarak çalışır. Kur.bat'ın
oluşturduğu zamanlanmış görev (oturum açınca, **Limited** = yönetici değil) aynen kullanılır; yeni görev ya da hizmet yok.

## Ön koşul

1. Bu dal Windows'taki geliştirme klasörüne alınmalı. **Dikkat:** kumandanın kendiliğinden güncellemesi
   (`core/guncelle.py`) `kurulum/kaynak.txt` içindeki klasörden kopyalar; GitHub'dan değil. Geliştirme klasörünü bu dala
   geçirmek çalışan kumandayı da günceller. Önce mevcut sürümü yedekle (`C:\PC_Kumanda` klasörünün kopyası).
2. Panelde hesap kurulmuş olmalı (SERVER_DEPLOYMENT.md).

## Eşleştirme (yönetici izni gerekmez)

1. Panel → **Cihazlar** → *Kurulum anahtarı oluştur* (10 dk geçerli, tek kullanım).
2. Windows'ta `C:\PC_Kumanda\Merkez_Esle.bat` çalıştır, sorulara cevap ver:
   - **Kurulum anahtarı** (`acc1:…`): sunucu adresi, port, kod ve CA parmak izi içinde.
   - **Cihaz adı** (varsayılan bilgisayar adı).
   - **Otomatik bağlansın mı?** Hayır denirse kayıt yapılır ama bağlanmaz (`Merkez_Esle.bat --baslat`).
   - **Yerel arayüz telefondan açılsın mı?** Hayır: kumanda sadece 127.0.0.1'de dinler (yeniden başlatınca).
3. Araç CA sertifikasını indirir, parmak izini anahtardakiyle karşılaştırır, eşleşir ve **bağlantı testi** yapar.
4. Jeton `%LOCALAPPDATA%\PC_Kumanda\merkez\agent.json` içinde **DPAPI** (kullanıcıya bağlı) ile şifreli durur.

## Kullanıcı kontrolü

- Kumanda yerel arayüzü → Sistem → **Merkez** bölümü: durum ve *bağlantıyı aç/kapat*.
- `Merkez_Durdur.bat`: bağlanmayı durdurur (kayıt silinmez). `Merkez_Esle.bat --durum`: kayıt + test.
- `Merkez_Esle.bat --unut`: bu PC'nin kaydını siler (panelden de *Erişimi kaldır*).
- Tamamen kapatmak: `eklentiler\merkez` klasörünü `_merkez` yap. Yerel ayarlar (`yerel\bu_pc.json`, `config.py`) hiçbir adımda silinmez.

## İsteğe bağlı ayarlar (`config.py`)

```python
MERKEZ = {
    "etkin": True,
    "uygulamalar": {            # panelden başlatılabilecekler: kimlik → yol. Panel yol/komut gönderemez.
        "spotify": {"ad": "Spotify", "yol": r"C:\Users\…\Spotify.exe", "argumanlar": [],
                    "kapat": "Spotify.exe"},   # "kapat" verilirse panelden kapatılabilir (taskkill, /F olmadan)
    },
    "voicemeeter": ["Oyun.xml", "Muzik.xml"],   # yüklenebilecek profiller
}
```

## Apex Finance eklentisi

Varsayılan kaynak artık `merkez`: Windows'ta ikinci bir Finance (Node) çalıştırılmaz, `otomatik_ac` kapalı. Eski
davranış için `yerel/bu_pc.json` → `"apex": {"kaynak": "yerel", "otomatik_ac": true}`.

## Kaldırma

`Merkez_Esle.bat --unut` + panelden erişimi kaldır. Kumandanın kendisi için mevcut `Kaldir.bat` değişmedi.
