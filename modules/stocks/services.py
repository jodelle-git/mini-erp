"""Services Stocks : entrepôts, mouvements, soldes calculés et alertes."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import case, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from core.audit import enregistrer_audit
from core.permissions import a_permission, exiger_permission
from modules.stocks.models import Entrepot, MouvementStock, SeuilStock


@dataclass(frozen=True)
class NiveauProduit:
    """Solde calculé et seuil éventuel d'un produit dans un entrepôt."""

    produit_id: UUID
    reference: str
    nom: str
    quantite: Decimal
    seuil: Decimal | None
    sous_seuil: bool


def _commettre(session: Session, message: str) -> None:
    """Valide une opération Stocks et convertit les conflits SQL en erreur lisible."""
    try:
        session.commit()
    except IntegrityError as erreur:
        session.rollback()
        raise ValueError(message) from erreur


def lister_entrepots(session: Session, utilisateur_id: UUID, inclure_inactifs: bool = False) -> list[Entrepot]:
    """Retourne les entrepôts accessibles, actifs par défaut."""
    exiger_permission(session, utilisateur_id, "stocks", "lire")
    requete = select(Entrepot)
    if not inclure_inactifs:
        requete = requete.where(Entrepot.actif.is_(True))
    return list(session.scalars(requete.order_by(Entrepot.nom)).all())


def obtenir_entrepot_par_defaut(session: Session, utilisateur_id: UUID) -> Entrepot:
    """Retourne l'entrepôt actif par défaut, en le verrouillant pour le flux de vente."""
    if not a_permission(session, utilisateur_id, "ventes", "modifier"):
        exiger_permission(session, utilisateur_id, "stocks", "lire")
    entrepot = session.scalar(
        select(Entrepot)
        .where(Entrepot.est_par_defaut.is_(True), Entrepot.actif.is_(True))
        .with_for_update()
    )
    if entrepot is None:
        raise ValueError("Aucun entrepôt actif n'est défini par défaut.")
    return entrepot


def obtenir_entrepot(
    session: Session, utilisateur_id: UUID, entrepot_id: UUID, module: str = "stocks"
) -> Entrepot:
    """Retourne un entrepôt actif après contrôle du droit du module appelant."""
    exiger_permission(session, utilisateur_id, module, "lire")
    entrepot = session.get(Entrepot, entrepot_id)
    if entrepot is None or not entrepot.actif:
        raise ValueError("L'entrepôt sélectionné est introuvable ou inactif.")
    return entrepot


def creer_entrepot(
    session: Session,
    utilisateur_id: UUID,
    code: str,
    nom: str,
    adresse: str | None = None,
    est_par_defaut: bool = False,
) -> Entrepot:
    """Crée un entrepôt; le premier est défini par défaut si nécessaire."""
    exiger_permission(session, utilisateur_id, "stocks", "creer")
    if not code.strip() or not nom.strip():
        raise ValueError("Le code et le nom de l'entrepôt sont obligatoires.")
    deja_un = session.scalar(select(Entrepot.id).where(Entrepot.est_par_defaut.is_(True)))
    par_defaut = est_par_defaut or deja_un is None
    if par_defaut:
        anciens = list(session.scalars(select(Entrepot).where(Entrepot.est_par_defaut.is_(True))).all())
        for ancien in anciens:
            ancien.est_par_defaut = False
            enregistrer_audit(session, utilisateur_id, "stocks", "modifier", ancien,
                              {"champ": "est_par_defaut", "ancien": True, "nouveau": False})
    entrepot = Entrepot(
        code=code.strip().upper(), nom=nom.strip(), adresse=adresse.strip() or None if adresse else None,
        actif=True, est_par_defaut=par_defaut,
    )
    session.add(entrepot)
    try:
        session.flush()
        enregistrer_audit(session, utilisateur_id, "stocks", "creer", entrepot,
                          {"code": entrepot.code, "nom": entrepot.nom, "est_par_defaut": par_defaut})
        _commettre(session, "Impossible de créer l'entrepôt : le code existe déjà.")
    except Exception:
        session.rollback()
        raise
    return entrepot


