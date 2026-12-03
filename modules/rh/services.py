"""Services RH : structure, collaborateurs, congés et calcul des soldes."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from core.audit import enregistrer_audit
from core.permissions import exiger_permission, roles_utilisateur
from modules.rh.models import (
    DemandeConge,
    Departement,
    Employe,
    allocations_conge,
    types_conge,
)


@dataclass(frozen=True)
class SoldeConge:
    """Allocation annuelle, jours consommés et solde restant d'un congé."""

    employe_id: UUID
    type_conge_id: str
    annee: int
    jours_alloues: Decimal
    jours_pris: Decimal
    solde: Decimal
    deduit_du_solde: bool


def _est_admin(session: Session, utilisateur_id: UUID) -> bool:
    """Indique si le compte possède le rôle d'administration global."""
    return "admin" in roles_utilisateur(session, utilisateur_id)


def _employe_connecte(session: Session, utilisateur_id: UUID) -> Employe:
    """Retourne la fiche RH active liée au compte courant."""
    employe = session.scalar(select(Employe).where(
        Employe.utilisateur_id == utilisateur_id, Employe.actif.is_(True)
    ))
    if employe is None:
        raise ValueError("Votre compte doit être lié à une fiche employé active dans le module RH.")
    return employe


def _verifier_perimetre_employe(session: Session, utilisateur_id: UUID, employe: Employe) -> None:
    """Limite le manager RH aux employés qui lui sont directement rattachés."""
    if _est_admin(session, utilisateur_id):
        return
    manager = _employe_connecte(session, utilisateur_id)
    if employe.manager_id != manager.id:
        raise PermissionError("Le manager RH ne peut agir que sur les employés de son équipe.")


def _commettre(session: Session, operation: str) -> None:
    """Valide la transaction courante ou renvoie une erreur métier lisible."""
    try:
        session.commit()
    except Exception as erreur:
        session.rollback()
        raise ValueError(f"Impossible de {operation}.") from erreur


def obtenir_employe_du_compte(
    session: Session,
    utilisateur_id: UUID,
    action_ventes: str = "creer",
    module: str = "ventes",
) -> Employe:
    """Retourne la fiche employé active liée au compte après contrôle du module appelant."""
    exiger_permission(session, utilisateur_id, module, action_ventes)
    employe = session.scalar(
        select(Employe).where(Employe.utilisateur_id == utilisateur_id, Employe.actif.is_(True))
    )
    if employe is None:
        raise ValueError(
            "Votre compte n'est relié à aucune fiche employé active. "
            "Associez-le à un employé actif dans le module RH avant de poursuivre."
        )
    return employe


def obtenir_employe_actif_pour_module(
    session: Session,
    utilisateur_id: UUID,
    employe_id: UUID,
    module: str,
    action: str = "lire",
) -> Employe:
    """Valide une fiche employé depuis un flux autorisé d'un autre module."""
    exiger_permission(session, utilisateur_id, module, action)
    employe = session.get(Employe, employe_id)
    if employe is None or not employe.actif:
        raise ValueError("La fiche employé choisie est introuvable ou inactive.")
    return employe


def lister_departements(session: Session, utilisateur_id: UUID) -> list[Departement]:
    """Liste les départements accessibles au rôle RH courant."""
    exiger_permission(session, utilisateur_id, "rh", "lire")
    return list(session.scalars(select(Departement).order_by(Departement.nom)).all())


def creer_departement(
    session: Session, utilisateur_id: UUID, code: str, nom: str, responsable_id: UUID | None = None
) -> Departement:
    """Crée un département et journalise son enregistrement."""
    exiger_permission(session, utilisateur_id, "rh", "creer")
    if not code.strip() or not nom.strip():
        raise ValueError("Le code et le nom du département sont obligatoires.")
    if responsable_id is not None:
        obtenir_employe_actif_pour_module(session, utilisateur_id, responsable_id, "rh", "creer")
    departement = Departement(code=code.strip().upper(), nom=nom.strip(), responsable_id=responsable_id)
    session.add(departement)
    try:
        session.flush()
        enregistrer_audit(session, utilisateur_id, "rh", "creer_departement", departement,
                          {"code": departement.code, "nom": departement.nom,
                           "responsable_id": responsable_id})
        _commettre(session, "créer le département")
    except Exception:
        session.rollback()
        raise
    return departement


