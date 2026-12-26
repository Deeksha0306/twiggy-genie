set -eu
export PORT=8461 DB=$(mktemp)
python -m uvicorn server:app --port "$PORT" >test.log 2>&1 &
pid=$!
trap 'kill "$pid" || true; rm -f "$DB"' EXIT
url=http://127.0.0.1:$PORT
for i in $(seq 1 80); do curl --noproxy '*' -fs "$url/health" && break; sleep .2; done
python "$1" "$url"
