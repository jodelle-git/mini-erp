"""Services RH et accès aux fiches employé depuis les flux autorisés."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from core.permissions import exiger_permission
from modules.rh.models import Employe


def obtenir_employe_du_compte(
    session: Session, utilisateur_id: UUID, action_ventes: str = "creer"
) -> Employe:
    """Retourne la fiche employé active du vendeur connecté, si elle existe."""
    exiger_permission(session, utilisateur_id, "ventes", action_ventes)
    employe = session.scalar(
        select(Employe).where(Employe.utilisateur_id == utilisateur_id, Employe.actif.is_(True))
    )
    if employe is None:
        raise ValueError(
            "Votre compte n'est relié à aucune fiche employé active. "
            "Associez-le à un employé dans le module RH avant de créer un devis."
        )
    return employe
