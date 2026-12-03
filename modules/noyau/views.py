"""Écrans Streamlit du noyau; toute écriture passe par les services métier."""

from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

import streamlit as st
from sqlalchemy.orm import Session

from core.crud import afficher_crud
from core.permissions import a_permission, roles_utilisateur
from core.ui import notifier_action, ouvrir_dialogue_creation
from modules.noyau import services
from modules.noyau.models import CategorieProduit, Produit


def _afficher_erreur(operation: str, fonction: Any, *arguments: object, **mots_cles: object) -> bool:
    """Appelle un service et affiche ses erreurs métier sans interrompre la page."""
    try:
        fonction(*arguments, **mots_cles)
        st.success(operation)
        notifier_action(operation)
        return True
    except (ValueError, PermissionError) as erreur:
        st.error(str(erreur))
        return False


def _lister_categories_crud(
    session: Session,
    utilisateur_id: UUID,
    recherche: str,
    filtre: object | None,
) -> list[object]:
    """Adapte le service de catégories au générateur CRUD réutilisable."""
    categories = services.lister_categories(session, utilisateur_id)
    terme = recherche.casefold()
    return [categorie for categorie in categories if terme in categorie.nom.casefold()]


def _creer_categorie_crud(
    session: Session,
    utilisateur_id: UUID,
    valeurs: dict[str, object | None],
) -> CategorieProduit:
    """Transmet les champs du formulaire de catégorie au service."""
    return services.creer_categorie(
        session, utilisateur_id, str(valeurs["nom"] or ""), valeurs["parent_id"]
    )  # type: ignore[arg-type]


def _modifier_categorie_crud(
    session: Session,
    utilisateur_id: UUID,
    categorie_id: UUID,
    valeurs: dict[str, object | None],
) -> CategorieProduit:
    """Transmet la catégorie modifiée au service métier."""
    return services.modifier_categorie(
        session,
        utilisateur_id,
        categorie_id,
        str(valeurs["nom"] or ""),
        valeurs["parent_id"],  # type: ignore[arg-type]
    )


def _creer_produit_crud(
    session: Session,
    utilisateur_id: UUID,
    valeurs: dict[str, object | None],
) -> Produit:
    """Transmet les champs du formulaire produit au service métier."""
    return services.creer_produit(
        session,
        utilisateur_id,
        str(valeurs["reference"] or ""),
        str(valeurs["nom"] or ""),
        str(valeurs["unite"] or ""),
        Decimal(str(valeurs["prix_vente"] or 0)),
        Decimal(str(valeurs["cout_achat"] or 0)),
        Decimal(str(valeurs["taux_tva"] or 0)),
        valeurs["categorie_id"],  # type: ignore[arg-type]
        bool(valeurs["actif"]),
    )


def _modifier_produit_crud(
    session: Session,
    utilisateur_id: UUID,
    produit_id: UUID,
    valeurs: dict[str, object | None],
) -> Produit:
    """Transmet les champs du produit modifié au service métier."""
    return services.modifier_produit(
        session,
        utilisateur_id,
        produit_id,
        str(valeurs["reference"] or ""),
        str(valeurs["nom"] or ""),
        str(valeurs["unite"] or ""),
        Decimal(str(valeurs["prix_vente"] or 0)),
        Decimal(str(valeurs["cout_achat"] or 0)),
        Decimal(str(valeurs["taux_tva"] or 0)),
        valeurs["categorie_id"],  # type: ignore[arg-type]
        bool(valeurs["actif"]),
    )


