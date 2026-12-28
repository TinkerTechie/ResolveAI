#!/usr/bin/env bash
# Execute on an isolated Docker host from the repository root.
set -euo pipefail
test -s .env
test -n "${DOMAIN:?Export the public hostname before deployment}"
[[ "$DOMAIN" =~ ^[a-zA-Z0-9.-]+$ ]] || exit 2
stack(){ docker compose -f docker-compose.yml -f compose.cloud.yml "$@"; }
stack config -q
if [[ -n "$(stack ps -q db)" ]]; then bash infra/backup.sh backup; fi
stack build --pull api worker beat migrate web
stack up -d --wait --wait-timeout 300
curl --retry 8 --retry-all-errors --retry-delay 5 --fail --silent --show-error "https://$DOMAIN/api/auth/options"