def modifier_entrepot(
    session: Session,
    utilisateur_id: UUID,
    entrepot_id: UUID,
    code: str,
    nom: str,
    adresse: str | None,
    actif: bool,
    est_par_defaut: bool,
) -> Entrepot:
    """Modifie les propriétés d'un entrepôt sans supprimer son historique."""
    exiger_permission(session, utilisateur_id, "stocks", "modifier")
    entrepot = session.get(Entrepot, entrepot_id)
    if entrepot is None:
        raise ValueError("Entrepôt introuvable.")
    if not code.strip() or not nom.strip():
        raise ValueError("Le code et le nom de l'entrepôt sont obligatoires.")
    avant = {"code": entrepot.code, "nom": entrepot.nom, "adresse": entrepot.adresse, "actif": entrepot.actif,
             "est_par_defaut": entrepot.est_par_defaut}
    try:
        if est_par_defaut:
            anciens = list(session.scalars(select(Entrepot).where(
                Entrepot.est_par_defaut.is_(True), Entrepot.id != entrepot_id
            )).all())
            for ancien in anciens:
                ancien.est_par_defaut = False
                enregistrer_audit(session, utilisateur_id, "stocks", "modifier", ancien,
                                  {"champ": "est_par_defaut", "ancien": True, "nouveau": False})
            session.flush()
        entrepot.nom = nom.strip()
        entrepot.code = code.strip().upper()
        entrepot.adresse = adresse.strip() or None if adresse else None
        entrepot.actif = actif
        entrepot.est_par_defaut = est_par_defaut
        if entrepot.est_par_defaut and not entrepot.actif:
            raise ValueError("Un entrepôt inactif ne peut pas être défini par défaut.")
        session.flush()
        enregistrer_audit(session, utilisateur_id, "stocks", "modifier", entrepot,
                          {"avant": avant, "apres": {"code": entrepot.code, "nom": entrepot.nom, "adresse": entrepot.adresse,
                                                       "actif": entrepot.actif, "est_par_defaut": entrepot.est_par_defaut}})
        _commettre(session, "Impossible de modifier l'entrepôt.")
    except Exception:
        session.rollback()
        raise
    return entrepot


def calculer_niveau_stock(session: Session, entrepot_id: UUID, produit_id: UUID) -> Decimal:
    """Calcule le solde comme entrées moins sorties pour un produit et un entrepôt."""
    valeur = session.scalar(
        select(func.coalesce(func.sum(
            case((MouvementStock.sens == "entree", MouvementStock.quantite),
                 else_=-MouvementStock.quantite)
        ), 0)).where(
            MouvementStock.entrepot_id == entrepot_id,
            MouvementStock.produit_id == produit_id,
        )
    )
    return Decimal(str(valeur or 0))


def niveaux_entrepot(session: Session, utilisateur_id: UUID, entrepot_id: UUID) -> list[NiveauProduit]:
    """Retourne les soldes calculés et les alertes de seuil d'un entrepôt."""
    exiger_permission(session, utilisateur_id, "stocks", "lire")
    entrepot = session.get(Entrepot, entrepot_id)
    if entrepot is None:
        raise ValueError("Entrepôt introuvable.")
    from modules.noyau.services import lister_produits

    produits = [produit for produit in lister_produits(session, utilisateur_id) if produit.actif]
    seuils = {
        ligne.produit_id: ligne.stock_minimum
        for ligne in session.scalars(select(SeuilStock).where(SeuilStock.entrepot_id == entrepot_id)).all()
    }
    resultat: list[NiveauProduit] = []
    for produit in produits:
        quantite = calculer_niveau_stock(session, entrepot_id, produit.id)
        seuil = seuils.get(produit.id)
        resultat.append(NiveauProduit(
            produit_id=produit.id, reference=produit.reference, nom=produit.nom,
            quantite=quantite, seuil=seuil,
            sous_seuil=seuil is not None and quantite < seuil,
        ))
    return resultat


