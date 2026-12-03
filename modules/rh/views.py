"""Écrans RH : structure, fiches employés, congés et soldes calculés."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from uuid import UUID

import streamlit as st
from sqlalchemy.orm import Session

from core.crud import afficher_crud
from core.permissions import a_permission
from core.ui import afficher_barre_progression, afficher_etat_vide, notifier_action
from modules.rh import services
from modules.rh.models import DemandeConge, Departement, Employe


def _uuid_requis(valeur: object | None, libelle: str) -> UUID:
    """Convertit une valeur de formulaire en UUID non nul."""
    if isinstance(valeur, UUID):
        return valeur
    if valeur:
        return UUID(str(valeur))
    raise ValueError(f"Sélectionnez {libelle}.")


def _uuid_optionnel(valeur: object | None) -> UUID | None:
    """Convertit une valeur facultative en UUID ou None."""
    if isinstance(valeur, UUID):
        return valeur
    return UUID(str(valeur)) if valeur else None


def _lister_departements(
    session: Session, utilisateur_id: UUID, recherche: str, filtre: object | None
) -> list[object]:
    """Adapte les filtres textuels du générateur à la liste des départements."""
    return [element for element in services.lister_departements(session, utilisateur_id)
            if recherche in f"{element.code} {element.nom}".casefold()]


def _creer_departement(
    session: Session, utilisateur_id: UUID, valeurs: dict[str, object | None]
) -> Departement:
    """Transmet la création du département au service RH."""
    return services.creer_departement(
        session, utilisateur_id, str(valeurs.get("code") or ""),
        str(valeurs.get("nom") or ""), _uuid_optionnel(valeurs.get("responsable_id")),
    )


def _modifier_departement(
    session: Session, utilisateur_id: UUID, identifiant: UUID,
    valeurs: dict[str, object | None],
) -> Departement:
    """Transmet les modifications du département au service RH."""
    return services.modifier_departement(
        session, utilisateur_id, identifiant, str(valeurs.get("code") or ""),
        str(valeurs.get("nom") or ""), _uuid_optionnel(valeurs.get("responsable_id")),
    )


def _lister_employes(
    session: Session, utilisateur_id: UUID, recherche: str, filtre: object | None
) -> list[object]:
    """Adapte la recherche et le filtre département au service RH."""
    return services.lister_employes(session, utilisateur_id, recherche, filtre)


def _creer_employe(
    session: Session, utilisateur_id: UUID, valeurs: dict[str, object | None]
) -> Employe:
    """Transmet la création d'une fiche employé au service RH."""
    date_embauche = valeurs.get("date_embauche")
    if not isinstance(date_embauche, date):
        date_embauche = date.today()
    return services.creer_employe(
        session, utilisateur_id, str(valeurs.get("prenom") or ""),
        str(valeurs.get("nom") or ""), str(valeurs.get("email") or ""), date_embauche,
        _uuid_optionnel(valeurs.get("departement_id")),
        _uuid_optionnel(valeurs.get("manager_id")),
        _uuid_optionnel(valeurs.get("utilisateur_id")),
    )


def _modifier_employe(
    session: Session, utilisateur_id: UUID, identifiant: UUID,
    valeurs: dict[str, object | None],
) -> Employe:
    """Transmet les changements de fiche employé au service RH."""
    date_embauche = valeurs.get("date_embauche")
    if not isinstance(date_embauche, date):
        raise ValueError("La date d'embauche est obligatoire.")
    return services.modifier_employe(
        session, utilisateur_id, identifiant, str(valeurs.get("prenom") or ""),
        str(valeurs.get("nom") or ""), str(valeurs.get("email") or ""), date_embauche,
        _uuid_optionnel(valeurs.get("departement_id")),
        _uuid_optionnel(valeurs.get("manager_id")),
        _uuid_optionnel(valeurs.get("utilisateur_id")), bool(valeurs.get("actif")),
    )


