# Gmail Alert API

Aplicación en Python 3.11 + Flask que monitorea el inbox de Gmail en busca de palabras clave sensibles y adjuntos peligrosos, generando alertas en archivo y/o webhook. Expone una API REST para que cualquier request o job externo pueda disparar el escaneo.

---

## Requisitos previos

- Docker y Docker Compose v2+
- Una cuenta de Google (se recomienda una cuenta de prueba)
- Un proyecto en [Google Cloud Console](https://console.cloud.google.com) con la **Gmail API** habilitada y credenciales OAuth 2.0 descargadas (`credentials.json`)

---

## Configuración inicial

### 1. Google Cloud Console

Todos los pasos se realizan en [console.cloud.google.com](https://console.cloud.google.com).

#### 1.1 Crear un proyecto

1. En el selector de proyectos (parte superior) hacer clic en **Nuevo proyecto**.
2. Darle un nombre y crearlo.
3. Asegurarse de que el proyecto quede seleccionado en el selector.

#### 1.2 Habilitar la Gmail API

1. Ir a **APIs y servicios → Biblioteca**.
2. Buscar **Gmail API**.
3. Hacer clic en **Habilitar**.

#### 1.3 Configurar la pantalla de consentimiento OAuth

Antes de crear credenciales, Google exige configurar la pantalla de consentimiento:

1. Ir a **APIs y servicios → Pantalla de consentimiento de OAuth**.
2. Seleccionar tipo de usuario: **Externo** → **Crear**.
3. Completar los campos obligatorios:
   - **Nombre de la app**: el nombre que quieras (ej. `Gmail Alert`)
   - **Correo de asistencia**: tu email
   - **Correo de contacto del desarrollador**: tu email
4. Hacer clic en **Guardar y continuar** en cada paso hasta terminar.
5. La app quedará en estado **En prueba (Testing)** — esto es suficiente para uso personal y desarrollo.

#### 1.4 Agregar usuario de prueba

Como la app está en modo Testing, solo los usuarios explícitamente autorizados pueden usarla:

1. En **APIs y servicios → Pantalla de consentimiento de OAuth**, bajar a la sección **Usuarios de prueba**.
2. Hacer clic en **+ Add Users**.
3. Agregar el email de la cuenta de Gmail que se usará para monitorear el inbox.
4. Guardar.

> Sin este paso Google devuelve `Error 403: access_denied` al intentar autorizar.

#### 1.5 Crear credenciales OAuth 2.0

1. Ir a **APIs y servicios → Credenciales**.
2. Hacer clic en **+ Crear credenciales → ID de cliente OAuth 2.0**.
3. Tipo de aplicación: **Aplicación web**.
4. En **URIs de redireccionamiento autorizados**, agregar:
   ```
   http://localhost:8080/auth/callback
   ```
5. Hacer clic en **Crear**.
6. En el diálogo que aparece, descargar el archivo haciendo clic en **Descargar JSON** — este es el `credentials.json`.

#### 1.6 Instalar el archivo de credenciales

```bash
mkdir secrets
cp /ruta/al/archivo/descargado.json secrets/credentials.json
```

> La carpeta `secrets/` está en `.gitignore` y `.dockerignore` — nunca se incluye en la imagen ni en el repositorio.

### 2. Variables de entorno

```bash
cp .env.example .env
```

Editar `.env` y completar al menos:

| Variable | Descripción | Generar con |
|---|---|---|
| `FLASK_SECRET_KEY` | Firma las cookies de sesión OAuth | `python -c "import secrets; print(secrets.token_hex(32))"` |
| `API_KEY` | Protege el endpoint `POST /scan` | `python -c "import secrets; print(secrets.token_hex(32))"` |

El resto de variables tienen valores por defecto funcionales para desarrollo local.

---

## Levantar con Docker

```bash
docker compose up --build
```

La app queda disponible en `http://localhost:5000`.

---

## Flujo de uso

### Paso 1 — Autorizar Gmail

Abrir en el navegador:

```
http://localhost:8080/auth/authorize
```

Esto redirige a la pantalla de consentimiento de Google. Al autorizar, el token queda guardado en el volumen Docker y el navegador muestra:

```json
{ "message": "Autenticación exitosa. Token guardado correctamente." }
```

Para verificar el estado del token en cualquier momento:

```bash
curl http://localhost:8080/auth/status
```

### Paso 2 — Disparar el escaneo

```bash
curl -X POST http://localhost:8080/scan \
     -H "X-API-Key: <tu_API_KEY>"
```

Respuesta:

```json
{
  "emails_scanned": 20,
  "total": 3,
  "keywords": 2,
  "attachments": 1,
  "webhook_errors": 0
}
```

Para limitar cuántos correos se leen en esa ejecución:

```bash
curl -X POST "http://localhost:8080/scan?max_results=5" \
     -H "X-API-Key: <tu_API_KEY>"
```

---

## Endpoints

| Método | Ruta | Auth | Descripción |
|---|---|---|---|
| `GET` | `/health` | No | Health check |
| `GET` | `/auth/authorize` | No | Inicia el flujo OAuth (abrir en navegador) |
| `GET` | `/auth/callback` | No | Callback OAuth (Google redirige aquí) |
| `GET` | `/auth/status` | No | Estado del token actual |
| `POST` | `/scan` | `X-API-Key` | Ejecuta el pipeline completo |

---

## Alertas generadas

Cada coincidencia produce una línea en `alertas.txt` (dentro del volumen Docker, en `/app/data/alertas.txt`) y un mensaje en stdout:

```
[2025-03-04 14:22:01 UTC] [KEYWORD] Asunto: "datos confidenciales" | Remitente: atacante@evil.com | Detectado: confidencial
[2025-03-04 14:22:01 UTC] [ADJUNTO PELIGROSO] Asunto: "mira esto" | Remitente: spam@raro.net | Detectado: virus.exe
```

Para leer el archivo desde el host:

```bash
docker exec gmail-alert cat /app/data/alertas.txt
```

---

## Configuración avanzada

Todas las opciones son variables de entorno en `.env`:

| Variable | Default | Descripción |
|---|---|---|
| `MAX_EMAILS` | `20` | Correos a leer por escaneo |
| `KEYWORDS` | `confidencial,contraseña` | Palabras clave (separadas por coma) |
| `WHITELIST_DOMAINS` | `@empresa.com,@google.com` | Dominios ignorados (separados por coma) |
| `DANGEROUS_EXTENSIONS` | `.zip,.exe,.js,.bat` | Extensiones de adjunto peligrosas |
| `ALERTS_FILE` | `/app/data/alertas.txt` | Ruta del archivo de alertas |
| `WEBHOOK_URL` | _(vacío)_ | URL para notificaciones HTTP POST (opcional) |

### Webhook

Si `WEBHOOK_URL` está configurado, cada alerta se envía como `POST` con este payload:

```json
{
  "timestamp": "2025-03-04T14:22:01+00:00",
  "alert_type": "keyword",
  "email_id": "18f3a...",
  "subject": "datos confidenciales",
  "sender": "atacante@evil.com",
  "trigger": "confidencial"
}
```

#### Receptor recomendado: webhook.site

[webhook.site](https://webhook.site) es un servicio gratuito que actúa como receptor del webhook sin necesidad de registro ni infraestructura propia.

**Pasos:**

1. Abrir [https://webhook.site](https://webhook.site) en el navegador.
2. Se genera automáticamente una URL única, por ejemplo:
   ```
   https://webhook.site/xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx
   ```
3. Copiar esa URL y pegarla en `.env`:
   ```
   WEBHOOK_URL=https://webhook.site/xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx
   ```
4. Reiniciar el contenedor para que tome el nuevo valor:
   ```bash
   docker compose up --build
   ```
5. Al ejecutar `POST /scan`, cada alerta aparece en tiempo real en la interfaz de webhook.site con el payload completo.

> **Limitaciones del plan gratuito:** el endpoint puede expirar tras varios días de inactividad y almacena un máximo de 500 requests. Es suficiente para pruebas y demostración.

---

## Estructura del proyecto

```
├── app/
│   ├── __init__.py     # App factory de Flask
│   ├── config.py       # Configuración desde variables de entorno
│   ├── auth.py         # Flujo OAuth 2.0 + helper get_gmail_service()
│   ├── reader.py       # Lectura y parseo MIME del inbox
│   ├── scanner.py      # Detección de keywords, whitelist y adjuntos
│   └── alerter.py      # Escritura en archivo, stdout y webhook
├── main.py             # Entry point (gunicorn / flask)
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
└── .env.example
```

---

## Desarrollo local sin Docker

```bash
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env  # completar variables
# Ajustar ALERTS_FILE=alertas.txt en .env para escritura local
flask --app main run --port 5000
```
