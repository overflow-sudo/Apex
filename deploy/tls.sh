#!/bin/bash
# Yerel CA + sunucu sertifikası üretir (bir kez). CA anahtarı sadece imzalamak için; sunucu konteyneri onu GÖRMEZ.
#   ./tls.sh <tls klasörü> <ip,ip,...> [dns,dns,...]
# Ajan eşleşmede CA parmak izini doğrular ve sabitler. Sertifika yenilemek için server.* silinip tekrar çalıştırılır
# (CA aynı kaldığı sürece ajanların yeniden eşleşmesi gerekmez).
set -euo pipefail
DIR="$1"; IPS="$2"; DNS="${3:-localhost}"
mkdir -p "$DIR/ca-private"; chmod 700 "$DIR" "$DIR/ca-private"
cd "$DIR"
if [ ! -f ca.crt ]; then
  openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -days 3650 \
    -keyout ca-private/ca.key -out ca.crt -subj "/CN=APEX Control Center Local CA" \
    -addext "basicConstraints=critical,CA:TRUE,pathlen:0" -addext "keyUsage=critical,keyCertSign,cRLSign" 2>/dev/null
  chmod 600 ca-private/ca.key; echo "CA oluşturuldu"
fi
if [ ! -f server.crt ]; then
  SAN=""
  IFS=',' read -ra A <<< "$IPS"; for i in "${A[@]}"; do SAN="${SAN:+$SAN,}IP:$i"; done
  IFS=',' read -ra B <<< "$DNS"; for d in "${B[@]}"; do SAN="${SAN:+$SAN,}DNS:$d"; done
  openssl req -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -keyout server.key -out server.csr \
    -subj "/CN=APEX Control Center" 2>/dev/null
  printf "subjectAltName=%s\nbasicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\nextendedKeyUsage=serverAuth\n" "$SAN" > server.ext
  openssl x509 -req -in server.csr -CA ca.crt -CAkey ca-private/ca.key -CAcreateserial -days 825 \
    -extfile server.ext -out server.crt 2>/dev/null
  cat ca.crt >> server.crt                      # zincir: sunucu + CA
  rm -f server.csr server.ext ca.srl; chmod 600 server.key; echo "sunucu sertifikası: $SAN"
fi
openssl x509 -in ca.crt -noout -fingerprint -sha256 | sed 's/^/CA /'
