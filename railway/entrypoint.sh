#!/bin/bash
# Railway wrapper for the official prefecthq/prefect image. One image, two services:
#   PREFECT_ROLE=server  the Prefect server: API, UI and the background services, behind
#                        upstream's basic auth (PREFECT_SERVER_API_AUTH_STRING, user:password)
#   PREFECT_ROLE=worker  a process worker that runs deployed flows; on the first start for a
#                        work pool it creates the pool and an example deployment (seed.py)
# Anything that would stop Prefect at startup shows a notice page on $PORT instead (HTTP 200 on
# every path), so the deploy doesn't restart in a loop and the domain says what to fix.
set -u
R=/opt/railway
NOTICE=/tmp/railway-notice.txt
ROLE="${PREFECT_ROLE:-server}"
notice_pid=""; job_pid=""

log() { echo "[railway] $*"; }

show_notice() { # title, body (paragraphs separated by blank lines)
  printf '%s\n%s\n' "$1" "$2" > "$NOTICE"
  if [ -z "$notice_pid" ] || ! kill -0 "$notice_pid" 2>/dev/null; then
    python3 "$R/notice.py" "$NOTICE" &
    notice_pid=$!
  fi
}
stop_notice() {
  if [ -n "$notice_pid" ]; then
    kill "$notice_pid" 2>/dev/null; wait "$notice_pid" 2>/dev/null; notice_pid=""
  fi
}
on_term() {
  [ -n "$job_pid" ] && kill -TERM "$job_pid" 2>/dev/null
  stop_notice
  exit 0
}
trap on_term TERM INT

nap() { sleep "$1" & job_pid=$!; wait "$job_pid"; job_pid=""; }
hold() { # title, body: show the notice until the next deploy
  log "$1"
  printf '%s\n' "$2" | sed '/^$/d; s/^/[railway]   /'
  show_notice "$1" "$2"
  while :; do nap 3600; done
}
# retry CHECK...: run a check until it passes. Code 10 (refused) shows its notice at once,
# anything else (no answer yet) after a minute of grace. Retried every 5 s, later every 15 s.
retry() {
  local tries=0 out rc last=""
  while :; do
    out=$("$@" 2>&1); rc=$?
    [ $rc -eq 0 ] && return 0
    tries=$((tries + 1))
    if [ "$out" != "$last" ] || [ $((tries % 20)) -eq 0 ]; then
      log "$(head -n 1 <<<"$out"): $(tail -n +2 <<<"$out" | head -n 1)"
      last="$out"
    fi
    if [ $rc -eq 10 ] || [ $tries -ge 12 ]; then
      show_notice "$(head -n 1 <<<"$out")" "$(tail -n +2 <<<"$out")"
    fi
    if [ $tries -lt 12 ]; then nap 5; else nap 15; fi
  done
}

# --- memory: below the floor Prefect is killed or stalls while it loads
lim=$(cat /sys/fs/cgroup/memory.max 2>/dev/null || echo max)
case "$lim" in ''|max|*[!0-9]*) mb=0 ;; *) mb=$((lim / 1024 / 1024)) ;; esac
if [ "$ROLE" = worker ]; then floor="${PREFECT_MIN_MEMORY_MB:-300}"; else floor="${PREFECT_MIN_MEMORY_MB:-400}"; fi
if [ "$mb" -gt 0 ] && [ "$mb" -lt "$floor" ]; then
  hold "Prefect needs more memory" "This service has ${mb} MB of memory. The Prefect $ROLE needs at least ${floor} MB.

Give the service more memory in Railway (Settings, Resources) or remove the limit, then redeploy."
fi

# Prefect sends anonymous usage data by default; not from this template.
export PREFECT_SERVER_ANALYTICS_ENABLED=false
export DO_NOT_TRACK=1

