"""Modèles Facturation : factures client/fournisseur, avoirs et paiements."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import CheckConstraint, Date, ForeignKey, Numeric, String, Uuid, text
from sqlalchemy.orm import Mapped, mapped_column

from core.base import Base


class Facture(Base):
    """Facture ou avoir avec lien facultatif à son document source."""

    __tablename__ = "factures"
    __table_args__ = (
        CheckConstraint("type IN ('client', 'fournisseur', 'avoir')", name="ck_facture_type"),
        CheckConstraint("statut IN ('brouillon', 'validee', 'partiellement_payee', 'payee', 'annulee')", name="ck_facture_statut"),
        CheckConstraint("NOT (commande_vente_id IS NOT NULL AND commande_achat_id IS NOT NULL)", name="ck_facture_une_commande_source"),
        CheckConstraint("(type = 'avoir' AND facture_origine_id IS NOT NULL) OR (type <> 'avoir' AND facture_origine_id IS NULL)", name="ck_avoir_facture_origine"),
        CheckConstraint("facture_origine_id IS NULL OR facture_origine_id <> id", name="ck_facture_origine_differente"),
    )
    numero: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    type: Mapped[str] = mapped_column(String(20), nullable=False)
    contact_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("contacts.id", ondelete="RESTRICT"), nullable=False)
    commande_vente_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("commandes_vente.id", ondelete="RESTRICT"), unique=True)
    commande_achat_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("commandes_achat.id", ondelete="RESTRICT"), unique=True)
    facture_origine_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("factures.id", ondelete="RESTRICT"))
    date_emission: Mapped[date] = mapped_column(Date, nullable=False)
    date_echeance: Mapped[date | None] = mapped_column(Date)
    statut: Mapped[str] = mapped_column(String(30), nullable=False, server_default=text("'brouillon'"))
    devise: Mapped[str] = mapped_column(String(3), nullable=False, server_default=text("'XOF'"))


class LigneFacture(Base):
    """Ligne de facturation avec prix, TVA et remise mémorisés."""

    __tablename__ = "lignes_facture"
    __table_args__ = (
        CheckConstraint("quantite > 0", name="ck_ligne_facture_quantite"),
        CheckConstraint("prix_unitaire >= 0", name="ck_ligne_facture_prix"),
        CheckConstraint("taux_tva >= 0 AND taux_tva <= 100", name="ck_ligne_facture_tva"),
        CheckConstraint("remise_pct >= 0 AND remise_pct <= 100", name="ck_ligne_facture_remise"),
    )
    facture_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("factures.id", ondelete="CASCADE"), nullable=False)
    produit_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("produits.id", ondelete="SET NULL"))
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    quantite: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    prix_unitaire: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    taux_tva: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, server_default=text("0"))
    remise_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, server_default=text("0"))


class Paiement(Base):
    """Paiement enregistré pour une facture."""

    __tablename__ = "paiements"
    __table_args__ = (CheckConstraint("montant > 0", name="ck_paiement_montant_positif"),)
    facture_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("factures.id", ondelete="RESTRICT"), nullable=False)
    date_paiement: Mapped[date] = mapped_column(Date, nullable=False)
    montant: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    moyen: Mapped[str] = mapped_column(String(30), nullable=False)
    reference: Mapped[str | None] = mapped_column(String(100))
