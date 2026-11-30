"""Services Achats : demandes, commandes fournisseur et réceptions stockées."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from core.audit import enregistrer_audit
from core.permissions import exiger_permission
from modules.achats.models import (
    CommandeAchat,
    DemandeAchat,
    LigneCommandeAchat,
    LigneDemandeAchat,
    LigneReception,
    Reception,
)

if TYPE_CHECKING:
    from modules.noyau.models import Contact
    from modules.rh.models import Employe


@dataclass(frozen=True)
class LigneARecevoir:
    """Quantité commandée, reçue et restant à réceptionner pour une ligne."""

    ligne_id: UUID
    produit_id: UUID
    reference: str
    nom: str
    quantite_commandee: Decimal
    quantite_recue: Decimal
    quantite_restante: Decimal


def _numero(prefixe: str) -> str:
    """Construit un numéro métier unique et lisible."""
    return f"{prefixe}-{date.today():%Y%m%d}-{uuid4().hex[:8].upper()}"


def _commettre(session: Session, operation: str) -> None:
    """Valide une opération d'achat et traduit les conflits SQL en erreur métier."""
    try:
        session.commit()
    except IntegrityError as erreur:
        session.rollback()
        raise ValueError(f"Impossible de {operation} : vérifiez les références et numéros uniques.") from erreur


def _contact_fournisseur(
    session: Session, utilisateur_id: UUID, fournisseur_id: UUID
) -> Contact:
    """Retourne un fournisseur actif via le service du Noyau."""
    from modules.noyau.services import obtenir_contact_fournisseur

    return obtenir_contact_fournisseur(session, utilisateur_id, fournisseur_id)


def _employe_demandeur(session: Session, utilisateur_id: UUID) -> Employe:
    """Retourne la fiche active liée au compte acheteur courant."""
    from modules.rh.services import obtenir_employe_du_compte

    return obtenir_employe_du_compte(session, utilisateur_id, "creer", module="achats")


def lister_demandes(session: Session, utilisateur_id: UUID) -> list[DemandeAchat]:
    """Liste les demandes d'achat les plus récentes."""
    exiger_permission(session, utilisateur_id, "achats", "lire")
    return list(session.scalars(select(DemandeAchat).order_by(DemandeAchat.date_demande.desc())).all())


def lister_lignes_demande(session: Session, utilisateur_id: UUID, demande_id: UUID) -> list[LigneDemandeAchat]:
    """Liste les lignes d'une demande après contrôle des droits."""
    exiger_permission(session, utilisateur_id, "achats", "lire")
    return list(session.scalars(select(LigneDemandeAchat).where(LigneDemandeAchat.demande_id == demande_id)).all())


def creer_demande(
    session: Session,
    utilisateur_id: UUID,
    date_demande: date | None = None,
) -> DemandeAchat:
    """Crée une demande brouillon rattachée à l'employé du compte courant."""
    exiger_permission(session, utilisateur_id, "achats", "creer")
    demandeur = _employe_demandeur(session, utilisateur_id)
    demande = DemandeAchat(
        numero=_numero("DA"), demandeur_id=demandeur.id,
        date_demande=date_demande or date.today(), statut="brouillon",
    )
    session.add(demande)
    try:
        session.flush()
        enregistrer_audit(session, utilisateur_id, "achats", "creer_demande", demande,
                          {"numero": demande.numero, "demandeur_id": demandeur.id})
        _commettre(session, "créer la demande d'achat")
    except Exception:
        session.rollback()
        raise
    return demande


def modifier_demande(
    session: Session,
    utilisateur_id: UUID,
    demande_id: UUID,
    date_demande: date,
) -> DemandeAchat:
    """Modifie la date d'une demande encore brouillon."""
    exiger_permission(session, utilisateur_id, "achats", "modifier")
    demande = session.get(DemandeAchat, demande_id)
    if demande is None:
        raise ValueError("Demande d'achat introuvable.")
    if demande.statut != "brouillon":
        raise ValueError("Seule une demande brouillon peut être modifiée.")
    avant = demande.date_demande
    demande.date_demande = date_demande
    try:
        enregistrer_audit(session, utilisateur_id, "achats", "modifier_demande", demande,
                          {"date_avant": avant, "date_apres": date_demande})
        _commettre(session, "modifier la demande d'achat")
    except Exception:
        session.rollback()
        raise
    return demande


