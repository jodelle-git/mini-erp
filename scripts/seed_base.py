"""Crée les rôles (dont Direction), les permissions des manifestes et l'admin démo."""

from __future__ import annotations

import os
from getpass import getpass

from sqlalchemy import delete, select

from core.auth import hacher_mot_de_passe
from core.permissions import ROLES_AUTORISES
from core.registry import charger_registre
from core.tenancy import assurer_espace_entreprise, creer_session_entreprise
from modules.noyau.models import Role, Utilisateur, permissions_role, utilisateur_roles

NOM_ADMIN = "admin"
EMAIL_ADMIN = "admin@mini-erp.local"


def initialiser_donnees_de_base() -> bool:
    """Insère les rôles et droits manquants ainsi que le compte administrateur."""
    entreprise = assurer_espace_entreprise()
    registre = charger_registre()
    nouveau_compte = False
    with creer_session_entreprise(entreprise.identifiant) as session:
        roles: dict[str, Role] = {}
        for code, libelle in ROLES_AUTORISES.items():
            role = session.scalar(select(Role).where(Role.code == code))
            if role is None:
                role = Role(code=code, libelle=libelle)
                session.add(role)
                session.flush()
            roles[code] = role

        # Direction reste en lecture seule, même si une ancienne seed lui avait accordé plus.
        session.execute(delete(permissions_role).where(
            permissions_role.c.role_id == roles["direction"].id,
            permissions_role.c.action.in_(["creer", "modifier", "supprimer"]),
        ))

        for module, manifeste in registre.items():
            for code_role, actions in manifeste.permissions.items():
                role = roles.get(code_role)
                if role is None:
                    raise ValueError(f"Rôle inconnu dans le manifeste {module}: {code_role}")
                for action in actions:
                    existante = session.execute(
                        select(permissions_role.c.role_id).where(
                            permissions_role.c.role_id == role.id,
                            permissions_role.c.module == module,
                            permissions_role.c.action == action,
                        )
                    ).first()
                    if existante is None:
                        session.execute(
                            permissions_role.insert().values(
                                role_id=role.id, module=module, action=action
                            )
                        )

        administrateur = session.scalar(
            select(Utilisateur).where(Utilisateur.nom_utilisateur == NOM_ADMIN)
        )
        if administrateur is None:
            mot_de_passe = os.environ.get("ERP_ADMIN_PASSWORD")
            if not mot_de_passe:
                mot_de_passe = getpass("Mot de passe initial pour admin : ")
                confirmation = getpass("Confirmez le mot de passe : ")
                if mot_de_passe != confirmation:
                    raise ValueError("Les deux mots de passe ne correspondent pas.")
            administrateur = Utilisateur(
                nom_utilisateur=NOM_ADMIN,
                email=EMAIL_ADMIN,
                mot_de_passe_hash=hacher_mot_de_passe(mot_de_passe),
                actif=True,
            )
            session.add(administrateur)
            session.flush()
            nouveau_compte = True

        role_admin = roles["admin"]
        association = session.execute(
            select(utilisateur_roles.c.utilisateur_id).where(
                utilisateur_roles.c.utilisateur_id == administrateur.id,
                utilisateur_roles.c.role_id == role_admin.id,
            )
        ).first()
        if association is None:
            session.execute(
                utilisateur_roles.insert().values(
                    utilisateur_id=administrateur.id, role_id=role_admin.id
                )
            )
        session.commit()
    return nouveau_compte


def main() -> None:
    """Lance l'initialisation et affiche les identifiants de démonstration."""
    nouveau_compte = initialiser_donnees_de_base()
    print("Rôles et permissions initialisés.")
    print(f"Compte admin : {NOM_ADMIN}")
    if nouveau_compte:
        print("Compte admin créé; aucun mot de passe n'a été affiché.")
    else:
        print("Le compte admin existait déjà; son mot de passe n'a pas été modifié.")


if __name__ == "__main__":
    main()
