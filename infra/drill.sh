#!/usr/bin/env bash
# Isolated project, no existing database or Redis volumes.
set -euo pipefail
project=resolve_drill_$$
stack(){ docker compose -p "$project" "$@"; }
if [[ -n "$(stack ps -aq)" ]] || [[ -n "$(docker volume ls -q --filter label=com.docker.compose.project="$project")" ]]; then exit 1; fi
trap 'stack down --volumes' EXIT
stack build verify
stack up --build -d --wait api worker beat
stack run --rm --no-deps verify python -m tests.integration
stack run --rm --no-deps verify python -m tests.stress --disposable --count "${COUNT:-10000}" --clients "${CLIENTS:-100}" &
job=$!
# Wait until the bulk wave has reached PostgreSQL.
for i in {1..180}; do
  pending=$(stack exec -T db psql -U resolve -d resolve -Atc "select count(*) from tickets where state='queued' and owner_id like 'RUN%'")
  if ((pending>5)); then break; fi
  sleep 1
done
((pending>5)) || { echo "No active workload to interrupt"; exit 1; }
stack kill -s SIGKILL worker
stack stop beat
# Complete authenticated submissions before intentionally disconnecting Redis.
target=$(( ${COUNT:-10000} + 1 ))
for i in {1..900}; do
  saved=$(stack exec -T db psql -U resolve -d resolve -Atc "select count(*) from tickets where owner_id like 'RUN%'")
  if ((saved>=target)); then break; fi
  sleep 1
done
((saved>=target)) || { echo "Intake incomplete"; exit 1; }
stack stop redis
stack exec -T api python -c "import httpx; assert httpx.get('http://localhost:8000/ready',timeout=6).status_code==503"
stack start redis worker beat
wait "$job"