def _afficher_contacts(session: Session, utilisateur_id: UUID) -> None:
    """Affiche la liste filtrable et les formulaires de contacts."""
    recherche = st.text_input("Rechercher un contact", key="noyau_contacts_recherche")
    type_label = st.selectbox("Type", ["Tous", "Client", "Fournisseur"], key="noyau_contacts_type")
    type_filtre = {"Tous": None, "Client": "client", "Fournisseur": "fournisseur"}[type_label]
    inclure_inactifs = st.checkbox("Inclure les contacts désactivés", key="noyau_contacts_inactifs")
    contacts = services.lister_contacts(
        session, utilisateur_id, recherche, type_filtre, actifs_seulement=not inclure_inactifs
    )
    lignes = []
    for contact in contacts:
        lignes.append({
            "Nom": contact.nom,
            "Types": ", ".join(sorted(services.types_du_contact(session, utilisateur_id, contact.id))),
            "Email": contact.email or "",
            "Téléphone": contact.telephone or "",
            "Actif": "Oui" if contact.actif else "Non",
        })
    st.dataframe(lignes, use_container_width=True, hide_index=True)

    peut_creer = a_permission(session, utilisateur_id, "noyau", "creer")
    peut_modifier = a_permission(session, utilisateur_id, "noyau", "modifier")
    onglets = []
    if peut_creer:
        onglets.append("Créer")
    if peut_modifier:
        onglets.append("Modifier / désactiver")
    if not onglets:
        return
    panneaux = st.tabs(onglets)
    index = 0
    if peut_creer:
        with panneaux[index]:
            def formulaire_contact() -> None:
                with st.form("noyau_contact_dialog_form"):
                    nom = st.text_input("Nom")
                    types = st.multiselect("Type(s)", ["client", "fournisseur"])
                    email = st.text_input("Email")
                    telephone = st.text_input("Téléphone")
                    adresse = st.text_area("Adresse")
                    soumettre = st.form_submit_button("Créer le contact", type="primary")
                if soumettre and _afficher_erreur(
                    "Contact créé.", services.creer_contact, session, utilisateur_id,
                    nom, set(types), email or None, telephone or None, adresse or None,
                ):
                    st.rerun()

            ouvrir_dialogue_creation("Créer un contact", formulaire_contact, "dialog_contact_creer")
        index += 1
    if peut_modifier:
        with panneaux[index]:
            contacts_tous = services.lister_contacts(
                session, utilisateur_id, recherche, type_filtre, actifs_seulement=False
            )
            if not contacts_tous:
                st.info("Aucun contact correspondant à ces filtres.")
                return
            choix = st.selectbox(
                "Contact", contacts_tous,
                format_func=lambda contact: f"{contact.nom} · {'actif' if contact.actif else 'désactivé'}",
                key="contact_modifier_selection",
            )
            types_actuels = set(services.types_du_contact(session, utilisateur_id, choix.id))
            prefixe = f"contact_modifier_{choix.id}"
            with st.form(prefixe):
                nom = st.text_input("Nom", value=choix.nom, key=f"{prefixe}_nom")
                types = st.multiselect(
                    "Type(s)", ["client", "fournisseur"], default=sorted(types_actuels),
                    key=f"{prefixe}_types",
                )
                email = st.text_input("Email", value=choix.email or "", key=f"{prefixe}_email")
                telephone = st.text_input("Téléphone", value=choix.telephone or "", key=f"{prefixe}_telephone")
                adresse = st.text_area("Adresse", value=choix.adresse or "", key=f"{prefixe}_adresse")
                modifier = st.form_submit_button("Enregistrer")
            if modifier:
                _afficher_erreur(
                    "Contact mis à jour.", services.modifier_contact, session, utilisateur_id,
                    choix.id, nom, set(types), email or None, telephone or None, adresse or None,
                )
            if choix.actif:
                confirmer = st.checkbox("Confirmer la désactivation", key="contact_confirmer_desactivation")
                if st.button("Désactiver le contact", disabled=not confirmer, key="contact_desactiver"):
                    _afficher_erreur("Contact désactivé.", services.desactiver_contact, session, utilisateur_id, choix.id)


