FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Устанавливаем системные зависимости (для работы с PostgreSQL и сборки)
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Копируем файл с зависимостями и устанавливаем
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Копируем исходный код
COPY . .

# Скрипт точки входа (миграции + запуск) — делаем исполняемым.
RUN chmod +x /app/docker/entrypoint.sh

EXPOSE 8000

# ENTRYPOINT не задаём глобально: миграции должен запускать только сервис app
# (через entrypoint в compose), а worker/beat — нет, чтобы не гонять их параллельно.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]