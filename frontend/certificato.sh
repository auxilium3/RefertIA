#!/bin/sh
# Al primo avvio crea un certificato autofirmato per localhost (RNF-SEC-02).
set -e
cd /etc/nginx/certificati
if [ ! -f server.crt ]; then
  openssl req -x509 -newkey rsa:2048 -nodes -days 365 -keyout server.key -out server.crt \
    -subj "/CN=localhost" -addext "subjectAltName=DNS:localhost,IP:127.0.0.1" 2>/dev/null
fi
