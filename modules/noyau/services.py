"""Services métier du Noyau : contacts, catalogue et administration des comptes."""

from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import delete, func, insert, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from core.audit import enregistrer_audit
from core.auth import hacher_mot_de_passe
from core.permissions import ROLES_AUTORISES, exiger_permission, roles_utilisateur
from modules.noyau.models import (
    CategorieProduit,
    Contact,
    Produit,
    Role,
    Utilisateur,
    types_contact,
    utilisateur_roles,
)

_TYPES_CONTACT = frozenset({"client", "fournisseur"})


def _commettre(session: Session, operation: str) -> None:
    """Valide la transaction et transforme les conflits d'intégrité en erreur métier."""
    try:
        session.commit()
    except IntegrityError as erreur:
        session.rollback()
        raise ValueError(f"Impossible de {operation} : une valeur unique ou une référence est invalide.") from erreur


def _exiger_administrateur(session: Session, utilisateur_id: UUID, action: str = "lire") -> None:
    """Vérifie le droit Noyau et le rôle administrateur pour la gestion des comptes."""
    exiger_permission(session, utilisateur_id, "noyau", action)
    if "admin" not in roles_utilisateur(session, utilisateur_id):
        raise PermissionError("La gestion des utilisateurs est réservée à l'administrateur.")


def lister_contacts(
    session: Session,
    utilisateur_id: UUID,
    recherche: str = "",
    type_contact: str | None = None,
    actifs_seulement: bool = True,
) -> list[Contact]:
    """Recherche et filtre les contacts par texte, statut actif et type."""
    exiger_permission(session, utilisateur_id, "noyau", "lire")
    if type_contact is not None and type_contact not in _TYPES_CONTACT:
        raise ValueError("Le type de contact doit être client ou fournisseur.")
    requete = select(Contact)
    if actifs_seulement:
        requete = requete.where(Contact.actif.is_(True))
    if type_contact in _TYPES_CONTACT:
        requete = requete.join(types_contact).where(types_contact.c.type == type_contact)
    terme = recherche.strip()
    if terme:
        motif = f"%{terme}%"
        requete = requete.where(
            Contact.nom.ilike(motif)
            | Contact.email.ilike(motif)
            | Contact.telephone.ilike(motif)
        )
    return list(session.scalars(requete.order_by(Contact.nom)).unique().all())


def types_du_contact(session: Session, utilisateur_id: UUID, contact_id: UUID) -> frozenset[str]:
    """Retourne les types client/fournisseur associés au contact."""
    exiger_permission(session, utilisateur_id, "noyau", "lire")
    resultat = session.scalars(
        select(types_contact.c.type).where(types_contact.c.contact_id == contact_id)
    ).all()
    return frozenset(resultat)


def _remplacer_types_contact(
    session: Session,
    contact_id: UUID,
    types: set[str] | frozenset[str],
) -> None:
    """Remplace atomiquement les associations de type d'un contact."""
    inconnus = set(types) - _TYPES_CONTACT
    if inconnus:
        raise ValueError(f"Types de contact inconnus : {', '.join(sorted(inconnus))}.")
    if not types:
        raise ValueError("Un contact doit être client, fournisseur ou les deux.")
    session.execute(delete(types_contact).where(types_contact.c.contact_id == contact_id))
    session.execute(
        insert(types_contact),
        [{"contact_id": contact_id, "type": type_contact} for type_contact in sorted(types)],
    )


def creer_contact(
    session: Session,
    utilisateur_id: UUID,
    nom: str,
    types: set[str] | frozenset[str],
    email: str | None = None,
    telephone: str | None = None,
    adresse: str | None = None,
) -> Contact:
    """Crée un contact avec son ou ses types et journalise l'opération."""
    exiger_permission(session, utilisateur_id, "noyau", "creer")
    if not nom.strip():
        raise ValueError("Le nom du contact est obligatoire.")
    inconnus = set(types) - _TYPES_CONTACT
    if inconnus or not types:
        raise ValueError("Choisissez client, fournisseur ou les deux.")
    contact = Contact(
        nom=nom.strip(),
        email=email.strip().lower() or None if email else None,
        telephone=telephone.strip() or None if telephone else None,
        adresse=adresse.strip() or None if adresse else None,
        actif=True,
    )
    session.add(contact)
    try:
        session.flush()
        _remplacer_types_contact(session, contact.id, set(types))
        enregistrer_audit(
            session, utilisateur_id, "noyau", "creer", contact,
            {"nom": contact.nom, "types": sorted(types)},
        )
        _commettre(session, "créer le contact")
    except Exception:
        session.rollback()
        raise
    return contact


