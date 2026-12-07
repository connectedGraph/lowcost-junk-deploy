#!/usr/bin/env bash
# Renew a Let's Encrypt certificate with certbot + DNSPod hooks and upload it
# to EasyPanel using the bundled bin/epanel CLI.
#
# Usage:
#   bin/renew-and-deploy.sh <domain> [--profile <name>] [--zone <apex-domain>] [--force]
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export PATH="$HOME/.local/bin:$PATH"

usage() {
  cat <<'EOF'
Usage: renew-and-deploy.sh <domain> [--profile <name>] [--zone <apex>] [--force]

Options:
  --profile <name>   epanel profile name (defaults to epanel's default profile)
  --zone <apex>      DNSPod apex domain for DNS-01 hook (or export DNS_ZONE)
  --force            upload existing live cert even if certbot skips renewal
  -h, --help         show this help
EOF
}

DOMAIN="${DOMAIN:-}"
PROFILE="${EP_PROFILE:-}"
FORCE=0

while [ $# -gt 0 ]; do
  case "$1" in
    --profile|-p)
      PROFILE="${2:?missing value for --profile}"
      shift 2
      ;;
    --zone|-z)
      export DNS_ZONE="${2:?missing value for --zone}"
      shift 2
      ;;
    --force)
      FORCE=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    -*)
      echo "unknown option: $1" >&2
      usage >&2
      exit 2
      ;;
    *)
      if [ -z "$DOMAIN" ]; then
        DOMAIN="$1"
        shift
      else
        echo "unexpected argument: $1" >&2
        usage >&2
        exit 2
      fi
      ;;
  esac
done

if [ -z "$DOMAIN" ]; then
  usage >&2
  exit 2
fi

for cmd in certbot openssl python3; do
  command -v "$cmd" >/dev/null 2>&1 || { echo "missing dependency: $cmd" >&2; exit 1; }
done

LIVE="${CERT_LIVE_DIR:-/etc/letsencrypt/live/$DOMAIN}"
OUT="$(mktemp -d)"
chmod 700 "$OUT"
trap 'rm -rf "$OUT"' EXIT

run_certbot() {
  if [ "$(id -u)" -eq 0 ]; then
    certbot "$@"
  else
    sudo env HOME="$HOME" PATH="$PATH" DNS_ZONE="${DNS_ZONE:-}" DNS_RECORD_LINE="${DNS_RECORD_LINE:-}" certbot "$@"
  fi
}

echo "==> certbot renew ($DOMAIN)"
run_certbot renew --cert-name "$DOMAIN" --non-interactive \
  --manual-auth-hook "$SCRIPT_DIR/dns-auth.sh" \
  --manual-cleanup-hook "$SCRIPT_DIR/dns-cleanup.sh" \
  --deploy-hook "cp '$LIVE/fullchain.pem' '$OUT/fullchain.pem' && cp '$LIVE/privkey.pem' '$OUT/privkey.pem'" \
  2>&1 | tail -10

if [ ! -f "$OUT/fullchain.pem" ]; then
  if [ "$FORCE" -eq 1 ]; then
    echo "==> not renewed, --force enabled: copying from $LIVE"
    if [ "$(id -u)" -eq 0 ]; then
      cp "$LIVE/fullchain.pem" "$OUT/fullchain.pem"
      cp "$LIVE/privkey.pem" "$OUT/privkey.pem"
    else
      sudo cp "$LIVE/fullchain.pem" "$OUT/fullchain.pem"
      sudo cp "$LIVE/privkey.pem" "$OUT/privkey.pem"
      sudo chown "$(id -u):$(id -g)" "$OUT/fullchain.pem" "$OUT/privkey.pem"
    fi
  else
    echo "==> certificate not due for renewal; skipping upload (pass --force to upload anyway)" >&2
    exit 0
  fi
fi

chmod 600 "$OUT/fullchain.pem" "$OUT/privkey.pem"

ep_args=()
if [ -n "$PROFILE" ]; then
  ep_args+=(--profile "$PROFILE")
fi

echo "==> uploading certificate to EasyPanel"
"$SCRIPT_DIR/epanel" "${ep_args[@]}" ssl upload "$OUT/fullchain.pem" "$OUT/privkey.pem"
"$SCRIPT_DIR/epanel" "${ep_args[@]}" restart

echo "==> verifying live TLS"
echo | timeout 12 openssl s_client -connect "$DOMAIN:443" -servername "$DOMAIN" 2>/dev/null \
  | openssl x509 -noout -subject -dates || true