def modifier_departement(
    session: Session,
    utilisateur_id: UUID,
    departement_id: UUID,
    code: str,
    nom: str,
    responsable_id: UUID | None,
) -> Departement:
    """Modifie le code, le nom et le responsable d'un département."""
    exiger_permission(session, utilisateur_id, "rh", "modifier")
    departement = session.get(Departement, departement_id)
    if departement is None:
        raise ValueError("Département introuvable.")
    if not code.strip() or not nom.strip():
        raise ValueError("Le code et le nom du département sont obligatoires.")
    if responsable_id is not None:
        obtenir_employe_actif_pour_module(session, utilisateur_id, responsable_id, "rh", "modifier")
    avant = {"code": departement.code, "nom": departement.nom,
             "responsable_id": departement.responsable_id}
    departement.code = code.strip().upper()
    departement.nom = nom.strip()
    departement.responsable_id = responsable_id
    try:
        enregistrer_audit(session, utilisateur_id, "rh", "modifier_departement", departement,
                          {"avant": avant, "apres": {"code": departement.code,
                                                       "nom": departement.nom,
                                                       "responsable_id": responsable_id}})
        _commettre(session, "modifier le département")
    except Exception:
        session.rollback()
        raise
    return departement


def lister_employes(
    session: Session, utilisateur_id: UUID, recherche: str = "", filtre: object | None = None
) -> list[Employe]:
    """Liste les fiches RH, limitées à l'équipe pour un manager RH."""
    exiger_permission(session, utilisateur_id, "rh", "lire")
    requete = select(Employe)
    if not _est_admin(session, utilisateur_id):
        manager = _employe_connecte(session, utilisateur_id)
        requete = requete.where(Employe.manager_id == manager.id)
    if filtre is not None:
        requete = requete.where(Employe.departement_id == filtre)
    terme = recherche.strip()
    if terme:
        requete = requete.where(
            Employe.nom.ilike(f"%{terme}%") | Employe.prenom.ilike(f"%{terme}%")
            | Employe.email.ilike(f"%{terme}%")
        )
    return list(session.scalars(requete.order_by(Employe.nom, Employe.prenom)).all())


def referentiel_employes_analytics(session: Session, utilisateur_id: UUID) -> dict[UUID, str]:
    """Fournit les noms de vendeurs aux rapports Analytics sans exposer les fiches RH."""
    exiger_permission(session, utilisateur_id, "analytics", "lire")
    return {employe.id: f"{employe.prenom} {employe.nom}"
            for employe in session.scalars(select(Employe)).all()}


def creer_employe(
    session: Session,
    utilisateur_id: UUID,
    prenom: str,
    nom: str,
    email: str,
    date_embauche: date,
    departement_id: UUID | None,
    manager_id: UUID | None,
    utilisateur_compte_id: UUID | None,
) -> Employe:
    """Crée une fiche employé active et auditée."""
    exiger_permission(session, utilisateur_id, "rh", "creer")
    if not prenom.strip() or not nom.strip() or not email.strip():
        raise ValueError("Le prénom, le nom et l'email de l'employé sont obligatoires.")
    if not _est_admin(session, utilisateur_id):
        manager = _employe_connecte(session, utilisateur_id)
        manager_id = manager.id
    if departement_id is not None and session.get(Departement, departement_id) is None:
        raise ValueError("Département introuvable.")
    if manager_id is not None and session.get(Employe, manager_id) is None:
        raise ValueError("Manager introuvable.")
    employe = Employe(
        prenom=prenom.strip(), nom=nom.strip(), email=email.strip().casefold(),
        date_embauche=date_embauche, departement_id=departement_id,
        manager_id=manager_id, utilisateur_id=utilisateur_compte_id, actif=True,
    )
    session.add(employe)
    try:
        session.flush()
        enregistrer_audit(session, utilisateur_id, "rh", "creer_employe", employe,
                          {"prenom": employe.prenom, "nom": employe.nom,
                           "departement_id": departement_id, "manager_id": manager_id,
                           "utilisateur_id": utilisateur_compte_id})
        _commettre(session, "créer la fiche employé")
    except Exception:
        session.rollback()
        raise
    return employe


