"""Modèles RH : départements, employés et gestion des congés."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    Boolean, CheckConstraint, Column, Date, DateTime, ForeignKey, Numeric, SmallInteger,
    String, Table, UniqueConstraint, Uuid, func, text,
)
from sqlalchemy.orm import Mapped, mapped_column

from core.base import Base


types_conge = Table(
    "types_conge", Base.metadata,
    Column("code", String(30), primary_key=True),
    Column("libelle", String(100), nullable=False),
    Column("deduit_du_solde", Boolean, nullable=False, server_default=text("true")),
)

allocations_conge = Table(
    "allocations_conge", Base.metadata,
    Column("employe_id", Uuid(as_uuid=True), ForeignKey("employes.id", ondelete="CASCADE"), primary_key=True),
    Column("type_conge_id", String(30), ForeignKey("types_conge.code"), primary_key=True),
    Column("annee", SmallInteger, primary_key=True),
    Column("jours_alloues", Numeric(6, 2), nullable=False),
    CheckConstraint("jours_alloues >= 0", name="ck_allocation_jours"),
)


class Departement(Base):
    """Unité organisationnelle de l'entreprise."""

    __tablename__ = "departements"
    code: Mapped[str] = mapped_column(String(30), nullable=False, unique=True)
    nom: Mapped[str] = mapped_column(String(100), nullable=False)
    responsable_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("employes.id", ondelete="SET NULL"))


class Employe(Base):
    """Employé partagé entre RH, ventes, achats et CRM."""

    __tablename__ = "employes"
    __table_args__ = (CheckConstraint("manager_id IS NULL OR manager_id <> id", name="ck_employe_pas_son_propre_manager"),)
    utilisateur_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("utilisateurs.id", ondelete="SET NULL"), unique=True)
    departement_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("departements.id", ondelete="SET NULL"))
    manager_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("employes.id", ondelete="SET NULL"))
    nom: Mapped[str] = mapped_column(String(100), nullable=False)
    prenom: Mapped[str] = mapped_column(String(100), nullable=False)
    email: Mapped[str] = mapped_column(String(254), nullable=False, unique=True)
    date_embauche: Mapped[date] = mapped_column(Date, nullable=False)
    actif: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))


class DemandeConge(Base):
    """Demande d'absence soumise à validation hiérarchique."""

    __tablename__ = "demandes_conge"
    __table_args__ = (
        CheckConstraint("date_debut <= date_fin", name="ck_conge_dates"),
        CheckConstraint("statut IN ('brouillon', 'soumise', 'approuvee', 'refusee', 'annulee')", name="ck_conge_statut"),
    )
    employe_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("employes.id", ondelete="RESTRICT"), nullable=False)
    type_conge_id: Mapped[str] = mapped_column(String(30), ForeignKey("types_conge.code", ondelete="RESTRICT"), nullable=False)
    date_debut: Mapped[date] = mapped_column(Date, nullable=False)
    date_fin: Mapped[date] = mapped_column(Date, nullable=False)
    motif: Mapped[str | None] = mapped_column(String(2000))
    statut: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'soumise'"))
    valide_par: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("employes.id", ondelete="SET NULL"))
    date_decision: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
