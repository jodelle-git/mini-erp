"""Services Ventes : devis, commandes confirmées et flux de livraison."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from core.audit import enregistrer_audit
from core.permissions import exiger_permission
from modules.ventes.models import (
    CommandeVente,
    Devis,
    Livraison,
    LigneLivraison,
    LigneCommandeVente,
    LigneDevis,
)


def donnees_commandes_analytiques(
    session: Session, utilisateur_id: UUID, debut: date, fin: date
) -> list[dict[str, object]]:
    """Expose les lignes de commandes valides au tableau Analytics."""
    exiger_permission(session, utilisateur_id, "analytics", "lire")
    lignes = session.execute(
        select(CommandeVente.id, CommandeVente.date_commande, CommandeVente.client_id,
               CommandeVente.vendeur_id, LigneCommandeVente.produit_id,
               LigneCommandeVente.quantite, LigneCommandeVente.prix_unitaire,
               LigneCommandeVente.remise_pct)
        .join(LigneCommandeVente, LigneCommandeVente.commande_id == CommandeVente.id)
        .where(CommandeVente.statut.in_({"confirmee", "en_cours", "livree"}),
               CommandeVente.date_commande >= debut, CommandeVente.date_commande <= fin)
    ).all()
    resultat: list[dict[str, object]] = []
    for commande_id, date_commande, client_id, vendeur_id, produit_id, quantite, prix, remise in lignes:
        montant_ht = quantite * prix * (1 - remise / 100)
        resultat.append({"commande_id": commande_id, "date": date_commande, "client_id": client_id,
                         "vendeur_id": vendeur_id, "produit_id": produit_id,
                         "quantite": quantite, "montant_ht": montant_ht})
    return resultat


@dataclass(frozen=True)
class LigneDevisSaisie:
    """Ligne demandée à la création d'un devis, basée sur le catalogue."""

    produit_id: UUID
    quantite: Decimal
    remise_pct: Decimal = Decimal("0")


@dataclass(frozen=True)
class ResultatConfirmation:
    """Documents créés lors de la confirmation atomique d'un devis."""

    commande: CommandeVente
    livraison: Livraison
    facture: object


def _numero(prefixe: str) -> str:
    """Construit un numéro lisible et unique sans séquence de base dédiée."""
    return f"{prefixe}-{date.today():%Y%m%d}-{uuid4().hex[:8].upper()}"


def _commettre(session: Session, message: str) -> None:
    """Valide le devis et convertit les conflits SQL en erreur lisible."""
    try:
        session.commit()
    except IntegrityError as erreur:
        session.rollback()
        raise ValueError(message) from erreur


def lister_devis(session: Session, utilisateur_id: UUID) -> list[Devis]:
    """Retourne les devis du plus récent au plus ancien."""
    exiger_permission(session, utilisateur_id, "ventes", "lire")
    return list(session.scalars(select(Devis).order_by(Devis.date_devis.desc(), Devis.numero)).all())


def lister_commandes(session: Session, utilisateur_id: UUID) -> list[CommandeVente]:
    """Retourne les commandes de vente, les plus récentes en premier."""
    exiger_permission(session, utilisateur_id, "ventes", "lire")
    return list(session.scalars(
        select(CommandeVente).order_by(CommandeVente.date_commande.desc(), CommandeVente.numero)
    ).all())


def lister_livraisons(session: Session, utilisateur_id: UUID) -> list[Livraison]:
    """Retourne les livraisons, les plus récentes en premier."""
    exiger_permission(session, utilisateur_id, "ventes", "lire")
    return list(session.scalars(
        select(Livraison).order_by(Livraison.date_livraison.desc(), Livraison.numero)
    ).all())


def lignes_du_devis(session: Session, utilisateur_id: UUID, devis_id: UUID) -> list[LigneDevis]:
    """Retourne les lignes d'un devis après contrôle de lecture."""
    exiger_permission(session, utilisateur_id, "ventes", "lire")
    if session.get(Devis, devis_id) is None:
        raise ValueError("Devis introuvable.")
    return list(session.scalars(select(LigneDevis).where(LigneDevis.devis_id == devis_id)).all())