def modifier_employe(
    session: Session,
    utilisateur_id: UUID,
    employe_id: UUID,
    prenom: str,
    nom: str,
    email: str,
    date_embauche: date,
    departement_id: UUID | None,
    manager_id: UUID | None,
    utilisateur_compte_id: UUID | None,
    actif: bool,
) -> Employe:
    """Modifie une fiche employé avec audit des valeurs avant et après."""
    exiger_permission(session, utilisateur_id, "rh", "modifier")
    employe = session.get(Employe, employe_id)
    if employe is None:
        raise ValueError("Fiche employé introuvable.")
    if not _est_admin(session, utilisateur_id):
        _verifier_perimetre_employe(session, utilisateur_id, employe)
        manager_id = employe.manager_id
    if not prenom.strip() or not nom.strip() or not email.strip():
        raise ValueError("Le prénom, le nom et l'email de l'employé sont obligatoires.")
    avant = {"prenom": employe.prenom, "nom": employe.nom, "email": employe.email,
             "actif": employe.actif, "departement_id": employe.departement_id,
             "manager_id": employe.manager_id, "utilisateur_id": employe.utilisateur_id}
    employe.prenom = prenom.strip()
    employe.nom = nom.strip()
    employe.email = email.strip().casefold()
    employe.date_embauche = date_embauche
    employe.departement_id = departement_id
    employe.manager_id = manager_id
    employe.utilisateur_id = utilisateur_compte_id
    employe.actif = actif
    try:
        enregistrer_audit(session, utilisateur_id, "rh", "modifier_employe", employe,
                          {"avant": avant, "apres": {"prenom": employe.prenom,
                                                       "nom": employe.nom, "email": employe.email,
                                                       "actif": employe.actif,
                                                       "departement_id": employe.departement_id,
                                                       "manager_id": employe.manager_id,
                                                       "utilisateur_id": employe.utilisateur_id}})
        _commettre(session, "modifier la fiche employé")
    except Exception:
        session.rollback()
        raise
    return employe


def _type_conge(session: Session, code: str):
    """Retourne un type de congé connu."""
    type_absence = session.execute(select(types_conge).where(types_conge.c.code == code)).mappings().first()
    if type_absence is None:
        raise ValueError("Type de congé inconnu.")
    return type_absence


def lister_types_conge(session: Session, utilisateur_id: UUID) -> list[dict[str, object]]:
    """Liste les types de congé configurés."""
    exiger_permission(session, utilisateur_id, "rh", "lire")
    return [dict(ligne) for ligne in session.execute(select(types_conge).order_by(types_conge.c.libelle)).mappings()]


def creer_type_conge(
    session: Session, utilisateur_id: UUID, code: str, libelle: str, deduit_du_solde: bool
) -> None:
    """Crée un type de congé et le consigne dans l'audit RH."""
    exiger_permission(session, utilisateur_id, "rh", "creer")
    if not code.strip() or not libelle.strip():
        raise ValueError("Le code et le libellé du congé sont obligatoires.")
    code_net = code.strip().upper()
    if session.execute(select(types_conge.c.code).where(types_conge.c.code == code_net)).first():
        raise ValueError("Ce code de congé existe déjà.")
    session.execute(types_conge.insert().values(
        code=code_net, libelle=libelle.strip(), deduit_du_solde=deduit_du_solde
    ))
    employe = _employe_connecte(session, utilisateur_id)
    enregistrer_audit(session, utilisateur_id, "rh", "creer_type_conge", employe,
                      {"code_type": code_net, "libelle": libelle.strip(),
                       "deduit_du_solde": deduit_du_solde})
    session.commit()


def definir_allocation_conge(
    session: Session,
    utilisateur_id: UUID,
    employe_id: UUID,
    type_conge_id: str,
    annee: int,
    jours_alloues: Decimal,
) -> None:
    """Crée ou remplace l'allocation annuelle et écrit un audit RH."""
    exiger_permission(session, utilisateur_id, "rh", "modifier")
    employe = session.get(Employe, employe_id)
    if employe is None or not employe.actif:
        raise ValueError("Choisissez un employé actif.")
    _verifier_perimetre_employe(session, utilisateur_id, employe)
    _type_conge(session, type_conge_id)
    if not 2000 <= annee <= 2200 or jours_alloues < 0:
        raise ValueError("L'année ou le nombre de jours alloués est invalide.")
    cle = (employe_id, type_conge_id, annee)
    ancienne = session.execute(select(allocations_conge).where(
        allocations_conge.c.employe_id == employe_id,
        allocations_conge.c.type_conge_id == type_conge_id,
        allocations_conge.c.annee == annee,
    )).mappings().first()
    if ancienne is None:
        session.execute(allocations_conge.insert().values(
            employe_id=cle[0], type_conge_id=cle[1], annee=cle[2], jours_alloues=jours_alloues
        ))
        avant = None
    else:
        avant = ancienne["jours_alloues"]
        session.execute(allocations_conge.update().where(
            allocations_conge.c.employe_id == employe_id,
            allocations_conge.c.type_conge_id == type_conge_id,
            allocations_conge.c.annee == annee,
        ).values(jours_alloues=jours_alloues))
    enregistrer_audit(session, utilisateur_id, "rh", "definir_allocation_conge", employe,
                      {"type_conge_id": type_conge_id, "annee": annee,
                       "jours_avant": avant, "jours_apres": jours_alloues})
    session.commit()


