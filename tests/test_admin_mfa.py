"""MFA regression: real database, local deterministic clock, no external services."""
import base64
import json
from secrets import token_urlsafe

from fastapi.testclient import TestClient
from sqlalchemy import select

from app import admin_mfa
from app.admin_mfa_models import AdminMFA
from app.core import SessionLocal, hash_password
from app.main import app
from app.models import Role, User, AuditEvent

HEADERS = {"X-Framatex-Request": "1"}

def test_totp_rfc_and_encrypted_recovery():
    secret = base64.b32encode(b"12345678901234567890").decode()
    # RFC 6238, SHA1 at 59 seconds, six-digit truncation.
    assert admin_mfa.totp(secret, 1) == "287082"
    assert admin_mfa.matching_counter(secret, "287082", now=59) == 1
    assert admin_mfa.matching_counter(secret, "287082", last_counter=1, now=59) is None
    encrypted = admin_mfa.seal(secret)
    assert secret not in encrypted
    assert admin_mfa.open_secret(encrypted) == secret
    codes, stored = admin_mfa.recovery_codes()
    assert len(set(codes)) == 8
    assert all(code not in stored for code in codes)
    assert all(admin_mfa.recovery_digest(code) in json.loads(stored) for code in codes)

def test_login_recovery_and_replay(monkeypatch):
    secret = admin_mfa.new_secret()
    codes, stored = admin_mfa.recovery_codes()
    email = "mfa-" + token_urlsafe(8).lower() + "@test.example"
    password, replacement = token_urlsafe(24), token_urlsafe(24)
    counter = 60000000
    with SessionLocal() as db:
        role = db.scalar(select(Role).where(Role.name == "Administrateur"))
        if not role:
            role = Role(name="Administrateur")
            db.add(role)
        user = User(name="MFA test", email=email, password_hash=hash_password(password), roles=[role])
        db.add(user)
        db.flush()
        uid = user.id
        db.commit()

    with TestClient(app) as old_client, TestClient(app) as client:
        def login(target, pw, otp=None):
            payload = {"email": email, "password": pw}
            if otp is not None:
                payload["otp"] = otp
            return target.post("/api/auth/login", headers=HEADERS, json=payload)

        assert login(old_client, password).status_code == 200
        with SessionLocal() as db:
            db.add(AdminMFA(user_id=uid, encrypted_secret=admin_mfa.seal(secret), recovery_digests=stored))
            db.commit()

        original_match = admin_mfa.matching_counter
        monkeypatch.setattr(admin_mfa, "matching_counter",
            lambda sec, code, last_counter=-1: original_match(sec, code, last_counter, now=counter*30))
        assert login(client, password).status_code == 400
        assert client.get("/api/auth/me").status_code == 401
        valid = admin_mfa.totp(secret, counter)
        assert login(client, password, valid).status_code == 200
        with TestClient(app) as replay:
            assert login(replay, password, valid).status_code == 400
            assert replay.get("/api/auth/me").status_code == 401

        counter += 2
        otp = admin_mfa.totp(secret, counter)
        with TestClient(app) as reset:
            payload = {"email": email, "otp": otp, "recovery_code": codes[0], "new_password": replacement}
            assert reset.post("/api/auth/recover", headers=HEADERS, json={**payload, "recovery_code": "not-a-real-code-123456"}).status_code == 400
            assert reset.post("/api/auth/recover", headers=HEADERS, json=payload).status_code == 200
            assert reset.get("/api/auth/me").status_code == 401
            assert old_client.get("/api/auth/me").status_code == 401
            assert client.get("/api/auth/me").status_code == 401
            counter += 2
            assert reset.post("/api/auth/recover", headers=HEADERS,
                json={**payload, "otp": admin_mfa.totp(secret, counter)}).status_code == 400
            assert login(reset, replacement, admin_mfa.totp(secret, counter)).status_code == 200

    with SessionLocal() as db:
        row = db.get(AdminMFA, uid)
        assert len(json.loads(row.recovery_digests)) == 7
        events = db.scalars(select(AuditEvent).where(AuditEvent.target_id == uid)).all()
        assert any(event.action == "security.admin.recovery" for event in events)
        assert all(codes[0] not in (event.detail or "") for event in events)
