"""Point d'entrée Streamlit : accueil, navigation et affichage des modules."""

from __future__ import annotations

import os
from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

import streamlit as st

from core.audit import lister_activites_recentes
from core.auth import (
    authentifier,
    fermer_session_utilisateur,
    obtenir_utilisateur_connecte,
    ouvrir_session_utilisateur,
)
from core.database import SessionLocale
from core.permissions import ROLES_AUTORISES, a_permission, roles_utilisateur
from core.registry import ManifesteModule, charger_registre, modules_autorises
from core.setup import creer_premiere_entreprise, obtenir_entreprise
from core.tenancy import (
    EntrepriseRegistre,
    creer_session_entreprise,
    creer_tables_registre,
    lister_entreprises,
    obtenir_entreprise_registre,
)
from core.ui import (
    DESCRIPTIONS_ACCUEIL_PUBLIC,
    DESCRIPTIONS_MODULES,
    appliquer_style,
    afficher_carte_fcfa,
    afficher_barre_superieure,
    afficher_entete_page,
    afficher_icone_application,
    afficher_indicateur_etapes,
    masquer_barre_laterale,
)


@st.cache_resource
def _initialiser_schema() -> None:
    """Crée le registre global et migre l'entreprise mono-espace existante."""
    creer_tables_registre()


def _afficher_connexion(entreprises: tuple[EntrepriseRegistre, ...]) -> None:
    """Affiche et traite le formulaire de connexion."""
    if not entreprises:
        st.info("Aucune entreprise n'est encore configurée. Créez votre entreprise pour commencer.")
        return
    afficher_entete_page(
        "lock", "Connexion", "Phronesis / Accès", action=_action_retour_accueil_public
    )
    _, centre, _ = st.columns([1, 2, 1])
    with centre:
        with st.container(border=True):
            st.markdown("#### Reprenez votre activité")
            with st.form("formulaire_connexion"):
                codes = [entreprise.identifiant for entreprise in entreprises]
                code_entreprise = st.selectbox(
                    "Entreprise", codes,
                    format_func=lambda code: next(e.nom for e in entreprises if e.identifiant == code),
                    key="connexion_entreprise",
                )
                identifiant = st.text_input("Nom d'utilisateur ou email")
                mot_de_passe = st.text_input("Mot de passe", type="password")
                soumettre = st.form_submit_button("Se connecter", type="primary", use_container_width=True)
    if soumettre:
        with creer_session_entreprise(code_entreprise) as session:
            utilisateur = authentifier(session, identifiant, mot_de_passe)
        if utilisateur is None:
            st.error("Identifiants invalides ou compte désactivé.")
            return
        st.session_state["entreprise_id"] = code_entreprise
        ouvrir_session_utilisateur(st.session_state, utilisateur)
        st.session_state["page_active"] = "accueil"
        st.session_state.pop("vue_publique", None)
        st.rerun()


