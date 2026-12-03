"""Écrans Streamlit Stocks; les opérations sont déléguées aux services."""

from __future__ import annotations

from decimal import Decimal
from uuid import UUID

import streamlit as st
from sqlalchemy.orm import Session

from core.crud import afficher_crud
from core.permissions import a_permission
from core.ui import afficher_barre_progression, afficher_etat_vide, notifier_action
from modules.noyau import services as services_noyau
from modules.stocks import services
from modules.stocks.models import Entrepot


def _lister_entrepots_crud(
    session: Session, utilisateur_id: UUID, recherche: str, filtre: object | None
) -> list[object]:
    """Adapte le service d'entrepôt au générateur CRUD."""
    return [
        entrepot for entrepot in services.lister_entrepots(session, utilisateur_id, True)
        if recherche in f"{entrepot.code} {entrepot.nom}".casefold()
    ]


def _creer_entrepot_crud(
    session: Session, utilisateur_id: UUID, valeurs: dict[str, object | None]
) -> Entrepot:
    """Transmet les champs du générateur au service de création."""
    return services.creer_entrepot(
        session, utilisateur_id, str(valeurs["code"] or ""), str(valeurs["nom"] or ""),
        valeurs["adresse"] if isinstance(valeurs["adresse"], str) else None,
        bool(valeurs["est_par_defaut"]),
    )


def _modifier_entrepot_crud(
    session: Session, utilisateur_id: UUID, entrepot_id: UUID,
    valeurs: dict[str, object | None],
) -> Entrepot:
    """Transmet les champs modifiés au service d'entrepôt."""
    return services.modifier_entrepot(
        session, utilisateur_id, entrepot_id, str(valeurs["code"] or ""),
        str(valeurs["nom"] or ""),
        valeurs["adresse"] if isinstance(valeurs["adresse"], str) else None,
        bool(valeurs["actif"]), bool(valeurs["est_par_defaut"]),
    )


def _afficher_entrepots(session: Session, utilisateur_id: UUID) -> None:
    """Affiche le CRUD des entrepôts sans autoriser leur suppression."""
    afficher_crud(
        session, Entrepot, "stocks", utilisateur_id, "Entrepôts",
        service_creer=_creer_entrepot_crud,
        service_modifier=_modifier_entrepot_crud,
        service_lister=_lister_entrepots_crud,
        suppression_autorisee=False,
    )
    st.caption("Le premier entrepôt créé devient l'entrepôt par défaut si aucun n'est défini.")


def _afficher_mouvements(session: Session, utilisateur_id: UUID) -> None:
    """Affiche les mouvements et le formulaire d'ajustement manuel."""
    entrepots = services.lister_entrepots(session, utilisateur_id)
    produits = [produit for produit in services_noyau.lister_produits(session, utilisateur_id) if produit.actif]
    if not entrepots:
        afficher_etat_vide("warehouse", "Aucun entrepôt", "Créez un entrepôt avant d’enregistrer des mouvements.")
        return
    filtre_entrepot = st.selectbox(
        "Entrepôt", entrepots,
        format_func=lambda entrepot: f"{entrepot.code} — {entrepot.nom}",
        key="stock_mouvement_filtre_entrepot",
    )
    mouvements = services.lister_mouvements(session, utilisateur_id, filtre_entrepot.id)
    produits_par_id = {produit.id: produit for produit in produits}
    st.dataframe(
        [
            {
                "Date": mouvement.date_mouvement,
                "Produit": (f"{produits_par_id[mouvement.produit_id].reference} — {produits_par_id[mouvement.produit_id].nom}"
                            if mouvement.produit_id in produits_par_id else "Produit indisponible"),
                "Type": mouvement.type,
                "Sens": mouvement.sens,
                "Quantité": mouvement.quantite,
                "Origine": mouvement.origine_type,
            }
            for mouvement in mouvements
        ],
        use_container_width=True,
        hide_index=True,
    )
    if not a_permission(session, utilisateur_id, "stocks", "creer"):
        return
    if not produits:
        st.info("Créez d'abord un produit actif dans le Noyau.")
        return
    with st.expander("Enregistrer un ajustement", expanded=False):
        with st.form("stock_ajustement_form"):
            produit = st.selectbox("Produit", produits, format_func=lambda element: f"{element.reference} — {element.nom}")
            sens = st.selectbox("Sens", ["entree", "sortie"], format_func=lambda valeur: "Entrée" if valeur == "entree" else "Sortie")
            quantite = Decimal(str(st.number_input("Quantité", min_value=0.001, value=1.0, step=0.001, format="%.3f")))
            motif = st.text_input("Motif")
            soumettre = st.form_submit_button("Enregistrer le mouvement")
        if soumettre:
            try:
                services.enregistrer_ajustement(
                    session, utilisateur_id, filtre_entrepot.id, produit.id, sens, quantite, motif
                )
                st.success("Ajustement enregistré.")
                notifier_action("Mouvement de stock enregistré.")
            except (ValueError, PermissionError) as erreur:
                st.error(str(erreur))


