#!/bin/bash
# Yedekten geri yükleme. Konteyneri DURDURUR, mevcut veritabanını .pre-restore olarak saklar, yedeği yükler, başlatır.
#   sudo ./restore.sh /mnt/backup/apex-control-center/control-center-YYYYmmdd-HHMMSS.db
set -euo pipefail
FILE="$1"; HOME_DIR="${ACC_HOME:-/opt/apex-control-center}"
DOCKER=$(command -v docker || echo /snap/bin/docker)
[ -f "$FILE" ] || { echo "dosya yok: $FILE" >&2; exit 1; }
python3 -c 'import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok"' "$FILE"
read -r -p "Control Center durdurulup $FILE geri yüklenecek. Devam? [e/H] " a; [ "$a" = "e" ] || exit 1
cd "$HOME_DIR"
"$DOCKER" compose --env-file .env -f repo/deploy/compose.yaml stop control-center
cp "$FILE" data/restore-in.db; chown 1000:1000 data/restore-in.db
"$DOCKER" compose --env-file .env -f repo/deploy/compose.yaml run --rm --no-deps control-center python -m merkez.server restore /data/restore-in.db
rm -f data/restore-in.db
"$DOCKER" compose --env-file .env -f repo/deploy/compose.yaml start control-center
echo "geri yüklendi; önceki veritabanı data/control-center.db.pre-restore"
