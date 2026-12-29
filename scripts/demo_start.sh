#!/usr/bin/env bash
# Khoi chay nhanh 5 tien trinh PBL3 (Central + 3 Gateway A/B/C + UDP Proxy)
# Cach dung:
#   ./scripts/demo_start.sh [rssi|saw|topsis|stop]

set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

MODE="${1:-rssi}"

stop_all() {
  pkill -9 -f 'bin/central\.exe' 2>/dev/null || true
  pkill -9 -f 'bin/gateway\.exe' 2>/dev/null || true
  pkill -9 -f 'bin/udp_proxy\.exe' 2>/dev/null || true
  sleep 0.4
}

case "$MODE" in
  stop)
    stop_all
    echo "[PBL3] Da dung Central, 3 Gateway va Proxy."
    exit 0
    ;;
  rssi|saw|topsis)
    node -e "
      const fs = require('node:fs');
      const p = 'config/central.json';
      const c = JSON.parse(fs.readFileSync(p, 'utf8'));
      c.handover.mode = '$MODE';
      fs.writeFileSync(p, JSON.stringify(c, null, 2) + '\n');
    "
    ;;
  *)
    echo "Cach dung: $0 [rssi|saw|topsis|stop]"
    exit 1
    ;;
esac

stop_all
mkdir -p out/dashboard-live out/central_metrics out/proxy_metrics out/gateway_metrics logs/central logs/proxy logs/gateway_a logs/gateway_b logs/gateway_c

echo "[PBL3] Dang khoi chay che do: $MODE"
wine bin/central.exe --config config/central.json > out/dashboard-live/central.log 2>&1 &
sleep 1.2
wine bin/gateway.exe --config config/gateways/gateway_a.json > out/dashboard-live/gw_a.log 2>&1 &
wine bin/gateway.exe --config config/gateways/gateway_b.json > out/dashboard-live/gw_b.log 2>&1 &
wine bin/gateway.exe --config config/gateways/gateway_c.json > out/dashboard-live/gw_c.log 2>&1 &
sleep 1.0
wine bin/udp_proxy.exe --config config/proxy.json --gateway A > out/dashboard-live/proxy.log 2>&1 &
sleep 1.2

echo "[PBL3] Da khoi chay xong 5 tien trinh ($MODE)!"
echo "  - Dashboard   : http://127.0.0.1:1880/px4-dashboard/monitoring"
echo "  - Central log : tail -f out/dashboard-live/central.log"
echo "  - Proxy log   : tail -f out/dashboard-live/proxy.log"
echo "  - Tat he thong: ./scripts/demo_start.sh stop"
echo ""
echo "=== CENTRAL ==="
head -n 6 out/dashboard-live/central.log || true
echo "=== PROXY ==="
head -n 6 out/dashboard-live/proxy.log || true