def _afficher_utilisateurs(session: Session, utilisateur_id: UUID) -> None:
    """Affiche les actions d'administration des comptes et de leurs rôles."""
    if "admin" not in roles_utilisateur(session, utilisateur_id):
        st.error("La gestion des utilisateurs est réservée à l'administrateur.")
        return
    utilisateurs = services.lister_utilisateurs(session, utilisateur_id)
    roles = services.lister_roles(session, utilisateur_id)
    codes_roles = [role.code for role in roles]
    libelles_roles = {role.code: f"{role.libelle} ({role.code})" for role in roles}
    st.dataframe(
        [
            {
                "Nom d'utilisateur": utilisateur.nom_utilisateur,
                "Email": utilisateur.email,
                "Rôles": ", ".join(sorted(services.roles_de_compte(session, utilisateur_id, utilisateur.id))),
                "Actif": "Oui" if utilisateur.actif else "Non",
            }
            for utilisateur in utilisateurs
        ],
        use_container_width=True,
        hide_index=True,
    )
    panneaux = st.tabs(["Créer un compte", "Rôles et état", "Réinitialiser le mot de passe"])
    with panneaux[0]:
        with st.form("noyau_utilisateur_creer"):
            nom_utilisateur = st.text_input("Nom d'utilisateur")
            email = st.text_input("Email")
            mot_de_passe = st.text_input("Mot de passe initial", type="password")
            roles_choisis = st.multiselect(
                "Rôles", codes_roles, format_func=lambda code: libelles_roles[code]
            )
            soumettre = st.form_submit_button("Créer l'utilisateur")
        if soumettre:
            _afficher_erreur(
                "Utilisateur créé.", services.creer_utilisateur, session, utilisateur_id,
                nom_utilisateur, email, mot_de_passe, set(roles_choisis),
            )
    if not utilisateurs:
        return
    with panneaux[1]:
        utilisateur = st.selectbox(
            "Utilisateur", utilisateurs,
            format_func=lambda compte: f"{compte.nom_utilisateur} · {compte.email}",
            key="noyau_utilisateur_selection_acces",
        )
        roles_actuels = services.roles_de_compte(session, utilisateur_id, utilisateur.id)
        prefixe_acces = f"noyau_utilisateur_acces_{utilisateur.id}"
        with st.form(prefixe_acces):
            roles_choisis = st.multiselect(
                "Rôles", codes_roles, default=sorted(roles_actuels),
                format_func=lambda code: libelles_roles[code],
                key=f"{prefixe_acces}_roles",
            )
            actif = st.checkbox("Compte actif", value=utilisateur.actif, key=f"{prefixe_acces}_actif")
            soumettre = st.form_submit_button("Enregistrer les accès")
        if soumettre:
            _afficher_erreur(
                "Accès mis à jour.", services.modifier_acces_utilisateur, session,
                utilisateur_id, utilisateur.id, set(roles_choisis), actif,
            )
    with panneaux[2]:
        cible = st.selectbox(
            "Compte", utilisateurs,
            format_func=lambda compte: f"{compte.nom_utilisateur} · {compte.email}",
            key="noyau_utilisateur_selection_mdp",
        )
        with st.form("noyau_utilisateur_mdp"):
            nouveau = st.text_input("Nouveau mot de passe", type="password")
            confirmation = st.text_input("Confirmer le mot de passe", type="password")
            soumettre = st.form_submit_button("Réinitialiser")
        if soumettre:
            if nouveau != confirmation:
                st.error("Les deux mots de passe ne correspondent pas.")
            else:
                _afficher_erreur(
                    "Mot de passe réinitialisé.", services.reinitialiser_mot_de_passe,
                    session, utilisateur_id, cible.id, nouveau,
                )


def afficher_noyau(session: Session, utilisateur_id: UUID, menu_id: str) -> None:
    """Affiche l'écran Noyau demandé par le menu de navigation."""
    if menu_id == "contacts":
        _afficher_contacts(session, utilisateur_id)
    elif menu_id == "produits":
        categories = services.lister_categories(session, utilisateur_id)
        options_categories = [(categorie.id, categorie.nom) for categorie in categories]

        def formulaire_produit() -> None:
            with st.form("noyau_produit_dialog_form"):
                reference = st.text_input("Référence")
                nom = st.text_input("Nom")
                unite = st.text_input("Unité", value="unité")
                categorie = st.selectbox("Catégorie", [None, *[c.id for c in categories]],
                                         format_func=lambda valeur: "— Aucune —" if valeur is None else next(c.nom for c in categories if c.id == valeur))
                prix = Decimal(str(st.number_input("Prix de vente", min_value=0.0, step=1000.0)))
                cout = Decimal(str(st.number_input("Coût d’achat", min_value=0.0, step=1000.0)))
                tva = Decimal(str(st.number_input("TVA %", min_value=0.0, max_value=100.0, value=19.25)))
                actif = st.checkbox("Actif", value=True)
                soumettre = st.form_submit_button("Créer le produit", type="primary")
            if soumettre:
                try:
                    _creer_produit_crud(session, utilisateur_id, {
                        "reference": reference, "nom": nom, "unite": unite,
                        "categorie_id": categorie, "prix_vente": prix, "cout_achat": cout,
                        "taux_tva": tva, "actif": actif,
                    })
                    notifier_action("Produit créé.")
                    st.rerun()
                except (ValueError, PermissionError) as erreur:
                    st.error(str(erreur))

        if a_permission(session, utilisateur_id, "noyau", "creer"):
            ouvrir_dialogue_creation("Créer un produit", formulaire_produit, "dialog_produit_creer")
        afficher_crud(
            session, Produit, "noyau", utilisateur_id, "Produits",
            service_creer=_creer_produit_crud,
            service_modifier=_modifier_produit_crud,
            service_lister=services.lister_produits,
            filtre_colonne="categorie_id",
            filtre_options=options_categories,
            suppression_autorisee=False,
            creation_autorisee=False,
        )
    elif menu_id == "categories":
        afficher_crud(
            session, CategorieProduit, "noyau", utilisateur_id, "Catégories de produits",
            service_creer=_creer_categorie_crud,
            service_modifier=_modifier_categorie_crud,
            service_lister=_lister_categories_crud,
            suppression_autorisee=False,
        )
    elif menu_id == "utilisateurs":
        _afficher_utilisateurs(session, utilisateur_id)
    else:
        st.error("Écran Noyau inconnu.")
