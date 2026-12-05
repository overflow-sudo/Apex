#!/bin/bash
# Tutarlı SQLite yedeği (sunucu çalışırken) + harici diske kopya. Zamanlayıcı: acc-backup.timer (günlük).
#   ./backup.sh [hedef klasör]     (varsayılan /mnt/backup/apex-control-center)
set -euo pipefail
HOME_DIR="${ACC_HOME:-/opt/apex-control-center}"
DEST="${1:-/mnt/backup/apex-control-center}"
DOCKER=$(command -v docker || echo /snap/bin/docker)
"$DOCKER" exec apex-control-center python -m merkez.server backup /data/backups >/dev/null
LAST=$(ls -1t "$HOME_DIR"/data/backups/control-center-*.db | head -1)
if mountpoint -q "$(dirname "$DEST")" 2>/dev/null || [ -d "$DEST" ]; then
  mkdir -p "$DEST"; chmod 700 "$DEST"
  cp --preserve=timestamps "$LAST" "$DEST/"     # harici disk sahiplik değişikliğini desteklemeyebilir
  cp "$HOME_DIR/tls/ca.crt" "$DEST/ca.crt"
  # CA özel anahtarı ve sunucu anahtarı da yedeklenir: kaybolursa bütün ajanlar yeniden eşleşmek zorunda kalır
  tar -C "$HOME_DIR" -czf "$DEST/tls-$(date +%Y%m%d).tgz" tls && { chmod 600 "$DEST"/tls-*.tgz 2>/dev/null || true; }
  ls -1t "$DEST"/control-center-*.db | tail -n +31 | xargs -r rm -f
  ls -1t "$DEST"/tls-*.tgz | tail -n +8 | xargs -r rm -f
  echo "yedek: $DEST/$(basename "$LAST")"
else
  echo "UYARI: $DEST yok; yedek sadece $LAST" >&2
fi