def modifier_contact(
    session: Session,
    utilisateur_id: UUID,
    contact_id: UUID,
    nom: str,
    types: set[str] | frozenset[str],
    email: str | None = None,
    telephone: str | None = None,
    adresse: str | None = None,
) -> Contact:
    """Modifie les coordonnées et les types d'un contact, puis audite."""
    exiger_permission(session, utilisateur_id, "noyau", "modifier")
    contact = session.get(Contact, contact_id)
    if contact is None:
        raise ValueError("Contact introuvable.")
    if not nom.strip():
        raise ValueError("Le nom du contact est obligatoire.")
    avant = {"nom": contact.nom, "email": contact.email, "telephone": contact.telephone, "adresse": contact.adresse, "types": sorted(types_du_contact(session, utilisateur_id, contact.id))}
    contact.nom = nom.strip()
    contact.email = email.strip().lower() or None if email else None
    contact.telephone = telephone.strip() or None if telephone else None
    contact.adresse = adresse.strip() or None if adresse else None
    try:
        _remplacer_types_contact(session, contact.id, set(types))
        session.flush()
        apres = {"nom": contact.nom, "email": contact.email, "telephone": contact.telephone, "adresse": contact.adresse, "types": sorted(types)}
        enregistrer_audit(session, utilisateur_id, "noyau", "modifier", contact, {"avant": avant, "apres": apres})
        _commettre(session, "modifier le contact")
    except Exception:
        session.rollback()
        raise
    return contact


def desactiver_contact(session: Session, utilisateur_id: UUID, contact_id: UUID) -> None:
    """Désactive un contact sans supprimer son historique de référence."""
    exiger_permission(session, utilisateur_id, "noyau", "modifier")
    contact = session.get(Contact, contact_id)
    if contact is None:
        raise ValueError("Contact introuvable.")
    if not contact.actif:
        return
    contact.actif = False
    enregistrer_audit(session, utilisateur_id, "noyau", "desactiver", contact, {"nom": contact.nom})
    _commettre(session, "désactiver le contact")


def lister_categories(session: Session, utilisateur_id: UUID) -> list[CategorieProduit]:
    """Retourne les catégories produit triées par nom."""
    exiger_permission(session, utilisateur_id, "noyau", "lire")
    return list(session.scalars(select(CategorieProduit).order_by(CategorieProduit.nom)).all())


def _verifier_parent_categorie(
    session: Session,
    categorie_id: UUID | None,
    parent_id: UUID | None,
) -> None:
    """Empêche une catégorie de devenir sa propre ancêtre."""
    courant = parent_id
    visites: set[UUID] = set()
    while courant is not None:
        if courant == categorie_id:
            raise ValueError("Une catégorie ne peut pas être son propre parent ou descendant.")
        if courant in visites:
            raise ValueError("La hiérarchie de catégories contient déjà un cycle.")
        visites.add(courant)
        parent = session.get(CategorieProduit, courant)
        if parent is None:
            raise ValueError("Catégorie parent introuvable.")
        courant = parent.parent_id


def creer_categorie(
    session: Session,
    utilisateur_id: UUID,
    nom: str,
    parent_id: UUID | None = None,
) -> CategorieProduit:
    """Crée une catégorie racine ou enfant et journalise la modification."""
    exiger_permission(session, utilisateur_id, "noyau", "creer")
    if not nom.strip():
        raise ValueError("Le nom de la catégorie est obligatoire.")
    _verifier_parent_categorie(session, None, parent_id)
    categorie = CategorieProduit(nom=nom.strip(), parent_id=parent_id)
    session.add(categorie)
    try:
        session.flush()
        enregistrer_audit(session, utilisateur_id, "noyau", "creer", categorie, {"nom": categorie.nom, "parent_id": parent_id})
        _commettre(session, "créer la catégorie")
    except Exception:
        session.rollback()
        raise
    return categorie


