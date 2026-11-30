"""Création initiale transactionnelle d'un espace d'entreprise isolé."""

from __future__ import annotations

import re
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from core.audit import enregistrer_audit
from core.auth import hacher_mot_de_passe
from core.database import creer_fabrique_sessions, racine_projet
from core.permissions import ROLES_AUTORISES
from core.registry import charger_registre
from core.tenancy import (
    EntrepriseRegistre,
    creer_moteur_entreprise,
    creer_tables_registre,
    chemin_espace,
    enregistrer_entreprise,
    initialiser_espace,
    lister_entreprises,
    supprimer_espace,
)
from modules.noyau.models import (
    CategorieProduit,
    Entreprise,
    Role,
    Utilisateur,
    permissions_role,
    utilisateur_roles,
)
from modules.stocks.models import Entrepot


def obtenir_entreprise(session: Session) -> Entreprise | None:
    """Retourne l'entreprise de configuration de l'espace courant."""
    return session.scalar(select(Entreprise).limit(1))


def obtenir_entreprise_registre(identifiant: str) -> EntrepriseRegistre | None:
    """Recherche une entreprise dans le registre global."""
    from core.tenancy import obtenir_entreprise_registre as rechercher

    return rechercher(identifiant)


def creer_premiere_entreprise(
    nom: str,
    identifiant: str,
    ville: str,
    pays: str,
    devise: str,
    tva_par_defaut: Decimal,
    identifiant_admin: str,
    mot_de_passe_admin: str,
) -> tuple[EntrepriseRegistre, Utilisateur]:
    """Crée un espace isolé, ses référentiels de base et son compte administrateur."""
    nom = nom.strip()
    identifiant = identifiant.strip().casefold()
    ville = ville.strip()
    pays = pays.strip()
    devise = devise.strip().upper()
    compte_admin = identifiant_admin.strip()
    if not nom or not ville or not pays:
        raise ValueError("Le nom de l'entreprise, la ville et le pays sont obligatoires.")
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{1,31}", identifiant):
        raise ValueError("L'identifiant court doit contenir 2 à 32 lettres minuscules, chiffres, tirets ou tirets bas.")
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,80}", compte_admin):
        raise ValueError("L'identifiant admin doit contenir 1 à 80 lettres, chiffres, points, tirets ou tirets bas.")
    if len(devise) not in {3, 4}:
        raise ValueError("La devise doit compter 3 ou 4 caractères, par exemple XAF ou FCFA.")
    if not Decimal("0") <= tva_par_defaut <= Decimal("100"):
        raise ValueError("La TVA par défaut doit être comprise entre 0 et 100 %.")
    if not mot_de_passe_admin:
        raise ValueError("Le mot de passe administrateur est obligatoire.")

    creer_tables_registre()
    entreprises = lister_entreprises()
    if any(element.identifiant == identifiant for element in entreprises):
        raise ValueError("Cet identifiant court est déjà utilisé.")
    emplacement = chemin_espace(identifiant)
    moteur = creer_moteur_entreprise(identifiant, emplacement)
    if moteur.dialect.name == "sqlite" and (racine_projet() / emplacement).exists():
        raise ValueError("Un fichier de données existe déjà pour cet identifiant.")

    try:
        initialiser_espace(identifiant, emplacement)
        fabrique = creer_fabrique_sessions(moteur)
        with fabrique() as session:
            id_admin = compte_admin.casefold()
            email_admin = f"{id_admin}@phronesis.local"
            roles: dict[str, Role] = {}
            for code, libelle in ROLES_AUTORISES.items():
                role = Role(code=code, libelle=libelle)
                session.add(role)
                session.flush()
                roles[code] = role

            for module, manifeste in charger_registre().items():
                for code_role, actions in manifeste.permissions.items():
                    for action in actions:
                        session.execute(permissions_role.insert().values(
                            role_id=roles[code_role].id, module=module, action=action
                        ))

            configuration = Entreprise(
                singleton=1, nom=nom, ville=ville, pays=pays,
                devise=devise, tva_par_defaut=tva_par_defaut,
            )
            session.add(configuration)
            administrateur = Utilisateur(
                nom_utilisateur=compte_admin,
                email=email_admin,
                mot_de_passe_hash=hacher_mot_de_passe(mot_de_passe_admin),
                actif=True,
            )
            session.add(administrateur)
            session.flush()
            session.execute(utilisateur_roles.insert().values(
                utilisateur_id=administrateur.id, role_id=roles["admin"].id
            ))

            entrepot = Entrepot(
                code="PRINCIPAL", nom="Entrepôt principal", adresse=ville,
                actif=True, est_par_defaut=True,
            )
            session.add(entrepot)
            for categorie in (
                "Ordinateurs portables", "Composants", "Périphériques",
                "Réseau", "Consommables",
            ):
                session.add(CategorieProduit(nom=categorie))
            session.flush()

            entree_registre = enregistrer_entreprise(session, identifiant, nom, emplacement)
            enregistrer_audit(session, administrateur.id, "noyau", "creer_entreprise", configuration,
                              {"identifiant": identifiant, "nom": nom})
            enregistrer_audit(session, administrateur.id, "noyau", "creer_admin_initial", administrateur,
                              {"nom_utilisateur": compte_admin, "role": "admin"})
            enregistrer_audit(session, administrateur.id, "stocks", "creer_entrepot_initial", entrepot,
                              {"code": entrepot.code, "est_par_defaut": True})
            session.commit()
            return entree_registre, administrateur
    except Exception as erreur:
        try:
            moteur.dispose()
        finally:
            supprimer_espace(identifiant, emplacement)
        if isinstance(erreur, IntegrityError):
            raise ValueError("La configuration n'a pas pu être enregistrée : une valeur existe déjà.") from erreur
        raise
