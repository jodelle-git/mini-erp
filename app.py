"""Point d'entrée Streamlit et navigation construite depuis les manifestes."""

from __future__ import annotations

import streamlit as st

from core.auth import (
    authentifier,
    fermer_session_utilisateur,
    obtenir_utilisateur_connecte,
    ouvrir_session_utilisateur,
)
from core.database import SessionLocale, creer_tables, moteur
from core.permissions import ROLES_AUTORISES, roles_utilisateur
from core.registry import charger_registre, modules_autorises


@st.cache_resource
def _initialiser_schema() -> None:
    """Crée le schéma une fois par processus Streamlit."""
    creer_tables(moteur)


def _afficher_connexion() -> None:
    """Affiche et traite le formulaire de connexion."""
    st.title("Phronesis")
    st.caption("ERP modulaire")
    st.subheader("Connexion")
    with st.form("formulaire_connexion"):
        identifiant = st.text_input("Nom d'utilisateur ou email")
        mot_de_passe = st.text_input("Mot de passe", type="password")
        soumettre = st.form_submit_button("Se connecter")
    if soumettre:
        with SessionLocale() as session:
            utilisateur = authentifier(session, identifiant, mot_de_passe)
        if utilisateur is None:
            st.error("Identifiants invalides ou compte désactivé.")
            return
        ouvrir_session_utilisateur(st.session_state, utilisateur)
        st.rerun()


def main() -> None:
    """Initialise le schéma et affiche uniquement la navigation autorisée."""
    st.set_page_config(page_title="Phronesis", page_icon="📊", layout="wide")
    _initialiser_schema()
    with SessionLocale() as session:
        utilisateur = obtenir_utilisateur_connecte(session, st.session_state)
        if utilisateur is None:
            _afficher_connexion()
            return

        registre = charger_registre()
        autorises = modules_autorises(session, utilisateur.id, registre)
        st.sidebar.title("Phronesis")
        st.sidebar.caption("ERP modulaire")
        st.sidebar.caption(f"Connecté : {utilisateur.nom_utilisateur}")
        roles = roles_utilisateur(session, utilisateur.id)
        noms_roles = [ROLES_AUTORISES.get(role, role) for role in sorted(roles)]
        st.sidebar.caption("Rôle(s) : " + (", ".join(noms_roles) if noms_roles else "aucun"))

        if st.sidebar.button("Se déconnecter"):
            fermer_session_utilisateur(st.session_state)
            st.rerun()
        if not autorises:
            st.warning("Aucun module ne vous est actuellement accessible.")
            return

        modules_par_id = {element.id: element for element in autorises}
        module_id = st.sidebar.selectbox(
            "Module",
            list(modules_par_id),
            format_func=lambda identifiant: f"{modules_par_id[identifiant].icone} {modules_par_id[identifiant].nom}",
            key="module_selectionne",
        )
        module = modules_par_id[module_id]
        menus_par_id = {element.id: element for element in module.menus}
        menu_id = st.sidebar.radio(
            "Navigation",
            list(menus_par_id),
            format_func=lambda identifiant: menus_par_id[identifiant].libelle,
            key=f"menu_{module.id}",
        )
        menu = menus_par_id[menu_id]
        st.title("Phronesis")
        st.caption("ERP modulaire")
        st.header(f"{module.icone} {module.nom}")
        st.subheader(menu.libelle)
        if module.id == "noyau":
            from modules.noyau.views import afficher_noyau

            afficher_noyau(session, utilisateur.id, menu.id)
        elif module.id == "stocks":
            from modules.stocks.views import afficher_stocks

            afficher_stocks(session, utilisateur.id, menu.id)
        elif module.id == "ventes":
            from modules.ventes.views import afficher_ventes

            afficher_ventes(session, utilisateur.id, menu.id)
        elif module.id == "facturation":
            from modules.facturation.views import afficher_facturation

            afficher_facturation(session, utilisateur.id, menu.id)
        elif module.id == "achats":
            from modules.achats.views import afficher_achats

            afficher_achats(session, utilisateur.id, menu.id)
        elif module.id == "crm":
            from modules.crm.views import afficher_crm

            afficher_crm(session, utilisateur.id, menu.id)
        elif module.id == "rh":
            from modules.rh.views import afficher_rh

            afficher_rh(session, utilisateur.id, menu.id)
        elif module.id == "analytics":
            from modules.analytics.views import afficher_analytics

            afficher_analytics(session, utilisateur.id, menu.id)
        else:
            st.info("Cette entrée de navigation est déclarée dans le manifeste du module.")


if __name__ == "__main__":
    main()
