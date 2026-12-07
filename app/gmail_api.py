"""Gmail API sender using OAuth 2.0 refresh tokens.

Only ``gmail.send`` is requested. The refresh token is read from the local
environment and is never written to the repository or logs.
"""
from __future__ import annotations

import base64
import threading
import time
from email.message import EmailMessage

import requests


TOKEN_URL = "https://oauth2.googleapis.com/token"
SEND_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"
SCOPE = "https://www.googleapis.com/auth/gmail.send"


class GmailApiError(RuntimeError):
    def __init__(self, code: str, detail: str = ""):
        self.code = code
        super().__init__(detail or code)


_lock = threading.Lock()
_access_token: str | None = None
_token_expires_at = 0.0
_token_identity: tuple[str, str, str] | None = None


def configured(settings) -> bool:
    return bool(settings.gmail_client_id and settings.gmail_client_secret
                and settings.gmail_refresh_token and settings.from_address)


def clear_token() -> None:
    global _access_token, _token_expires_at, _token_identity
    with _lock:
        _access_token = None
        _token_expires_at = 0.0
        _token_identity = None


def check(settings) -> None:
    """Refresh the OAuth access token without sending a message."""
    if not configured(settings):
        raise GmailApiError("gmail_not_configured")
    _token(settings, force=True)


def _token(settings, *, force: bool = False) -> str:
    global _access_token, _token_expires_at, _token_identity
    identity = (settings.gmail_client_id, settings.gmail_client_secret, settings.gmail_refresh_token)
    with _lock:
        if (_access_token and not force and _token_identity == identity
                and time.monotonic() < _token_expires_at):
            return _access_token
        try:
            response = requests.post(TOKEN_URL, data={
                "client_id": settings.gmail_client_id,
                "client_secret": settings.gmail_client_secret,
                "refresh_token": settings.gmail_refresh_token,
                "grant_type": "refresh_token",
            }, timeout=settings.smtp_timeout)
        except requests.RequestException as exc:
            raise GmailApiError("gmail_token_network", type(exc).__name__) from exc
        if response.status_code == 429 or response.status_code >= 500:
            raise GmailApiError("gmail_token_network", f"HTTP {response.status_code}")
        if response.status_code >= 400:
            # Google response bodies can contain sensitive details; keep only a stable status.
            raise GmailApiError("gmail_token_authorization", f"HTTP {response.status_code}")
        try:
            payload = response.json()
            token = payload["access_token"]
            if not isinstance(token, str) or not token.strip():
                raise ValueError("empty access token")
            expires_in = max(0, int(payload.get("expires_in", 3600)))
        except (ValueError, KeyError, TypeError) as exc:
            raise GmailApiError("gmail_token_invalid") from exc
        _access_token = token
        _token_expires_at = time.monotonic() + max(0, expires_in - 60)
        _token_identity = identity
        return _access_token


def send(message: EmailMessage, settings) -> str:
    """Submit one RFC822 message. HTTP 2xx means accepted by Gmail API only."""
    if not configured(settings):
        raise GmailApiError("gmail_not_configured")
    raw = base64.urlsafe_b64encode(message.as_bytes()).decode("ascii").rstrip("=")
    for attempt in range(2):
        token = _token(settings, force=attempt == 1)
        try:
            response = requests.post(SEND_URL, headers={"Authorization": f"Bearer {token}"},
                                     json={"raw": raw}, timeout=settings.smtp_timeout)
        except requests.RequestException as exc:
            raise GmailApiError("gmail_network", type(exc).__name__) from exc
        if response.status_code == 401 and attempt == 0:
            clear_token(); continue
        if response.status_code == 401:
            raise GmailApiError("gmail_authorization", "HTTP 401")
        if response.status_code == 429:
            raise GmailApiError("gmail_retryable", "HTTP 429")
        if response.status_code >= 500:
            # A server error after submission cannot establish non-delivery.
            raise GmailApiError("gmail_network", f"HTTP {response.status_code}")
        if response.status_code >= 400:
            raise GmailApiError("gmail_rejected", f"HTTP {response.status_code}")
        try:
            return str(response.json().get("id") or "")
        except (ValueError, AttributeError):
            return ""
    raise GmailApiError("gmail_authorization")
