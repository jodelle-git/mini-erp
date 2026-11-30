"""Services Facturation : brouillons, validation et paiements."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from core.audit import enregistrer_audit
from core.permissions import exiger_permission
from modules.facturation.models import Facture, LigneFacture, Paiement

_CENTIME = Decimal("0.01")


@dataclass(frozen=True)
class EtatFacture:
    """Totaux calculés, paiements et indicateur de retard d'une facture."""

    facture: Facture
    total_ht: Decimal
    total_tva: Decimal
    total_ttc: Decimal
    montant_paye: Decimal
    solde: Decimal
    en_retard: bool


def _arrondir(valeur: Decimal) -> Decimal:
    """Arrondit un montant à deux décimales selon la règle commerciale."""
    return valeur.quantize(_CENTIME, rounding=ROUND_HALF_UP)


def calculer_totaux(lignes: list[LigneFacture]) -> tuple[Decimal, Decimal, Decimal]:
    """Calcule HT, TVA et TTC en intégrant la remise de chaque ligne."""
    total_ht = Decimal("0")
    total_tva = Decimal("0")
    for ligne in lignes:
        brut = ligne.quantite * ligne.prix_unitaire
        net = _arrondir(brut * (Decimal("1") - ligne.remise_pct / Decimal("100")))
        tva = _arrondir(net * ligne.taux_tva / Decimal("100"))
        total_ht += net
        total_tva += tva
    total_ht = _arrondir(total_ht)
    total_tva = _arrondir(total_tva)
    return total_ht, total_tva, _arrondir(total_ht + total_tva)


def _montant_paye(session: Session, facture_id: UUID) -> Decimal:
    """Retourne la somme des paiements enregistrés pour une facture."""
    montant = session.scalar(
        select(func.coalesce(func.sum(Paiement.montant), 0)).where(Paiement.facture_id == facture_id)
    )
    return Decimal(str(montant or 0))


def obtenir_etat_facture(session: Session, facture: Facture, au: date | None = None) -> EtatFacture:
    """Construit l'état calculé d'une facture sans persister le retard."""
    lignes = list(session.scalars(select(LigneFacture).where(LigneFacture.facture_id == facture.id)).all())
    total_ht, total_tva, total_ttc = calculer_totaux(lignes)
    montant_paye = _montant_paye(session, facture.id)
    solde = max(Decimal("0"), total_ttc - montant_paye)
    date_reference = au or date.today()
    en_retard = (
        facture.statut in {"validee", "partiellement_payee"}
        and facture.date_echeance is not None
        and facture.date_echeance < date_reference
        and solde > 0
    )
    return EtatFacture(facture, total_ht, total_tva, total_ttc, montant_paye, solde, en_retard)


def lister_factures(session: Session, utilisateur_id: UUID) -> list[EtatFacture]:
    """Retourne les factures avec totaux et retard calculés à la lecture."""
    exiger_permission(session, utilisateur_id, "facturation", "lire")
    factures = session.scalars(select(Facture).order_by(Facture.date_emission.desc(), Facture.numero)).all()
    return [obtenir_etat_facture(session, facture) for facture in factures]


def lignes_de_facture(session: Session, utilisateur_id: UUID, facture_id: UUID) -> list[LigneFacture]:
    """Retourne les lignes d'une facture après vérification du droit de lecture."""
    exiger_permission(session, utilisateur_id, "facturation", "lire")
    if session.get(Facture, facture_id) is None:
        raise ValueError("Facture introuvable.")
    return list(session.scalars(select(LigneFacture).where(LigneFacture.facture_id == facture_id)).all())


def valider_facture(session: Session, utilisateur_id: UUID, facture_id: UUID) -> Facture:
    """Valide un brouillon de facture et journalise le changement de statut."""
    exiger_permission(session, utilisateur_id, "facturation", "modifier")
    facture = session.get(Facture, facture_id)
    if facture is None:
        raise ValueError("Facture introuvable.")
    if facture.statut != "brouillon":
        raise ValueError("Seule une facture brouillon peut être validée.")
    lignes = list(session.scalars(select(LigneFacture).where(LigneFacture.facture_id == facture.id)).all())
    if not lignes:
        raise ValueError("Une facture sans ligne ne peut pas être validée.")
    facture.statut = "validee"
    try:
        enregistrer_audit(session, utilisateur_id, "facturation", "valider", facture,
                          {"ancien_statut": "brouillon", "nouveau_statut": "validee"})
        session.commit()
    except Exception:
        session.rollback()
        raise
    return facture


