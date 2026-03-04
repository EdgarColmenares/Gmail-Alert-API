from __future__ import annotations

import logging
from functools import wraps

from flask import Blueprint, jsonify, request

from .alerter import process
from .config import Config
from .exceptions import AuthError, ScanError
from .reader import fetch_inbox
from .scanner import scan

logger = logging.getLogger(__name__)
routes_bp = Blueprint("routes", __name__)

# Límites de validación para el parámetro max_results
_MAX_RESULTS_MIN = 1
_MAX_RESULTS_MAX = 500


# ---------------------------------------------------------------------------
# Middleware: API Key
# ---------------------------------------------------------------------------


def require_api_key(f):
    """Protege un endpoint exigiendo la cabecera X-API-Key."""
    @wraps(f)
    def decorated(*args, **kwargs):
        key = request.headers.get("X-API-Key", "")
        # Comparación directa — API_KEY nunca viene de input del usuario
        if not key or key != Config.API_KEY:
            return jsonify({"error": "No autorizado."}), 401
        return f(*args, **kwargs)
    return decorated


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@routes_bp.get("/health")
def health():
    """Health check para el orquestador (Docker, k8s, cron job, etc.)."""
    return jsonify({"status": "ok"}), 200


@routes_bp.post("/scan")
@require_api_key
def scan_inbox():
    """
    Dispara el pipeline completo: leer inbox → detectar → alertar.
    Requiere cabecera: X-API-Key: <valor de API_KEY>

    Query params opcionales:
      - max_results (int, 1-500): sobrescribe MAX_EMAILS para esta ejecución.

    Respuesta exitosa (200):
      {
        "emails_scanned": 15,
        "total": 3,
        "keywords": 2,
        "attachments": 1,
        "webhook_errors": 0
      }
    """
    max_results = _parse_max_results()
    if isinstance(max_results, tuple):
        return max_results  # respuesta de error ya formateada

    try:
        emails = fetch_inbox(max_results=max_results)
    except AuthError as exc:
        logger.error("Error de autenticación al leer inbox: %s", exc)
        return jsonify({"error": "Autenticación requerida. Visita /auth/authorize."}), 503
    except ScanError as exc:
        logger.error("Error leyendo inbox: %s", exc)
        return jsonify({"error": "Error al leer el inbox. Intente nuevamente."}), 503

    alerts = scan(emails)
    summary = process(alerts)

    return jsonify({"emails_scanned": len(emails), **summary}), 200


def _parse_max_results() -> int | None | tuple:
    """
    Extrae y valida el query param max_results.
    Retorna el valor entero, None si no fue enviado,
    o una tupla (response, status_code) si la validación falla.
    """
    raw = request.args.get("max_results")
    if raw is None:
        return None

    # Validar que sea un entero positivo dentro del rango permitido
    if not raw.isdigit():
        return jsonify({"error": "max_results debe ser un entero positivo."}), 400

    value = int(raw)
    if not (_MAX_RESULTS_MIN <= value <= _MAX_RESULTS_MAX):
        return jsonify(
            {"error": f"max_results debe estar entre {_MAX_RESULTS_MIN} y {_MAX_RESULTS_MAX}."}
        ), 400

    return value
