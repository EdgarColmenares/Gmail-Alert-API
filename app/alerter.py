from __future__ import annotations

import logging
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

import requests

from .config import Config
from .scanner import Alert, AlertType

logger = logging.getLogger(__name__)

# Límite de re-intentos del security rule: nunca pasar input del usuario a URLs
# WEBHOOK_URL es config interna — validada en Config, no controlada por el usuario
_ALERT_LABEL: dict[AlertType, str] = {
    AlertType.KEYWORD: "KEYWORD",
    AlertType.ATTACHMENT: "ADJUNTO PELIGROSO",
}


# ---------------------------------------------------------------------------
# API pública
# ---------------------------------------------------------------------------


def process(alerts: list[Alert]) -> dict:
    """
    Procesa la lista de alertas generada por el scanner:
      1. Imprime cada alerta en stdout.
      2. Escribe cada alerta en alertas.txt (append).
      3. Si WEBHOOK_URL está configurado, envía cada alerta por HTTP POST.

    Retorna un resumen con el total procesado y cuántos webhooks fallaron.
    """
    if not alerts:
        return {"total": 0, "keywords": 0, "attachments": 0, "webhook_errors": 0}

    webhook_errors = 0

    for alert in alerts:
        _print_alert(alert)
        _write_to_file(alert)

        if Config.WEBHOOK_URL:
            if not _send_webhook(alert):
                webhook_errors += 1

    keywords = sum(1 for a in alerts if a.alert_type == AlertType.KEYWORD)
    attachments = sum(1 for a in alerts if a.alert_type == AlertType.ATTACHMENT)

    return {
        "total": len(alerts),
        "keywords": keywords,
        "attachments": attachments,
        "webhook_errors": webhook_errors,
    }


# ---------------------------------------------------------------------------
# Salidas
# ---------------------------------------------------------------------------


def _print_alert(alert: Alert) -> None:
    """Imprime la alerta en stdout con el formato requerido por el challenge."""
    label = _ALERT_LABEL[alert.alert_type]
    print(
        f"[ALERTA/{label}] "
        f'Asunto: "{alert.subject}" | '
        f"Remitente: {alert.sender} | "
        f"Detectado: {alert.trigger}"
    )


def _write_to_file(alert: Alert) -> None:
    """
    Agrega la alerta al archivo alertas.txt en modo append.
    Cada línea incluye timestamp UTC para trazabilidad.
    """
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    label = _ALERT_LABEL[alert.alert_type]
    line = (
        f'[{timestamp}] [{label}] '
        f'Asunto: "{alert.subject}" | '
        f"Remitente: {alert.sender} | "
        f"Detectado: {alert.trigger}\n"
    )

    try:
        # pathlib para operaciones de archivo — más expresivo y seguro que open()
        Path(Config.ALERTS_FILE).open("a", encoding="utf-8").write(line)
    except OSError as exc:
        # Log sin exponer la ruta completa ni el contenido de la alerta en producción
        logger.error("Error escribiendo alerta en archivo: %s", type(exc).__name__)


def _send_webhook(alert: Alert) -> bool:
    """
    Envía la alerta como JSON al webhook configurado.
    Retorna True si el envío fue exitoso, False si falló.
    WEBHOOK_URL es configuración interna — nunca controlada por input del usuario.
    """
    payload = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        **asdict(alert),
        "alert_type": alert.alert_type.value,  # serializar Enum como string plain
    }

    try:
        response = requests.post(Config.WEBHOOK_URL, json=payload, timeout=5)
        response.raise_for_status()
        return True
    except requests.RequestException as exc:
        # Solo se loguea el tipo de error — no el email_id ni datos del alert
        logger.error("Error enviando webhook: %s", type(exc).__name__)
        return False
