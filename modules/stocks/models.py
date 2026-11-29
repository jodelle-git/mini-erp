"""Modèles Stocks : entrepôts, seuils et journal des mouvements."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    Boolean, CheckConstraint, DateTime, ForeignKey, Index, Numeric, String,
    UniqueConstraint, Uuid, func, text,
)
from sqlalchemy.orm import Mapped, mapped_column

from core.base import Base


class Entrepot(Base):
    """Lieu de stockage; un seul entrepôt peut être marqué par défaut."""

    __tablename__ = "entrepots"
    __table_args__ = (
        Index("uq_entrepot_par_defaut", "est_par_defaut", unique=True,
              sqlite_where=text("est_par_defaut = 1"),
              postgresql_where=text("est_par_defaut IS TRUE")),
    )
    code: Mapped[str] = mapped_column(String(30), nullable=False, unique=True)
    nom: Mapped[str] = mapped_column(String(100), nullable=False)
    adresse: Mapped[str | None] = mapped_column(String(500))
    actif: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    est_par_defaut: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))


class SeuilStock(Base):
    """Seuil d'alerte configuré pour un produit dans un entrepôt."""

    __tablename__ = "seuils_stock"
    __table_args__ = (
        UniqueConstraint("entrepot_id", "produit_id", name="uq_seuil_entrepot_produit"),
        CheckConstraint("stock_minimum >= 0", name="ck_seuil_stock_non_negatif"),
    )
    entrepot_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("entrepots.id", ondelete="CASCADE"), nullable=False)
    produit_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("produits.id", ondelete="CASCADE"), nullable=False)
    stock_minimum: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)


class MouvementStock(Base):
    """Entrée ou sortie de quantité positive, associée à son origine métier."""

    __tablename__ = "mouvements_stock"
    __table_args__ = (
        CheckConstraint("type IN ('vente', 'achat', 'ajustement', 'transfert')", name="ck_mouvement_type"),
        CheckConstraint("sens IN ('entree', 'sortie')", name="ck_mouvement_sens"),
        CheckConstraint("quantite > 0", name="ck_mouvement_quantite_positive"),
    )
    produit_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("produits.id", ondelete="RESTRICT"), nullable=False)
    entrepot_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("entrepots.id", ondelete="RESTRICT"), nullable=False)
    type: Mapped[str] = mapped_column(String(20), nullable=False)
    sens: Mapped[str] = mapped_column(String(10), nullable=False)
    quantite: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    date_mouvement: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    origine_type: Mapped[str] = mapped_column(String(40), nullable=False)
    origine_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    cree_par: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("utilisateurs.id", ondelete="SET NULL"))
