# ============================================================
# NEXA Meta Ads Agent — Dockerfile
# Python 3.11, Telegram polling bot (main_local.py)
# ============================================================

FROM python:3.11-slim

# Evitar archivos .pyc y habilitar output sin buffer
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Instalar dependencias del sistema necesarias para psycopg2 y cryptography
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Copiar e instalar dependencias Python (aprovecha cache de Docker)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copiar el código de la aplicación
COPY . .

# Crear directorio para la DB SQLite (montado como volumen en runtime)
RUN mkdir -p /data

# Las variables de entorno se inyectan via docker-compose (env_file: .env)
# NUNCA hardcodear secrets aquí
CMD ["python", "main_local.py"]
