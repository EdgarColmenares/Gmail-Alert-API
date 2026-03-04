from __future__ import annotations

import json
import os
from pathlib import Path

from .exceptions import AuthError, ConfigError

# Ruta estándar donde Docker Compose monta los secrets
_SECRETS_PATH = Path("/run/secrets/google_credentials")


class Config:
    # Clave secreta para firmar las sesiones de Flask (requerida)
    SECRET_KEY: str = os.environ.get("FLASK_SECRET_KEY", "")

    # URI registrada en Google Cloud Console para recibir el callback OAuth
    REDIRECT_URI: str = os.environ.get(
        "REDIRECT_URI", "http://localhost:8080/auth/callback"
    )

    # Ruta donde se persiste el token OAuth (dentro del volumen Docker)
    TOKEN_FILE: str = os.environ.get("TOKEN_FILE", "/app/data/token.json")

    # Clave para proteger los endpoints de la API (requerida)
    API_KEY: str = os.environ.get("API_KEY", "")

    # Cantidad máxima de correos a leer por escaneo
    MAX_EMAILS: int = int(os.environ.get("MAX_EMAILS", "20"))

    # Palabras clave a buscar en asunto y cuerpo (separadas por coma)
    KEYWORDS: list[str] = [
        kw.strip().lower()
        for kw in os.environ.get("KEYWORDS", "confidencial,contraseña").split(",")
        if kw.strip()
    ]

    # Dominios de confianza cuyos correos se ignoran (separados por coma)
    WHITELIST_DOMAINS: list[str] = [
        d.strip().lower()
        for d in os.environ.get("WHITELIST_DOMAINS", "@empresa.com,@google.com").split(",")
        if d.strip()
    ]

    # Extensiones de adjunto consideradas peligrosas (separadas por coma)
    DANGEROUS_EXTENSIONS: list[str] = [
        ext.strip().lower()
        for ext in os.environ.get("DANGEROUS_EXTENSIONS", ".zip,.exe,.js,.bat").split(",")
        if ext.strip()
    ]

    # Ruta del archivo de alertas generado por la app
    ALERTS_FILE: str = os.environ.get("ALERTS_FILE", "/app/data/alertas.txt")

    # URL del webhook para notificaciones (opcional, bonus)
    WEBHOOK_URL: str = os.environ.get("WEBHOOK_URL", "")

    @staticmethod
    def get_credentials_json() -> dict:
        """
        Carga el contenido de credentials.json con la siguiente prioridad:
        1. Docker secret montado en /run/secrets/google_credentials
        2. Variable de entorno GOOGLE_CREDENTIALS_JSON (JSON serializado como string)
        """
        # Prioridad 1: Docker secret (más seguro — nunca pasa por env vars)
        if _SECRETS_PATH.exists():
            return json.loads(_SECRETS_PATH.read_text())

        # Prioridad 2: variable de entorno (fallback para CI/CD sin secrets)
        raw = os.environ.get("GOOGLE_CREDENTIALS_JSON")
        if raw:
            return json.loads(raw)

        raise AuthError(
            "Credenciales de Google no encontradas. "
            "Monta el secret 'google_credentials' en Docker "
            "o define la variable GOOGLE_CREDENTIALS_JSON."
        )

    @classmethod
    def validate(cls) -> None:
        """Falla rápido si las variables críticas no están configuradas."""
        missing = [
            name
            for name, value in [("FLASK_SECRET_KEY", cls.SECRET_KEY), ("API_KEY", cls.API_KEY)]
            if not value
        ]
        if missing:
            raise ConfigError(
                f"Variables de entorno requeridas no configuradas: {', '.join(missing)}"
            )