def creer_devis(
    session: Session,
    utilisateur_id: UUID,
    client_id: UUID,
    lignes: list[LigneDevisSaisie],
    valide_jusqu_au: date | None = None,
) -> Devis:
    """Crée un devis et ses lignes avec prix et TVA instantanés du catalogue."""
    exiger_permission(session, utilisateur_id, "ventes", "creer")
    if not lignes:
        raise ValueError("Ajoutez au moins une ligne au devis.")
    from modules.noyau.services import obtenir_contact_client, obtenir_produit
    from modules.rh.services import obtenir_employe_du_compte

    client = obtenir_contact_client(session, utilisateur_id, client_id)
    employe = obtenir_employe_du_compte(session, utilisateur_id)
    produits = []
    for ligne in lignes:
        if ligne.quantite <= 0:
            raise ValueError("La quantité d'une ligne doit être strictement positive.")
        if ligne.remise_pct < 0 or ligne.remise_pct > 100:
            raise ValueError("La remise doit être comprise entre 0 et 100 %.")
        produits.append((ligne, obtenir_produit(session, utilisateur_id, ligne.produit_id)))
    devis = Devis(
        numero=_numero("DV"), client_id=client.id, cree_par=employe.id,
        date_devis=date.today(), valide_jusqu_au=valide_jusqu_au,
        statut="brouillon", devise="XAF",
    )
    session.add(devis)
    try:
        session.flush()
        for saisie, produit in produits:
            ligne_devis = LigneDevis(
                devis_id=devis.id,
                produit_id=produit.id,
                description=produit.nom,
                quantite=saisie.quantite,
                prix_unitaire=produit.prix_vente,
                taux_tva=produit.taux_tva,
                remise_pct=saisie.remise_pct,
            )
            session.add(ligne_devis)
            session.flush()
            enregistrer_audit(session, utilisateur_id, "ventes", "creer", ligne_devis,
                              {"devis_id": devis.id, "produit": produit.reference,
                               "quantite": saisie.quantite, "remise_pct": saisie.remise_pct})
        enregistrer_audit(session, utilisateur_id, "ventes", "creer", devis,
                          {"numero": devis.numero, "client": client.nom, "nombre_lignes": len(produits)})
        _commettre(session, "Impossible de créer le devis.")
    except Exception:
        session.rollback()
        raise
    return devis


def creer_devis_brouillon_crm(
    session: Session,
    utilisateur_id: UUID,
    opportunite_id: UUID,
    client_id: UUID,
    lignes: list[LigneDevisSaisie],
    valide_jusqu_au: date | None = None,
) -> Devis:
    """Crée un devis brouillon CRM dans la transaction de conversion appelante."""
    exiger_permission(session, utilisateur_id, "crm", "modifier")
    exiger_permission(session, utilisateur_id, "ventes", "creer")
    if not lignes:
        raise ValueError("Ajoutez au moins une ligne au devis issu de l'opportunité.")
    from modules.noyau.services import obtenir_contact_client, obtenir_produit
    from modules.rh.services import obtenir_employe_du_compte

    client = obtenir_contact_client(session, utilisateur_id, client_id)
    employe = obtenir_employe_du_compte(session, utilisateur_id, "creer")
    produits = []
    for saisie in lignes:
        if saisie.quantite <= 0:
            raise ValueError("La quantité d'une ligne doit être strictement positive.")
        if saisie.remise_pct < 0 or saisie.remise_pct > 100:
            raise ValueError("La remise doit être comprise entre 0 et 100 %.")
        produits.append((saisie, obtenir_produit(session, utilisateur_id, saisie.produit_id)))

    devis = Devis(
        numero=_numero("DV"), client_id=client.id, opportunite_id=opportunite_id,
        cree_par=employe.id, date_devis=date.today(), valide_jusqu_au=valide_jusqu_au,
        statut="brouillon", devise="XAF",
    )
    session.add(devis)
    session.flush()
    for saisie, produit in produits:
        ligne_devis = LigneDevis(
            devis_id=devis.id, produit_id=produit.id, description=produit.nom,
            quantite=saisie.quantite, prix_unitaire=produit.prix_vente,
            taux_tva=produit.taux_tva, remise_pct=saisie.remise_pct,
        )
        session.add(ligne_devis)
        session.flush()
        enregistrer_audit(session, utilisateur_id, "ventes", "creer_ligne_devis_crm", ligne_devis,
                          {"opportunite_id": opportunite_id, "reference": produit.reference,
                           "quantite": saisie.quantite})
    enregistrer_audit(session, utilisateur_id, "ventes", "creer_devis_crm", devis,
                      {"opportunite_id": opportunite_id, "client_id": client.id,
                       "nombre_lignes": len(produits), "statut": "brouillon"})
    session.flush()
    return devis