def modifier_categorie(
    session: Session,
    utilisateur_id: UUID,
    categorie_id: UUID,
    nom: str,
    parent_id: UUID | None,
) -> CategorieProduit:
    """Renomme une catégorie ou la déplace sans créer de cycle."""
    exiger_permission(session, utilisateur_id, "noyau", "modifier")
    categorie = session.get(CategorieProduit, categorie_id)
    if categorie is None:
        raise ValueError("Catégorie introuvable.")
    if not nom.strip():
        raise ValueError("Le nom de la catégorie est obligatoire.")
    _verifier_parent_categorie(session, categorie.id, parent_id)
    avant = {"nom": categorie.nom, "parent_id": categorie.parent_id}
    categorie.nom = nom.strip()
    categorie.parent_id = parent_id
    try:
        session.flush()
        enregistrer_audit(session, utilisateur_id, "noyau", "modifier", categorie, {"avant": avant, "apres": {"nom": categorie.nom, "parent_id": parent_id}})
        _commettre(session, "modifier la catégorie")
    except Exception:
        session.rollback()
        raise
    return categorie


def lister_produits(
    session: Session,
    utilisateur_id: UUID,
    recherche: str = "",
    categorie_id: UUID | None = None,
) -> list[Produit]:
    """Recherche les produits et applique le filtre facultatif de catégorie."""
    exiger_permission(session, utilisateur_id, "noyau", "lire")
    requete = select(Produit)
    if categorie_id is not None:
        requete = requete.where(Produit.categorie_id == categorie_id)
    terme = recherche.strip()
    if terme:
        motif = f"%{terme}%"
        requete = requete.where(Produit.reference.ilike(motif) | Produit.nom.ilike(motif))
    return list(session.scalars(requete.order_by(Produit.reference)).all())


def obtenir_produit(session: Session, utilisateur_id: UUID, produit_id: UUID) -> Produit:
    """Retourne un produit actif du référentiel après vérification du droit de lecture."""
    exiger_permission(session, utilisateur_id, "noyau", "lire")
    produit = session.get(Produit, produit_id)
    if produit is None or not produit.actif:
        raise ValueError("Produit introuvable ou inactif.")
    return produit


def obtenir_contact_client(session: Session, utilisateur_id: UUID, contact_id: UUID) -> Contact:
    """Retourne un contact actif portant le rôle client."""
    exiger_permission(session, utilisateur_id, "noyau", "lire")
    contact = session.get(Contact, contact_id)
    if contact is None or not contact.actif or "client" not in types_du_contact(session, utilisateur_id, contact_id):
        raise ValueError("Le contact sélectionné n'est pas un client actif.")
    return contact


def obtenir_contact_fournisseur(session: Session, utilisateur_id: UUID, contact_id: UUID) -> Contact:
    """Retourne un contact actif portant le rôle fournisseur."""
    exiger_permission(session, utilisateur_id, "noyau", "lire")
    contact = session.get(Contact, contact_id)
    if contact is None or not contact.actif or "fournisseur" not in types_du_contact(session, utilisateur_id, contact_id):
        raise ValueError("Le contact sélectionné n'est pas un fournisseur actif.")
    return contact


def referentiel_analytics(session: Session, utilisateur_id: UUID) -> dict[str, dict[UUID, object]]:
    """Fournit les libellés du référentiel partagé aux rapports Analytics."""
    exiger_permission(session, utilisateur_id, "analytics", "lire")
    produits = list(session.scalars(select(Produit)).all())
    contacts = list(session.scalars(select(Contact)).all())
    categories = list(session.scalars(select(CategorieProduit)).all())
    return {
        "produits": {p.id: {"reference": p.reference, "nom": p.nom,
                            "cout_achat": p.cout_achat, "categorie_id": p.categorie_id}
                     for p in produits},
        "contacts": {c.id: c.nom for c in contacts},
        "categories": {c.id: c.nom for c in categories},
    }


def creer_produit(
    session: Session,
    utilisateur_id: UUID,
    reference: str,
    nom: str,
    unite: str,
    prix_vente: Decimal,
    cout_achat: Decimal,
    taux_tva: Decimal,
    categorie_id: UUID | None = None,
    actif: bool = True,
) -> Produit:
    """Crée un produit après validation métier et journalise les champs."""
    exiger_permission(session, utilisateur_id, "noyau", "creer")
    _valider_produit(reference, nom, unite, prix_vente, cout_achat, taux_tva)
    produit = Produit(
        reference=reference.strip(), nom=nom.strip(), unite=unite.strip(),
        prix_vente=prix_vente, cout_achat=cout_achat, taux_tva=taux_tva,
        categorie_id=categorie_id, actif=actif,
    )
    session.add(produit)
    try:
        session.flush()
        enregistrer_audit(session, utilisateur_id, "noyau", "creer", produit, _details_produit(produit))
        _commettre(session, "créer le produit")
    except Exception:
        session.rollback()
        raise
    return produit