def ajouter_ligne_demande(
    session: Session,
    utilisateur_id: UUID,
    demande_id: UUID,
    produit_id: UUID,
    quantite: Decimal,
    motif: str | None = None,
) -> LigneDemandeAchat:
    """Ajoute une ligne produit à une demande brouillon."""
    exiger_permission(session, utilisateur_id, "achats", "modifier")
    demande = session.get(DemandeAchat, demande_id)
    if demande is None or demande.statut != "brouillon":
        raise ValueError("Choisissez une demande d'achat brouillon.")
    if quantite <= 0:
        raise ValueError("La quantité demandée doit être strictement positive.")
    from modules.noyau.services import obtenir_produit

    produit = obtenir_produit(session, utilisateur_id, produit_id)
    ligne = LigneDemandeAchat(
        demande_id=demande.id, produit_id=produit.id, quantite=quantite,
        motif=motif.strip() or None if motif else None,
    )
    session.add(ligne)
    try:
        session.flush()
        enregistrer_audit(session, utilisateur_id, "achats", "ajouter_ligne_demande", ligne,
                          {"demande_id": demande.id, "produit": produit.reference,
                           "quantite": quantite, "motif": motif})
        _commettre(session, "ajouter la ligne à la demande")
    except Exception:
        session.rollback()
        raise
    return ligne


def lister_commandes(session: Session, utilisateur_id: UUID) -> list[CommandeAchat]:
    """Liste les commandes fournisseur par date décroissante."""
    exiger_permission(session, utilisateur_id, "achats", "lire")
    return list(session.scalars(select(CommandeAchat).order_by(CommandeAchat.date_commande.desc())).all())


def lister_lignes_commande(session: Session, utilisateur_id: UUID, commande_id: UUID) -> list[LigneCommandeAchat]:
    """Liste les lignes d'une commande fournisseur."""
    exiger_permission(session, utilisateur_id, "achats", "lire")
    return list(session.scalars(
        select(LigneCommandeAchat).where(LigneCommandeAchat.commande_achat_id == commande_id)
    ).all())


def creer_commande_brouillon(
    session: Session,
    utilisateur_id: UUID,
    fournisseur_id: UUID,
    date_commande: date | None = None,
    demande_id: UUID | None = None,
) -> CommandeAchat:
    """Crée un brouillon de commande qui recevra ses lignes avant confirmation."""
    exiger_permission(session, utilisateur_id, "achats", "creer")
    fournisseur = _contact_fournisseur(session, utilisateur_id, fournisseur_id)
    commande = CommandeAchat(
        numero=_numero("CA"), fournisseur_id=fournisseur.id, demande_id=demande_id,
        date_commande=date_commande or date.today(), statut="brouillon",
    )
    if demande_id is not None:
        demande = session.get(DemandeAchat, demande_id)
        if demande is None or demande.statut not in {"brouillon", "approuvee"}:
            raise ValueError("La demande liée est introuvable ou déjà commandée.")
    session.add(commande)
    try:
        session.flush()
        enregistrer_audit(session, utilisateur_id, "achats", "creer_commande", commande,
                          {"numero": commande.numero, "fournisseur": fournisseur.nom,
                           "demande_id": demande_id})
        _commettre(session, "créer la commande fournisseur")
    except Exception:
        session.rollback()
        raise
    return commande


def modifier_commande_brouillon(
    session: Session,
    utilisateur_id: UUID,
    commande_id: UUID,
    fournisseur_id: UUID,
    date_commande: date,
) -> CommandeAchat:
    """Modifie le fournisseur ou la date d'une commande non confirmée."""
    exiger_permission(session, utilisateur_id, "achats", "modifier")
    commande = session.get(CommandeAchat, commande_id)
    if commande is None or commande.statut != "brouillon":
        raise ValueError("Seule une commande fournisseur brouillon peut être modifiée.")
    fournisseur = _contact_fournisseur(session, utilisateur_id, fournisseur_id)
    avant = {"fournisseur_id": commande.fournisseur_id, "date_commande": commande.date_commande}
    commande.fournisseur_id = fournisseur.id
    commande.date_commande = date_commande
    try:
        enregistrer_audit(session, utilisateur_id, "achats", "modifier_commande", commande,
                          {"avant": avant, "apres": {"fournisseur_id": fournisseur.id,
                                                       "date_commande": date_commande}})
        _commettre(session, "modifier la commande fournisseur")
    except Exception:
        session.rollback()
        raise
    return commande


