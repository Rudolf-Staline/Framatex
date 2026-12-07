"""Recovery endpoint: proof of possession of BOTH pre-enrolled factors."""
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .core import COOKIE, get_db, hash_password, login_attempt_allowed, login_limit_key, record_login_failure, clear_login_failures, utcnow
from .models import User
from .admin_mfa import locked_record, verify, revoke_sessions

router = APIRouter()

class RecoverInput(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    otp: str = Field(max_length=16)
    recovery_code: str = Field(min_length=16, max_length=128)
    new_password: str = Field(min_length=12, max_length=256)

@router.post("/api/auth/recover")
def recover(payload: RecoverInput, request: Request, response: Response, db: Session = Depends(get_db)):
    from .main import audit, is_admin
    key = login_limit_key(request.client.host if request.client else "unknown", "recovery:" + payload.email)
    if not login_attempt_allowed(key):
        raise HTTPException(429, "Trop de tentatives. Réessayez dans quelques minutes.")
    user = db.scalar(select(User).where(User.email == payload.email.strip().lower()).with_for_update())
    row = locked_record(db, user.id) if user and user.active and is_admin(user) else None
    if row is None:
        record_login_failure(key)
        raise HTTPException(400, "Vérification de sécurité impossible. Contrôlez vos codes.")
    verify(db, row, payload.otp, recovery_code=payload.recovery_code)
    user.password_hash = hash_password(payload.new_password)
    profile = revoke_sessions(db, user)
    profile.must_change_password = False
    profile.password_changed_at = utcnow()
    audit(db, user, "security.admin.recovery", "user", user.id, {"sessions_revoked": True})
    db.commit()
    clear_login_failures(key)
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}
