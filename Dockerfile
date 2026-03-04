FROM python:3.11-slim

# Metadatos
LABEL maintainer="challenge"
LABEL description="Gmail Alert API — monitoreo de keywords en el inbox"

# Crear usuario sin privilegios para no correr como root
RUN useradd -m -u 1000 appuser

WORKDIR /app

# Instalar dependencias primero (layer cache eficiente)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copiar el código fuente
COPY . .

# Crear directorio de datos y asignar permisos al usuario de la app
RUN mkdir -p /app/data && chown -R appuser:appuser /app

# Cambiar al usuario sin privilegios
USER appuser

EXPOSE 5000

# Gunicorn como servidor WSGI de producción
# 1 worker: la app mantiene estado de sesión en memoria (OAuth flow)
CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "1", "--timeout", "120", "main:app"]
