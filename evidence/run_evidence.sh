#!/usr/bin/env bash
# 10851 证据采集：起本地 http.server → 连跑两轮 check_reference → 落盘日志 + 3 张截图
set -u
PKG="$(cd "$(dirname "$0")/.." && pwd)"
PORT=8181
OUT="$PKG/evidence/verify_reference.txt"

{
  echo "== 10851 证据采集 =="
  echo "host: $(uname -sr)"
  echo "python: $(python3 -V 2>&1)"
  echo "start: $(date -Is)"
  cd "$PKG/03_reference" || exit 1
  python3 -m http.server "$PORT" --bind 127.0.0.1 >/tmp/http_10851.log 2>&1 &
  SRV=$!
  sleep 1
  echo "-- http.server pid=$SRV port=$PORT ($(date -Is))"
  curl -s -o /dev/null -w "-- GET /index.html -> %{http_code} %{size_download}B\n" "http://127.0.0.1:$PORT/index.html"
  for f in src/app.js src/data.js src/styles.css; do
    echo "-- GET /$f -> $(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$PORT/$f")"
  done
  cd "$PKG" || exit 1
  for R in 1 2; do
    echo "-- round $R start $(date -Is)"
    if [ "$R" = "1" ]; then
      python3 04_rubric/check_reference.py --out evidence/verify_reference.json --shots evidence/shots > /tmp/chk_10851_r$R.txt 2>&1
    else
      python3 04_rubric/check_reference.py --out evidence/verify_reference.json > /tmp/chk_10851_r$R.txt 2>&1
    fi
    RC=$?
    echo "-- round $R exit=$RC end $(date -Is)"
    grep -E "^\[(PASS|FAIL)\]|^SUMMARY" /tmp/chk_10851_r$R.txt | cut -c1-150
    [ "$RC" -eq 0 ] || echo "!! FAILED IN ROUND $R"
  done
  echo "-- shots"
  ls -l evidence/shots | sed 's/^/   /'
  echo "-- http.server access log tail"
  tail -n 8 /tmp/http_10851.log | sed 's/^/   /'
  kill "$SRV" 2>/dev/null
  wait "$SRV" 2>/dev/null
  echo "-- server stopped $(date -Is)"
  echo "end: $(date -Is)"
} > "$OUT" 2>&1
echo "wrote $OUT ($(wc -c < "$OUT")B)"