def _afficher_accueil_public(entreprises: tuple[EntrepriseRegistre, ...]) -> None:
    """Présente l'accueil public et ses parcours avant authentification."""
    masquer_barre_laterale()
    st.markdown(
        '<section class="phr-welcome"><div class="phr-welcome-copy">'
        '<h1>Phronesis</h1>'
        '<div class="phr-slogan">Pilotez toute votre entreprise depuis un seul outil.</div>'
        '<p>Ventes, achats, stocks, facturation, CRM, ressources humaines et analyses : '
        'des modules connectés autour des mêmes données, pour décider vite et sans ressaisie.</p>'
        '</div><aside class="phr-welcome-facts">'
        '<div class="phr-welcome-fact">8 modules intégrés</div>'
        '<div class="phr-welcome-fact">7 flux automatisés</div>'
        "<div class=\"phr-welcome-fact\">Droits d'accès par rôle</div>"
        '</aside></section>',
        unsafe_allow_html=True,
    )
    st.markdown("### Tout ce dont votre entreprise a besoin")
    if entreprises:
        st.caption("Espaces disponibles : " + " · ".join(e.nom for e in entreprises))
    modules = tuple(charger_registre().values())
    colonnes = st.columns(4)
    for index, module in enumerate(modules):
        with colonnes[index % len(colonnes)]:
            with st.container(border=True):
                afficher_icone_application(module.icone)
                st.markdown(f'<div class="phr-app-name">{module.nom}</div>', unsafe_allow_html=True)
                st.markdown(
                    f'<div class="phr-app-description">{DESCRIPTIONS_ACCUEIL_PUBLIC.get(module.id, "")}</div>',
                    unsafe_allow_html=True,
                )

    st.markdown('<div class="phr-grid-actions-spacer"></div>', unsafe_allow_html=True)
    boutons = st.columns(3)
    if boutons[0].button("Se connecter", type="primary", use_container_width=True,
                         key="public_connecter"):
        st.session_state["vue_publique"] = "connexion"
        st.rerun()
    if boutons[1].button("Créer mon entreprise", use_container_width=True, key="public_creer"):
        st.session_state["assistant_etape"] = 1
        st.session_state["vue_publique"] = "assistant"
        st.rerun()
    if boutons[2].button("Découvrir la démo", use_container_width=True, key="public_demo"):
        entreprise_demo = obtenir_entreprise_registre("techdistrib")
        mot_de_passe = os.environ.get("ERP_DEMO_PASSWORD", "")
        if entreprise_demo is None:
            st.warning("L'espace de démonstration TechDistrib n'est pas encore enregistré.")
        elif not mot_de_passe:
            st.error("Définissez ERP_DEMO_PASSWORD et créez le compte de démonstration.")
        else:
            with creer_session_entreprise("techdistrib") as session:
                visiteur = authentifier(session, "visiteur", mot_de_passe)
                roles_visiteur = roles_utilisateur(session, visiteur.id) if visiteur else frozenset()
            if visiteur is None or roles_visiteur != frozenset({"direction"}):
                st.error("Compte visiteur absent ou mal configuré. Relancez scripts/seed_demo.py.")
            else:
                st.session_state["entreprise_id"] = "techdistrib"
                ouvrir_session_utilisateur(st.session_state, visiteur)
                st.session_state["page_active"] = "accueil"
                st.session_state.pop("vue_publique", None)
                st.rerun()

    st.markdown("### Opérationnel en trois étapes")
    etapes = st.columns(3)
    for colonne, titre, detail in zip(
        etapes,
        ("1. Créez votre entreprise", "2. Configurez vos accès", "3. Pilotez votre activité"),
        ("Identité et administrateur", "Rôles et modules par équipe",
         "Ventes, stocks, factures et résultats"),
    ):
        with colonne:
            with st.container(border=True):
                st.markdown(f"#### {titre}")
                st.write(detail)
    st.markdown(
        '<footer class="phr-public-footer">Phronesis · ERP modulaire · '
        "Projet de Système d'Information, ENSPY</footer>",
        unsafe_allow_html=True,
    )


