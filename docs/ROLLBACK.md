# Geri Alma

Her adım bağımsız geri alınabilir; hiçbiri mevcut servisleri ya da Finance verisini değiştirmez.

## Sunucu

```bash
cd /opt/apex-control-center
docker compose --env-file .env -f repo/deploy/compose.yaml down          # konteyneri kaldırır, veri kalır
sudo systemctl disable --now acc-finance-summary.timer acc-backup.timer
sudo rm /etc/systemd/system/acc-finance-summary.{service,timer} /etc/systemd/system/acc-backup.{service,timer}
sudo systemctl daemon-reload
```

Tamamen silmek (veri dahil — önce yedek alın, **onay gerektirir**): `/home/<kullanıcı>/apex-control-center`,
`/opt/apex-control-center` bağlantısı ve `docker rmi apex-control-center:local`. `/mnt/backup/apex-control-center` ayrı silinir.

Sürüm geri alma: `git -C repo checkout <önceki commit>` + `up -d --build`. Veritabanı: `deploy/restore.sh <yedek>`.

## Windows

1. `Merkez_Durdur.bat` (anında) ya da `eklentiler\merkez` → `_merkez` (kumanda yeniden başlayınca eklenti yüklenmez).
2. Panelden *Erişimi kaldır*.
3. Finance eklentisinin eski davranışı: `yerel\bu_pc.json` → `"apex": {"kaynak": "yerel", "otomatik_ac": true}`.
4. Yerel arayüz yalnızca 127.0.0.1'e kapatıldıysa: `"merkez": {"yerel_arayuz": true}` ve kumandayı yeniden başlat.
5. Kod tamamen geri: geliştirme klasörünü (`kurulum/kaynak.txt`) önceki commit'e (`9a39c5a`) almak; kumanda kendiliğinden günceller.
   Ya da `C:\PC_Kumanda`'nın kurulum öncesi kopyasını geri koymak.

## Yerel kumanda sertleştirmesi

`core/server.py` değişiklikleri geriye uyumlu (aynı istemciler çalışır). Sorun olursa: telefondan farklı bir adla
erişiliyorsa `config.py` → `EK_HOSTLAR = ["pc-adi.local"]`; tamamen geri almak için "Yerel kumanda sertleştirme" commit'ini `git revert` et (`git log --oneline -- core/server.py`).
