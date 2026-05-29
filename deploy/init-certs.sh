#!/usr/bin/env bash
# Initial SSL certificate issuance for CakeMate.
# Run once before starting the full stack for the first time.
#
# Usage:
#   DOMAIN=cakemate.example.com CERTBOT_EMAIL=you@example.com ./deploy/init-certs.sh
#
set -euo pipefail

: "${DOMAIN:?Set DOMAIN (e.g. cakemate.example.com)}"
: "${CERTBOT_EMAIL:?Set CERTBOT_EMAIL for Let's Encrypt notifications}"

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

echo "==> Starting temporary Nginx for ACME challenge..."
docker compose -f "$SCRIPT_DIR/docker-compose.yml" up -d nginx

echo "==> Requesting certificate for $DOMAIN..."
docker compose -f "$SCRIPT_DIR/docker-compose.yml" run --rm certbot \
  certonly --webroot --webroot-path=/var/www/certbot \
  -d "$DOMAIN" --email "$CERTBOT_EMAIL" --agree-tos --no-eff-email

echo "==> Reloading Nginx with new certificate..."
docker compose -f "$SCRIPT_DIR/docker-compose.yml" exec nginx nginx -s reload

echo "==> Done! You can now start the full stack:"
echo "    docker compose -f $SCRIPT_DIR/docker-compose.yml up -d"