def calculer_solde_conge(
    session: Session,
    utilisateur_id: UUID,
    employe_id: UUID,
    type_conge_id: str,
    annee: int,
) -> SoldeConge:
    """Calcule le solde à partir de l'allocation et des congés approuvés de l'année."""
    exiger_permission(session, utilisateur_id, "rh", "lire")
    employe = session.get(Employe, employe_id)
    if employe is None:
        raise ValueError("Employé introuvable.")
    _verifier_perimetre_employe(session, utilisateur_id, employe)
    type_absence = _type_conge(session, type_conge_id)
    allocation = session.execute(select(allocations_conge.c.jours_alloues).where(
        allocations_conge.c.employe_id == employe_id,
        allocations_conge.c.type_conge_id == type_conge_id,
        allocations_conge.c.annee == annee,
    )).scalar_one_or_none()
    jours_alloues = Decimal(str(allocation or 0))
    deduit = bool(type_absence["deduit_du_solde"])
    jours_pris = Decimal("0")
    if deduit:
        debut_annee = date(annee, 1, 1)
        fin_annee = date(annee, 12, 31)
        demandes = session.scalars(select(DemandeConge).where(
            DemandeConge.employe_id == employe_id,
            DemandeConge.type_conge_id == type_conge_id,
            DemandeConge.statut == "approuvee",
            DemandeConge.date_fin >= debut_annee,
            DemandeConge.date_debut <= fin_annee,
        )).all()
        for demande in demandes:
            debut = max(demande.date_debut, debut_annee)
            fin = min(demande.date_fin, fin_annee)
            jours_pris += Decimal((fin - debut).days + 1)
    return SoldeConge(
        employe_id=employe_id, type_conge_id=type_conge_id, annee=annee,
        jours_alloues=jours_alloues, jours_pris=jours_pris,
        solde=max(Decimal("0"), jours_alloues - jours_pris), deduit_du_solde=deduit,
    )


def creer_demande_conge(
    session: Session,
    utilisateur_id: UUID,
    employe_id: UUID,
    type_conge_id: str,
    date_debut: date,
    date_fin: date,
    motif: str | None = None,
) -> DemandeConge:
    """Crée une demande soumise pour un membre de l'équipe autorisée."""
    exiger_permission(session, utilisateur_id, "rh", "creer")
    employe = session.get(Employe, employe_id)
    if employe is None or not employe.actif:
        raise ValueError("Choisissez un employé actif.")
    _verifier_perimetre_employe(session, utilisateur_id, employe)
    _type_conge(session, type_conge_id)
    if date_debut > date_fin:
        raise ValueError("La date de début doit précéder ou égaler la date de fin.")
    demande = DemandeConge(
        employe_id=employe.id, type_conge_id=type_conge_id,
        date_debut=date_debut, date_fin=date_fin, motif=motif.strip() or None if motif else None,
        statut="soumise",
    )
    session.add(demande)
    try:
        session.flush()
        enregistrer_audit(session, utilisateur_id, "rh", "creer_demande_conge", demande,
                          {"employe_id": employe.id, "type_conge_id": type_conge_id,
                           "date_debut": date_debut, "date_fin": date_fin})
        _commettre(session, "créer la demande de congé")
    except Exception:
        session.rollback()
        raise
    return demande


