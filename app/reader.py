from __future__ import annotations

import base64
import re
from dataclasses import dataclass, field
from typing import Any

from .auth import get_gmail_service
from .config import Config


@dataclass(frozen=True)
class Attachment:
    filename: str
    mime_type: str


@dataclass
class Email:
    id: str
    subject: str
    sender: str
    body: str
    attachments: list[Attachment] = field(default_factory=list)


# ---------------------------------------------------------------------------
# API pública
# ---------------------------------------------------------------------------


def fetch_inbox(max_results: int | None = None) -> list[Email]:
    """
    Obtiene los últimos correos del inbox del usuario autenticado.

    Args:
        max_results: cuántos correos traer. Si es None usa MAX_EMAILS del Config.

    Returns:
        Lista de objetos Email listos para analizar.
    """
    limit = max_results or Config.MAX_EMAILS
    service = get_gmail_service()

    response = (
        service.users()
        .messages()
        .list(userId="me", labelIds=["INBOX"], maxResults=limit)
        .execute()
    )

    messages = response.get("messages", [])
    return [_parse_message(service, msg["id"]) for msg in messages]


# ---------------------------------------------------------------------------
# Parseo interno
# ---------------------------------------------------------------------------


def _parse_message(service: Any, msg_id: str) -> Email:
    """Descarga el mensaje completo y extrae subject, sender, body y adjuntos."""
    raw = (
        service.users()
        .messages()
        .get(userId="me", id=msg_id, format="full")
        .execute()
    )

    headers = {h["name"].lower(): h["value"] for h in raw["payload"]["headers"]}

    return Email(
        id=msg_id,
        subject=headers.get("subject", "(sin asunto)"),
        sender=headers.get("from", "(remitente desconocido)"),
        body=_extract_body(raw["payload"]),
        attachments=_extract_attachments(raw["payload"]),
    )


def _extract_leaf_content(payload: dict, mime_type: str) -> str | None:
    """Extrae y decodifica el contenido de un nodo hoja MIME si tiene data."""
    if "body" not in payload or not payload["body"].get("data"):
        return None
    text = _decode_base64url(payload["body"]["data"])
    return _strip_html(text) if mime_type == "text/html" else text


def _extract_body(payload: dict) -> str:
    """
    Extrae el texto del mensaje recorriendo el árbol MIME de forma recursiva.
    Prioriza text/plain sobre text/html.
    El contenido de la API llega codificado en base64url.
    """
    mime_type = payload.get("mimeType", "")

    leaf = _extract_leaf_content(payload, mime_type)
    if leaf is not None:
        return leaf

    parts = payload.get("parts", [])
    plain = next((p for p in parts if p.get("mimeType") == "text/plain"), None)
    if plain:
        return _extract_body(plain)

    # Búsqueda recursiva en sub-partes si no hay text/plain directo
    return next((r for part in parts if (r := _extract_body(part))), "")


def _extract_attachments(payload: dict) -> list[Attachment]:
    """Recorre el árbol MIME y devuelve todos los adjuntos encontrados."""
    attachments: list[Attachment] = []
    _collect_attachments(payload, attachments)
    return attachments


def _collect_attachments(payload: dict, result: list[Attachment]) -> None:
    """Función recursiva auxiliar para recolectar adjuntos."""
    filename = _get_filename(payload)
    if filename:
        result.append(Attachment(filename=filename, mime_type=payload.get("mimeType", "")))

    for part in payload.get("parts", []):
        _collect_attachments(part, result)


def _get_filename(payload: dict) -> str:
    """Extrae el filename del part desde sus headers, si existe."""
    for header in payload.get("headers", []):
        if header["name"].lower() == "content-disposition":
            # Content-Disposition: attachment; filename="archivo.zip"
            match = re.search(r'filename=["\']?([^"\';\s]+)', header["value"], re.IGNORECASE)
            if match:
                return match.group(1)
    return payload.get("body", {}).get("attachmentId", "") and payload.get("filename", "")


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------


def _decode_base64url(data: str) -> str:
    """Decodifica el formato base64url que usa la API de Gmail."""
    # La API omite el padding '=' — se añade dinámicamente antes de decodificar
    padded = data + "=" * (4 - len(data) % 4)
    return base64.urlsafe_b64decode(padded).decode("utf-8", errors="replace")


def _strip_html(html: str) -> str:
    """Elimina etiquetas HTML para quedarse solo con el texto plano."""
    text = re.sub(r"<[^>]+>", " ", html)
    return re.sub(r"\s+", " ", text).strip()
