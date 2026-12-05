# Sunucu Kurulumu (Ubuntu, Docker Compose)

İlk kurulum **sadece yerel ağ** içindir. Alan adı, Cloudflare Tunnel ya da internetten erişim açmak ayrı onay gerektirir.

## Klasör düzeni

```
/opt/apex-control-center  → /home/<kullanıcı>/apex-control-center   (snap Docker /opt'u bağlayamadığı için bağlantı)
├── repo/        bu deponun kopyası (feature/centralized-control-center)
├── .env         ayarlar (600)
├── data/        SQLite, kurulum kodu, Finance özeti, yedekler   (uid 1000, 700) → konteynerde /data
└── tls/         ca.crt, server.crt, server.key (konteynere salt okunur), ca-private/ca.key (konteyner GÖRMEZ)
```

## Kurulum

```bash
H=/home/<kullanıcı>/apex-control-center
mkdir -p $H && git clone -b feature/centralized-control-center <depo> $H/repo
install -d -o 1000 -g 1000 -m 700 $H/data
bash $H/repo/deploy/tls.sh $H/tls <sunucu-lan-ip>,127.0.0.1 <ad>,<ad>.lan,localhost    # 1000 kullanıcısıyla
cp $H/repo/deploy/.env.example $H/.env && chmod 600 $H/.env      # ACC_BIND ve ACC_ALLOWED_HOSTS'u düzenle
sudo ln -s $H /opt/apex-control-center
cd /opt/apex-control-center && docker compose --env-file .env -f repo/deploy/compose.yaml up -d --build
```

Konteyner: root olmayan kullanıcı (1000), salt okunur kök dosya sistemi, `cap_drop: ALL`, 256 MB bellek sınırı,
`restart: unless-stopped`, HTTPS healthcheck, json-file log döndürme (10 MB × 3), host ağı (LAN ajanları + WoL yayını).
`no-new-privileges` snap Docker'da başlatmayı engellediği için kullanılmıyor (bkz. SECURITY.md).

## İlk hesap

Sunucu ilk açılışta kurulum kodunu **dosyaya** yazar (log'a ya da ekrana yazmaz):

```bash
sudo cat /opt/apex-control-center/data/setup-code.txt
```

Tarayıcıda `https://<sunucu-lan-ip>:8771` → kodu, kullanıcı adını, parolayı (en az 10 karakter) gir. Kod kullanılınca dosya silinir.
Tarayıcı sertifika uyarısı verir: *Ayarlar → Sertifika → CA sertifikasını indir* ile cihaza yüklenebilir.
Parola unutulursa: `docker exec -it apex-control-center python -m merkez.server reset-password <kullanıcı>`.

## Finance özeti

```bash
sudo install -m 644 repo/deploy/finance/acc-finance-summary.{service,timer} /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now acc-finance-summary.timer
```

Her 2 dakikada `apex-finance` konteynerinde salt okunur bir sorgu çalıştırır, `data/finance/summary.json` dosyasını
atomik yazar. Finance kapalıysa son iyi özet korunur, panel “özet eski” der.

## Homepage kartı (isteğe bağlı)

`deploy/homepage/acc-homepage-summary.py`, [Homepage](https://gethomepage.dev) panosunun `customapi` kartı için
küçük bir JSON özeti yazar: çevrimiçi durumu, CPU/GPU (% · °C), RAM, aktif mod ve çalan medya. Veritabanını
**salt okunur** açar; komut göndermez, ağ kullanmaz. Çıktıda anahtar, token, IP veya MAC yoktur.

- Servis `emir` kullanıcısıyla çalışır (`ProtectSystem=strict`, `PrivateNetwork=yes`); yalnızca çıktı klasörüne yazabilir.
- Çevrimiçi kararı son telemetri satırına göre verilir (bağlıyken `history_every` sn'de bir yazılır).
- `acc-homepage-summary.service` içindeki yolları kendi kurulumuna göre düzenle, ardından
  `systemctl enable --now acc-homepage-summary.timer` (dakikada bir).
- Homepage `public/` klasöründeki dosyaları açılışta tarar: yeni dosya ilk kez eklendiğinde Homepage'i bir kez yeniden başlat.

Homepage `services.yaml` örneği:

```yaml
- APEX Control Center:
    icon: mdi-monitor-dashboard
    href: https://<sunucu>:8771
    widget:
      type: customapi
      url: http://127.0.0.1:3000/<public-yolu>/control-center.json
      refreshInterval: 30000
      display: list
      mappings:
        - {field: status, label: Durum}
        - {field: mode, label: Mod}
        - {field: cpu, label: CPU}
        - {field: gpu, label: GPU}
        - {field: ram, label: RAM}
        - {field: media, label: Çalan}
```

## Yedekleme ve geri yükleme

```bash
sudo install -m 644 repo/deploy/acc-backup.{service,timer} /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now acc-backup.timer      # her gün 04:20
sudo ACC_HOME=/opt/apex-control-center repo/deploy/backup.sh                       # elle
sudo ACC_HOME=/opt/apex-control-center repo/deploy/restore.sh /mnt/backup/apex-control-center/control-center-….db
```

Yedek: SQLite yedekleme API'si (sunucu çalışırken tutarlı) + bütünlük denetimi; `/mnt/backup/apex-control-center`'a
kopya (son 30) ve TLS klasörü (CA anahtarı dahil — kaybolursa bütün ajanlar yeniden eşleşmeli). Geri yükleme
konteyneri durdurur, mevcut veritabanını `.pre-restore-…` olarak saklar.

## Güncelleme

```bash
cd /opt/apex-control-center && git -C repo pull && docker compose --env-file .env -f repo/deploy/compose.yaml up -d --build
```

## Durum

```bash
docker ps --filter name=apex-control-center        # (healthy)
docker logs --tail 50 apex-control-center
systemctl list-timers 'acc-*'
```
