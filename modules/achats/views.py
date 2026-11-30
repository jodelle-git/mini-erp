"""Écrans Streamlit Achats, bâtis autour du CRUD réutilisable et des services."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from uuid import UUID

import streamlit as st
from sqlalchemy.orm import Session

from core.crud import afficher_crud
from modules.achats import services
from modules.achats.models import CommandeAchat, DemandeAchat, Reception
from modules.noyau import services as services_noyau
from modules.stocks import services as services_stocks


def _uuid(valeur: object | None, libelle: str) -> UUID:
    """Convertit une valeur de formulaire en UUID requis."""
    if isinstance(valeur, UUID):
        return valeur
    if valeur:
        return UUID(str(valeur))
    raise ValueError(f"Sélectionnez {libelle}.")


def _lister_demandes(session: Session, utilisateur_id: UUID, recherche: str, filtre: object | None) -> list[object]:
    """Adapte la recherche du générateur à la liste des demandes."""
    demandes = services.lister_demandes(session, utilisateur_id)
    return [element for element in demandes if recherche in element.numero.casefold()]


def _creer_demande(session: Session, utilisateur_id: UUID, valeurs: dict[str, object | None]) -> DemandeAchat:
    """Adapte le formulaire CRUD au service de création des demandes."""
    valeur_date = valeurs.get("date_demande")
    return services.creer_demande(
        session, utilisateur_id, valeur_date if isinstance(valeur_date, date) else date.today()
    )


def _modifier_demande(
    session: Session, utilisateur_id: UUID, identifiant: UUID, valeurs: dict[str, object | None]
) -> DemandeAchat:
    """Adapte le formulaire CRUD au service de modification des demandes."""
    valeur_date = valeurs.get("date_demande")
    if not isinstance(valeur_date, date):
        raise ValueError("La date de demande est obligatoire.")
    return services.modifier_demande(session, utilisateur_id, identifiant, valeur_date)


def _lister_commandes(session: Session, utilisateur_id: UUID, recherche: str, filtre: object | None) -> list[object]:
    """Adapte la recherche du générateur à la liste des commandes fournisseur."""
    return [element for element in services.lister_commandes(session, utilisateur_id)
            if recherche in element.numero.casefold()]


def _creer_commande(
    session: Session, utilisateur_id: UUID, valeurs: dict[str, object | None]
) -> CommandeAchat:
    """Crée un brouillon de commande via le service Achats."""
    date_saisie = valeurs.get("date_commande")
    demande_id = valeurs.get("demande_id")
    return services.creer_commande_brouillon(
        session, utilisateur_id, _uuid(valeurs.get("fournisseur_id"), "un fournisseur actif"),
        date_saisie if isinstance(date_saisie, date) else date.today(),
        demande_id if isinstance(demande_id, UUID) else None,
    )


def _modifier_commande(
    session: Session, utilisateur_id: UUID, identifiant: UUID, valeurs: dict[str, object | None]
) -> CommandeAchat:
    """Modifie un brouillon de commande via le service Achats."""
    date_saisie = valeurs.get("date_commande")
    if not isinstance(date_saisie, date):
        raise ValueError("La date de commande est obligatoire.")
    return services.modifier_commande_brouillon(
        session, utilisateur_id, identifiant,
        _uuid(valeurs.get("fournisseur_id"), "un fournisseur actif"), date_saisie,
    )


def _lister_receptions(session: Session, utilisateur_id: UUID, recherche: str, filtre: object | None) -> list[object]:
    """Adapte la recherche du générateur aux réceptions."""
    return [element for element in services.lister_receptions(session, utilisateur_id)
            if recherche in element.numero.casefold()]


def _afficher_demandes(session: Session, utilisateur_id: UUID) -> None:
    """Affiche le CRUD des demandes et leur ajout de lignes ou conversion."""
    afficher_crud(
        session, DemandeAchat, "achats", utilisateur_id, "Demandes d'achat",
        service_creer=_creer_demande, service_modifier=_modifier_demande,
        service_lister=_lister_demandes, suppression_autorisee=False,
    )
    demandes = [demande for demande in services.lister_demandes(session, utilisateur_id)
                if demande.statut in {"brouillon", "approuvee"}]
    produits = services_noyau.lister_produits(session, utilisateur_id)
    produits = [produit for produit in produits if produit.actif]
    if demandes and produits:
        st.markdown("#### Ajouter une ligne à une demande")
        with st.form("achats_ajouter_ligne_demande"):
            demande = st.selectbox("Demande brouillon", demandes,
                                   format_func=lambda element: element.numero)
            produit = st.selectbox("Produit", produits,
                                   format_func=lambda element: f"{element.reference} — {element.nom}")
            quantite = Decimal(str(st.number_input("Quantité demandée", min_value=0.001,
                                                   value=1.0, step=1.0, format="%.3f")))
            motif = st.text_input("Motif / besoin")
            soumettre = st.form_submit_button("Ajouter la ligne")
        if soumettre:
            try:
                services.ajouter_ligne_demande(session, utilisateur_id, demande.id,
                                               produit.id, quantite, motif or None)
                st.success("Ligne ajoutée à la demande.")
            except (ValueError, PermissionError) as erreur:
                st.error(str(erreur))

    demandes_avec_lignes = [demande for demande in demandes
                            if services.lister_lignes_demande(session, utilisateur_id, demande.id)]
    fournisseurs = services_noyau.lister_contacts(
        session, utilisateur_id, type_contact="fournisseur"
    )
    if demandes_avec_lignes and fournisseurs:
        st.markdown("#### Créer une commande fournisseur depuis une demande")
        with st.form("achats_convertir_demande"):
            demande = st.selectbox("Demande à commander", demandes_avec_lignes,
                                   format_func=lambda element: element.numero)
            fournisseur = st.selectbox("Fournisseur", fournisseurs,
                                       format_func=lambda element: element.nom)
            soumettre = st.form_submit_button("Créer et confirmer la commande")
        if soumettre:
            try:
                commande = services.creer_commande_depuis_demande(
                    session, utilisateur_id, demande.id, fournisseur.id
                )
                st.success(f"Commande {commande.numero} créée et confirmée.")
            except (ValueError, PermissionError) as erreur:
                st.error(str(erreur))


def _afficher_commandes(session: Session, utilisateur_id: UUID) -> None:
    """Affiche le CRUD des commandes et leur cycle de lignes/confirmation."""
    afficher_crud(
        session, CommandeAchat, "achats", utilisateur_id, "Commandes fournisseur",
        service_creer=_creer_commande, service_modifier=_modifier_commande,
        service_lister=_lister_commandes, suppression_autorisee=False,
    )
    commandes = services.lister_commandes(session, utilisateur_id)
    brouillons = [commande for commande in commandes if commande.statut == "brouillon"]
    produits = [produit for produit in services_noyau.lister_produits(session, utilisateur_id)
                if produit.actif]
    if brouillons and produits:
        st.markdown("#### Ajouter une ligne à un brouillon")
        with st.form("achats_ajouter_ligne_commande"):
            commande = st.selectbox("Commande brouillon", brouillons,
                                    format_func=lambda element: element.numero)
            produit = st.selectbox("Produit à commander", produits,
                                   format_func=lambda element: f"{element.reference} — {element.nom}")
            quantite = Decimal(str(st.number_input("Quantité", min_value=0.001,
                                                   value=1.0, step=1.0, format="%.3f")))
            cout = Decimal(str(st.number_input("Coût unitaire FCFA", min_value=0.0,
                                               value=float(produit.cout_achat), step=1000.0)))
            soumettre = st.form_submit_button("Ajouter la ligne")
        if soumettre:
            try:
                services.ajouter_ligne_commande(session, utilisateur_id, commande.id,
                                                produit.id, quantite, cout)
                st.success("Ligne ajoutée à la commande.")
            except (ValueError, PermissionError) as erreur:
                st.error(str(erreur))

    confirmables = [commande for commande in brouillons
                    if services.lister_lignes_commande(session, utilisateur_id, commande.id)]
    if confirmables:
        commande = st.selectbox("Commande prête à confirmer", confirmables,
                                format_func=lambda element: element.numero,
                                key="achats_commande_a_confirmer")
        if st.button("Confirmer la commande fournisseur", key="achats_confirmer_commande"):
            try:
                services.confirmer_commande(session, utilisateur_id, commande.id)
                st.success(f"Commande {commande.numero} confirmée.")
            except (ValueError, PermissionError) as erreur:
                st.error(str(erreur))


def _afficher_receptions(session: Session, utilisateur_id: UUID) -> None:
    """Affiche le CRUD des réceptions et le formulaire transactionnel de réception."""
    afficher_crud(
        session, Reception, "achats", utilisateur_id, "Réceptions",
        service_lister=_lister_receptions, suppression_autorisee=False,
        creation_autorisee=False,
        modification_autorisee=False,
    )
    commandes = [commande for commande in services.lister_commandes(session, utilisateur_id)
                 if commande.statut in {"confirmee", "partiellement_recue"}]
    entrepots = services_stocks.lister_entrepots(session, utilisateur_id)
    if not commandes or not entrepots:
        st.info("Une commande confirmée et un entrepôt actif sont nécessaires pour réceptionner.")
        return
    st.markdown("#### Réceptionner une commande")
    commande = st.selectbox("Commande à réceptionner", commandes,
                            format_func=lambda element: element.numero,
                            key="achats_reception_commande")
    lignes = services.lignes_a_recevoir(session, utilisateur_id, commande.id)
    entrepot = st.selectbox("Entrepôt de destination", entrepots,
                            format_func=lambda element: f"{element.code} — {element.nom}")
    with st.form("achats_recevoir_form"):
        date_reception = st.date_input("Date de réception", value=date.today())
        quantites: list[tuple[UUID, Decimal]] = []
        for index, ligne in enumerate(lignes):
            qte = Decimal(str(st.number_input(
                f"{ligne.reference} — {ligne.nom} (reste {ligne.quantite_restante})",
                min_value=0.0, max_value=float(ligne.quantite_restante), value=0.0, step=1.0,
                key=f"achats_qte_recue_{index}_{ligne.ligne_id}",
            )))
            if qte > 0:
                quantites.append((ligne.ligne_id, qte))
        soumettre = st.form_submit_button("Valider la réception et entrer le stock")
    if soumettre:
        try:
            reception = services.recevoir_commande(
                session, utilisateur_id, commande.id, entrepot.id, quantites, date_reception
            )
            st.success(f"Réception {reception.numero} validée; les mouvements d'entrée sont enregistrés.")
        except (ValueError, PermissionError) as erreur:
            st.error(str(erreur))


def afficher_achats(session: Session, utilisateur_id: UUID, menu_id: str) -> None:
    """Affiche l'écran Achats sélectionné dans le manifeste."""
    if menu_id == "demandes":
        _afficher_demandes(session, utilisateur_id)
    elif menu_id == "commandes":
        _afficher_commandes(session, utilisateur_id)
    elif menu_id == "receptions":
        _afficher_receptions(session, utilisateur_id)
    else:
        st.error("Écran Achats inconnu.")
