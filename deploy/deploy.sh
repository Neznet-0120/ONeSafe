#!/usr/bin/env bash
# Ship the committed HEAD to the VPS and restart ONeSafe. Usage: deploy/deploy.sh [user@host]
# Uploads `git archive HEAD` (never .env or the DB), rebuilds the image, restarts api+bot.
set -euo pipefail
HOST="${1:-nazir@89.58.57.153}"
cd "$(git rev-parse --show-toplevel)"
echo "→ shipping $(git rev-parse --short HEAD) to $HOST"
git archive --format=tar HEAD backend frontend presentation deploy .dockerignore \
  | ssh "$HOST" 'set -e; rm -rf /opt/onesafe/app.new && mkdir -p /opt/onesafe/app.new \
      && tar -x -C /opt/onesafe/app.new && rm -rf /opt/onesafe/app && mv /opt/onesafe/app.new /opt/onesafe/app \
      && cp /opt/onesafe/app/deploy/docker-compose.yml /opt/onesafe/docker-compose.yml'
ssh "$HOST" 'set -e; cd /opt/onesafe && docker compose build --quiet api && docker compose up -d \
  && for i in $(seq 1 30); do s=$(docker inspect -f "{{.State.Health.Status}}" onesafe-api-1); [ "$s" = healthy ] && break; sleep 2; done; \
  docker compose ps; curl -fsS https://onesafe.oneads.me/api/health; echo'