def _afficher_assistant_entreprise() -> None:
    """Collecte les paramètres initiaux et connecte le premier administrateur."""
    masquer_barre_laterale()
    etape = int(st.session_state.get("assistant_etape", 1))
    afficher_entete_page(":material/business:", "Créer votre entreprise", "Phronesis / Première configuration")
    st.markdown("### Un espace de travail prêt à grandir avec votre activité")
    st.write("Quelques informations suffisent pour préparer votre environnement de gestion.")
    afficher_indicateur_etapes(etape)

    if etape == 1:
        with st.form("assistant_entreprise"):
            nom = st.text_input("Nom de l'entreprise", value=st.session_state.get("assistant_nom", ""))
            identifiant_court = st.text_input(
                "Identifiant court", value=st.session_state.get("assistant_identifiant_court", "")
            )
            ville = st.text_input("Ville", value=st.session_state.get("assistant_ville", ""))
            pays = st.text_input("Pays", value=st.session_state.get("assistant_pays", "Cameroun"))
            devise = st.text_input("Devise", value=st.session_state.get("assistant_devise", "FCFA"), max_chars=4)
            tva = st.number_input("TVA par défaut (%)", min_value=0.0, max_value=100.0,
                                  value=float(st.session_state.get("assistant_tva", 19.25)),
                                  step=0.25, format="%.2f")
            continuer = st.form_submit_button("Continuer vers l’administrateur", type="primary", use_container_width=True)
        if continuer:
            if not nom.strip() or not identifiant_court.strip() or not ville.strip() or not pays.strip():
                st.error("Renseignez le nom, l'identifiant court, la ville et le pays.")
            else:
                st.session_state.update({"assistant_nom": nom, "assistant_identifiant_court": identifiant_court,
                                         "assistant_ville": ville,
                                         "assistant_pays": pays, "assistant_devise": devise,
                                         "assistant_tva": tva, "assistant_etape": 2})
                st.rerun()
    elif etape == 2:
        with st.form("assistant_administrateur"):
            identifiant = st.text_input("Identifiant administrateur",
                                        value=st.session_state.get("assistant_identifiant", "admin"))
            mot_de_passe = st.text_input("Mot de passe", type="password")
            confirmer = st.text_input("Confirmer le mot de passe", type="password")
            precedent, suivant = st.columns(2)
            retour = precedent.form_submit_button("Retour à l’entreprise", use_container_width=True)
            continuer = suivant.form_submit_button("Continuer vers le démarrage", type="primary", use_container_width=True)
        if retour:
            st.session_state["assistant_etape"] = 1
            st.rerun()
        if continuer:
            if not identifiant.strip() or not mot_de_passe:
                st.error("Saisissez un identifiant et un mot de passe.")
            elif mot_de_passe != confirmer:
                st.error("Les mots de passe ne correspondent pas.")
            else:
                st.session_state.update({"assistant_identifiant": identifiant,
                                         "assistant_mot_de_passe": mot_de_passe,
                                         "assistant_etape": 3})
                st.rerun()
    else:
        st.markdown("#### Vérifiez les informations")
        st.write(f"**Entreprise :** {st.session_state.get('assistant_nom', '')}")
        st.write(f"**Identifiant court :** {st.session_state.get('assistant_identifiant_court', '')}")
        st.write(f"**Ville et pays :** {st.session_state.get('assistant_ville', '')}, {st.session_state.get('assistant_pays', '')}")
        st.write(f"**Administrateur :** {st.session_state.get('assistant_identifiant', 'admin')}")
        retour, demarrer = st.columns(2)
        if retour.button("Retour à l’administrateur", use_container_width=True):
            st.session_state["assistant_etape"] = 2
            st.rerun()
        if demarrer.button("Créer l’entreprise et démarrer", type="primary", use_container_width=True):
            try:
                entreprise_creee, administrateur = creer_premiere_entreprise(
                    st.session_state["assistant_nom"],
                    st.session_state["assistant_identifiant_court"],
                    st.session_state["assistant_ville"],
                    st.session_state["assistant_pays"],
                    st.session_state["assistant_devise"],
                    Decimal(str(st.session_state["assistant_tva"])),
                    st.session_state["assistant_identifiant"],
                    st.session_state["assistant_mot_de_passe"],
                )
                ouvrir_session_utilisateur(st.session_state, administrateur)
                st.session_state["entreprise_id"] = entreprise_creee.identifiant
                st.session_state["page_active"] = "accueil"
                st.session_state.pop("vue_publique", None)
                for cle in tuple(st.session_state):
                    if cle.startswith("assistant_"):
                        st.session_state.pop(cle, None)
                st.rerun()
            except ValueError as erreur:
                st.error(str(erreur))