def ajouter_ligne_commande(
    session: Session,
    utilisateur_id: UUID,
    commande_id: UUID,
    produit_id: UUID,
    quantite: Decimal,
    cout_unitaire: Decimal | None = None,
) -> LigneCommandeAchat:
    """Ajoute une ligne tarifée au brouillon d'une commande d'achat."""
    exiger_permission(session, utilisateur_id, "achats", "modifier")
    commande = session.get(CommandeAchat, commande_id)
    if commande is None or commande.statut != "brouillon":
        raise ValueError("Choisissez une commande fournisseur brouillon.")
    if quantite <= 0:
        raise ValueError("La quantité commandée doit être strictement positive.")
    from modules.noyau.services import obtenir_produit

    produit = obtenir_produit(session, utilisateur_id, produit_id)
    cout = cout_unitaire if cout_unitaire is not None else produit.cout_achat
    if cout < 0:
        raise ValueError("Le coût unitaire ne peut pas être négatif.")
    ligne = LigneCommandeAchat(
        commande_achat_id=commande.id, produit_id=produit.id,
        quantite=quantite, cout_unitaire=cout,
    )
    session.add(ligne)
    try:
        session.flush()
        enregistrer_audit(session, utilisateur_id, "achats", "ajouter_ligne_commande", ligne,
                          {"commande_id": commande.id, "produit": produit.reference,
                           "quantite": quantite, "cout_unitaire": cout})
        _commettre(session, "ajouter une ligne à la commande")
    except Exception:
        session.rollback()
        raise
    return ligne


def creer_commande_depuis_demande(
    session: Session,
    utilisateur_id: UUID,
    demande_id: UUID,
    fournisseur_id: UUID,
) -> CommandeAchat:
    """Convertit toutes les lignes d'une demande approuvée en commande confirmée."""
    exiger_permission(session, utilisateur_id, "achats", "modifier")
    demande = session.get(DemandeAchat, demande_id)
    if demande is None or demande.statut not in {"brouillon", "approuvee"}:
        raise ValueError("Seule une demande brouillon ou approuvée peut être commandée.")
    lignes_demande = list(session.scalars(select(LigneDemandeAchat).where(
        LigneDemandeAchat.demande_id == demande.id
    )).all())
    if not lignes_demande:
        raise ValueError("Ajoutez au moins une ligne avant de créer la commande fournisseur.")
    fournisseur = _contact_fournisseur(session, utilisateur_id, fournisseur_id)
    commande = CommandeAchat(
        numero=_numero("CA"), fournisseur_id=fournisseur.id, demande_id=demande.id,
        date_commande=date.today(), statut="confirmee",
    )
    session.add(commande)
    try:
        session.flush()
        for ligne_demande in lignes_demande:
            ligne_commande = LigneCommandeAchat(
                commande_achat_id=commande.id, produit_id=ligne_demande.produit_id,
                quantite=ligne_demande.quantite,
                cout_unitaire=self_cout_unitaire(session, utilisateur_id, ligne_demande.produit_id),
            )
            session.add(ligne_commande)
            session.flush()
            enregistrer_audit(session, utilisateur_id, "achats", "creer_ligne_commande", ligne_commande,
                              {"demande_id": demande.id, "produit_id": ligne_demande.produit_id,
                               "quantite": ligne_demande.quantite})
        ancien_statut = demande.statut
        demande.statut = "commandee"
        enregistrer_audit(session, utilisateur_id, "achats", "creer_commande_depuis_demande", commande,
                          {"demande_id": demande.id, "fournisseur": fournisseur.nom,
                           "nombre_lignes": len(lignes_demande)})
        enregistrer_audit(session, utilisateur_id, "achats", "modifier_statut_demande", demande,
                          {"ancien_statut": ancien_statut, "nouveau_statut": demande.statut})
        _commettre(session, "convertir la demande en commande")
    except Exception:
        session.rollback()
        raise
    return commande


def self_cout_unitaire(session: Session, utilisateur_id: UUID, produit_id: UUID) -> Decimal:
    """Retourne le coût catalogue d'un produit via le service du Noyau."""
    from modules.noyau.services import obtenir_produit

    return obtenir_produit(session, utilisateur_id, produit_id).cout_achat


def confirmer_commande(session: Session, utilisateur_id: UUID, commande_id: UUID) -> CommandeAchat:
    """Confirme un brouillon qui contient au moins une ligne."""
    exiger_permission(session, utilisateur_id, "achats", "modifier")
    commande = session.get(CommandeAchat, commande_id)
    if commande is None or commande.statut != "brouillon":
        raise ValueError("Seule une commande fournisseur brouillon peut être confirmée.")
    lignes = lister_lignes_commande(session, utilisateur_id, commande.id)
    if not lignes:
        raise ValueError("Une commande fournisseur doit contenir au moins une ligne.")
    commande.statut = "confirmee"
    try:
        enregistrer_audit(session, utilisateur_id, "achats", "confirmer_commande", commande,
                          {"nombre_lignes": len(lignes), "statut": "confirmee"})
        _commettre(session, "confirmer la commande fournisseur")
    except Exception:
        session.rollback()
        raise
    return commande


