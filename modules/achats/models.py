"""Modèles Achats : demandes, commandes fournisseurs et réceptions."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import CheckConstraint, Date, ForeignKey, Numeric, String, Uuid, text
from sqlalchemy.orm import Mapped, mapped_column

from core.base import Base


class DemandeAchat(Base):
    """Demande interne d'approvisionnement."""

    __tablename__ = "demandes_achat"
    __table_args__ = (
        CheckConstraint("statut IN ('brouillon', 'soumise', 'approuvee', 'refusee', 'partiellement_commandee', 'commandee', 'annulee')", name="ck_demande_achat_statut"),
    )
    numero: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    demandeur_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("employes.id", ondelete="RESTRICT"), nullable=False)
    date_demande: Mapped[date] = mapped_column(Date, nullable=False)
    statut: Mapped[str] = mapped_column(String(30), nullable=False, server_default=text("'brouillon'"))


class LigneDemandeAchat(Base):
    """Produit et quantité demandés en approvisionnement."""

    __tablename__ = "lignes_demande_achat"
    __table_args__ = (CheckConstraint("quantite > 0", name="ck_ligne_demande_achat_quantite"),)
    demande_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("demandes_achat.id", ondelete="CASCADE"), nullable=False)
    produit_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("produits.id", ondelete="RESTRICT"), nullable=False)
    quantite: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    motif: Mapped[str | None] = mapped_column(String(2000))


class CommandeAchat(Base):
    """Commande transmise à un fournisseur."""

    __tablename__ = "commandes_achat"
    __table_args__ = (
        CheckConstraint("statut IN ('brouillon', 'confirmee', 'partiellement_recue', 'recue', 'annulee')", name="ck_commande_achat_statut"),
    )
    numero: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    fournisseur_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("contacts.id", ondelete="RESTRICT"), nullable=False)
    demande_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("demandes_achat.id", ondelete="SET NULL"))
    date_commande: Mapped[date] = mapped_column(Date, nullable=False)
    statut: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'brouillon'"))


class LigneCommandeAchat(Base):
    """Produit et coût unitaire commandés au fournisseur."""

    __tablename__ = "lignes_commande_achat"
    __table_args__ = (
        CheckConstraint("quantite > 0", name="ck_ligne_commande_achat_quantite"),
        CheckConstraint("cout_unitaire >= 0", name="ck_ligne_commande_achat_cout"),
    )
    commande_achat_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("commandes_achat.id", ondelete="CASCADE"), nullable=False)
    produit_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("produits.id", ondelete="RESTRICT"), nullable=False)
    quantite: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    cout_unitaire: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)


class Reception(Base):
    """Réception de marchandises dans un entrepôt donné."""

    __tablename__ = "receptions"
    __table_args__ = (
        CheckConstraint("statut IN ('brouillon', 'partielle', 'terminee', 'annulee')", name="ck_reception_statut"),
    )
    numero: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    commande_achat_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("commandes_achat.id", ondelete="RESTRICT"), nullable=False)
    entrepot_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("entrepots.id", ondelete="RESTRICT"), nullable=False)
    date_reception: Mapped[date] = mapped_column(Date, nullable=False)
    statut: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'brouillon'"))


class LigneReception(Base):
    """Quantité reçue pour une ligne de commande d'achat donnée."""

    __tablename__ = "lignes_reception"
    __table_args__ = (CheckConstraint("quantite > 0", name="ck_ligne_reception_quantite"),)
    reception_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("receptions.id", ondelete="CASCADE"), nullable=False)
    ligne_commande_achat_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("lignes_commande_achat.id", ondelete="RESTRICT"), nullable=False)
    quantite: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