def _afficher_accueil(
    session: Any, utilisateur: Any, modules: tuple[ManifesteModule, ...], nom_entreprise: str
) -> None:
    """Présente les modules autorisés, les indicateurs du mois et les activités récentes."""
    noms_roles = [ROLES_AUTORISES.get(role, role) for role in sorted(roles_utilisateur(session, utilisateur.id))]
    roles = ", ".join(noms_roles) if noms_roles else "Aucun rôle"
    nom_affichage = utilisateur.nom_utilisateur
    if a_permission(session, utilisateur.id, "rh", "lire"):
        try:
            from modules.rh.services import lister_employes

            employe = next(
                (element for element in lister_employes(session, utilisateur.id)
                 if element.utilisateur_id == utilisateur.id),
                None,
            )
            if employe is not None:
                nom_affichage = employe.prenom
        except (PermissionError, ValueError):
            pass
    afficher_entete_page("home", "Accueil", "Espace de travail")
    st.markdown(f"### Bonjour, {nom_affichage}")
    st.caption(f"{nom_entreprise} · {roles}")

    aujourdhui = date.today()
    debut_mois = aujourdhui.replace(day=1)
    try:
        from modules.analytics.services import construire_tableau

        tableau = construire_tableau(session, utilisateur.id, debut_mois, aujourdhui)
        ca = tableau.kpi["ca"]
        commandes = tableau.kpi["commandes"]
        sous_seuil = len({ligne["produit_id"] for ligne in tableau.stocks if ligne["sous_seuil"]})
    except (ValueError, PermissionError):
        ca, commandes, sous_seuil = None, None, None

    factures_retard: int | None = None
    if a_permission(session, utilisateur.id, "facturation", "lire"):
        from modules.facturation.services import lister_factures

        factures_retard = sum(etat.en_retard for etat in lister_factures(session, utilisateur.id))

    st.markdown("#### Indicateurs du mois")
    cartes = st.columns(4)
    if ca is None:
        cartes[0].metric("Chiffre d’affaires du mois", "n/a")
    else:
        with cartes[0]:
            afficher_carte_fcfa("Chiffre d’affaires du mois", ca)
    cartes[1].metric("Commandes du mois", commandes if commandes is not None else "n/a")
    cartes[2].metric("Factures en retard", factures_retard if factures_retard is not None else "n/a")
    cartes[3].metric("Produits sous le seuil", sous_seuil if sous_seuil is not None else "n/a")

    st.markdown("#### Applications")
    colonnes = st.columns(4)
    for index, module in enumerate(modules):
        with colonnes[index % len(colonnes)]:
            if st.button(
                module.nom,
                key=f"tuile_{module.id}",
                icon=f":material/{module.icone}:",
                use_container_width=True,
                help=DESCRIPTIONS_MODULES.get(module.id, "Ouvrir le module"),
            ):
                st.session_state["module_actif"] = module.id
                st.session_state["page_active"] = "module"
                st.rerun()

    st.markdown("#### Activités récentes")
    try:
        activites = lister_activites_recentes(session, utilisateur.id, 8)
    except PermissionError:
        activites = []
    if not activites:
        st.info("Aucune activité enregistrée.")
    for activite in activites:
        date_heure = activite["horodatage"]
        date_affichee = date_heure.strftime("%d/%m/%Y %H:%M") if hasattr(date_heure, "strftime") else str(date_heure)
        action = str(activite["action"]).replace("_", " ").capitalize()
        module = str(activite["module"]).capitalize()
        st.markdown(
            f"`{date_affichee}` · **{module}** · {action} · "
            f"{activite['entite']} · {activite['acteur']}"
        )


def _afficher_navigation(
    modules: tuple[ManifesteModule, ...], module_actif: str | None,
    roles: frozenset[str],
) -> tuple[str | None, str | None]:
    """Affiche uniquement les sous-pages du module sélectionné."""
    module_par_id = {module.id: module for module in modules}
    if module_actif not in module_par_id:
        return None, None
    module = module_par_id[module_actif]
    st.sidebar.markdown(f"### :material/{module.icone}: {module.nom}")
    st.sidebar.caption("Pages du module")
    menus = [menu for menu in module.menus
             if not (module.id == "noyau" and menu.id == "utilisateurs"
                     and "direction" in roles and "admin" not in roles)]
    menu_id = st.sidebar.radio(
        "Pages", [menu.id for menu in menus],
        format_func=lambda identifiant: next(menu.libelle for menu in menus if menu.id == identifiant),
        key=f"menu_{module.id}",
        label_visibility="collapsed",
    )
    return module.id, menu_id


def _afficher_module(session: Any, utilisateur_id: UUID, module_id: str, menu_id: str) -> None:
    """Appelle la vue du module après l'affichage de son en-tête commun."""
    modules_vues = {
        "noyau": ("modules.noyau.views", "afficher_noyau"),
        "stocks": ("modules.stocks.views", "afficher_stocks"),
        "ventes": ("modules.ventes.views", "afficher_ventes"),
        "facturation": ("modules.facturation.views", "afficher_facturation"),
        "achats": ("modules.achats.views", "afficher_achats"),
        "crm": ("modules.crm.views", "afficher_crm"),
        "rh": ("modules.rh.views", "afficher_rh"),
        "analytics": ("modules.analytics.views", "afficher_analytics"),
    }
    module_vue = modules_vues.get(module_id)
    if module_vue is None:
        st.info("Cette entrée de navigation est déclarée dans le manifeste du module.")
        return
    from importlib import import_module

    vue = getattr(import_module(module_vue[0]), module_vue[1])
    vue(session, utilisateur_id, menu_id)


