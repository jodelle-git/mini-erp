"""Registre global des entreprises et résolution de leurs espaces isolés."""

from __future__ import annotations

import os
import re
import shutil
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

from sqlalchemy import DateTime, Engine, String, inspect, select, text
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from core.database import creer_moteur, moteur_base, racine_projet


class BaseRegistre(DeclarativeBase):
    """Métadonnées séparées des tables métier de chaque entreprise."""


class EntrepriseRegistre(BaseRegistre):
    """Entrée globale permettant de retrouver l'espace de données d'une entreprise."""

    __tablename__ = "entreprises_registre"
    identifiant: Mapped[str] = mapped_column(String(32), primary_key=True)
    nom: Mapped[str] = mapped_column(String(160), nullable=False)
    emplacement: Mapped[str] = mapped_column(String(500), nullable=False, unique=True)
    cree_le: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )


@lru_cache(maxsize=1)
def moteur_registre() -> Engine:
    """Retourne le moteur du registre SQLite local ou du schéma public PostgreSQL."""
    if moteur_base.dialect.name == "postgresql":
        return creer_moteur(schema_postgresql="public")

    chemin_registre = racine_projet() / "data" / "entreprises.db"
    chemin_registre.parent.mkdir(parents=True, exist_ok=True)
    moteur = creer_moteur(f"sqlite:///{chemin_registre.as_posix()}", attacher_registre=False)
    return moteur


_REGISTRE_PRET = False


def creer_tables_registre() -> None:
    """Crée les tables globales une seule fois par processus."""
    global _REGISTRE_PRET
    if _REGISTRE_PRET:
        return
    moteur = moteur_registre()
    BaseRegistre.metadata.create_all(moteur)
    fabrique = sessionmaker(bind=moteur, expire_on_commit=False, class_=Session)
    with fabrique() as session:
        if session.scalar(select(EntrepriseRegistre.identifiant).limit(1)) is None:
            _migrer_entreprise_existante(session)
        session.commit()
    _REGISTRE_PRET = True


def obtenir_identifiant_entreprise() -> str:
    """Retourne le code demandé par l'environnement, ou TechDistrib par défaut."""
    return os.environ.get("ERP_ENTREPRISE", "techdistrib").strip().casefold() or "techdistrib"


def assurer_espace_entreprise(identifiant: str | None = None) -> EntrepriseRegistre:
    """Assure l'inscription et la création des tables de l'espace cible."""
    code = (identifiant or obtenir_identifiant_entreprise()).strip().casefold()
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{1,31}", code):
        raise ValueError("ERP_ENTREPRISE doit être un identifiant court valide.")
    creer_tables_registre()
    entree = obtenir_entreprise_registre(code)
    if entree is None:
        emplacement = chemin_espace(code)
        initialiser_espace(code, emplacement)
        fabrique = sessionmaker(bind=moteur_registre(), expire_on_commit=False, class_=Session)
        with fabrique() as session:
            entree = enregistrer_entreprise(
                session, code, "TechDistrib Cameroun", emplacement
            )
            session.commit()
    else:
        initialiser_espace(entree.identifiant, entree.emplacement)
    return entree


def _migrer_entreprise_existante(session: Session) -> None:
    """Enregistre TechDistrib depuis le fichier ou le schéma mono-entreprise."""
    if moteur_base.dialect.name == "postgresql":
        _migrer_postgresql(session)
        return

    ancienne_url = moteur_base.url
    if not ancienne_url.database:
        return
    ancien_fichier = Path(ancienne_url.database)
    if not ancien_fichier.is_absolute():
        ancien_fichier = racine_projet() / ancien_fichier
    if not ancien_fichier.exists():
        return
    ancien_moteur = creer_moteur(str(ancienne_url), attacher_registre=False)
    try:
        if "entreprise" not in inspect(ancien_moteur).get_table_names():
            return
        with ancien_moteur.connect() as connexion:
            ligne = connexion.execute(text("SELECT nom FROM entreprise ORDER BY singleton LIMIT 1")).first()
        if ligne is None:
            return
        nom = str(ligne[0])
        identifiant = "techdistrib" if "techdistrib" in nom.casefold() else _identifiant_court(nom)
        dossier = racine_projet() / "data"
        dossier.mkdir(parents=True, exist_ok=True)
        destination = dossier / f"{identifiant}.db"
        if ancien_fichier.resolve() != destination.resolve() and not destination.exists():
            shutil.copy2(ancien_fichier, destination)
        session.add(EntrepriseRegistre(
            identifiant=identifiant,
            nom=nom,
            emplacement=destination.relative_to(racine_projet()).as_posix(),
        ))
    finally:
        ancien_moteur.dispose()


def _migrer_postgresql(session: Session) -> None:
    """Déplace les anciennes tables publiques vers le schéma TechDistrib."""
    from core.database import charger_modeles
    from core.base import Base

    charger_modeles()
    noms_publics = set(inspect(moteur_base).get_table_names(schema="public"))
    noms = noms_publics.intersection(Base.metadata.tables)
    if "entreprise" not in noms:
        return
    session.execute(text('CREATE SCHEMA IF NOT EXISTS "erp_techdistrib"'))
    for nom_table in sorted(noms):
        session.execute(text(f'ALTER TABLE public."{nom_table}" SET SCHEMA "erp_techdistrib"'))
    nom = session.execute(
        text("SELECT nom FROM erp_techdistrib.entreprise ORDER BY singleton LIMIT 1")
    ).scalar()
    if nom:
        session.add(EntrepriseRegistre(
            identifiant="techdistrib", nom=str(nom), emplacement="erp_techdistrib"
        ))