def lister_receptions(session: Session, utilisateur_id: UUID) -> list[Reception]:
    """Liste les réceptions par date décroissante."""
    exiger_permission(session, utilisateur_id, "achats", "lire")
    return list(session.scalars(select(Reception).order_by(Reception.date_reception.desc())).all())


def creer_reception_brouillon(
    session: Session,
    utilisateur_id: UUID,
    commande_id: UUID,
    entrepot_id: UUID,
    date_reception: date | None = None,
) -> Reception:
    """Crée une réception brouillon vide; la validation des quantités utilise le flux dédié."""
    exiger_permission(session, utilisateur_id, "achats", "creer")
    commande = session.get(CommandeAchat, commande_id)
    if commande is None or commande.statut not in {"confirmee", "partiellement_recue"}:
        raise ValueError("Une réception brouillon doit être liée à une commande confirmée.")
    from modules.stocks.services import obtenir_entrepot

    entrepot = obtenir_entrepot(session, utilisateur_id, entrepot_id, module="achats")
    reception = Reception(
        numero=_numero("REC-DRAFT"), commande_achat_id=commande.id,
        entrepot_id=entrepot.id, date_reception=date_reception or date.today(), statut="brouillon",
    )
    session.add(reception)
    try:
        session.flush()
        enregistrer_audit(session, utilisateur_id, "achats", "creer_reception_brouillon", reception,
                          {"commande_id": commande.id, "entrepot_id": entrepot.id})
        _commettre(session, "créer la réception brouillon")
    except Exception:
        session.rollback()
        raise
    return reception

def modifier_reception_brouillon(
    session: Session,
    utilisateur_id: UUID,
    reception_id: UUID,
    date_reception: date,
) -> Reception:
    """Modifie une date de réception brouillon et journalise les valeurs."""
    exiger_permission(session, utilisateur_id, "achats", "modifier")
    reception = session.get(Reception, reception_id)
    if reception is None or reception.statut != "brouillon":
        raise ValueError("Seule une réception brouillon peut être modifiée.")
    avant = reception.date_reception
    reception.date_reception = date_reception
    try:
        enregistrer_audit(session, utilisateur_id, "achats", "modifier_reception_brouillon", reception,
                          {"date_avant": avant, "date_apres": date_reception})
        _commettre(session, "modifier la réception brouillon")
    except Exception:
        session.rollback()
        raise
    return reception


def lignes_a_recevoir(
    session: Session, utilisateur_id: UUID, commande_id: UUID
) -> list[LigneARecevoir]:
    """Calcule les reliquats en agrégeant les réceptions partielles et terminées."""
    exiger_permission(session, utilisateur_id, "achats", "lire")
    commande = session.get(CommandeAchat, commande_id)
    if commande is None:
        raise ValueError("Commande fournisseur introuvable.")
    lignes = list(session.scalars(select(LigneCommandeAchat).where(
        LigneCommandeAchat.commande_achat_id == commande_id
    )).all())
    quantites = session.execute(
        select(LigneReception.ligne_commande_achat_id, func.coalesce(func.sum(LigneReception.quantite), 0))
        .join(Reception, Reception.id == LigneReception.reception_id)
        .where(Reception.statut.in_(["partielle", "terminee"]))
        .group_by(LigneReception.ligne_commande_achat_id)
    ).all()
    recues = {ligne_id: Decimal(str(quantite)) for ligne_id, quantite in quantites}
    from modules.noyau.services import obtenir_produit

    resultat: list[LigneARecevoir] = []
    for ligne in lignes:
        produit = obtenir_produit(session, utilisateur_id, ligne.produit_id)
        quantite_recue = recues.get(ligne.id, Decimal("0"))
        resultat.append(LigneARecevoir(
            ligne_id=ligne.id, produit_id=produit.id, reference=produit.reference,
            nom=produit.nom, quantite_commandee=ligne.quantite,
            quantite_recue=quantite_recue,
            quantite_restante=max(Decimal("0"), ligne.quantite - quantite_recue),
        ))
    return resultat