def _action_retour_accueil_public(zone: Any) -> None:
    """Place le retour à l'accueil dans le panneau de contrôle de connexion."""
    with zone:
        if st.button("Retour à l'accueil", key="connexion_retour_accueil", icon=":material/arrow_back:"):
            st.session_state["vue_publique"] = "accueil"
            st.rerun()


def _action_retour_applications(zone: Any) -> None:
    """Place un accès au lanceur de modules dans le panneau de contrôle de page."""
    with zone:
        if st.button("Applications", key="action_retour_applications", icon=":material/apps:"):
            st.session_state["page_active"] = "accueil"
            st.rerun()


def main() -> None:
    """Initialise le schéma, affiche l'accueil et la navigation filtrée par droits."""
    st.set_page_config(page_title="Phronesis", page_icon="P", layout="wide", initial_sidebar_state="expanded")
    appliquer_style()
    _initialiser_schema()
    action = st.query_params.get("phronesis_action")
    if action == "logout":
        fermer_session_utilisateur(st.session_state)
        st.session_state["page_active"] = "accueil"
        st.session_state["vue_publique"] = "accueil"
    elif action == "home":
        st.session_state["page_active"] = "accueil"
    if action:
        try:
            del st.query_params["phronesis_action"]
        except KeyError:
            pass
        st.rerun()

    entreprises = lister_entreprises()
    vue_publique = st.session_state.get("vue_publique", "accueil")
    if vue_publique == "assistant":
        _afficher_assistant_entreprise()
        return
    if vue_publique == "connexion":
        masquer_barre_laterale()
        _afficher_connexion(entreprises)
        return

    identifiant_entreprise = st.session_state.get("entreprise_id")
    if not st.session_state.get("utilisateur_id") or not isinstance(identifiant_entreprise, str):
        masquer_barre_laterale()
        _afficher_accueil_public(entreprises)
        return
    if not any(element.identifiant == identifiant_entreprise for element in entreprises):
        fermer_session_utilisateur(st.session_state)
        st.session_state.pop("entreprise_id", None)
        masquer_barre_laterale()
        _afficher_accueil_public(entreprises)
        return

    with SessionLocale() as session:
        utilisateur = obtenir_utilisateur_connecte(session, st.session_state)
        if utilisateur is None:
            masquer_barre_laterale()
            _afficher_accueil_public(entreprises)
            return
        entreprise = obtenir_entreprise(session)
        if entreprise is None:
            fermer_session_utilisateur(st.session_state)
            st.session_state.pop("entreprise_id", None)
            st.warning("Les paramètres de cet espace sont incomplets.")
            return

        st.session_state["nom_utilisateur"] = utilisateur.nom_utilisateur
        afficher_barre_superieure(entreprise.nom, utilisateur.nom_utilisateur)
        registre = charger_registre()
        modules = modules_autorises(session, utilisateur.id, registre)
        if not modules:
            masquer_barre_laterale()
            afficher_entete_page("home", "Accueil", "Espace de travail")
            st.warning("Aucun module ne vous est actuellement accessible.")
            return
        module_actif = st.session_state.get("module_actif")
        if module_actif not in {module.id for module in modules}:
            module_actif = modules[0].id if modules else None
            st.session_state["module_actif"] = module_actif
        page_active = st.session_state.setdefault("page_active", "accueil")
        if page_active != "module":
            masquer_barre_laterale()
        roles = roles_utilisateur(session, utilisateur.id)
        module_choisi, menu_id = _afficher_navigation(modules, module_actif, roles)
        if page_active == "accueil" or module_choisi is None:
            _afficher_accueil(session, utilisateur, modules, entreprise.nom)
            return
        manifeste = registre[module_choisi]
        menu = next(item for item in manifeste.menus if item.id == menu_id)
        afficher_entete_page(
            manifeste.icone, menu.libelle,
            f"Accueil  /  {manifeste.nom}  /  {menu.libelle}",
            action=_action_retour_applications,
        )
        _afficher_module(session, utilisateur.id, module_choisi, menu_id or "")


if __name__ == "__main__":
    main()
