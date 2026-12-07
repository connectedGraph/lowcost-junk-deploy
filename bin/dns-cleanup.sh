#!/usr/bin/env bash
# Certbot manual DNS-01 cleanup hook using Tencent Cloud CLI (tccli) + DNSPod.
set -euo pipefail

export PATH="$HOME/.local/bin:$PATH"

for cmd in tccli python3; do
  command -v "$cmd" >/dev/null 2>&1 || { echo "[dns-cleanup] missing dependency: $cmd" >&2; exit 1; }
done

fqdn="${CERTBOT_DOMAIN:-}"
val="${CERTBOT_VALIDATION:-}"
if [ -z "$fqdn" ]; then
  echo "[dns-cleanup] missing CERTBOT_DOMAIN" >&2
  exit 1
fi

if [ -z "${DNS_ZONE:-}" ]; then
  dots="${fqdn//[^.]/}"
  if [ "${#dots}" -eq 1 ]; then
    ZONE="$fqdn"
  else
    echo "[dns-cleanup] please set DNS_ZONE (apex domain, e.g. DNS_ZONE=example.com) for $fqdn" >&2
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
    *) echo "[dns-cleanup] CERTBOT_DOMAIN ($fqdn) does not match DNS_ZONE ($ZONE)" >&2; exit 1 ;;
  esac
fi

echo "[dns-cleanup] cleaning TXT $sub.$ZONE" >&2
tccli dnspod DescribeRecordList --Domain "$ZONE" --Subdomain "$sub" \
  --RecordType TXT --Limit 100 --output json 2>/dev/null \
| python3 -I -c '
import json, sys
want = sys.argv[1] if len(sys.argv) > 1 else ""
try:
    data = json.loads(sys.stdin.read())
except Exception:
    sys.exit(0)
for rec in data.get("RecordList", []):
    if not want or rec.get("Value") == want:
        print(rec["RecordId"])
' "$val" \
| while read -r rid; do
    [ -n "$rid" ] || continue
    echo "[dns-cleanup] deleting RecordId=$rid" >&2
    tccli dnspod DeleteRecord --Domain "$ZONE" --RecordId "$rid" --output json >/dev/null
  done