def _identifiant_court(nom: str) -> str:
    """Convertit un nom en identifiant ASCII court et unique par lisibilité."""
    import unicodedata

    texte = unicodedata.normalize("NFKD", nom).encode("ascii", "ignore").decode().casefold()
    identifiant = re.sub(r"[^a-z0-9]+", "-", texte).strip("-")[:32]
    return identifiant or "entreprise"


_CACHE_ENTREPRISES: tuple[float, tuple[EntrepriseRegistre, ...]] | None = None
_DUREE_CACHE_ENTREPRISES = 30.0


def vider_cache_entreprises() -> None:
    """Force la prochaine lecture de la liste depuis la base."""
    global _CACHE_ENTREPRISES
    _CACHE_ENTREPRISES = None


def lister_entreprises() -> tuple[EntrepriseRegistre, ...]:
    """Retourne les entreprises enregistrées, triées par nom (gardées 30 s en mémoire)."""
    global _CACHE_ENTREPRISES
    from time import monotonic

    maintenant = monotonic()
    if _CACHE_ENTREPRISES is not None and maintenant - _CACHE_ENTREPRISES[0] < _DUREE_CACHE_ENTREPRISES:
        return _CACHE_ENTREPRISES[1]
    creer_tables_registre()
    moteur = moteur_registre()
    fabrique = sessionmaker(bind=moteur, expire_on_commit=False, class_=Session)
    with fabrique() as session:
        resultat = tuple(session.scalars(select(EntrepriseRegistre).order_by(EntrepriseRegistre.nom)).all())
    _CACHE_ENTREPRISES = (maintenant, resultat)
    return resultat

def obtenir_entreprise_registre(identifiant: str) -> EntrepriseRegistre | None:
    """Recherche une entreprise par son identifiant court."""
    creer_tables_registre()
    moteur = moteur_registre()
    fabrique = sessionmaker(bind=moteur, expire_on_commit=False, class_=Session)
    with fabrique() as session:
        return session.get(EntrepriseRegistre, identifiant)


def enregistrer_entreprise(
    session: Session, identifiant: str, nom: str, emplacement: str
) -> EntrepriseRegistre:
    """Ajoute une entreprise au registre dans la transaction fournie."""
    entreprise = EntrepriseRegistre(identifiant=identifiant, nom=nom, emplacement=emplacement)
    session.add(entreprise)
    session.flush()
    vider_cache_entreprises()
    return entreprise


@lru_cache(maxsize=64)
def creer_moteur_entreprise(identifiant: str, emplacement: str | None = None) -> Engine:
    """Retourne un moteur limité au schéma ou au fichier de l'entreprise."""
    from core.database import creer_moteur

    if moteur_base.dialect.name == "postgresql":
        schema = emplacement or f"erp_{identifiant}"
        return creer_moteur(schema_postgresql=schema)
    dossier = racine_projet() / "data"
    dossier.mkdir(parents=True, exist_ok=True)
    chemin = racine_projet() / emplacement if emplacement else dossier / f"{identifiant}.db"
    return creer_moteur(f"sqlite:///{chemin.as_posix()}", attacher_registre=True)


@lru_cache(maxsize=64)
def fabrique_sessions_entreprise(identifiant: str) -> sessionmaker[Session]:
    """Met en cache les sessions de chaque entreprise, sans partager leur espace."""
    from core.database import creer_fabrique_sessions

    entree = obtenir_entreprise_registre(identifiant)
    if entree is None:
        raise ValueError(f"Entreprise inconnue dans le registre : {identifiant}.")
    return creer_fabrique_sessions(creer_moteur_entreprise(identifiant, entree.emplacement))


def creer_session_entreprise(identifiant: str) -> Session:
    """Ouvre une session SQLAlchemy explicitement dans l'espace indiqué."""
    return fabrique_sessions_entreprise(identifiant)()


def creer_session_espace_courant() -> Session:
    """Ouvre une session selon le choix Streamlit ou le premier espace disponible."""
    identifiant: object | None = None
    try:
        from streamlit.runtime.scriptrunner import get_script_run_ctx

        if get_script_run_ctx(suppress_warning=True) is not None:
            import streamlit as st

            identifiant = st.session_state.get("entreprise_id")
    except (ImportError, RuntimeError):
        pass
    if not identifiant:
        entreprises = lister_entreprises()
        if entreprises:
            identifiant = entreprises[0].identifiant
    if not isinstance(identifiant, str):
        raise RuntimeError("Aucune entreprise n'est sélectionnée pour ouvrir une session.")
    return creer_session_entreprise(identifiant)


def initialiser_espace(identifiant: str, emplacement: str) -> None:
    """Crée le schéma métier de l'entreprise avant sa configuration initiale."""
    if moteur_base.dialect.name == "postgresql":
        if not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]*", emplacement):
            raise ValueError("Nom de schéma PostgreSQL invalide.")
        with moteur_base.begin() as connexion:
            connexion.execute(text(f'CREATE SCHEMA IF NOT EXISTS "{emplacement}"'))
    moteur = creer_moteur_entreprise(identifiant, emplacement)
    from core.database import creer_tables

    creer_tables(moteur)


def chemin_espace(identifiant: str) -> str:
    """Construit la valeur d'emplacement à enregistrer pour un nouvel espace."""
    if moteur_base.dialect.name == "postgresql":
        return f"erp_{identifiant}"
    return f"data/{identifiant}.db"


def supprimer_espace(identifiant: str, emplacement: str) -> None:
    """Supprime un espace partiellement créé après un échec de configuration."""
    if moteur_base.dialect.name == "postgresql":
        with moteur_base.begin() as connexion:
            connexion.execute(text(f'DROP SCHEMA IF EXISTS "{emplacement}" CASCADE'))
        return
    fichier = racine_projet() / emplacement
    if fichier.exists():
        fichier.unlink()


