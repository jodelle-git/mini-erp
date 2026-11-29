"""Modèles CRM : opportunités et activités commerciales."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, ForeignKey, Numeric, SmallInteger, String, Uuid, text
from sqlalchemy.orm import Mapped, mapped_column

from core.base import Base


class Opportunite(Base):
    """Affaire commerciale suivie dans le pipeline CRM."""

    __tablename__ = "opportunites"
    __table_args__ = (
        CheckConstraint("etape IN ('nouvelle', 'qualification', 'proposition', 'negociation', 'gagnee', 'perdue')", name="ck_opportunite_etape"),
        CheckConstraint("probabilite >= 0 AND probabilite <= 100", name="ck_opportunite_probabilite"),
        CheckConstraint("montant_estime IS NULL OR montant_estime >= 0", name="ck_opportunite_montant"),
        CheckConstraint("etape <> 'perdue' OR (motif_perte IS NOT NULL AND length(trim(motif_perte)) > 0)", name="ck_opportunite_motif_perte"),
    )
    titre: Mapped[str] = mapped_column(String(160), nullable=False)
    contact_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("contacts.id", ondelete="RESTRICT"), nullable=False)
    responsable_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("employes.id", ondelete="RESTRICT"), nullable=False)
    etape: Mapped[str] = mapped_column(String(30), nullable=False, server_default=text("'nouvelle'"))
    probabilite: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default=text("0"))
    montant_estime: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    date_cloture_prevue: Mapped[date | None] = mapped_column(Date)
    date_cloture_reelle: Mapped[date | None] = mapped_column(Date)
    motif_perte: Mapped[str | None] = mapped_column(String(2000))


class ActiviteCRM(Base):
    """Action à réaliser ou historique d'activité d'une opportunité."""

    __tablename__ = "activites_crm"
    type: Mapped[str] = mapped_column(String(30), nullable=False)
    sujet: Mapped[str] = mapped_column(String(160), nullable=False)
    opportunite_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("opportunites.id", ondelete="CASCADE"), nullable=False)
    responsable_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("employes.id", ondelete="RESTRICT"), nullable=False)
    echeance: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    terminee: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