def modifier_produit(
    session: Session,
    utilisateur_id: UUID,
    produit_id: UUID,
    reference: str,
    nom: str,
    unite: str,
    prix_vente: Decimal,
    cout_achat: Decimal,
    taux_tva: Decimal,
    categorie_id: UUID | None = None,
    actif: bool = True,
) -> Produit:
    """Met à jour le catalogue et conserve une trace avant/après."""
    exiger_permission(session, utilisateur_id, "noyau", "modifier")
    produit = session.get(Produit, produit_id)
    if produit is None:
        raise ValueError("Produit introuvable.")
    _valider_produit(reference, nom, unite, prix_vente, cout_achat, taux_tva)
    avant = _details_produit(produit)
    produit.reference = reference.strip()
    produit.nom = nom.strip()
    produit.unite = unite.strip()
    produit.prix_vente = prix_vente
    produit.cout_achat = cout_achat
    produit.taux_tva = taux_tva
    produit.categorie_id = categorie_id
    produit.actif = actif
    try:
        session.flush()
        enregistrer_audit(session, utilisateur_id, "noyau", "modifier", produit, {"avant": avant, "apres": _details_produit(produit)})
        _commettre(session, "modifier le produit")
    except Exception:
        session.rollback()
        raise
    return produit


def _valider_produit(
    reference: str,
    nom: str,
    unite: str,
    prix_vente: Decimal,
    cout_achat: Decimal,
    taux_tva: Decimal,
) -> None:
    """Vérifie les champs requis et les intervalles de prix et de taxe."""
    if not reference.strip() or not nom.strip() or not unite.strip():
        raise ValueError("La référence, le nom et l'unité sont obligatoires.")
    if prix_vente < 0 or cout_achat < 0:
        raise ValueError("Les prix et coûts doivent être positifs ou nuls.")
    if taux_tva < 0 or taux_tva > 100:
        raise ValueError("Le taux de TVA doit être compris entre 0 et 100.")


def _details_produit(produit: Produit) -> dict[str, Any]:
    """Construit les champs auditables d'un produit sans métadonnées système."""
    return {
        "reference": produit.reference,
        "nom": produit.nom,
        "unite": produit.unite,
        "prix_vente": produit.prix_vente,
        "cout_achat": produit.cout_achat,
        "taux_tva": produit.taux_tva,
        "categorie_id": produit.categorie_id,
        "actif": produit.actif,
    }


def lister_utilisateurs(session: Session, utilisateur_id: UUID) -> list[Utilisateur]:
    """Retourne les comptes pour l'écran d'administration."""
    _exiger_administrateur(session, utilisateur_id)
    return list(session.scalars(select(Utilisateur).order_by(Utilisateur.nom_utilisateur)).all())


def lister_roles(session: Session, utilisateur_id: UUID) -> list[Role]:
    """Retourne les rôles attribuables par l'administrateur."""
    _exiger_administrateur(session, utilisateur_id)
    return list(session.scalars(select(Role).order_by(Role.libelle)).all())


def roles_de_compte(session: Session, utilisateur_id: UUID, compte_id: UUID) -> frozenset[str]:
    """Retourne les rôles d'un compte après vérification du droit admin."""
    _exiger_administrateur(session, utilisateur_id)
    return frozenset(
        session.scalars(
            select(Role.code)
            .join(utilisateur_roles, utilisateur_roles.c.role_id == Role.id)
            .where(utilisateur_roles.c.utilisateur_id == compte_id)
        ).all()
    )


def _valider_roles(roles: set[str] | frozenset[str]) -> None:
    """Vérifie que le compte reçoit au moins un rôle connu."""
    inconnus = set(roles) - ROLES_AUTORISES.keys()
    if inconnus:
        raise ValueError(f"Rôles inconnus : {', '.join(sorted(inconnus))}.")
    if not roles:
        raise ValueError("Attribuez au moins un rôle au compte.")


