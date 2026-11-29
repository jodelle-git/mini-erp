"""Modèles Analytics pour conserver les résultats des prévisions."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, JSON, Numeric, SmallInteger, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from core.base import Base


class ExecutionPrevision(Base):
    """Exécution documentée d'un modèle de prévision."""

    __tablename__ = "executions_prevision"
    __table_args__ = (CheckConstraint("horizon_mois > 0", name="ck_prevision_horizon"),)
    horizon_mois: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    methode: Mapped[str] = mapped_column(String(60), nullable=False)
    parametres: Mapped[dict[str, Any] | None] = mapped_column(JSON)


class PrevisionVente(Base):
    """Valeur prévue et intervalle de confiance pour une période."""

    __tablename__ = "previsions_vente"
    __table_args__ = (
        UniqueConstraint("execution_id", "periode", name="uq_prevision_execution_periode"),
        CheckConstraint("borne_basse IS NULL OR borne_haute IS NULL OR borne_basse <= borne_haute", name="ck_prevision_bornes"),
    )
    execution_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("executions_prevision.id", ondelete="CASCADE"), nullable=False)
    periode: Mapped[date] = mapped_column(Date, nullable=False)
    montant_prevu: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    borne_basse: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    borne_haute: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
