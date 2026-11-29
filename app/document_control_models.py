"""Versioned document-control evidence and recorded human decisions."""
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from .core import Base, utcnow


class DocumentControlReading(Base):
    __tablename__ = 'document_control_readings'

    version_id: Mapped[str] = mapped_column(ForeignKey('document_versions.id', ondelete='CASCADE'), primary_key=True)
    extraction: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    confirmed: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class DocumentControlDecision(Base):
    __tablename__ = 'document_control_decisions'

    launch_id: Mapped[str] = mapped_column(ForeignKey('launches.id'), primary_key=True)
    signature: Mapped[str] = mapped_column(String(64), primary_key=True)
    rule: Mapped[str] = mapped_column(String(48))
    status: Mapped[str] = mapped_column(String(16))
    reason: Mapped[str] = mapped_column(Text)
    evidence: Mapped[list] = mapped_column(JSON)
    decided_by: Mapped[str] = mapped_column(ForeignKey('users.id'))
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    note_id: Mapped[str | None] = mapped_column(ForeignKey('internal_experience_notes.id'), unique=True, nullable=True)
