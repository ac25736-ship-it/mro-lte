#!/usr/bin/env bash
# MongoDB 7.0 en Docker para Open5GS (MongoDB 8.0 no arranca con kernel >= 6.19: SERVER-121912).
# Sin sudo si el usuario está en el grupo docker. Solo escucha en 127.0.0.1:27017.
set -euo pipefail
IMG=mongo:7.0
docker pull -q "$IMG"
if ! docker ps -a --format '{{.Names}}' | grep -qx open5gs-mongo; then
  docker run -d --name open5gs-mongo --restart unless-stopped \
    -p 127.0.0.1:27017:27017 -v open5gs-mongo-data:/data/db "$IMG"
else
  docker start open5gs-mongo >/dev/null
fi
for i in $(seq 1 30); do
  docker exec open5gs-mongo mongosh --quiet --eval 'db.runCommand({ping:1}).ok' 2>/dev/null | grep -q 1 && break; sleep 1
done
echo "MongoDB: $(docker exec open5gs-mongo mongod --version | head -1)"
echo "Imagen: $(docker image inspect --format '{{index .RepoDigests 0}}' "$IMG")"
