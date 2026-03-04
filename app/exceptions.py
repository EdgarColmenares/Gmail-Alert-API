from __future__ import annotations


class AppError(Exception):
    """Base para todas las excepciones de dominio de la aplicación."""


class AuthError(AppError):
    """Fallo en autenticación OAuth o token inválido/ausente."""


class ScanError(AppError):
    """Fallo durante la lectura o análisis del inbox de Gmail."""


class ConfigError(AppError):
    """Variable de entorno requerida no configurada o credenciales faltantes."""
