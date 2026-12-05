#!/bin/bash
# Finance özetini üretip Control Center'ın veri klasörüne atomik olarak yazar (systemd zamanlayıcısı, 2 dk).
# Finance kapalıysa eski dosyaya dokunmaz: Control Center dosyanın yaşından "eski" olduğunu gösterir.
set -euo pipefail
ACC_DATA="${ACC_DATA:-/opt/apex-control-center/data}"
DIR="$ACC_DATA/finance"; OUT="$DIR/summary.json"
HERE="$(cd "$(dirname "$0")" && pwd)"
SNAP=/snap/bin/docker; DOCKER=$(command -v docker || echo $SNAP)
mkdir -p "$DIR"; chmod 700 "$DIR"; chown 1000:1000 "$DIR"
TMP=$(mktemp "$DIR/.summary.XXXXXX")
trap 'rm -f "$TMP"' EXIT
if ! "$DOCKER" exec -i apex-finance node --input-type=module - < "$HERE/acc-finance-summary.mjs" > "$TMP" 2>/dev/null; then
  echo "Finance konteynerine ulaşılamadı; özet güncellenmedi" >&2; exit 0
fi
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); assert isinstance(d,dict)' "$TMP"
if python3 -c 'import json,sys; sys.exit(0 if json.load(open(sys.argv[1])).get("ok") else 1)' "$TMP" || [ ! -s "$OUT" ]; then
  chmod 600 "$TMP"; chown 1000:1000 "$TMP"; mv -f "$TMP" "$OUT"; trap - EXIT
else
  echo "Finance hata bildirdi; son iyi özet korunuyor" >&2
fi