def definir_seuil(
    session: Session,
    utilisateur_id: UUID,
    entrepot_id: UUID,
    produit_id: UUID,
    stock_minimum: Decimal,
) -> SeuilStock:
    """Crée ou met à jour le seuil d'alerte d'un couple entrepôt-produit."""
    exiger_permission(session, utilisateur_id, "stocks", "modifier")
    if stock_minimum < 0:
        raise ValueError("Le seuil de stock ne peut pas être négatif.")
    entrepot = session.get(Entrepot, entrepot_id)
    if entrepot is None:
        raise ValueError("Entrepôt introuvable.")
    from modules.noyau.services import obtenir_produit

    obtenir_produit(session, utilisateur_id, produit_id)
    seuil = session.scalar(select(SeuilStock).where(
        SeuilStock.entrepot_id == entrepot_id, SeuilStock.produit_id == produit_id
    ))
    action = "modifier"
    avant: dict[str, object] | None = None
    if seuil is None:
        seuil = SeuilStock(entrepot_id=entrepot_id, produit_id=produit_id, stock_minimum=stock_minimum)
        session.add(seuil)
        action = "creer"
    else:
        avant = {"stock_minimum": seuil.stock_minimum}
        seuil.stock_minimum = stock_minimum
    try:
        session.flush()
        details: dict[str, object] = {"produit_id": produit_id, "entrepot_id": entrepot_id,
                                      "stock_minimum": stock_minimum}
        if avant is not None:
            details["avant"] = avant
        enregistrer_audit(session, utilisateur_id, "stocks", action, seuil, details)
        _commettre(session, "Impossible d'enregistrer le seuil de stock.")
    except Exception:
        session.rollback()
        raise
    return seuil


def lister_mouvements(session: Session, utilisateur_id: UUID, entrepot_id: UUID | None = None) -> list[MouvementStock]:
    """Retourne les mouvements les plus récents, avec filtre d'entrepôt facultatif."""
    exiger_permission(session, utilisateur_id, "stocks", "lire")
    requete = select(MouvementStock)
    if entrepot_id is not None:
        requete = requete.where(MouvementStock.entrepot_id == entrepot_id)
    return list(session.scalars(requete.order_by(MouvementStock.date_mouvement.desc())).all())


def niveaux_analytics(session: Session, utilisateur_id: UUID) -> list[dict[str, object]]:
    """Expose niveaux de stock calculés aux rapports Analytics."""
    exiger_permission(session, utilisateur_id, "analytics", "lire")
    from modules.noyau.services import lister_produits

    produits = lister_produits(session, utilisateur_id)
    entrepots = list(session.scalars(select(Entrepot).where(Entrepot.actif.is_(True))).all())
    seuils = {(s.entrepot_id, s.produit_id): s.stock_minimum
              for s in session.scalars(select(SeuilStock)).all()}
    resultat: list[dict[str, object]] = []
    for entrepot in entrepots:
        for produit in produits:
            quantite = calculer_niveau_stock(session, entrepot.id, produit.id)
            seuil = seuils.get((entrepot.id, produit.id))
            resultat.append({"entrepot": entrepot.nom, "produit_id": produit.id,
                             "reference": produit.reference, "nom": produit.nom,
                             "cout_achat": produit.cout_achat, "quantite": quantite,
                             "seuil": seuil,
                             "sous_seuil": seuil is not None and quantite < seuil})
    return resultat


def enregistrer_ajustement(
    session: Session,
    utilisateur_id: UUID,
    entrepot_id: UUID,
    produit_id: UUID,
    sens: str,
    quantite: Decimal,
    motif: str,
) -> MouvementStock:
    """Enregistre un ajustement positif avec sens explicite et audit."""
    exiger_permission(session, utilisateur_id, "stocks", "creer")
    if sens not in {"entree", "sortie"}:
        raise ValueError("Le sens doit être entree ou sortie.")
    if quantite <= 0:
        raise ValueError("La quantité d'ajustement doit être strictement positive.")
    if not motif.strip():
        raise ValueError("Le motif de l'ajustement est obligatoire.")
    entrepot = session.get(Entrepot, entrepot_id)
    if entrepot is None or not entrepot.actif:
        raise ValueError("Choisissez un entrepôt actif.")
    from modules.noyau.services import obtenir_produit

    produit = obtenir_produit(session, utilisateur_id, produit_id)
    if sens == "sortie":
        disponible = calculer_niveau_stock(session, entrepot_id, produit_id)
        if quantite > disponible:
            raise ValueError(f"Stock insuffisant pour {produit.reference} : disponible {disponible}, sortie demandée {quantite}.")
    mouvement_id = uuid4()
    mouvement = MouvementStock(
        id=mouvement_id, produit_id=produit_id, entrepot_id=entrepot_id,
        type="ajustement", sens=sens, quantite=quantite,
        origine_type="ajustement_manuel", origine_id=mouvement_id,
        cree_par=utilisateur_id,
    )
    session.add(mouvement)
    try:
        session.flush()
        enregistrer_audit(session, utilisateur_id, "stocks", "ajustement", mouvement,
                          {"produit": produit.reference, "entrepot": entrepot.code,
                           "sens": sens, "quantite": quantite, "motif": motif.strip()})
        _commettre(session, "Impossible d'enregistrer l'ajustement.")
    except Exception:
        session.rollback()
        raise
    return mouvement


