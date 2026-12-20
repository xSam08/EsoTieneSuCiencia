#!/bin/sh
set -eu

echo "Checking the local production environment..."
python3 -m engine.health
echo "Production environment ready."
exec "$@"
