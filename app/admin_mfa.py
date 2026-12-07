"""Local TOTP and recovery; no mail delivery or third-party service."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import secrets
import time
from datetime import timedelta, timezone
from urllib.parse import quote, urlencode

from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException
from sqlalchemy import select
from .core import SECRET_KEY, IS_POSTGRES, utcnow
from .admin_mfa_models import AdminMFA

def _key(label):
    return hmac.digest(SECRET_KEY.encode(), label, "sha256")

def _cipher():
    return Fernet(base64.urlsafe_b64encode(_key(b"framatex-admin-mfa-encryption-v1")))

def new_secret():
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii")

def seal(secret):
    return _cipher().encrypt(secret.encode("ascii")).decode("ascii")

def open_secret(value):
    try:
        return _cipher().decrypt(value.encode("ascii")).decode("ascii")
    except (InvalidToken, ValueError, UnicodeError):
        raise HTTPException(503, "Vérification de sécurité indisponible. Contactez le service informatique.") from None

def totp(secret, counter):
    key = base64.b32decode(secret)
    digest = hmac.digest(key, int(counter).to_bytes(8, "big"), "sha1")
    offset = digest[-1] & 15
    value = int.from_bytes(digest[offset:offset+4], "big") & 0x7fffffff
    return f"{value % 1000000:06d}"

def matching_counter(secret, code, last_counter=-1, now=None):
    if not isinstance(code, str) or not re.fullmatch(r"[0-9]{6}", code):
        return None
    step = int(time.time() if now is None else now) // 30
    for counter in (step, step-1, step+1):
        if counter >= 0 and counter > last_counter and hmac.compare_digest(totp(secret, counter), code):
            return counter
    return None

def provisioning_uri(email, secret):
    return "otpauth://totp/" + quote("Framatex:" + email, safe="") + "?" + urlencode({
        "secret": secret, "issuer": "Framatex", "algorithm": "SHA1", "digits": 6, "period": 30})

def recovery_digest(code):
    return hmac.digest(_key(b"framatex-admin-recovery-v1"), code.encode("utf-8"), "sha256").hex()

def recovery_codes():
    codes = [secrets.token_urlsafe(24) for _ in range(8)]
    return codes, json.dumps([recovery_digest(code) for code in codes])

def locked_record(db, user_id):
    if not IS_POSTGRES:
        return None
    return db.scalar(select(AdminMFA).where(AdminMFA.user_id == user_id).with_for_update())

def verify(db, row, code, *, recovery_code=None):
    """Call with the user and factor rows locked. Commit failures and successes explicitly."""
    from .main import audit
    from .models import User
    now = utcnow()
    blocked = row.blocked_until
    if blocked and blocked.tzinfo is None:
        blocked = blocked.replace(tzinfo=timezone.utc)
    if blocked and blocked > now:
        raise HTTPException(429, "Trop de tentatives. Réessayez dans quelques minutes.")
    if blocked:
        row.failures, row.blocked_until = 0, None
    counter = matching_counter(open_secret(row.encrypted_secret), code, row.last_counter)
    digests = json.loads(row.recovery_digests)
    matched = None
    if recovery_code is not None:
        candidate = recovery_digest(recovery_code)
        matched = next((i for i, value in enumerate(digests) if hmac.compare_digest(value, candidate)), None)
    if counter is None or (recovery_code is not None and matched is None):
        row.failures += 1
        if row.failures >= 5:
            row.blocked_until = now + timedelta(minutes=5)
        audit(db, None, "security.mfa.failure", "user", row.user_id, {"recovery": recovery_code is not None})
        db.commit()
        raise HTTPException(400, "Vérification de sécurité impossible. Contrôlez vos codes.")
    row.last_counter = counter
    row.failures, row.blocked_until = 0, None
    if matched is not None:
        del digests[matched]
        row.recovery_digests = json.dumps(digests)

def revoke_sessions(db, user):
    from .access_models import CollaboratorProfile, SCOPE_LEGACY
    profile = db.get(CollaboratorProfile, user.id)
    if profile is None:
        profile = CollaboratorProfile(user_id=user.id, access_scope=SCOPE_LEGACY, notification_prefs="{}")
        db.add(profile)
    profile.sessions_valid_after = utcnow()
    return profile
