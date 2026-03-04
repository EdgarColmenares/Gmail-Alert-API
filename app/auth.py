from __future__ import annotations

from pathlib import Path

from flask import Blueprint, jsonify, redirect, request, session
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build

from .config import Config
from .exceptions import AuthError

auth_bp = Blueprint("auth", __name__, url_prefix="/auth")

SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]


def _build_flow() -> Flow:
    """Instancia el flujo OAuth usando las credenciales configuradas."""
    return Flow.from_client_config(
        Config.get_credentials_json(),
        scopes=SCOPES,
        redirect_uri=Config.REDIRECT_URI,
    )


def get_gmail_service():
    """
    Retorna un servicio Gmail autenticado y listo para usar.
    Renueva el token automáticamente si está expirado.
    Lanza AuthError si no existe token o no es recuperable.
    """
    token_path = Path(Config.TOKEN_FILE)

    if not token_path.exists():
        raise AuthError("token_not_found")

    creds = Credentials.from_authorized_user_file(str(token_path), SCOPES)

    if not creds.valid:
        if creds.expired and creds.refresh_token:
            creds.refresh(Request())
            _persist_token(creds)
        else:
            raise AuthError("token_invalid")

    return build("gmail", "v1", credentials=creds)


def _persist_token(creds: Credentials) -> None:
    """Guarda el token en disco (dentro del volumen Docker)."""
    token_path = Path(Config.TOKEN_FILE)
    # Crear el directorio padre si no existe (ej. primer arranque del volumen)
    token_path.parent.mkdir(parents=True, exist_ok=True)
    token_path.write_text(creds.to_json())


# ---------------------------------------------------------------------------
# Endpoints OAuth
# ---------------------------------------------------------------------------


@auth_bp.get("/authorize")
def authorize():
    """
    Inicia el flujo OAuth 2.0.
    Redirige al usuario a la pantalla de consentimiento de Google.
    """
    flow = _build_flow()
    auth_url, state = flow.authorization_url(
        access_type="offline",
        include_granted_scopes="true",
        prompt="consent",  # Garantiza la emisión de refresh_token en cada autorización
    )
    # Almacenar state en sesión para validación CSRF en el callback
    session["oauth_state"] = state
    return redirect(auth_url)


@auth_bp.get("/callback")
def callback():
    """
    Recibe el código de autorización de Google.
    Lo intercambia por un access + refresh token y lo persiste.
    """
    # Validar state para prevenir ataques CSRF
    incoming_state = request.args.get("state")
    if not incoming_state or incoming_state != session.get("oauth_state"):
        return jsonify({"error": "Solicitud inválida."}), 400

    if request.args.get("error"):
        return jsonify({"error": "Autorización denegada."}), 400

    auth_response = request.url
    # OAUTHLIB_INSECURE_TRANSPORT=1 solo debe estar activo en desarrollo local
    if auth_response.startswith("http://") and not _is_insecure_transport_allowed():
        return jsonify({"error": "Se requiere HTTPS."}), 400

    flow = _build_flow()
    flow.fetch_token(authorization_response=auth_response)
    _persist_token(flow.credentials)

    return jsonify({"message": "Autenticación exitosa. Token guardado correctamente."}), 200


@auth_bp.get("/status")
def status():
    """Indica si existe un token válido sin exponer su contenido."""
    token_path = Path(Config.TOKEN_FILE)

    if not token_path.exists():
        return jsonify({"authenticated": False, "reason": "Token no encontrado."}), 200

    creds = Credentials.from_authorized_user_file(str(token_path), SCOPES)

    if creds.valid:
        return jsonify({"authenticated": True}), 200

    if creds.expired and creds.refresh_token:
        return jsonify({"authenticated": False, "reason": "Token expirado, renovable."}), 200

    return jsonify({"authenticated": False, "reason": "Token inválido o revocado."}), 200


def _is_insecure_transport_allowed() -> bool:
    """Solo True si la variable está explícitamente habilitada para desarrollo local."""
    import os
    return os.environ.get("OAUTHLIB_INSECURE_TRANSPORT") == "1"