def modifier_demande_conge(
    session: Session,
    utilisateur_id: UUID,
    demande_id: UUID,
    employe_id: UUID,
    type_conge_id: str,
    date_debut: date,
    date_fin: date,
    motif: str | None,
) -> DemandeConge:
    """Modifie les détails d'une demande encore soumise, sans modifier sa décision."""
    exiger_permission(session, utilisateur_id, "rh", "modifier")
    demande = session.get(DemandeConge, demande_id)
    employe = session.get(Employe, employe_id)
    if demande is None or demande.statut != "soumise":
        raise ValueError("Seule une demande soumise peut être modifiée.")
    if employe is None or not employe.actif:
        raise ValueError("Choisissez un employé actif.")
    _verifier_perimetre_employe(session, utilisateur_id, employe)
    _type_conge(session, type_conge_id)
    if date_debut > date_fin:
        raise ValueError("La date de début doit précéder ou égaler la date de fin.")
    avant = {"employe_id": demande.employe_id, "type_conge_id": demande.type_conge_id,
             "date_debut": demande.date_debut, "date_fin": demande.date_fin,
             "motif": demande.motif}
    demande.employe_id = employe.id
    demande.type_conge_id = type_conge_id
    demande.date_debut = date_debut
    demande.date_fin = date_fin
    demande.motif = motif.strip() if motif else None
    try:
        enregistrer_audit(session, utilisateur_id, "rh", "modifier_demande_conge", demande,
                          {"avant": avant, "apres": {"employe_id": demande.employe_id,
                                                       "type_conge_id": demande.type_conge_id,
                                                       "date_debut": date_debut, "date_fin": date_fin,
                                                       "motif": demande.motif}})
        _commettre(session, "modifier la demande de congé")
    except Exception:
        session.rollback()
        raise
    return demande


def lister_demandes_conge(session: Session, utilisateur_id: UUID) -> list[DemandeConge]:
    """Liste toutes les demandes pour l'admin et seulement celles de l'équipe du manager."""
    exiger_permission(session, utilisateur_id, "rh", "lire")
    requete = select(DemandeConge)
    if not _est_admin(session, utilisateur_id):
        manager = _employe_connecte(session, utilisateur_id)
        requete = requete.join(Employe, Employe.id == DemandeConge.employe_id).where(
            Employe.manager_id == manager.id
        )
    return list(session.scalars(requete.order_by(DemandeConge.date_debut.desc())).all())


def traiter_demande_conge(
    session: Session, utilisateur_id: UUID, demande_id: UUID, approuver: bool
) -> DemandeConge:
    """Approuve ou refuse une demande soumise, sous contrôle d'équipe et de solde."""
    exiger_permission(session, utilisateur_id, "rh", "modifier")
    demande = session.get(DemandeConge, demande_id)
    if demande is None or demande.statut != "soumise":
        raise ValueError("Seule une demande soumise peut recevoir une décision.")
    employe = session.get(Employe, demande.employe_id)
    if employe is None:
        raise ValueError("La fiche employé de la demande est introuvable.")
    _verifier_perimetre_employe(session, utilisateur_id, employe)
    validateur = _employe_connecte(session, utilisateur_id)
    if approuver:
        type_absence = _type_conge(session, demande.type_conge_id)
        if type_absence["deduit_du_solde"]:
            annees = set(range(demande.date_debut.year, demande.date_fin.year + 1))
            for annee in annees:
                solde = calculer_solde_conge(
                    session, utilisateur_id, employe.id, demande.type_conge_id, annee
                )
                debut = max(demande.date_debut, date(annee, 1, 1))
                fin = min(demande.date_fin, date(annee, 12, 31))
                jours_demandes = Decimal((fin - debut).days + 1)
                if solde.solde < jours_demandes:
                    raise ValueError(
                        f"Solde insuffisant pour {annee} : {solde.solde} jour(s) disponible(s), "
                        f"{jours_demandes} demandé(s)."
                    )
    ancien_statut = demande.statut
    demande.statut = "approuvee" if approuver else "refusee"
    demande.valide_par = validateur.id
    demande.date_decision = datetime.now().astimezone()
    try:
        enregistrer_audit(session, utilisateur_id, "rh", "decider_demande_conge", demande,
                          {"ancien_statut": ancien_statut, "nouveau_statut": demande.statut,
                           "valide_par": validateur.id})
        _commettre(session, "enregistrer la décision de congé")
    except Exception:
        session.rollback()
        raise
    return demande


def prenoms_utilisateurs(
    session: Session, utilisateur_id: UUID, comptes_ids: set[UUID]
) -> dict[UUID, str]:
    """Retourne les prénoms des auteurs liés à des comptes pour l'activité récente."""
    exiger_permission(session, utilisateur_id, "noyau", "lire")
    if not comptes_ids:
        return {}
    return dict(session.execute(
        select(Employe.utilisateur_id, Employe.prenom).where(
            Employe.utilisateur_id.in_(comptes_ids), Employe.actif.is_(True)
        )
    ).all())
