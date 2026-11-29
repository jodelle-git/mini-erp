"""Modèles Ventes : devis, commandes et livraisons."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import CheckConstraint, Date, ForeignKey, Numeric, String, Uuid, text
from sqlalchemy.orm import Mapped, mapped_column

from core.base import Base


class Devis(Base):
    """Proposition commerciale adressée à un client ou issue du CRM."""

    __tablename__ = "devis"
    __table_args__ = (
        CheckConstraint("statut IN ('brouillon', 'envoye', 'accepte', 'refuse', 'expire', 'converti')", name="ck_devis_statut"),
    )
    numero: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    client_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("contacts.id", ondelete="RESTRICT"), nullable=False)
    opportunite_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("opportunites.id", ondelete="SET NULL"))
    cree_par: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("employes.id", ondelete="RESTRICT"), nullable=False)
    date_devis: Mapped[date] = mapped_column(Date, nullable=False)
    valide_jusqu_au: Mapped[date | None] = mapped_column(Date)
    statut: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'brouillon'"))
    devise: Mapped[str] = mapped_column(String(3), nullable=False, server_default=text("'XOF'"))


class LigneDevis(Base):
    """Produit et conditions tarifaires figées sur un devis."""

    __tablename__ = "lignes_devis"
    __table_args__ = (
        CheckConstraint("quantite > 0", name="ck_ligne_devis_quantite"),
        CheckConstraint("prix_unitaire >= 0", name="ck_ligne_devis_prix"),
        CheckConstraint("taux_tva >= 0 AND taux_tva <= 100", name="ck_ligne_devis_tva"),
        CheckConstraint("remise_pct >= 0 AND remise_pct <= 100", name="ck_ligne_devis_remise"),
    )
    devis_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("devis.id", ondelete="CASCADE"), nullable=False)
    produit_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("produits.id", ondelete="RESTRICT"), nullable=False)
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    quantite: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    prix_unitaire: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    taux_tva: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, server_default=text("0"))
    remise_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, server_default=text("0"))


class CommandeVente(Base):
    """Commande confirmée par un client et rattachée à son vendeur."""

    __tablename__ = "commandes_vente"
    __table_args__ = (
        CheckConstraint("statut IN ('brouillon', 'confirmee', 'en_cours', 'livree', 'annulee')", name="ck_commande_vente_statut"),
    )
    numero: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    devis_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("devis.id", ondelete="SET NULL"), unique=True)
    client_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("contacts.id", ondelete="RESTRICT"), nullable=False)
    vendeur_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("employes.id", ondelete="RESTRICT"), nullable=False)
    date_commande: Mapped[date] = mapped_column(Date, nullable=False)
    statut: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'brouillon'"))


class LigneCommandeVente(Base):
    """Produit et conditions tarifaires figées sur une commande de vente."""

    __tablename__ = "lignes_commande_vente"
    __table_args__ = (
        CheckConstraint("quantite > 0", name="ck_ligne_commande_vente_quantite"),
        CheckConstraint("prix_unitaire >= 0", name="ck_ligne_commande_vente_prix"),
        CheckConstraint("taux_tva >= 0 AND taux_tva <= 100", name="ck_ligne_commande_vente_tva"),
        CheckConstraint("remise_pct >= 0 AND remise_pct <= 100", name="ck_ligne_commande_vente_remise"),
    )
    commande_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("commandes_vente.id", ondelete="CASCADE"), nullable=False)
    produit_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("produits.id", ondelete="RESTRICT"), nullable=False)
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    quantite: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    prix_unitaire: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    taux_tva: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, server_default=text("0"))
    remise_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, server_default=text("0"))


class Livraison(Base):
    """Expédition issue d'une commande et affectée à un entrepôt."""

    __tablename__ = "livraisons"
    __table_args__ = (
        CheckConstraint("statut IN ('brouillon', 'preparee', 'expediee', 'livree', 'annulee')", name="ck_livraison_statut"),
    )
    numero: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    commande_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("commandes_vente.id", ondelete="RESTRICT"), nullable=False)
    entrepot_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("entrepots.id", ondelete="RESTRICT"), nullable=False)
    date_livraison: Mapped[date] = mapped_column(Date, nullable=False)
    statut: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'brouillon'"))


class LigneLivraison(Base):
    """Quantité expédiée pour une ligne de commande donnée."""

    __tablename__ = "lignes_livraison"
    __table_args__ = (CheckConstraint("quantite > 0", name="ck_ligne_livraison_quantite"),)
    livraison_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("livraisons.id", ondelete="CASCADE"), nullable=False)
    ligne_commande_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("lignes_commande_vente.id", ondelete="RESTRICT"), nullable=False)
    quantite: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
