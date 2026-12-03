"""Écrans Facturation : suivi des factures, validation et paiements."""

from __future__ import annotations

from decimal import Decimal
from uuid import UUID

import streamlit as st
import pandas as pd
from sqlalchemy.orm import Session

from core.permissions import a_permission
from core.ui import afficher_etat_vide, notifier_action, styliser_statuts_tableau
from modules.facturation import services
from modules.noyau import services as services_noyau


def _afficher_factures(session: Session, utilisateur_id: UUID) -> None:
    """Affiche les factures et leurs montants calculés."""
    etats = services.lister_factures(session, utilisateur_id)
    contacts = services_noyau.lister_contacts(session, utilisateur_id, actifs_seulement=False)
    noms_contacts = {contact.id: contact.nom for contact in contacts}
    tableau_factures = pd.DataFrame(
        [
            {
                "Numéro": etat.facture.numero,
                "Type": etat.facture.type,
                "Contact": noms_contacts.get(etat.facture.contact_id, "Contact indisponible"),
                "Statut": "en_retard (calculé)" if etat.en_retard else etat.facture.statut,
                "Émission": etat.facture.date_emission,
                "Échéance": etat.facture.date_echeance,
                "HT": etat.total_ht,
                "TVA": etat.total_tva,
                "TTC": etat.total_ttc,
                "Payé": etat.montant_paye,
                "Solde": etat.solde,
                "Devise": etat.facture.devise,
            }
            for etat in etats
        ],
    )
    st.dataframe(styliser_statuts_tableau(tableau_factures), use_container_width=True, hide_index=True)
    if not etats:
        afficher_etat_vide("receipt_long", "Aucune facture pour l’instant",
                            "Une facture brouillon sera créée à la confirmation d’une commande client.")
        return
    facture = st.selectbox(
        "Détail de facture", [etat.facture for etat in etats],
        format_func=lambda element: f"{element.numero} — {element.statut}",
        key="facturation_facture_selection",
    )
    etat = next(element for element in etats if element.facture.id == facture.id)
    lignes = services.lignes_de_facture(session, utilisateur_id, facture.id)
    st.dataframe(
        [
            {"Description": ligne.description, "Quantité": ligne.quantite,
             "Prix unitaire": ligne.prix_unitaire, "Remise %": ligne.remise_pct,
             "TVA %": ligne.taux_tva}
            for ligne in lignes
        ],
        use_container_width=True,
        hide_index=True,
    )
    st.caption(f"Total HT : {etat.total_ht} | TVA : {etat.total_tva} | TTC : {etat.total_ttc} {facture.devise}")

    peut_modifier = a_permission(session, utilisateur_id, "facturation", "modifier")
    if facture.statut == "brouillon" and peut_modifier:
        if st.button("Valider la facture", key=f"facturation_valider_{facture.id}"):
            try:
                services.valider_facture(session, utilisateur_id, facture.id)
                st.success("Facture validée et verrouillée.")
                notifier_action("Facture validée.")
            except (ValueError, PermissionError) as erreur:
                st.error(str(erreur))
    elif facture.statut in {"validee", "partiellement_payee"} and peut_modifier:
        st.markdown("#### Enregistrer un paiement")
        if etat.solde <= 0:
            st.info("Aucun solde restant à payer.")
            return
        with st.form(f"paiement_form_{facture.id}"):
            montant = Decimal(str(st.number_input(
                f"Montant à payer (solde : {etat.solde} {facture.devise})",
                min_value=0.01, max_value=float(etat.solde), value=min(float(etat.solde), 1.0),
                step=0.01, format="%.2f",
            )))
            moyen = st.selectbox("Moyen", ["virement", "especes", "carte", "cheque", "autre"])
            reference = st.text_input("Référence (facultative)")
            soumettre = st.form_submit_button("Enregistrer le paiement")
        if soumettre:
            try:
                services.enregistrer_paiement(
                    session, utilisateur_id, facture.id, montant, moyen, reference or None
                )
                st.success("Paiement enregistré; le statut de la facture a été recalculé.")
                notifier_action("Paiement enregistré.")
            except (ValueError, PermissionError) as erreur:
                st.error(str(erreur))


def afficher_facturation(session: Session, utilisateur_id: UUID, menu_id: str) -> None:
    """Route vers l'écran Facturation demandé par le manifeste."""
    if menu_id in {"factures", "paiements"}:
        _afficher_factures(session, utilisateur_id)
    else:
        st.error("Écran Facturation inconnu.")
