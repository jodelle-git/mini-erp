"""Configuration SQLAlchemy pour SQLite local et PostgreSQL en production."""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from core.base import Base


def obtenir_url_base() -> str:
    """Retourne DATABASE_URL, les secrets Streamlit, ou la base SQLite locale."""
    url = os.environ.get("DATABASE_URL")
    if url:
        return url
    try:
        import streamlit as st

        url = st.secrets.get("DATABASE_URL")
        if url:
            return str(url)
    except Exception:
        # Hors de Streamlit ou sans secrets configurés, on utilise SQLite local.
        pass
    return "sqlite:///mini_erp.db"


def creer_moteur(url: str | None = None) -> Engine:
    """Crée un moteur SQLAlchemy et active les clés étrangères pour SQLite."""
    url_effective = url or obtenir_url_base()
    if url_effective.startswith("postgres://"):
        url_effective = "postgresql+psycopg://" + url_effective.removeprefix("postgres://")
    elif url_effective.startswith("postgresql://"):
        url_effective = "postgresql+psycopg://" + url_effective.removeprefix("postgresql://")
    options: dict[str, object] = {"pool_pre_ping": True}
    if url_effective.startswith("sqlite"):
        options["connect_args"] = {"check_same_thread": False}
    moteur = create_engine(url_effective, **options)
    if url_effective.startswith("sqlite"):
        @event.listens_for(moteur, "connect")
        def activer_cles_etrangeres(connexion: object, enregistrement: object) -> None:
            """Active les contraintes FK pour chaque connexion SQLite."""
            curseur = connexion.cursor()  # type: ignore[attr-defined]
            curseur.execute("PRAGMA foreign_keys=ON")
            curseur.close()
    return moteur


def charger_modeles() -> None:
    """Importe tous les modèles afin de les enregistrer dans les métadonnées."""
    import modules.achats.models  # noqa: F401
    import modules.analytics.models  # noqa: F401
    import modules.crm.models  # noqa: F401
    import modules.facturation.models  # noqa: F401
    import modules.noyau.models  # noqa: F401
    import modules.rh.models  # noqa: F401
    import modules.stocks.models  # noqa: F401
    import modules.ventes.models  # noqa: F401


def creer_tables(moteur: Engine) -> None:
    """Crée toutes les tables déclarées par les modules de Phronesis."""
    charger_modeles()
    Base.metadata.create_all(moteur)


def creer_fabrique_sessions(moteur: Engine) -> sessionmaker[Session]:
    """Construit une fabrique de sessions SQLAlchemy liée au moteur fourni."""
    return sessionmaker(bind=moteur, expire_on_commit=False, class_=Session)


@contextmanager
def ouvrir_session(fabrique: sessionmaker[Session]) -> Iterator[Session]:
    """Ouvre une session et annule automatiquement la transaction en cas d'erreur."""
    with fabrique() as session:
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise


moteur = creer_moteur()
SessionLocale = creer_fabrique_sessions(moteur)