def enregistrer_paiement(
    session: Session,
    utilisateur_id: UUID,
    facture_id: UUID,
    montant: Decimal,
    moyen: str,
    reference: str | None = None,
    date_paiement: date | None = None,
) -> Paiement:
    """Enregistre un paiement partiel ou total et recalcule le statut de facture."""
    exiger_permission(session, utilisateur_id, "facturation", "modifier")
    facture = session.get(Facture, facture_id)
    if facture is None:
        raise ValueError("Facture introuvable.")
    if facture.statut not in {"validee", "partiellement_payee"}:
        raise ValueError("Seule une facture validée et non soldée peut recevoir un paiement.")
    if montant <= 0:
        raise ValueError("Le montant du paiement doit être strictement positif.")
    if not moyen.strip():
        raise ValueError("Le moyen de paiement est obligatoire.")
    etat = obtenir_etat_facture(session, facture)
    if montant > etat.solde:
        raise ValueError(f"Le paiement dépasse le solde restant de {etat.solde} {facture.devise}.")
    paiement = Paiement(
        facture_id=facture.id,
        date_paiement=date_paiement or date.today(),
        montant=montant,
        moyen=moyen.strip(),
        reference=reference.strip() or None if reference else None,
    )
    ancien_statut = facture.statut
    nouveau_solde = etat.solde - montant
    facture.statut = "payee" if nouveau_solde == 0 else "partiellement_payee"
    session.add(paiement)
    try:
        session.flush()
        enregistrer_audit(session, utilisateur_id, "facturation", "paiement", paiement,
                          {"facture_id": facture.id, "montant": montant, "moyen": moyen.strip()})
        enregistrer_audit(session, utilisateur_id, "facturation", "modifier_statut", facture,
                          {"ancien_statut": ancien_statut, "nouveau_statut": facture.statut,
                           "solde": nouveau_solde})
        session.commit()
    except Exception:
        session.rollback()
        raise
    return paiement


def creer_facture_brouillon_vente(
    session: Session,
    utilisateur_id: UUID,
    commande_id: UUID,
    commande_numero: str,
    client_id: UUID,
    devise: str,
    date_emission: date,
    date_echeance: date,
    lignes: list[tuple[UUID, str, Decimal, Decimal, Decimal, Decimal]],
) -> Facture:
    """Crée la facture client brouillon d'une commande dans la transaction Ventes."""
    exiger_permission(session, utilisateur_id, "ventes", "modifier")
    if not lignes:
        raise ValueError("La commande ne contient aucune ligne à facturer.")
    facture = Facture(
        numero=f"FAC-{date_emission:%Y%m%d}-{uuid4().hex[:8].upper()}",
        type="client", contact_id=client_id, commande_vente_id=commande_id,
        date_emission=date_emission, date_echeance=date_echeance,
        statut="brouillon", devise=devise,
    )
    session.add(facture)
    session.flush()
    for produit_id, description, quantite, prix_unitaire, taux_tva, remise_pct in lignes:
        ligne_facture = LigneFacture(
            facture_id=facture.id, produit_id=produit_id, description=description,
            quantite=quantite, prix_unitaire=prix_unitaire,
            taux_tva=taux_tva, remise_pct=remise_pct,
        )
        session.add(ligne_facture)
        session.flush()
        enregistrer_audit(session, utilisateur_id, "facturation", "creer_ligne", ligne_facture,
                          {"facture_id": facture.id, "commande": commande_numero,
                           "description": description, "quantite": quantite})
    enregistrer_audit(session, utilisateur_id, "facturation", "creer", facture,
                      {"commande_id": commande_id, "commande_numero": commande_numero,
                       "client_id": client_id, "statut": "brouillon"})
    session.flush()
    return facture