def _lister_demandes(
    session: Session, utilisateur_id: UUID, recherche: str, filtre: object | None
) -> list[object]:
    """Adapte la recherche au périmètre des congés autorisé pour ce rôle."""
    demandes = services.lister_demandes_conge(session, utilisateur_id)
    if not demandes:
        afficher_etat_vide("event_available", "Aucune demande de congé",
                            "Les nouvelles demandes apparaîtront ici pour être suivies.")
    return [demande for demande in demandes
            if recherche in f"{demande.statut} {demande.motif or ''}".casefold()]


def _creer_demande(
    session: Session, utilisateur_id: UUID, valeurs: dict[str, object | None]
) -> DemandeConge:
    """Crée une demande soumise via le service RH."""
    debut, fin = valeurs.get("date_debut"), valeurs.get("date_fin")
    if not isinstance(debut, date) or not isinstance(fin, date):
        raise ValueError("Les dates de début et de fin sont obligatoires.")
    return services.creer_demande_conge(
        session, utilisateur_id, _uuid_requis(valeurs.get("employe_id"), "un employé de votre équipe"),
        str(valeurs.get("type_conge_id") or ""), debut, fin,
        str(valeurs.get("motif") or "") or None,
    )


def _modifier_demande(
    session: Session, utilisateur_id: UUID, identifiant: UUID,
    valeurs: dict[str, object | None],
) -> DemandeConge:
    """Modifie le détail d'une demande soumise via le service RH."""
    debut, fin = valeurs.get("date_debut"), valeurs.get("date_fin")
    if not isinstance(debut, date) or not isinstance(fin, date):
        raise ValueError("Les dates de début et de fin sont obligatoires.")
    return services.modifier_demande_conge(
        session, utilisateur_id, identifiant,
        _uuid_requis(valeurs.get("employe_id"), "un employé de votre équipe"),
        str(valeurs.get("type_conge_id") or ""), debut, fin,
        str(valeurs.get("motif") or "") or None,
    )


def _afficher_departements(session: Session, utilisateur_id: UUID) -> None:
    """Affiche le CRUD réutilisable des départements."""
    afficher_crud(
        session, Departement, "rh", utilisateur_id, "Départements",
        service_creer=_creer_departement, service_modifier=_modifier_departement,
        service_lister=_lister_departements, suppression_autorisee=False,
    )


def _afficher_employes(session: Session, utilisateur_id: UUID) -> None:
    """Affiche le CRUD réutilisable des fiches employés."""
    departements = services.lister_departements(session, utilisateur_id)
    options = [(departement.id, departement.nom) for departement in departements]
    afficher_crud(
        session, Employe, "rh", utilisateur_id, "Employés",
        service_creer=_creer_employe, service_modifier=_modifier_employe,
        service_lister=_lister_employes, filtre_colonne="departement_id",
        filtre_options=options, suppression_autorisee=False,
    )


