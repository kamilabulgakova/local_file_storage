#!/usr/bin/env sh
# Точка входа контейнера приложения: дожидается БД, применяет миграции, запускает CMD.
set -e

echo "[entrypoint] Мингрируем Alembic..."
attempts=0
until alembic upgrade head; do
  attempts=$((attempts + 1))
  if [ "$attempts" -ge 10 ]; then
    echo "[entrypoint] БД недоступна после $attempts попыток — выходим." >&2
    exit 1
  fi
  echo "[entrypoint] БД ещё не готова, повтор через 3с (попытка $attempts)..."
  sleep 3
done

echo "[entrypoint] Миграции применены. Запускаю: $*"
exec "$@"
