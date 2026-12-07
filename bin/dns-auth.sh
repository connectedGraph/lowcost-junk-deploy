#!/usr/bin/env bash
# Certbot manual DNS-01 auth hook using Tencent Cloud CLI (tccli) + DNSPod.
# Certbot injects CERTBOT_DOMAIN and CERTBOT_VALIDATION.
# Set DNS_ZONE for subdomains (e.g. DNS_ZONE=example.com for blog.example.com).
set -euo pipefail

export PATH="$HOME/.local/bin:$PATH"

for cmd in tccli curl; do
  command -v "$cmd" >/dev/null 2>&1 || { echo "[dns-auth] missing dependency: $cmd" >&2; exit 1; }
done

fqdn="${CERTBOT_DOMAIN:-}"
val="${CERTBOT_VALIDATION:-}"
if [ -z "$fqdn" ] || [ -z "$val" ]; then
  echo "[dns-auth] missing CERTBOT_DOMAIN or CERTBOT_VALIDATION" >&2
  exit 1
fi

if [ -z "${DNS_ZONE:-}" ]; then
  dots="${fqdn//[^.]/}"
  if [ "${#dots}" -eq 1 ]; then
    ZONE="$fqdn"
  else
    echo "[dns-auth] please set DNS_ZONE (apex domain, e.g. DNS_ZONE=example.com) for $fqdn" >&2
    exit 1
  fi
else
  ZONE="$DNS_ZONE"
fi

if [ "$fqdn" = "$ZONE" ]; then
  sub="_acme-challenge"
else
  case "$fqdn" in
    *."$ZONE") sub="_acme-challenge.${fqdn%."$ZONE"}" ;;
    *) echo "[dns-auth] CERTBOT_DOMAIN ($fqdn) does not match DNS_ZONE ($ZONE)" >&2; exit 1 ;;
  esac
fi

echo "[dns-auth] creating TXT $sub.$ZONE" >&2
tccli dnspod CreateRecord --Domain "$ZONE" --SubDomain "$sub" \
  --RecordType TXT --RecordLine "${DNS_RECORD_LINE:-默认}" \
  --Value "$val" --TTL 600 --output json >/dev/null

# Poll public DoH until the TXT record is visible to reduce negative-cache failures.
doh_url="${DNS_DOH_URL:-https://dns.alidns.com/resolve}"
max="${DNS_PROPAGATION_WAIT:-180}"
interval=5
i=0
while [ "$i" -lt "$max" ]; do
  got=$(curl -s --max-time 8 "${doh_url}?name=${sub}.${ZONE}&type=TXT" || true)
  if printf '%s' "$got" | grep -qF "$val"; then
    echo "[dns-auth] TXT visible (${i}s)" >&2
    break
  fi
  sleep "$interval"
  i=$((i + interval))
done
if [ "$i" -ge "$max" ]; then
  echo "[dns-auth] warning: TXT not visible via DoH within ${max}s; continuing anyway" >&2
fi

sleep "${DNS_EXTRA_WAIT:-20}"
