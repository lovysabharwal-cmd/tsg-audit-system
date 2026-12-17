#!/usr/bin/env sh
# Starts the phone test server and prints its HTTPS address. Needs Docker Desktop (or Docker Engine) running.
set -e
cd "$(dirname "$0")"
if [ ! -f .env ]; then
  rnd() { LC_ALL=C tr -dc 'A-Za-z0-9' </dev/urandom | head -c "$1"; }
  { echo "SECRET_KEY=$(rnd 64)"; echo "POSTGRES_PASSWORD=$(rnd 24)"; echo "DEMO_PASSWORD=Tsg$(rnd 8)7"; } > .env
  chmod 600 .env
fi
docker compose up -d --build
echo "Waiting for the HTTPS link..."
for i in $(seq 1 60); do
  URL=$(docker compose logs tunnel 2>/dev/null | grep -o 'https://[a-z0-9-]*\.trycloudflare\.com' | tail -1)
  [ -n "$URL" ] && break; sleep 2
done
echo
echo "Server address for the app and portal: ${URL:-not found yet, run: docker compose logs tunnel}"
echo "Demo password: $(grep DEMO_PASSWORD .env | cut -d= -f2)"
