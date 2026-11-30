"""Écrans CRM, CRUD des opportunités et vue pipeline par étape."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

import streamlit as st
from sqlalchemy.orm import Session

from core.crud import afficher_crud
from modules.crm import services
from modules.crm.models import ActiviteCRM, Opportunite
from modules.noyau import services as services_noyau


def _uuid(valeur: object | None, nom: str) -> UUID:
    """Convertit une valeur de formulaire en UUID requis."""
    if isinstance(valeur, UUID):
        return valeur
    if valeur:
        return UUID(str(valeur))
    raise ValueError(f"Choisissez {nom}.")


def _lister_opportunites(
    session: Session, utilisateur_id: UUID, recherche: str, filtre: object | None
) -> list[object]:
    """Adapte la recherche CRUD à la liste CRM."""
    elements = services.lister_opportunites(session, utilisateur_id)
    return [element for element in elements
            if recherche in f"{element.titre} {element.etape}".casefold()]


def _creer_opportunite(
    session: Session, utilisateur_id: UUID, valeurs: dict[str, object | None]
) -> Opportunite:
    """Transmet les valeurs du formulaire générique au service CRM."""
    montant = valeurs.get("montant_estime")
    return services.creer_opportunite(
        session, utilisateur_id,
        str(valeurs.get("titre") or ""),
        _uuid(valeurs.get("contact_id"), "un client"),
        _uuid(valeurs.get("responsable_id"), "un responsable actif"),
        str(valeurs.get("etape") or "nouvelle"),
        int(valeurs.get("probabilite") or 0),
        montant if isinstance(montant, Decimal) else None,
        valeurs.get("date_cloture_prevue") if isinstance(valeurs.get("date_cloture_prevue"), date) else None,
        str(valeurs.get("motif_perte") or "") or None,
    )


def _modifier_opportunite(
    session: Session, utilisateur_id: UUID, identifiant: UUID,
    valeurs: dict[str, object | None],
) -> Opportunite:
    """Transmet les modifications au service qui applique les règles d'étape."""
    montant = valeurs.get("montant_estime")
    date_prevue = valeurs.get("date_cloture_prevue")
    return services.modifier_opportunite(
        session, utilisateur_id, identifiant,
        str(valeurs.get("titre") or ""),
        _uuid(valeurs.get("contact_id"), "un client"),
        _uuid(valeurs.get("responsable_id"), "un responsable actif"),
        str(valeurs.get("etape") or "nouvelle"),
        int(valeurs.get("probabilite") or 0),
        montant if isinstance(montant, Decimal) else None,
        date_prevue if isinstance(date_prevue, date) else None,
        str(valeurs.get("motif_perte") or "") or None,
    )


def _lister_activites(
    session: Session, utilisateur_id: UUID, recherche: str, filtre: object | None
) -> list[object]:
    """Adapte la recherche CRUD à la liste des activités."""
    elements = services.lister_activites(session, utilisateur_id)
    return [element for element in elements
            if recherche in f"{element.type} {element.sujet}".casefold()]


def _creer_activite(
    session: Session, utilisateur_id: UUID, valeurs: dict[str, object | None]
) -> ActiviteCRM:
    """Transmet la création d'activité au service CRM."""
    echeance = valeurs.get("echeance")
    return services.creer_activite(
        session, utilisateur_id, str(valeurs.get("type") or ""),
        str(valeurs.get("sujet") or ""), _uuid(valeurs.get("opportunite_id"), "une opportunité"),
        _uuid(valeurs.get("responsable_id"), "un responsable actif"),
        echeance if isinstance(echeance, datetime) else None,
        bool(valeurs.get("terminee")),
    )


def _modifier_activite(
    session: Session, utilisateur_id: UUID, identifiant: UUID,
    valeurs: dict[str, object | None],
) -> ActiviteCRM:
    """Transmet les modifications d'activité au service CRM."""
    echeance = valeurs.get("echeance")
    return services.modifier_activite(
        session, utilisateur_id, identifiant, str(valeurs.get("type") or ""),
        str(valeurs.get("sujet") or ""), _uuid(valeurs.get("opportunite_id"), "une opportunité"),
        _uuid(valeurs.get("responsable_id"), "un responsable actif"),
        echeance if isinstance(echeance, datetime) else None, bool(valeurs.get("terminee")),
    )


