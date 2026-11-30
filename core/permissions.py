"""Vérification des rôles et des droits enregistrés dans la base."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from modules.noyau.models import Role, permissions_role, utilisateur_roles

ROLES_AUTORISES: dict[str, str] = {
    "admin": "Administrateur",
    "vendeur": "Vendeur",
    "acheteur": "Acheteur",
    "magasinier": "Magasinier",
    "comptable": "Comptable",
    "manager_rh": "Manager RH",
    "direction": "Direction",
}
ACTIONS_AUTORISEES = frozenset({"lire", "creer", "modifier", "supprimer"})


def roles_utilisateur(session: Session, utilisateur_id: UUID) -> frozenset[str]:
    """Retourne les codes des rôles attribués à un utilisateur."""
    requete = (
        select(Role.code)
        .join(utilisateur_roles, utilisateur_roles.c.role_id == Role.id)
        .where(utilisateur_roles.c.utilisateur_id == utilisateur_id)
    )
    return frozenset(session.scalars(requete).all())


def actions_autorisees(
    session: Session,
    utilisateur_id: UUID,
    module: str,
) -> frozenset[str]:
    """Retourne les actions autorisées pour l'utilisateur et le module."""
    requete = (
        select(permissions_role.c.action)
        .select_from(
            utilisateur_roles.join(
                permissions_role,
                utilisateur_roles.c.role_id == permissions_role.c.role_id,
            )
        )
        .where(
            utilisateur_roles.c.utilisateur_id == utilisateur_id,
            permissions_role.c.module == module,
        )
    )
    return frozenset(session.scalars(requete).all())


def a_permission(
    session: Session,
    utilisateur_id: UUID,
    module: str,
    action: str,
) -> bool:
    """Indique si l'utilisateur détient une action sur un module."""
    if action not in ACTIONS_AUTORISEES:
        return False
    return action in actions_autorisees(session, utilisateur_id, module)


def exiger_permission(
    session: Session,
    utilisateur_id: UUID,
    module: str,
    action: str,
) -> None:
    """Lève PermissionError lorsque l'action demandée n'est pas autorisée."""
    if not a_permission(session, utilisateur_id, module, action):
        raise PermissionError(f"Action '{action}' non autorisée pour le module '{module}'.")
