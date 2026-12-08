#!/bin/bash
RAVEN="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

echo "Stopping RayFronts..."
docker stop rayfronts_container 2>/dev/null || true

echo "Stopping LVLM..."
docker stop lvlm_container 2>/dev/null || true

echo "Stopping AirStack..."
if [[ "${2:-airsim}" == isaac ]]; then
    docker compose -f "$RAVEN/AirStack/docker-compose.yaml" down
else
    "$RAVEN/airsim/runtime.sh" down
fi

echo "Done."
tmux kill-session -t raven