def _afficher_opportunites(session: Session, utilisateur_id: UUID) -> None:
    """Affiche les étapes du pipeline et le CRUD des opportunités."""
    opportunites = services.lister_opportunites(session, utilisateur_id)
    contacts = services_noyau.lister_contacts(
        session, utilisateur_id, type_contact="client", actifs_seulement=False
    )
    noms_contacts = {contact.id: contact.nom for contact in contacts}
    st.markdown("#### Pipeline par étape")
    colonnes = st.columns(3)
    etapes_affichees = (
        ("nouvelle", "Nouvelles"), ("qualification", "Qualification"),
        ("proposition", "Proposition"), ("negociation", "Négociation"),
        ("gagnee", "Gagnées"), ("perdue", "Perdues"),
    )
    for index, (code, libelle) in enumerate(etapes_affichees):
        with colonnes[index % len(colonnes)]:
            groupe = [element for element in opportunites if element.etape == code]
            st.markdown(f"**{libelle} · {len(groupe)}**")
            st.dataframe(
                [
                    {"Opportunité": element.titre,
                     "Client": noms_contacts.get(element.contact_id, str(element.contact_id)),
                     "Probabilité %": element.probabilite,
                     "Montant estimé": element.montant_estime,
                     "Motif de perte": element.motif_perte if code == "perdue" else ""}
                    for element in groupe
                ], use_container_width=True, hide_index=True,
            )

    afficher_crud(
        session, Opportunite, "crm", utilisateur_id, "Gestion des opportunités",
        service_creer=_creer_opportunite, service_modifier=_modifier_opportunite,
        service_lister=_lister_opportunites,
        service_supprimer=services.supprimer_opportunite,
    )

    ouvertes = [element for element in opportunites if element.etape not in {"gagnee", "perdue"}]
    produits = [produit for produit in services_noyau.lister_produits(session, utilisateur_id)
                if produit.actif]
    if ouvertes and produits:
        st.markdown("#### Gagner une opportunité et préparer le devis")
        with st.form("crm_gagner_opportunite"):
            opportunite = st.selectbox("Opportunité ouverte", ouvertes,
                                       format_func=lambda element: f"{element.titre} — {noms_contacts.get(element.contact_id, '')}")
            produit = st.selectbox("Produit du devis", produits,
                                   format_func=lambda element: f"{element.reference} — {element.nom}")
            quantite = Decimal(str(st.number_input("Quantité", min_value=0.001,
                                                   value=1.0, step=1.0, format="%.3f")))
            remise = Decimal(str(st.number_input("Remise %", min_value=0.0, max_value=100.0,
                                                 value=0.0, step=1.0)))
            soumettre = st.form_submit_button("Marquer gagnée et créer un devis brouillon")
        if soumettre:
            try:
                resultat, devis = services.gagner_opportunite_avec_devis(
                    session, utilisateur_id, opportunite.id, produit.id, quantite, remise
                )
                st.success(f"Opportunité gagnée; devis {devis.numero} créé en brouillon.")
            except (ValueError, PermissionError) as erreur:
                st.error(str(erreur))


def _afficher_activites(session: Session, utilisateur_id: UUID) -> None:
    """Affiche le CRUD réutilisable de suivi des activités commerciales."""
    afficher_crud(
        session, ActiviteCRM, "crm", utilisateur_id, "Activités CRM",
        service_creer=_creer_activite, service_modifier=_modifier_activite,
        service_lister=_lister_activites, service_supprimer=services.supprimer_activite,
    )


def afficher_crm(session: Session, utilisateur_id: UUID, menu_id: str) -> None:
    """Route vers l'écran CRM demandé dans le manifeste."""
    if menu_id == "opportunites":
        _afficher_opportunites(session, utilisateur_id)
    elif menu_id == "activites":
        _afficher_activites(session, utilisateur_id)
    else:
        st.error("Écran CRM inconnu.")