def confirmer_devis(
    session: Session,
    utilisateur_id: UUID,
    devis_id: UUID,
) -> ResultatConfirmation:
    """Convertit un devis en commande, livraison validée et facture brouillon dans une transaction."""
    exiger_permission(session, utilisateur_id, "ventes", "modifier")
    devis = session.get(Devis, devis_id)
    if devis is None:
        raise ValueError("Devis introuvable.")
    if devis.statut not in {"brouillon", "accepte"}:
        raise ValueError("Seul un devis brouillon ou accepté peut être confirmé.")
    if devis.valide_jusqu_au is not None and devis.valide_jusqu_au < date.today():
        raise ValueError("La période de validité du devis est expirée.")
    ancien_statut = devis.statut
    lignes_devis = list(session.scalars(
        select(LigneDevis).where(LigneDevis.devis_id == devis.id).order_by(LigneDevis.id)
    ).all())
    if not lignes_devis:
        raise ValueError("Le devis ne contient aucune ligne.")

    from modules.facturation.services import creer_facture_brouillon_vente
    from modules.noyau.services import obtenir_contact_client, obtenir_produit
    from modules.rh.services import obtenir_employe_du_compte
    from modules.stocks.services import (
        creer_sorties_livraison,
        obtenir_entrepot_par_defaut,
        verifier_disponibilite_vente,
    )

    try:
        obtenir_contact_client(session, utilisateur_id, devis.client_id)
        for ligne in lignes_devis:
            obtenir_produit(session, utilisateur_id, ligne.produit_id)
        employe = obtenir_employe_du_compte(session, utilisateur_id, "modifier")
        entrepot = obtenir_entrepot_par_defaut(session, utilisateur_id)
        lignes_stock = [(ligne.produit_id, ligne.quantite, ligne.description) for ligne in lignes_devis]
        verifier_disponibilite_vente(session, utilisateur_id, entrepot.id, lignes_stock)

        commande = CommandeVente(
            numero=_numero("CMD"), devis_id=devis.id, client_id=devis.client_id,
            vendeur_id=employe.id, date_commande=date.today(), statut="confirmee",
        )
        session.add(commande)
        session.flush()
        lignes_commande: list[LigneCommandeVente] = []
        for ligne in lignes_devis:
            ligne_commande = LigneCommandeVente(
                commande_id=commande.id, produit_id=ligne.produit_id,
                description=ligne.description, quantite=ligne.quantite,
                prix_unitaire=ligne.prix_unitaire, taux_tva=ligne.taux_tva,
                remise_pct=ligne.remise_pct,
            )
            session.add(ligne_commande)
            lignes_commande.append(ligne_commande)
        session.flush()
        for ligne_commande in lignes_commande:
            enregistrer_audit(session, utilisateur_id, "ventes", "creer_ligne_commande", ligne_commande,
                              {"commande_id": commande.id, "produit_id": ligne_commande.produit_id,
                               "quantite": ligne_commande.quantite})

        livraison = Livraison(
            numero=_numero("LIV"), commande_id=commande.id, entrepot_id=entrepot.id,
            date_livraison=date.today(), statut="livree",
        )
        session.add(livraison)
        session.flush()
        enregistrer_audit(session, utilisateur_id, "ventes", "creer_livraison", livraison,
                          {"commande_id": commande.id, "entrepot_id": entrepot.id, "statut": "livree"})
        for ligne_commande in lignes_commande:
            ligne_livraison = LigneLivraison(
                livraison_id=livraison.id,
                ligne_commande_id=ligne_commande.id,
                quantite=ligne_commande.quantite,
            )
            session.add(ligne_livraison)
        session.flush()
        for ligne_livraison in session.scalars(
            select(LigneLivraison).where(LigneLivraison.livraison_id == livraison.id)
        ).all():
            enregistrer_audit(session, utilisateur_id, "ventes", "creer_ligne_livraison", ligne_livraison,
                              {"livraison_id": livraison.id, "quantite": ligne_livraison.quantite})

        creer_sorties_livraison(session, utilisateur_id, livraison.id, entrepot.id, lignes_stock)
        facture = creer_facture_brouillon_vente(
            session,
            utilisateur_id,
            commande_id=commande.id,
            commande_numero=commande.numero,
            client_id=devis.client_id,
            devise=devis.devise,
            date_emission=date.today(),
            date_echeance=date.today() + timedelta(days=30),
            lignes=[
                (ligne.produit_id, ligne.description, ligne.quantite, ligne.prix_unitaire,
                 ligne.taux_tva, ligne.remise_pct)
                for ligne in lignes_commande
            ],
        )
        devis.statut = "converti"
        enregistrer_audit(session, utilisateur_id, "ventes", "confirmer", commande,
                          {"numero": commande.numero, "devis_id": devis.id, "livraison_id": livraison.id,
                           "facture_id": facture.id, "entrepot_id": entrepot.id})
        enregistrer_audit(session, utilisateur_id, "ventes", "convertir", devis,
                          {"ancien_statut": ancien_statut, "nouveau_statut": "converti"})
        _commettre(session, "Impossible de confirmer le devis.")
        return ResultatConfirmation(commande, livraison, facture)
    except Exception:
        session.rollback()
        raise