case "$ROLE" in
server)
  if ! url=$(python3 "$R/check.py" server-vars 2>&1); then
    hold "$(head -n 1 <<<"$url")" "$(tail -n +2 <<<"$url")"
  fi
  export PORT="${PORT:-4200}"
  export PREFECT_SERVER_DATABASE_CONNECTION_URL="$url"
  unset PREFECT_API_DATABASE_CONNECTION_URL PREFECT_API_URL
  # Upstream's basic auth: every API call (and so every page of the UI) needs
  # PREFECT_SERVER_API_AUTH_STRING; server-vars refuses to go on without a strong one.
  export PREFECT_SERVER_API_PORT="$PORT"
  # The UI calls the API on the address it was opened from, so a custom domain works as is.
  export PREFECT_UI_API_URL="${PREFECT_UI_API_URL:-/api}"
  if [ -z "${PREFECT_UI_URL:-}" ] && [ -n "${RAILWAY_PUBLIC_DOMAIN:-}" ]; then
    export PREFECT_UI_URL="https://$RAILWAY_PUBLIC_DOMAIN"
  fi
  export PREFECT_SERVER_UI_SHOW_PROMOTIONAL_CONTENT="${PREFECT_SERVER_UI_SHOW_PROMOTIONAL_CONTENT:-false}"

  retry python3 "$R/check.py" db "$url"
  log "Postgres answers"
  # Migrations as a step of their own, so a failure shows a notice instead of a crash loop.
  # Each one runs in a transaction, so a cut-off migration is rolled back and simply runs again.
  for try in 1 2 3; do
    prefect --no-prompt server database upgrade -y & job_pid=$!
    wait "$job_pid"; rc=$?; job_pid=""
    [ $rc -eq 0 ] && break
    if [ $try -eq 3 ]; then
      hold "Prefect's database could not be prepared" "Creating or migrating the tables failed three times (code $rc). The deploy logs have the full message; redeploy to try again."
    fi
    log "migrations failed (code $rc); trying again in 10 seconds"
    nap 10
    retry python3 "$R/check.py" db "$url"
  done
  stop_notice
  export PREFECT_SERVER_DATABASE_MIGRATE_ON_START=false
  log "starting the Prefect server on port $PORT"
  # serve.py: upstream's foreground start on a socket for both the private network (IPv6) and
  # Railway's edge and healthcheck (IPv4).
  exec python3 "$R/serve.py"
  ;;

worker)
  if ! out=$(python3 "$R/check.py" worker-vars 2>&1); then
    hold "$(head -n 1 <<<"$out")" "$(tail -n +2 <<<"$out")"
  fi
  export PORT="${PORT:-8080}"
  # The worker's /health is only for Railway's healthcheck. An empty host listens on IPv4 and
  # IPv6 both (Railway's healthcheck came over the private IPv6 network in the 12-20 tests).
  export PREFECT_WORKER_WEBSERVER_HOST="" PREFECT_WORKER_WEBSERVER_PORT="$PORT"

  # Packages your flows import, installed at every start (upstream's EXTRA_PIP_PACKAGES).
  if [ -n "${EXTRA_PIP_PACKAGES:-}" ]; then
    show_notice "The Prefect worker is installing packages" "EXTRA_PIP_PACKAGES: ${EXTRA_PIP_PACKAGES}"
    log "installing $EXTRA_PIP_PACKAGES"
    # shellcheck disable=SC2086 # a list of packages
    if ! out=$(uv pip install --system $EXTRA_PIP_PACKAGES 2>&1); then
      hold "The worker could not install EXTRA_PIP_PACKAGES" "uv pip install failed for: ${EXTRA_PIP_PACKAGES}

$(tail -n 5 <<<"$out" | cut -c1-300)

Correct or remove EXTRA_PIP_PACKAGES and redeploy."
    fi
  fi

  retry python3 "$R/check.py" api
  log "the Prefect server answers at $PREFECT_API_URL"
  python3 "$R/seed.py" || log "setting up the work pool failed; the worker creates the pool itself, without the example"
  stop_notice

  # Each flow run is a Python process of its own (~100-150 MB plus what the flow loads), so the
  # number running at once follows the memory: 1 at 0.5 GB, 3 at 1 GB, 10 at most.
  limit="${WORKER_CONCURRENCY_LIMIT:-}"
  if [ -z "$limit" ]; then
    if [ "$mb" -gt 0 ]; then limit=$(( (mb - 250) / 180 )); else limit=10; fi
    [ "$limit" -lt 1 ] && limit=1
    [ "$limit" -gt 10 ] && limit=10
  fi
  log "starting a process worker for work pool '$PREFECT_WORK_POOL', up to $limit flow runs at once"
  exec prefect worker start --pool "$PREFECT_WORK_POOL" --type process --with-healthcheck --limit "$limit"
  ;;

*)
  hold "PREFECT_ROLE is not valid" "PREFECT_ROLE is \`$ROLE\`. It is \`server\` on the Prefect service and \`worker\` on the worker; leave it as the template set it."
  ;;
esac
