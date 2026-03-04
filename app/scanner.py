from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from .config import Config
from .reader import Email


class AlertType(str, Enum):
    KEYWORD = "keyword"
    ATTACHMENT = "attachment"


@dataclass(frozen=True)
class Alert:
    """Inmutable por diseño: una vez creada, una alerta no debe modificarse."""
    email_id: str
    subject: str
    sender: str
    trigger: str       # keyword detectada o nombre del adjunto peligroso
    alert_type: AlertType


# ---------------------------------------------------------------------------
# API pública
# ---------------------------------------------------------------------------


def scan(emails: list[Email]) -> list[Alert]:
    """
    Analiza una lista de correos y devuelve todas las alertas encontradas.

    Por cada correo:
      1. Si el remitente pertenece a un dominio de la whitelist → se ignora.
      2. Se buscan las keywords en asunto y cuerpo (case-insensitive).
      3. Se inspeccionan los adjuntos en busca de extensiones peligrosas.
    """
    alerts: list[Alert] = []

    for email in emails:
        if _is_whitelisted(email.sender):
            continue
        alerts.extend(_check_keywords(email))
        alerts.extend(_check_attachments(email))

    return alerts


# ---------------------------------------------------------------------------
# Whitelist
# ---------------------------------------------------------------------------


def _is_whitelisted(sender: str) -> bool:
    """
    Devuelve True si el dominio del remitente está en WHITELIST_DOMAINS.

    Soporta ambos formatos del campo From:
      - "Nombre Apellido <usuario@dominio.com>"
      - "usuario@dominio.com"
    """
    email_address = _extract_email_address(sender).lower()
    return any(email_address.endswith(domain) for domain in Config.WHITELIST_DOMAINS)


def _extract_email_address(sender: str) -> str:
    """Extrae la dirección de email de un campo From con o sin nombre."""
    match = re.search(r"<([^>]+)>", sender)
    return match.group(1) if match else sender.strip()


# ---------------------------------------------------------------------------
# Detección de keywords
# ---------------------------------------------------------------------------


def _check_keywords(email: Email) -> list[Alert]:
    """
    Busca cada keyword en asunto y cuerpo (case-insensitive).
    Genera una Alert por cada keyword única encontrada.
    """
    search_text = f"{email.subject} {email.body}".lower()

    return [
        Alert(
            email_id=email.id,
            subject=email.subject,
            sender=email.sender,
            trigger=keyword,
            alert_type=AlertType.KEYWORD,
        )
        for keyword in Config.KEYWORDS
        if keyword in search_text
    ]


# ---------------------------------------------------------------------------
# Detección de adjuntos peligrosos
# ---------------------------------------------------------------------------


def _check_attachments(email: Email) -> list[Alert]:
    """
    Alerta por cada adjunto cuya extensión esté en DANGEROUS_EXTENSIONS.
    Usa pathlib.Path para extracción de extensión consistente y segura.
    """
    return [
        Alert(
            email_id=email.id,
            subject=email.subject,
            sender=email.sender,
            trigger=attachment.filename,
            alert_type=AlertType.ATTACHMENT,
        )
        for attachment in email.attachments
        if Path(attachment.filename.lower()).suffix in Config.DANGEROUS_EXTENSIONS
    ]
