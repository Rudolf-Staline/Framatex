"""Opt-in administrator second factor, independent of collaborator permissions."""
from datetime import datetime
from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from .core import Base

class AdminMFA(Base):
    __tablename__ = "admin_mfa"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    encrypted_secret: Mapped[str] = mapped_column(Text)
    recovery_digests: Mapped[str] = mapped_column(Text)
    last_counter: Mapped[int] = mapped_column(Integer, default=-1)
    failures: Mapped[int] = mapped_column(Integer, default=0)
    blocked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
