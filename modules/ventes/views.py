"""Écrans Ventes : devis avec lignes, confirmation et suivi des documents."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

import pandas as pd
import streamlit as st
from sqlalchemy.orm import Session

from core.permissions import a_permission
from core.ui import afficher_etat_vide, notifier_action, ouvrir_dialogue_creation
from modules.noyau import services as services_noyau
from modules.stocks import services as services_stocks
from modules.ventes import services
from modules.ventes.services import LigneDevisSaisie


def _afficher_devis(session: Session, utilisateur_id: UUID) -> None:
    """Affiche les devis, leur détail, la création et la confirmation."""
    devis = services.lister_devis(session, utilisateur_id)
    clients = services_noyau.lister_contacts(session, utilisateur_id, type_contact="client")
    produits = [produit for produit in services_noyau.lister_produits(session, utilisateur_id) if produit.actif]
    produits_par_reference = {produit.reference: produit for produit in produits}
    if devis:
        st.dataframe(
            [
                {"Numéro": element.numero, "Client": next((client.nom for client in clients if client.id == element.client_id), "Client indisponible"),
                 "Date": element.date_devis, "Valide jusqu'au": element.valide_jusqu_au,
                 "Statut": element.statut, "Lignes": len(services.lignes_du_devis(session, utilisateur_id, element.id))}
                for element in devis
            ],
            use_container_width=True,
            hide_index=True,
        )
    else:
        afficher_etat_vide("request_quote", "Aucun devis pour l’instant",
                            "Créez un devis pour démarrer une nouvelle vente.")

    peut_creer = a_permission(session, utilisateur_id, "ventes", "creer")
    if peut_creer and clients and produits:
        def formulaire_devis() -> None:
            with st.form("ventes_devis_creation"):
                client = st.selectbox(
                    "Client", clients,
                    format_func=lambda element: f"{element.nom} — {element.email or element.telephone or ''}",
                )
                valide_jusqu_au = st.date_input("Valide jusqu'au", value=date.today() + timedelta(days=30))
                tableau_initial = pd.DataFrame([
                    {"reference": "", "quantite": 1.0, "remise_pct": 0.0}
                ])
                lignes_saisies = st.data_editor(
                    tableau_initial,
                    num_rows="dynamic",
                    use_container_width=True,
                    hide_index=True,
                    column_config={
                        "reference": st.column_config.SelectboxColumn(
                            "Référence produit", options=list(produits_par_reference), required=False
                        ),
                        "quantite": st.column_config.NumberColumn(
                            "Quantité", min_value=0.001, step=0.001, format="%.3f", default=1.0
                        ),
                        "remise_pct": st.column_config.NumberColumn(
                            "Remise %", min_value=0.0, max_value=100.0, step=0.5, format="%.2f", default=0.0
                        ),
                    },
                    key="ventes_devis_lignes",
                )
                soumettre = st.form_submit_button("Enregistrer le devis")
            if soumettre:
                lignes: list[LigneDevisSaisie] = []
                for entree in lignes_saisies.to_dict("records"):
                    reference = str(entree.get("reference") or "").strip()
                    if not reference:
                        continue
                    lignes.append(LigneDevisSaisie(
                        produit_id=produits_par_reference[reference].id,
                        quantite=Decimal(str(entree.get("quantite") or 0)),
                        remise_pct=Decimal(str(entree.get("remise_pct") or 0)),
                    ))
                try:
                    resultat = services.creer_devis(
                        session, utilisateur_id, client.id, lignes, valide_jusqu_au
                    )
                    st.success(f"Devis {resultat.numero} créé en brouillon.")
                    notifier_action(f"Devis {resultat.numero} créé.")
                    st.rerun()
                except (ValueError, PermissionError) as erreur:
                    st.error(str(erreur))
        ouvrir_dialogue_creation("Créer un devis", formulaire_devis, "dialog_ventes_devis")
    elif peut_creer:
        st.info("Ajoutez au moins un contact de type client et un produit actif dans le Noyau.")

    if not devis:
        return
    selection = st.selectbox(
        "Consulter un devis", devis,
        format_func=lambda element: f"{element.numero} — {element.statut}",
        key="ventes_devis_selection",
    )
    lignes = services.lignes_du_devis(session, utilisateur_id, selection.id)
    st.dataframe(
        [
            {"Produit": ligne.description, "Quantité": ligne.quantite,
             "Prix unitaire": ligne.prix_unitaire, "TVA %": ligne.taux_tva,
             "Remise %": ligne.remise_pct}
            for ligne in lignes
        ],
        use_container_width=True,
        hide_index=True,
    )
    if selection.statut in {"brouillon", "accepte"} and a_permission(session, utilisateur_id, "ventes", "modifier"):
        if st.button("Confirmer le devis et créer les documents", key=f"confirmer_devis_{selection.id}"):
            try:
                resultat = services.confirmer_devis(session, utilisateur_id, selection.id)
                st.success(
                    f"Commande {resultat.commande.numero} confirmée, livraison "
                    f"{resultat.livraison.numero} validée et facture {resultat.facture.numero} créée en brouillon."
                )
                notifier_action("Devis confirmé, livraison validée et facture créée.")
            except (ValueError, PermissionError) as erreur:
                st.error(str(erreur))


def _afficher_commandes(session: Session, utilisateur_id: UUID) -> None:
    """Affiche les commandes clients créées par confirmation des devis."""
    commandes = services.lister_commandes(session, utilisateur_id)
    contacts = services_noyau.lister_contacts(session, utilisateur_id, type_contact="client", actifs_seulement=False)
    noms_clients = {contact.id: contact.nom for contact in contacts}
    st.dataframe(
        [
            {"Numéro": commande.numero, "Client": noms_clients.get(commande.client_id, "Client indisponible"),
             "Date": commande.date_commande, "Statut": commande.statut}
            for commande in commandes
        ],
        use_container_width=True,
        hide_index=True,
    )


def _afficher_livraisons(session: Session, utilisateur_id: UUID) -> None:
    """Affiche les livraisons validées et leur entrepôt d'expédition."""
    livraisons = services.lister_livraisons(session, utilisateur_id)
    entrepots = services_stocks.lister_entrepots(session, utilisateur_id, inclure_inactifs=True)
    entrepots_par_id = {entrepot.id: f"{entrepot.code} — {entrepot.nom}" for entrepot in entrepots}
    commandes_par_id = {commande.id: commande.numero for commande in services.lister_commandes(session, utilisateur_id)}
    st.dataframe(
        [
            {"Numéro": livraison.numero, "Commande": commandes_par_id.get(livraison.commande_id, "Commande indisponible"),
             "Entrepôt": entrepots_par_id.get(livraison.entrepot_id, str(livraison.entrepot_id)),
             "Date": livraison.date_livraison, "Statut": livraison.statut}
            for livraison in livraisons
        ],
        use_container_width=True,
        hide_index=True,
    )


def afficher_ventes(session: Session, utilisateur_id: UUID, menu_id: str) -> None:
    """Route vers la page Ventes demandée par le manifeste."""
    if menu_id == "devis":
        _afficher_devis(session, utilisateur_id)
    elif menu_id == "commandes":
        _afficher_commandes(session, utilisateur_id)
    elif menu_id == "livraisons":
        _afficher_livraisons(session, utilisateur_id)
    else:
        st.error("Écran Ventes inconnu.")