def _afficher_niveaux_et_alertes(session: Session, utilisateur_id: UUID) -> None:
    """Présente les soldes calculés et gère les seuils d'alerte."""
    entrepots = services.lister_entrepots(session, utilisateur_id)
    if not entrepots:
        afficher_etat_vide("warehouse", "Aucun entrepôt", "Créez un entrepôt pour consulter ses niveaux de stock.")
        return
    entrepot = st.selectbox(
        "Entrepôt à analyser", entrepots,
        format_func=lambda element: f"{element.code} — {element.nom}",
        key="stock_niveaux_entrepot",
    )
    niveaux = services.niveaux_entrepot(session, utilisateur_id, entrepot.id)
    alertes = [niveau for niveau in niveaux if niveau.sous_seuil]
    if alertes:
        st.warning(f"{len(alertes)} produit(s) sous le seuil de stock.")
    else:
        st.success("Aucune alerte de rupture pour cet entrepôt.")
    st.dataframe(
        [
            {"Référence": niveau.reference, "Produit": niveau.nom, "Niveau calculé": niveau.quantite,
             "Seuil": niveau.seuil if niveau.seuil is not None else "—",
             "Alerte": "Oui" if niveau.sous_seuil else "Non"}
            for niveau in niveaux
        ],
        use_container_width=True,
        hide_index=True,
    )
    st.markdown("#### Progression des niveaux de stock")
    for niveau in niveaux:
        if niveau.seuil is not None and niveau.seuil > 0:
            afficher_barre_progression(
                f"{niveau.reference} · {niveau.nom}", float(niveau.quantite), float(niveau.seuil)
            )
    if not a_permission(session, utilisateur_id, "stocks", "modifier"):
        return
    produits = [produit for produit in services_noyau.lister_produits(session, utilisateur_id) if produit.actif]
    if not produits:
        st.info("Créez d'abord un produit actif dans le Noyau pour définir un seuil.")
        return
    with st.expander("Définir un seuil de rupture"):
        with st.form("stock_seuil_form"):
            produit = st.selectbox("Produit du seuil", produits, format_func=lambda element: f"{element.reference} — {element.nom}")
            minimum = Decimal(str(st.number_input("Seuil minimum", min_value=0.0, value=0.0, step=0.001, format="%.3f")))
            soumettre = st.form_submit_button("Enregistrer le seuil")
        if soumettre:
            try:
                services.definir_seuil(session, utilisateur_id, entrepot.id, produit.id, minimum)
                st.success("Seuil enregistré.")
            notifier_action("Seuil de stock enregistré.")
            except (ValueError, PermissionError) as erreur:
                st.error(str(erreur))


def afficher_stocks(session: Session, utilisateur_id: UUID, menu_id: str) -> None:
    """Route vers l'écran Stocks demandé par le manifeste."""
    if menu_id == "entrepots":
        _afficher_entrepots(session, utilisateur_id)
    elif menu_id == "mouvements":
        _afficher_mouvements(session, utilisateur_id)
    elif menu_id == "alertes":
        _afficher_niveaux_et_alertes(session, utilisateur_id)
    else:
        st.error("Écran Stocks inconnu.")
