"""Services CRM : pipeline d'opportunités et activités commerciales."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from core.audit import enregistrer_audit
from core.permissions import exiger_permission
from modules.crm.models import ActiviteCRM, Opportunite

ETAPES_OPPORTUNITE = ("nouvelle", "qualification", "proposition", "negociation", "gagnee", "perdue")


def lister_opportunites(session: Session, utilisateur_id: UUID) -> list[Opportunite]:
    """Retourne les opportunités du pipeline après contrôle de lecture."""
    exiger_permission(session, utilisateur_id, "crm", "lire")
    return list(session.scalars(select(Opportunite).order_by(Opportunite.etape, Opportunite.titre)).all())


def creer_opportunite(
    session: Session,
    utilisateur_id: UUID,
    titre: str,
    contact_id: UUID,
    responsable_id: UUID,
    etape: str = "nouvelle",
    probabilite: int = 0,
    montant_estime: Decimal | None = None,
    date_cloture_prevue: date | None = None,
    motif_perte: str | None = None,
) -> Opportunite:
    """Crée une opportunité dans une étape ouverte et journalise ses champs."""
    exiger_permission(session, utilisateur_id, "crm", "creer")
    _valider_champs_opportunite(titre, etape, probabilite, montant_estime, motif_perte)
    if etape == "gagnee":
        raise ValueError("Utilisez l'action de conversion en gagnée pour créer aussi un devis brouillon.")
    from modules.noyau.services import obtenir_contact_client
    from modules.rh.services import obtenir_employe_actif_pour_module

    contact = obtenir_contact_client(session, utilisateur_id, contact_id)
    responsable = obtenir_employe_actif_pour_module(
        session, utilisateur_id, responsable_id, "crm", "creer"
    )
    opportunite = Opportunite(
        titre=titre.strip(), contact_id=contact.id, responsable_id=responsable.id,
        etape=etape, probabilite=probabilite, montant_estime=montant_estime,
        date_cloture_prevue=date_cloture_prevue,
        motif_perte=motif_perte.strip() if motif_perte else None,
        date_cloture_reelle=date.today() if etape == "perdue" else None,
    )
    session.add(opportunite)
    try:
        session.flush()
        enregistrer_audit(session, utilisateur_id, "crm", "creer_opportunite", opportunite,
                          {"titre": opportunite.titre, "etape": etape, "contact_id": contact.id,
                           "responsable_id": responsable.id})
        session.commit()
    except Exception:
        session.rollback()
        raise
    return opportunite


def _valider_champs_opportunite(
    titre: str,
    etape: str,
    probabilite: int,
    montant_estime: Decimal | None,
    motif_perte: str | None,
) -> None:
    """Vérifie les étapes CRM et les contraintes du pipeline."""
    if not titre.strip():
        raise ValueError("Le titre de l'opportunité est obligatoire.")
    if etape not in ETAPES_OPPORTUNITE:
        raise ValueError("Étape invalide. Valeurs : " + ", ".join(ETAPES_OPPORTUNITE) + ".")
    if not 0 <= probabilite <= 100:
        raise ValueError("La probabilité doit être comprise entre 0 et 100 %.")
    if montant_estime is not None and montant_estime < 0:
        raise ValueError("Le montant estimé ne peut pas être négatif.")
    if etape == "perdue" and not (motif_perte or "").strip():
        raise ValueError("Le motif de perte est obligatoire pour une opportunité perdue.")


def modifier_opportunite(
    session: Session,
    utilisateur_id: UUID,
    opportunite_id: UUID,
    titre: str,
    contact_id: UUID,
    responsable_id: UUID,
    etape: str,
    probabilite: int,
    montant_estime: Decimal | None,
    date_cloture_prevue: date | None,
    motif_perte: str | None,
) -> Opportunite:
    """Modifie une opportunité ouverte sans contourner le flux de conversion gagnée."""
    exiger_permission(session, utilisateur_id, "crm", "modifier")
    opportunite = session.get(Opportunite, opportunite_id)
    if opportunite is None:
        raise ValueError("Opportunité introuvable.")
    if opportunite.etape == "gagnee":
        raise ValueError("Une opportunité gagnée et son devis associé ne peuvent plus être modifiés ici.")
    _valider_champs_opportunite(titre, etape, probabilite, montant_estime, motif_perte)
    if etape == "gagnee":
        raise ValueError("Utilisez l'action de conversion en gagnée pour créer aussi un devis brouillon.")
    from modules.noyau.services import obtenir_contact_client
    from modules.rh.services import obtenir_employe_actif_pour_module

    contact = obtenir_contact_client(session, utilisateur_id, contact_id)
    responsable = obtenir_employe_actif_pour_module(
        session, utilisateur_id, responsable_id, "crm", "modifier"
    )
    avant = {"titre": opportunite.titre, "etape": opportunite.etape,
             "probabilite": opportunite.probabilite, "motif_perte": opportunite.motif_perte}
    opportunite.titre = titre.strip()
    opportunite.contact_id = contact.id
    opportunite.responsable_id = responsable.id
    opportunite.etape = etape
    opportunite.probabilite = probabilite
    opportunite.montant_estime = montant_estime
    opportunite.date_cloture_prevue = date_cloture_prevue
    opportunite.motif_perte = motif_perte.strip() if etape == "perdue" and motif_perte else None
    if etape != "perdue":
        opportunite.date_cloture_reelle = None
    else:
        opportunite.date_cloture_reelle = opportunite.date_cloture_reelle or date.today()
    try:
        enregistrer_audit(session, utilisateur_id, "crm", "modifier_opportunite", opportunite,
                          {"avant": avant, "apres": {"titre": titre, "etape": etape,
                                                       "probabilite": probabilite,
                                                       "motif_perte": opportunite.motif_perte}})
        session.commit()
    except Exception:
        session.rollback()
        raise
    return opportunite


def gagner_opportunite_avec_devis(
    session: Session,
    utilisateur_id: UUID,
    opportunite_id: UUID,
    produit_id: UUID,
    quantite: Decimal,
    remise_pct: Decimal = Decimal("0"),
) -> tuple[Opportunite, object]:
    """Gagne une opportunité et crée son devis brouillon dans la même transaction."""
    exiger_permission(session, utilisateur_id, "crm", "modifier")
    opportunite = session.get(Opportunite, opportunite_id)
    if opportunite is None:
        raise ValueError("Opportunité introuvable.")
    if opportunite.etape in {"gagnee", "perdue"}:
        raise ValueError("Seule une opportunité ouverte peut être gagnée.")
    if quantite <= 0:
        raise ValueError("La quantité du devis doit être strictement positive.")
    if not 0 <= remise_pct <= 100:
        raise ValueError("La remise doit être comprise entre 0 et 100 %.")

    from modules.ventes.services import LigneDevisSaisie, creer_devis_brouillon_crm

    ancienne_etape = opportunite.etape
    try:
        devis = creer_devis_brouillon_crm(
            session,
            utilisateur_id,
            opportunite.id,
            opportunite.contact_id,
            [LigneDevisSaisie(produit_id, quantite, remise_pct)],
            valide_jusqu_au=date.today() + timedelta(days=30),
        )
        opportunite.etape = "gagnee"
        opportunite.probabilite = 100
        opportunite.date_cloture_reelle = date.today()
        enregistrer_audit(session, utilisateur_id, "crm", "gagner_opportunite", opportunite,
                          {"ancienne_etape": ancienne_etape, "nouvelle_etape": "gagnee",
                           "devis_id": devis.id})
        session.commit()
    except Exception:
        session.rollback()
        raise
    return opportunite, devis


def supprimer_opportunite(session: Session, utilisateur_id: UUID, opportunite_id: UUID) -> None:
    """Supprime une opportunité non gagnée et journalise la suppression."""
    exiger_permission(session, utilisateur_id, "crm", "supprimer")
    opportunite = session.get(Opportunite, opportunite_id)
    if opportunite is None:
        raise ValueError("Opportunité introuvable.")
    if opportunite.etape == "gagnee":
        raise ValueError("Une opportunité gagnée liée à un devis ne peut pas être supprimée.")
    enregistrer_audit(session, utilisateur_id, "crm", "supprimer_opportunite", opportunite,
                      {"titre": opportunite.titre, "etape": opportunite.etape})
    session.delete(opportunite)
    session.commit()


def lister_activites(session: Session, utilisateur_id: UUID) -> list[ActiviteCRM]:
    """Retourne les activités CRM de la plus proche échéance à la plus lointaine."""
    exiger_permission(session, utilisateur_id, "crm", "lire")
    return list(session.scalars(select(ActiviteCRM).order_by(ActiviteCRM.echeance, ActiviteCRM.sujet)).all())


def creer_activite(
    session: Session,
    utilisateur_id: UUID,
    type_activite: str,
    sujet: str,
    opportunite_id: UUID,
    responsable_id: UUID,
    echeance: datetime | None,
    terminee: bool = False,
) -> ActiviteCRM:
    """Crée une activité de suivi et journalise la création."""
    exiger_permission(session, utilisateur_id, "crm", "creer")
    if not type_activite.strip() or not sujet.strip():
        raise ValueError("Le type et le sujet de l'activité sont obligatoires.")
    if session.get(Opportunite, opportunite_id) is None:
        raise ValueError("Opportunité introuvable.")
    from modules.rh.services import obtenir_employe_actif_pour_module

    responsable = obtenir_employe_actif_pour_module(
        session, utilisateur_id, responsable_id, "crm", "creer"
    )
    activite = ActiviteCRM(
        type=type_activite.strip(), sujet=sujet.strip(), opportunite_id=opportunite_id,
        responsable_id=responsable.id, echeance=echeance, terminee=terminee,
    )
    session.add(activite)
    try:
        session.flush()
        enregistrer_audit(session, utilisateur_id, "crm", "creer_activite", activite,
                          {"sujet": activite.sujet, "opportunite_id": opportunite_id})
        session.commit()
    except Exception:
        session.rollback()
        raise
    return activite


def modifier_activite(
    session: Session,
    utilisateur_id: UUID,
    activite_id: UUID,
    type_activite: str,
    sujet: str,
    opportunite_id: UUID,
    responsable_id: UUID,
    echeance: datetime | None,
    terminee: bool,
) -> ActiviteCRM:
    """Modifie une activité CRM et journalise les valeurs avant/après."""
    exiger_permission(session, utilisateur_id, "crm", "modifier")
    activite = session.get(ActiviteCRM, activite_id)
    if activite is None:
        raise ValueError("Activité introuvable.")
    if not type_activite.strip() or not sujet.strip() or session.get(Opportunite, opportunite_id) is None:
        raise ValueError("Type, sujet et opportunité valide sont obligatoires.")
    from modules.rh.services import obtenir_employe_actif_pour_module

    responsable = obtenir_employe_actif_pour_module(
        session, utilisateur_id, responsable_id, "crm", "modifier"
    )
    avant = {"type": activite.type, "sujet": activite.sujet, "terminee": activite.terminee}
    activite.type = type_activite.strip()
    activite.sujet = sujet.strip()
    activite.opportunite_id = opportunite_id
    activite.responsable_id = responsable.id
    activite.echeance = echeance
    activite.terminee = terminee
    try:
        enregistrer_audit(session, utilisateur_id, "crm", "modifier_activite", activite,
                          {"avant": avant, "apres": {"type": activite.type, "sujet": activite.sujet,
                                                        "terminee": activite.terminee}})
        session.commit()
    except Exception:
        session.rollback()
        raise
    return activite


def supprimer_activite(session: Session, utilisateur_id: UUID, activite_id: UUID) -> None:
    """Supprime une activité après avoir écrit son événement d'audit."""
    exiger_permission(session, utilisateur_id, "crm", "supprimer")
    activite = session.get(ActiviteCRM, activite_id)
    if activite is None:
        raise ValueError("Activité introuvable.")
    enregistrer_audit(session, utilisateur_id, "crm", "supprimer_activite", activite,
                      {"sujet": activite.sujet, "opportunite_id": activite.opportunite_id})
    session.delete(activite)
    session.commit()