def creer_utilisateur(
    session: Session,
    administrateur_id: UUID,
    nom_utilisateur: str,
    email: str,
    mot_de_passe: str,
    roles: set[str] | frozenset[str],
) -> Utilisateur:
    """Crée un compte avec mot de passe haché et rôles attribués."""
    _exiger_administrateur(session, administrateur_id, "creer")
    _valider_roles(roles)
    if not nom_utilisateur.strip() or not email.strip():
        raise ValueError("Le nom d'utilisateur et l'email sont obligatoires.")
    utilisateur = Utilisateur(
        nom_utilisateur=nom_utilisateur.strip(),
        email=email.strip().lower(),
        mot_de_passe_hash=hacher_mot_de_passe(mot_de_passe),
        actif=True,
    )
    session.add(utilisateur)
    try:
        session.flush()
        objets_roles = list(session.scalars(select(Role).where(Role.code.in_(roles))).all())
        if len(objets_roles) != len(roles):
            raise ValueError("Un ou plusieurs rôles n'ont pas été initialisés.")
        session.execute(
            insert(utilisateur_roles),
            [{"utilisateur_id": utilisateur.id, "role_id": role.id} for role in objets_roles],
        )
        enregistrer_audit(
            session, administrateur_id, "noyau", "creer", utilisateur,
            {"nom_utilisateur": utilisateur.nom_utilisateur, "email": utilisateur.email, "roles": sorted(roles)},
        )
        _commettre(session, "créer le compte")
    except Exception:
        session.rollback()
        raise
    return utilisateur


def modifier_acces_utilisateur(
    session: Session,
    administrateur_id: UUID,
    compte_id: UUID,
    roles: set[str] | frozenset[str],
    actif: bool,
) -> Utilisateur:
    """Modifie les rôles et l'état actif d'un compte, avec protection admin."""
    _exiger_administrateur(session, administrateur_id, "modifier")
    _valider_roles(roles)
    utilisateur = session.get(Utilisateur, compte_id)
    if utilisateur is None:
        raise ValueError("Utilisateur introuvable.")
    anciens_roles = roles_de_compte(session, administrateur_id, compte_id)
    nouvel_ensemble = frozenset(roles)
    retire_admin = "admin" in anciens_roles and "admin" not in nouvel_ensemble
    desactive_admin = "admin" in anciens_roles and not actif and utilisateur.actif
    if utilisateur.actif and (retire_admin or desactive_admin):
        nombre = session.scalar(
            select(func.count(Utilisateur.id))
            .join(utilisateur_roles, utilisateur_roles.c.utilisateur_id == Utilisateur.id)
            .join(Role, utilisateur_roles.c.role_id == Role.id)
            .where(Utilisateur.actif.is_(True), Role.code == "admin")
        )
        if nombre is not None and nombre <= 1:
            raise ValueError("Impossible de retirer ou désactiver le dernier administrateur actif.")
    anciens_details = {"roles": sorted(anciens_roles), "actif": utilisateur.actif}
    objets_roles = list(session.scalars(select(Role).where(Role.code.in_(nouvel_ensemble))).all())
    try:
        session.execute(delete(utilisateur_roles).where(utilisateur_roles.c.utilisateur_id == compte_id))
        session.execute(
            insert(utilisateur_roles),
            [{"utilisateur_id": compte_id, "role_id": role.id} for role in objets_roles],
        )
        utilisateur.actif = actif
        session.flush()
        enregistrer_audit(
            session, administrateur_id, "noyau", "modifier", utilisateur,
            {"avant": anciens_details, "apres": {"roles": sorted(nouvel_ensemble), "actif": actif}},
        )
        _commettre(session, "modifier les accès")
    except Exception:
        session.rollback()
        raise
    return utilisateur


def reinitialiser_mot_de_passe(
    session: Session,
    administrateur_id: UUID,
    compte_id: UUID,
    nouveau_mot_de_passe: str,
) -> None:
    """Réinitialise le mot de passe d'un compte, action réservée à l'admin."""
    _exiger_administrateur(session, administrateur_id, "modifier")
    if not nouveau_mot_de_passe:
        raise ValueError("Le nouveau mot de passe est obligatoire.")
    utilisateur = session.get(Utilisateur, compte_id)
    if utilisateur is None:
        raise ValueError("Utilisateur introuvable.")
    utilisateur.mot_de_passe_hash = hacher_mot_de_passe(nouveau_mot_de_passe)
    enregistrer_audit(
        session, administrateur_id, "noyau", "reinitialiser_mot_de_passe", utilisateur,
        {"nom_utilisateur": utilisateur.nom_utilisateur},
    )
    _commettre(session, "réinitialiser le mot de passe")
