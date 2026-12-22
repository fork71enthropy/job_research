#!/bin/sh
# Lance tous les tests. Aucun n'appelle Claude, Telegram, l'API La bonne alternance ni Indeed : ils sont simulés.
# Il faut la base locale (docker start alternance_db). Chaque test travaille dans une transaction annulée à la fin.
cd "$(dirname "$0")/.." || exit 1
for f in tests/test_*.py; do
    echo "=== $f"
    .venv/bin/python "$f" || { echo "ÉCHEC : $f"; exit 1; }
done
echo "Tous les tests sont passés."
