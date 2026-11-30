"""Modèles du noyau : accès, contacts, catalogue et journal d'audit."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import (
    JSON, Boolean, CheckConstraint, DateTime, ForeignKey, Numeric, SmallInteger, String, Table,
    Text, UniqueConstraint, Uuid, Column, func, text,
)
from sqlalchemy.orm import Mapped, mapped_column

from core.base import Base


utilisateur_roles = Table(
    "utilisateur_roles", Base.metadata,
    Column("utilisateur_id", Uuid(as_uuid=True), ForeignKey("utilisateurs.id", ondelete="CASCADE"), primary_key=True),
    Column("role_id", Uuid(as_uuid=True), ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True),
)

permissions_role = Table(
    "permissions_role", Base.metadata,
    Column("role_id", Uuid(as_uuid=True), ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True),
    Column("module", String(40), primary_key=True),
    Column("action", String(20), primary_key=True),
    CheckConstraint("action IN ('lire', 'creer', 'modifier', 'supprimer')", name="ck_permission_action"),
)

types_contact = Table(
    "types_contact", Base.metadata,
    Column("contact_id", Uuid(as_uuid=True), ForeignKey("contacts.id", ondelete="CASCADE"), primary_key=True),
    Column("type", String(20), primary_key=True),
    CheckConstraint("type IN ('client', 'fournisseur')", name="ck_type_contact"),
)


class Utilisateur(Base):
    """Compte d'accès à l'application."""

    __tablename__ = "utilisateurs"
    nom_utilisateur: Mapped[str] = mapped_column(String(80), nullable=False, unique=True)
    email: Mapped[str] = mapped_column(String(254), nullable=False, unique=True)
    mot_de_passe_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    actif: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))


class Role(Base):
    """Rôle attribuable aux comptes et utilisé par le contrôle d'accès."""

    __tablename__ = "roles"
    code: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    libelle: Mapped[str] = mapped_column(String(100), nullable=False)


class Entreprise(Base):
    """Paramètres de l'entreprise associés à l'espace de données courant."""

    __tablename__ = "entreprise"
    __table_args__ = (
        UniqueConstraint("singleton", name="uq_entreprise_singleton"),
        CheckConstraint("singleton = 1", name="ck_entreprise_singleton"),
        CheckConstraint("length(trim(nom)) > 0", name="ck_entreprise_nom_non_vide"),
        CheckConstraint("length(devise) BETWEEN 3 AND 4", name="ck_entreprise_devise"),
        CheckConstraint("tva_par_defaut >= 0 AND tva_par_defaut <= 100", name="ck_entreprise_tva"),
    )
    singleton: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=1, server_default=text("1"))
    nom: Mapped[str] = mapped_column(String(160), nullable=False)
    adresse: Mapped[str | None] = mapped_column(String(500))
    ville: Mapped[str] = mapped_column(String(100), nullable=False)
    pays: Mapped[str] = mapped_column(String(100), nullable=False)
    devise: Mapped[str] = mapped_column(String(4), nullable=False, server_default=text("'FCFA'"))
    tva_par_defaut: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, server_default=text("19.25"))


class Contact(Base):
    """Référentiel commun des clients et fournisseurs."""

    __tablename__ = "contacts"
    nom: Mapped[str] = mapped_column(String(160), nullable=False)
    email: Mapped[str | None] = mapped_column(String(254), unique=True)
    telephone: Mapped[str | None] = mapped_column(String(40))
    adresse: Mapped[str | None] = mapped_column(Text)
    actif: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))


class CategorieProduit(Base):
    """Catégorie hiérarchique du catalogue de produits."""

    __tablename__ = "categories_produit"
    nom: Mapped[str] = mapped_column(String(100), nullable=False)
    parent_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("categories_produit.id", ondelete="SET NULL"))


class Produit(Base):
    """Référentiel commun des produits vendus, achetés et stockés."""

    __tablename__ = "produits"
    __table_args__ = (
        CheckConstraint("prix_vente >= 0", name="ck_produit_prix_vente"),
        CheckConstraint("cout_achat >= 0", name="ck_produit_cout_achat"),
        CheckConstraint("taux_tva >= 0 AND taux_tva <= 100", name="ck_produit_tva"),
    )
    reference: Mapped[str] = mapped_column(String(60), nullable=False, unique=True)
    nom: Mapped[str] = mapped_column(String(160), nullable=False)
    categorie_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("categories_produit.id", ondelete="SET NULL"))
    unite: Mapped[str] = mapped_column(String(20), nullable=False)
    prix_vente: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    cout_achat: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    taux_tva: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, server_default=text("0"))
    actif: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))


class JournalAudit(Base):
    """Événement d'audit rattaché logiquement à une entité métier."""

    __tablename__ = "journal_audit"
    __table_args__ = ()
    utilisateur_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("utilisateurs.id", ondelete="SET NULL"))
    action: Mapped[str] = mapped_column(String(40), nullable=False)
    module: Mapped[str] = mapped_column(String(40), nullable=False)
    type_entite: Mapped[str] = mapped_column(String(60), nullable=False)
    entite_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    horodatage: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    details: Mapped[dict[str, Any] | None] = mapped_column(JSON)
