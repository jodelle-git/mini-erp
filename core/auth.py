"""Authentification par mot de passe scrypt et état de session Streamlit."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from collections.abc import MutableMapping
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from modules.noyau.models import Utilisateur

_SCRYPT_N = 2**14
_SCRYPT_R = 8
_SCRYPT_P = 1
_SESSION_USER_KEY = "utilisateur_id"


def hacher_mot_de_passe(mot_de_passe: str) -> str:
    """Produit un hachage scrypt salé, stockable dans la colonne de compte."""
    if not mot_de_passe:
        raise ValueError("Le mot de passe ne peut pas être vide.")
    sel = secrets.token_bytes(16)
    derive = hashlib.scrypt(
        mot_de_passe.encode("utf-8"),
        salt=sel,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=64,
    )
    return f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}${sel.hex()}${derive.hex()}"


def verifier_mot_de_passe(mot_de_passe: str, hachage: str) -> bool:
    """Vérifie un mot de passe contre un hachage scrypt enregistré."""
    try:
        algorithme, n, r, p, sel_hex, attendu_hex = hachage.split("$", maxsplit=5)
        if algorithme != "scrypt":
            return False
        n_int, r_int, p_int = int(n), int(r), int(p)
        sel = bytes.fromhex(sel_hex)
        attendu = bytes.fromhex(attendu_hex)
        if (n_int, r_int, p_int) != (_SCRYPT_N, _SCRYPT_R, _SCRYPT_P):
            return False
        if len(sel) != 16 or len(attendu) != 64:
            return False
        obtenu = hashlib.scrypt(
            mot_de_passe.encode("utf-8"),
            salt=sel,
            n=n_int,
            r=r_int,
            p=p_int,
            dklen=len(attendu),
        )
        return hmac.compare_digest(obtenu, attendu)
    except (ValueError, TypeError, MemoryError):
        return False


def authentifier(
    session: Session,
    identifiant: str,
    mot_de_passe: str,
) -> Utilisateur | None:
    """Recherche un compte par nom ou email et vérifie son mot de passe."""
    identifiant_normalise = identifiant.strip().casefold()
    if not identifiant_normalise or not mot_de_passe:
        return None
    requete = select(Utilisateur).where(
        or_(
            func.lower(Utilisateur.nom_utilisateur) == identifiant_normalise,
            func.lower(Utilisateur.email) == identifiant_normalise,
        )
    )
    utilisateur = session.scalar(requete)
    if (
        utilisateur is None
        or not utilisateur.actif
        or not verifier_mot_de_passe(mot_de_passe, utilisateur.mot_de_passe_hash)
    ):
        return None
    return utilisateur


def ouvrir_session_utilisateur(
    etat: MutableMapping[str, object],
    utilisateur: Utilisateur,
) -> None:
    """Enregistre l'identifiant du compte dans l'état de session Streamlit."""
    etat[_SESSION_USER_KEY] = str(utilisateur.id)


def fermer_session_utilisateur(etat: MutableMapping[str, object]) -> None:
    """Déconnecte le compte en effaçant son identifiant de session."""
    etat.pop(_SESSION_USER_KEY, None)


def obtenir_utilisateur_connecte(session: Session, etat: MutableMapping[str, object]) -> Utilisateur | None:
    """Charge le compte de session et nettoie l'état si le compte est invalide."""
    identifiant = etat.get(_SESSION_USER_KEY)
    if not isinstance(identifiant, str):
        return None
    try:
        utilisateur = session.get(Utilisateur, UUID(identifiant))
    except (ValueError, TypeError):
        utilisateur = None
    if utilisateur is None or not utilisateur.actif:
        fermer_session_utilisateur(etat)
        return None
    return utilisateur