def verifier_disponibilite_vente(
    session: Session,
    utilisateur_id: UUID,
    entrepot_id: UUID,
    lignes: list[tuple[UUID, Decimal, str]],
) -> None:
    """Verrouille l'entrepôt et vérifie le stock agrégé avant une confirmation de vente."""
    exiger_permission(session, utilisateur_id, "ventes", "modifier")
    entrepot = session.scalar(
        select(Entrepot).where(Entrepot.id == entrepot_id, Entrepot.actif.is_(True)).with_for_update()
    )
    if entrepot is None:
        raise ValueError("L'entrepôt sélectionné n'est pas actif.")
    totaux: dict[UUID, tuple[Decimal, str]] = {}
    for produit_id, quantite, description in lignes:
        ancienne, libelle = totaux.get(produit_id, (Decimal("0"), description))
        totaux[produit_id] = (ancienne + quantite, libelle)
    for produit_id, (requise, libelle) in totaux.items():
        disponible = calculer_niveau_stock(session, entrepot_id, produit_id)
        if disponible < requise:
            raise ValueError(
                f"Stock insuffisant pour {libelle} : disponible {disponible}, requis {requise}. "
                f"La commande, la livraison et la facture n'ont pas été créées."
            )


def creer_sorties_livraison(
    session: Session,
    utilisateur_id: UUID,
    livraison_id: UUID,
    entrepot_id: UUID,
    lignes: list[tuple[UUID, Decimal, str]],
) -> list[MouvementStock]:
    """Crée les mouvements de sortie d'une livraison dans la transaction appelante."""
    exiger_permission(session, utilisateur_id, "ventes", "modifier")
    mouvements: list[MouvementStock] = []
    for produit_id, quantite, description in lignes:
        mouvement_id = uuid4()
        mouvement = MouvementStock(
            id=mouvement_id, produit_id=produit_id, entrepot_id=entrepot_id,
            type="vente", sens="sortie", quantite=quantite,
            origine_type="livraison", origine_id=livraison_id, cree_par=utilisateur_id,
        )
        session.add(mouvement)
        session.flush()
        enregistrer_audit(session, utilisateur_id, "stocks", "sortie_vente", mouvement,
                          {"livraison_id": livraison_id, "description": description, "quantite": quantite})
        mouvements.append(mouvement)
    return mouvements


def creer_entrees_reception(
    session: Session,
    utilisateur_id: UUID,
    reception_id: UUID,
    entrepot_id: UUID,
    lignes: list[tuple[UUID, Decimal, str]],
) -> list[MouvementStock]:
    """Crée les entrées issues d'une réception dans la transaction Achats appelante."""
    exiger_permission(session, utilisateur_id, "achats", "modifier")
    entrepot = obtenir_entrepot(session, utilisateur_id, entrepot_id, module="achats")
    if not lignes:
        raise ValueError("Une réception doit contenir au moins une ligne de stock.")
    mouvements: list[MouvementStock] = []
    for produit_id, quantite, description in lignes:
        if quantite <= 0:
            raise ValueError("La quantité reçue doit être strictement positive.")
        mouvement_id = uuid4()
        mouvement = MouvementStock(
            id=mouvement_id, produit_id=produit_id, entrepot_id=entrepot.id,
            type="achat", sens="entree", quantite=quantite,
            origine_type="reception", origine_id=reception_id, cree_par=utilisateur_id,
        )
        session.add(mouvement)
        session.flush()
        enregistrer_audit(session, utilisateur_id, "stocks", "entree_achat", mouvement,
                          {"reception_id": reception_id, "description": description,
                           "quantite": quantite, "entrepot_id": entrepot.id})
        mouvements.append(mouvement)
    return mouvements