def _afficher_conges(session: Session, utilisateur_id: UUID) -> None:
    """Affiche le CRUD des demandes, les décisions et le solde calculé."""
    afficher_crud(
        session, DemandeConge, "rh", utilisateur_id, "Demandes de congé",
        service_creer=_creer_demande, service_modifier=_modifier_demande,
        service_lister=_lister_demandes, suppression_autorisee=False,
    )
    demandes = services.lister_demandes_conge(session, utilisateur_id)
    en_attente = [demande for demande in demandes if demande.statut == "soumise"]
    if en_attente and a_permission(session, utilisateur_id, "rh", "modifier"):
        st.markdown("#### Valider ou refuser une demande de l'équipe")
        selection = st.selectbox(
            "Demande soumise", en_attente,
            format_func=lambda demande: f"{demande.date_debut} → {demande.date_fin} · {demande.motif or 'sans motif'}",
        )
        col_valider, col_refuser = st.columns(2)
        with col_valider:
            if st.button("Approuver", key=f"rh_approuver_{selection.id}"):
                try:
                    services.traiter_demande_conge(session, utilisateur_id, selection.id, True)
                    st.success("Demande approuvée.")
                    notifier_action("Demande de congé approuvée.")
                except (ValueError, PermissionError) as erreur:
                    st.error(str(erreur))
        with col_refuser:
            if st.button("Refuser", key=f"rh_refuser_{selection.id}"):
                try:
                    services.traiter_demande_conge(session, utilisateur_id, selection.id, False)
                    st.success("Demande refusée.")
                    notifier_action("Demande de congé refusée.")
                except (ValueError, PermissionError) as erreur:
                    st.error(str(erreur))

    types = services.lister_types_conge(session, utilisateur_id)
    employes = [employe for employe in services.lister_employes(session, utilisateur_id)
                if employe.actif]
    if types and employes:
        st.markdown("#### Solde annuel calculé")
        with st.form("rh_solde_conge_form"):
            employe = st.selectbox("Employé", employes,
                                   format_func=lambda element: f"{element.prenom} {element.nom}")
            type_absence = st.selectbox("Type de congé", types,
                                        format_func=lambda element: str(element["libelle"]))
            annee = int(st.number_input("Année", min_value=2000, max_value=2200,
                                        value=date.today().year, step=1))
            calculer = st.form_submit_button("Calculer le solde")
        if calculer:
            try:
                solde = services.calculer_solde_conge(
                    session, utilisateur_id, employe.id, str(type_absence["code"]), annee
                )
                st.info(
                    f"Allocation : {solde.jours_alloues} j · Jours approuvés consommés : "
                    f"{solde.jours_pris} j · Solde : {solde.solde} j"
                    + (" (type non déduit du solde)" if not solde.deduit_du_solde else "")
                )
                afficher_barre_progression(
                    "Solde restant", float(max(solde.solde, Decimal("0"))),
                    float(solde.jours_alloues),
                )
            except (ValueError, PermissionError) as erreur:
                st.error(str(erreur))

        st.markdown("#### Définir une allocation annuelle")
        with st.form("rh_allocation_conge_form"):
            employe_allocation = st.selectbox(
                "Employé pour l'allocation", employes,
                format_func=lambda element: f"{element.prenom} {element.nom}",
                key="rh_allocation_employe",
            )
            type_allocation = st.selectbox("Type à allouer", types,
                                           format_func=lambda element: str(element["libelle"]),
                                           key="rh_allocation_type")
            annee_allocation = int(st.number_input("Année d'allocation", min_value=2000,
                                                   max_value=2200, value=date.today().year,
                                                   step=1, key="rh_allocation_annee"))
            jours = Decimal(str(st.number_input("Jours alloués", min_value=0.0,
                                                value=25.0, step=0.5, key="rh_allocation_jours")))
            allouer = st.form_submit_button("Enregistrer l'allocation")
        if allouer:
            try:
                services.definir_allocation_conge(
                    session, utilisateur_id, employe_allocation.id,
                    str(type_allocation["code"]), annee_allocation, jours,
                )
                st.success("Allocation enregistrée.")
                notifier_action("Allocation de congés enregistrée.")
            except (ValueError, PermissionError) as erreur:
                st.error(str(erreur))

    if a_permission(session, utilisateur_id, "rh", "creer"):
        with st.expander("Ajouter un type de congé"):
            with st.form("rh_creer_type_conge"):
                code = st.text_input("Code")
                libelle = st.text_input("Libellé")
                deduit = st.checkbox("Déduit du solde annuel", value=True)
                soumettre = st.form_submit_button("Créer le type")
            if soumettre:
                try:
                    services.creer_type_conge(session, utilisateur_id, code, libelle, deduit)
                    st.success("Type de congé créé.")
                    notifier_action("Type de congé créé.")
                except (ValueError, PermissionError) as erreur:
                    st.error(str(erreur))

    st.caption("Le solde = jours alloués − jours calendaires des demandes approuvées qui sont déduites du solde.")


def afficher_rh(session: Session, utilisateur_id: UUID, menu_id: str) -> None:
    """Route vers l'écran RH déclaré dans le manifeste."""
    if menu_id == "departements":
        _afficher_departements(session, utilisateur_id)
    elif menu_id == "employes":
        _afficher_employes(session, utilisateur_id)
    elif menu_id == "conges":
        _afficher_conges(session, utilisateur_id)
    else:
        st.error("Écran RH inconnu.")