def recevoir_commande(
    session: Session,
    utilisateur_id: UUID,
    commande_id: UUID,
    entrepot_id: UUID,
    lignes: list[tuple[UUID, Decimal]],
    date_reception: date | None = None,
) -> Reception:
    """Réceptionne tout ou partie d'une commande et crée les entrées stock atomiquement."""
    exiger_permission(session, utilisateur_id, "achats", "modifier")
    commande = session.scalar(select(CommandeAchat).where(
        CommandeAchat.id == commande_id
    ).with_for_update())
    if commande is None or commande.statut not in {"confirmee", "partiellement_recue"}:
        raise ValueError("La commande doit être confirmée et encore ouverte à réception.")
    if not lignes:
        raise ValueError("Saisissez au moins une quantité à réceptionner.")
    from modules.stocks.services import obtenir_entrepot

    entrepot = obtenir_entrepot(session, utilisateur_id, entrepot_id, module="achats")
    lignes_commande = list(session.scalars(select(LigneCommandeAchat).where(
        LigneCommandeAchat.commande_achat_id == commande.id
    )).all())
    quantites_deja_recues: dict[UUID, Decimal] = {}
    recues = session.execute(
        select(LigneReception.ligne_commande_achat_id, func.coalesce(func.sum(LigneReception.quantite), 0))
        .join(Reception, Reception.id == LigneReception.reception_id)
        .where(Reception.statut.in_(["partielle", "terminee"]))
        .group_by(LigneReception.ligne_commande_achat_id)
    ).all()
    quantites_deja_recues = {identifiant: Decimal(str(quantite)) for identifiant, quantite in recues}
    lignes_par_id = {ligne.id: ligne for ligne in lignes_commande}
    quantites_saisies: dict[UUID, Decimal] = {}
    for ligne_id, quantite in lignes:
        if ligne_id not in lignes_par_id:
            raise ValueError("Une ligne sélectionnée n'appartient pas à cette commande.")
        if quantite <= 0:
            raise ValueError("La quantité réceptionnée doit être strictement positive.")
        quantites_saisies[ligne_id] = quantites_saisies.get(ligne_id, Decimal("0")) + quantite
    for ligne_id, quantite in quantites_saisies.items():
        commandee = lignes_par_id[ligne_id].quantite
        deja_recue = quantites_deja_recues.get(ligne_id, Decimal("0"))
        if quantite > commandee - deja_recue:
            raise ValueError(
                f"La quantité réceptionnée dépasse le reliquat de {commandee - deja_recue}."
            )

    toutes_recues = all(
        quantites_deja_recues.get(ligne.id, Decimal("0"))
        + quantites_saisies.get(ligne.id, Decimal("0")) >= ligne.quantite
        for ligne in lignes_commande
    )
    reception = Reception(
        numero=_numero("REC"), commande_achat_id=commande.id, entrepot_id=entrepot.id,
        date_reception=date_reception or date.today(),
        statut="terminee" if toutes_recues else "partielle",
    )
    ancien_statut = commande.statut
    session.add(reception)
    try:
        session.flush()
        mouvements: list[tuple[UUID, Decimal, str]] = []
        for ligne_id, quantite in quantites_saisies.items():
            ligne_commande = lignes_par_id[ligne_id]
            ligne_reception = LigneReception(
                reception_id=reception.id, ligne_commande_achat_id=ligne_id, quantite=quantite
            )
            session.add(ligne_reception)
            session.flush()
            from modules.noyau.services import obtenir_produit

            produit = obtenir_produit(session, utilisateur_id, ligne_commande.produit_id)
            mouvements.append((produit.id, quantite, produit.nom))
            enregistrer_audit(session, utilisateur_id, "achats", "creer_ligne_reception", ligne_reception,
                              {"commande_id": commande.id, "produit": produit.reference,
                               "quantite": quantite})

        from modules.stocks.services import creer_entrees_reception

        creer_entrees_reception(session, utilisateur_id, reception.id, entrepot.id, mouvements)
        commande.statut = "recue" if toutes_recues else "partiellement_recue"
        enregistrer_audit(session, utilisateur_id, "achats", "recevoir_commande", reception,
                          {"commande_id": commande.id, "entrepot_id": entrepot.id,
                           "statut_reception": reception.statut, "nombre_lignes": len(mouvements)})
        enregistrer_audit(session, utilisateur_id, "achats", "modifier_statut_commande", commande,
                          {"ancien_statut": ancien_statut, "nouveau_statut": commande.statut})
        session.commit()
    except Exception:
        session.rollback()
        raise
    return reception
