#!/bin/sh
# Corre todas las pruebas: las de cada servicio y las de punta a punta.
# Requiere el sistema levantado (docker compose up -d) para las de punta a punta.
set -e
cd "$(dirname "$0")/.."

for servicio in registro cobros gestion monitoreo notificaciones; do
  printf "\n=== Pruebas de %s ===\n" "$servicio"
  docker compose run --rm "$servicio" pytest -q
done

printf "\n=== Pruebas de punta a punta y de arquitectura ===\n"
docker compose --profile pruebas run --rm pruebas pytest -c pruebas_e2e/pytest.ini --rootdir=/repo -q comun/pruebas pruebas_e2e
