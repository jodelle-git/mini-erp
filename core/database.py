"""Moteurs et sessions SQLAlchemy routés vers l'espace d'une entreprise."""

from __future__ import annotations

import os
import re
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from core.base import Base


def racine_projet() -> Path:
    """Retourne le dossier racine du projet."""
    return Path(__file__).resolve().parent.parent


def obtenir_url_base() -> str:
    """Retourne DATABASE_URL, les secrets Streamlit, ou la base de migration locale."""
    url = os.environ.get("DATABASE_URL")
    if url:
        return url
    try:
        from streamlit.runtime.scriptrunner import get_script_run_ctx

        if get_script_run_ctx(suppress_warning=True) is None:
            return f"sqlite:///{(racine_projet() / 'mini_erp.db').as_posix()}"
        import streamlit as st

        try:
            url = st.secrets.get("DATABASE_URL")
        except Exception:
            # Streamlit peut ne pas avoir de fichier secrets dans un environnement local.
            url = None
        if url:
            return str(url)
    except (ImportError, RuntimeError):
        pass
    return f"sqlite:///{(racine_projet() / 'mini_erp.db').as_posix()}"


def creer_moteur(
    url: str | None = None,
    *,
    attacher_registre: bool = False,
    poolclass: Any | None = None,
    schema_postgresql: str | None = None,
) -> Engine:
    """Crée un moteur SQLAlchemy; les connexions locales peuvent joindre le registre."""
    url_effective = url or obtenir_url_base()
    if url_effective.startswith("postgres://"):
        url_effective = "postgresql+psycopg://" + url_effective.removeprefix("postgres://")
    elif url_effective.startswith("postgresql://"):
        url_effective = "postgresql+psycopg://" + url_effective.removeprefix("postgresql://")
    options: dict[str, object] = {"pool_pre_ping": False, "pool_recycle": 240}
    if poolclass is not None:
        options["poolclass"] = poolclass
    if url_effective.startswith("sqlite"):
        options["connect_args"] = {"check_same_thread": False}
    moteur = create_engine(url_effective, **options)
    if url_effective.startswith("sqlite"):
        @event.listens_for(moteur, "connect")
        def preparer_connexion(connexion: object, enregistrement: object) -> None:
            """Active les clés étrangères et attache le registre partagé si demandé."""
            curseur = connexion.cursor()  # type: ignore[attr-defined]
            curseur.execute("PRAGMA foreign_keys=ON")
            if attacher_registre:
                dossier = racine_projet() / "data"
                dossier.mkdir(parents=True, exist_ok=True)
                chemin_registre = dossier / "entreprises.db"
                curseur.execute("ATTACH DATABASE ? AS registre", (str(chemin_registre),))
            curseur.close()
    elif schema_postgresql is not None:
        if not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]*", schema_postgresql):
            raise ValueError("Nom de schéma PostgreSQL invalide.")

        @event.listens_for(moteur, "connect")
        def definir_search_path(connexion: object, enregistrement: object) -> None:
            """Fixe le chemin de recherche PostgreSQL propre à ce moteur."""
            curseur = connexion.cursor()  # type: ignore[attr-defined]
            curseur.execute(f'SET search_path TO "{schema_postgresql}", public')
            curseur.close()
            # Le SET est transactionnel avec psycopg; le valider évite que le
            # rollback d'une session réinitialise le search_path du pool.
            connexion.commit()  # type: ignore[attr-defined]
    return moteur


def charger_modeles() -> None:
    """Importe tous les modèles métier afin de les enregistrer dans les métadonnées."""
    import modules.achats.models  # noqa: F401
    import modules.analytics.models  # noqa: F401
    import modules.crm.models  # noqa: F401
    import modules.facturation.models  # noqa: F401
    import modules.noyau.models  # noqa: F401
    import modules.rh.models  # noqa: F401
    import modules.stocks.models  # noqa: F401
    import modules.ventes.models  # noqa: F401


def creer_tables(moteur: Engine) -> None:
    """Crée les tables métier dans le fichier ou le schéma associé au moteur."""
    charger_modeles()
    Base.metadata.create_all(moteur)


def creer_fabrique_sessions(moteur: Engine) -> sessionmaker[Session]:
    """Construit une fabrique de sessions SQLAlchemy liée au moteur fourni."""
    return sessionmaker(bind=moteur, expire_on_commit=False, class_=Session)


def SessionLocale() -> Session:
    """Ouvre une session pour l'entreprise choisie dans Streamlit ou le contexte courant."""
    from core.tenancy import creer_session_espace_courant

    return creer_session_espace_courant()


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


# Moteur racine conservé pour les migrations de l'ancien schéma et l'accès public.
moteur_base = creer_moteur(attacher_registre=False)
moteur = moteur_base
