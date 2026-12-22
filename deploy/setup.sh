#!/usr/bin/env bash
# One-time setup of DevPulse with HTTPS on a fresh Linux server (Ubuntu/Debian).
#   git clone <repo> devpulse && cd devpulse && ./deploy/setup.sh
# Asks for the domain and e-mail, writes .env (with a generated encryption key), checks DNS and starts
# DevPulse behind Caddy, which obtains the SSL certificate. Safe to run again: existing values are kept.
set -euo pipefail
cd "$(dirname "$0")/.."

say() { printf '\n\033[1m%s\033[0m\n' "$*"; }

if ! command -v docker >/dev/null 2>&1 || ! docker compose version >/dev/null 2>&1; then
  say "Docker with the compose plugin is required. Install it with:"
  echo "  curl -fsSL https://get.docker.com | sh"
  exit 1
fi

touch .env
chmod 600 .env
get() { grep -E "^$1=" .env | tail -1 | cut -d= -f2- || true; }
put() {
  if grep -qE "^$1=" .env; then sed -i "s|^$1=.*|$1=$2|" .env; else echo "$1=$2" >> .env; fi
}

# Public IPv4 of this server (used for the no-domain address and the DNS check).
server_ip=$(curl -fsS4 --max-time 5 https://api.ipify.org 2>/dev/null || curl -fsS4 --max-time 5 https://ifconfig.me 2>/dev/null || true)
[ -n "$server_ip" ] || server_ip=$(hostname -I 2>/dev/null | awk '{print $1}')

domain=$(get DOMAIN)
if [ -z "$domain" ]; then
  echo "Domain for DevPulse, e.g. devpulse.example.com."
  echo "No domain? Press Enter to use a free address that points at this server: ${server_ip//./-}.sslip.io"
  read -rp "Domain: " domain
  domain=${domain#http://}; domain=${domain#https://}; domain=${domain%%/*}
  if [ -z "$domain" ]; then
    [ -n "$server_ip" ] || { echo "Could not detect this server's public IP; enter a domain instead."; exit 1; }
    domain="${server_ip//./-}.sslip.io"
  fi
  put DOMAIN "$domain"
fi

email=$(get ACME_EMAIL)
if [ -z "$email" ]; then
  read -rp "E-mail for Let's Encrypt certificate notices: " email
  [ -n "$email" ] || { echo "An e-mail is required."; exit 1; }
  put ACME_EMAIL "$email"
fi

if [ -z "$(get DEVPULSE_SECRET_KEY)" ]; then
  put DEVPULSE_SECRET_KEY "$(openssl rand -base64 32 | tr '+/' '-_')"
  say "Generated DEVPULSE_SECRET_KEY in .env. Back up .env: without this key stored provider keys cannot be read."
fi
[ -n "$(get ALLOW_REGISTRATION)" ] || put ALLOW_REGISTRATION true
[ -n "$(get DOCS_ENABLED)" ] || put DOCS_ENABLED false

say "Checking DNS for $domain"
dns_ip=$(getent ahostsv4 "$domain" | awk 'NR==1{print $1}' || true)
echo "  this server: ${server_ip:-unknown}"
echo "  $domain:   ${dns_ip:-not found}"
if [ -z "$dns_ip" ] || { [ -n "$server_ip" ] && [ "$dns_ip" != "$server_ip" ]; }; then
  echo "  Point an A record for $domain at ${server_ip:-the IP of this server} first."
  echo "  Caddy keeps retrying, so you can also continue and fix DNS afterwards."
  read -rp "Continue anyway? [y/N] " go
  [ "${go,,}" = "y" ] || exit 1
fi

files=(-f docker-compose.yml -f docker-compose.https.yml)
[ -n "$(get POSTGRES_PASSWORD)" ] && files+=(-f docker-compose.postgres.yml)

say "Building and starting DevPulse (first build takes a few minutes)"
docker compose "${files[@]}" up -d --build

say "Waiting for the certificate and the app"
for _ in $(seq 1 60); do
  if curl -fsS --max-time 5 "https://$domain/api/health" >/dev/null 2>&1; then
    say "DevPulse is live: https://$domain"
    echo "Next: open it, create your account, then set ALLOW_REGISTRATION=false in .env and run:"
    echo "  docker compose ${files[*]} up -d"
    exit 0
  fi
  sleep 5
done
say "Not reachable over HTTPS yet. Check DNS and that ports 80 and 443 are open, then look at the logs:"
echo "  docker compose ${files[*]} logs caddy --tail 50"
exit 1
