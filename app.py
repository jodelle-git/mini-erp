"""Point d'entrée Streamlit : accueil, navigation et affichage des modules."""

from __future__ import annotations

import os
from datetime import date, timedelta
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
    afficher_selecteur_theme,
    afficher_barre_superieure,
    afficher_carte_kpi,
    afficher_etat_vide,
    afficher_ligne_a_faire,
    afficher_entete_page,
    afficher_icone_application,
    afficher_indicateur_etapes,
    masquer_barre_laterale,
    obtenir_theme_utilisateur,
    formater_fcfa_compact,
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
                code_saisi = st.text_input(
                    "Identifiant de l'entreprise",
                    value="techdistrib",
                    key="connexion_entreprise",
                    help="Pour l'espace de démonstration : techdistrib",
                )
                code_entreprise = code_saisi.strip().lower()
                identifiant = st.text_input("Nom d'utilisateur ou email")
                mot_de_passe = st.text_input("Mot de passe", type="password")
                soumettre = st.form_submit_button("Se connecter", type="primary", use_container_width=True)
    if soumettre:
        if code_entreprise not in {e.identifiant for e in entreprises}:
            st.error("Identifiants invalides ou compte désactivé.")
            return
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
        '<h1><span class="phr-logo" style="width:54px;height:54px;font-size:1.9rem;border-radius:15px;margin-right:.9rem;vertical-align:middle;border:2px solid rgba(255,255,255,.35)">P</span>Phronesis</h1>'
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
    demo = [e for e in entreprises if e.identifiant == "techdistrib"]
    if demo:
        st.caption("Espace de démonstration : " + demo[0].nom)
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
        '<footer class="phr-public-footer">Phronesis · ERP modulaire pour les PME africaines'
        "</footer>",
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


def _taches_a_faire(session: Any, utilisateur_id: UUID) -> list[dict[str, str]]:
    """Construit les actions visibles à partir des permissions et services disponibles."""
    taches: list[dict[str, str]] = []
    aujourdhui = date.today()
    roles = roles_utilisateur(session, utilisateur_id)
    if roles.intersection({"comptable", "admin", "direction"}) and a_permission(session, utilisateur_id, "facturation", "lire"):
        try:
            from modules.facturation.services import lister_factures

            en_retard = [etat for etat in lister_factures(session, utilisateur_id) if etat.en_retard]
            if en_retard:
                numeros = ", ".join(etat.facture.numero for etat in en_retard[:3])
                taches.append({"titre": "Factures à relancer", "detail": f"{len(en_retard)} en retard · {numeros}",
                               "module": "facturation", "menu": "factures", "icone": "receipt_long"})
        except (PermissionError, ValueError):
            pass

    if roles.intersection({"magasinier", "acheteur", "admin", "direction"}) and a_permission(session, utilisateur_id, "stocks", "lire"):
        try:
            from modules.stocks.services import lister_entrepots, niveaux_entrepot

            niveaux = [niveau for entrepot in lister_entrepots(session, utilisateur_id)
                       for niveau in niveaux_entrepot(session, utilisateur_id, entrepot.id)
                       if niveau.sous_seuil]
            if niveaux:
                details = ", ".join(niveau.reference for niveau in niveaux[:4])
                taches.append({"titre": "Stocks sous le seuil", "detail": f"{len(niveaux)} produit(s) · {details}",
                               "module": "stocks", "menu": "alertes", "icone": "inventory_2"})
        except (PermissionError, ValueError):
            pass

    if roles.intersection({"manager_rh", "admin"}) and a_permission(session, utilisateur_id, "rh", "modifier"):
        try:
            from modules.rh.services import lister_demandes_conge

            demandes = [demande for demande in lister_demandes_conge(session, utilisateur_id)
                        if demande.statut == "soumise"]
            if demandes:
                prochaines = ", ".join(demande.date_debut.strftime("%d/%m") for demande in demandes[:3])
                taches.append({"titre": "Congés à valider", "detail": f"{len(demandes)} demande(s) en attente · {prochaines}",
                               "module": "rh", "menu": "conges", "icone": "event_available"})
        except (PermissionError, ValueError):
            pass

    if roles.intersection({"vendeur", "admin", "direction"}) and a_permission(session, utilisateur_id, "crm", "lire"):
        try:
            from modules.crm.services import lister_activites, lister_opportunites

            activites_retard = [activite for activite in lister_activites(session, utilisateur_id)
                                if not activite.terminee and activite.echeance is not None
                                and activite.echeance.date() <= aujourdhui]
            opportunites = lister_opportunites(session, utilisateur_id)
            clotures_a_suivre = [opportunite for opportunite in opportunites
                                 if opportunite.etape not in {"gagnee", "perdue"}
                                 and opportunite.date_cloture_prevue is not None
                                 and opportunite.date_cloture_prevue <= aujourdhui]
            relances = len(activites_retard) + len(clotures_a_suivre)
            if relances:
                noms = [activite.sujet for activite in activites_retard[:2]]
                noms += [opportunite.titre for opportunite in clotures_a_suivre[:2]]
                taches.append({"titre": "Opportunités à relancer", "detail": f"{relances} suivi(s) à faire · {', '.join(noms)}",
                               "module": "crm", "menu": "activites", "icone": "support_agent"})
        except (PermissionError, ValueError):
            pass

    if roles.intersection({"vendeur", "admin", "direction"}) and a_permission(session, utilisateur_id, "ventes", "lire"):
        try:
            from modules.ventes.services import lister_devis

            devis_brouillon = [devis for devis in lister_devis(session, utilisateur_id)
                               if devis.statut == "brouillon"]
            if devis_brouillon:
                taches.append({"titre": "Devis à finaliser", "detail": f"{len(devis_brouillon)} devis en brouillon",
                               "module": "ventes", "menu": "devis", "icone": "request_quote"})
        except (PermissionError, ValueError):
            pass
    return taches


@st.cache_data(ttl=300, show_spinner=False)
def _indicateurs_accueil(
    identifiant_entreprise: str, utilisateur_id: int, jour: date
) -> dict[str, Any]:
    """Calcule les indicateurs de l'accueil une fois toutes les 5 minutes."""
    debut_mois = jour.replace(day=1)
    resultat: dict[str, Any] = {
        "ca": None, "commandes": None, "sous_seuil": None,
        "tendances_ca": [], "tendances_commandes": [], "factures_retard": None,
    }
    with creer_session_entreprise(identifiant_entreprise) as session:
        try:
            from modules.analytics.services import construire_tableau

            tableau = construire_tableau(session, utilisateur_id, debut_mois, jour)
            resultat["ca"] = tableau.kpi["ca"]
            resultat["commandes"] = tableau.kpi["commandes"]
            resultat["sous_seuil"] = len(
                {ligne["produit_id"] for ligne in tableau.stocks if ligne["sous_seuil"]}
            )
            mois_index = jour.year * 12 + jour.month - 1
            for decalage in range(5, -1, -1):
                index = mois_index - decalage
                debut = date(index // 12, index % 12 + 1, 1)
                prochain_index = index + 1
                fin = date(prochain_index // 12, prochain_index % 12 + 1, 1) - timedelta(days=1)
                stats_mois = construire_tableau(session, utilisateur_id, debut, min(fin, jour))
                resultat["tendances_ca"].append(float(stats_mois.kpi["ca"]))
                resultat["tendances_commandes"].append(float(stats_mois.kpi["commandes"]))
        except (ValueError, PermissionError):
            resultat["tendances_ca"], resultat["tendances_commandes"] = [], []
            resultat["ca"] = resultat["commandes"] = resultat["sous_seuil"] = None
        if a_permission(session, utilisateur_id, "facturation", "lire"):
            from modules.facturation.services import lister_factures

            resultat["factures_retard"] = sum(
                etat.en_retard for etat in lister_factures(session, utilisateur_id)
            )
    return resultat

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
    identifiant_entreprise = st.session_state.get("entreprise_id")
    indicateurs = _indicateurs_accueil(str(identifiant_entreprise), utilisateur.id, aujourdhui)
    ca = indicateurs["ca"]
    commandes = indicateurs["commandes"]
    sous_seuil = indicateurs["sous_seuil"]
    tendances_ca = indicateurs["tendances_ca"]
    tendances_commandes = indicateurs["tendances_commandes"]
    factures_retard = indicateurs["factures_retard"]
    
    st.markdown("#### Indicateurs du mois")
    cartes = st.columns(4)
    variation_ca = ((tendances_ca[-1] - tendances_ca[-2]) / abs(tendances_ca[-2]) * 100
                    if len(tendances_ca) > 1 and tendances_ca[-2] else None)
    variation_commandes = ((tendances_commandes[-1] - tendances_commandes[-2]) /
                           abs(tendances_commandes[-2]) * 100
                           if len(tendances_commandes) > 1 and tendances_commandes[-2] else None)
    with cartes[0]:
        afficher_carte_kpi("Chiffre d’affaires du mois", "n/a" if ca is None else formater_fcfa_compact(ca),
                           tendances_ca, variation_ca)
    with cartes[1]:
        afficher_carte_kpi("Commandes du mois", "n/a" if commandes is None else commandes,
                           tendances_commandes, variation_commandes)
    with cartes[2]:
        afficher_carte_kpi("Factures en retard", "n/a" if factures_retard is None else factures_retard)
    with cartes[3]:
        afficher_carte_kpi("Produits sous le seuil", "n/a" if sous_seuil is None else sous_seuil)

    st.markdown("#### À faire aujourd’hui")
    taches = _taches_a_faire(session, utilisateur.id)
    if taches:
        for index, tache in enumerate(taches):
            afficher_ligne_a_faire(tache["titre"], tache["detail"], tache["module"],
                                   tache["menu"], tache["icone"], f"tache_accueil_{index}")
    else:
        afficher_etat_vide("task_alt", "Tout est à jour", "Aucune relance ni validation ne vous attend aujourd’hui.")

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
    prenoms_auteurs: dict[UUID, str] = {}
    if a_permission(session, utilisateur.id, "noyau", "lire"):
        try:
            from modules.rh.services import prenoms_utilisateurs

            comptes_auteurs = {activite["acteur_id"] for activite in activites
                               if isinstance(activite.get("acteur_id"), UUID)}
            prenoms_auteurs = prenoms_utilisateurs(session, utilisateur.id, comptes_auteurs)
        except PermissionError:
            pass
    if not activites:
        st.info("Aucune activité enregistrée.")
    for activite in activites:
        date_heure = activite["horodatage"]
        date_affichee = date_heure.strftime("%d/%m/%Y %H:%M") if hasattr(date_heure, "strftime") else str(date_heure)
        details = activite.get("details", {})
        details = details if isinstance(details, dict) else {}
        action_brute = str(activite["action"])
        acteur_id = activite.get("acteur_id")
        acteur = prenoms_auteurs.get(acteur_id, str(activite["acteur"])) if isinstance(acteur_id, UUID) else str(activite["acteur"])
        numero = details.get("numero")
        if action_brute == "confirmer" and numero:
            phrase = f"{acteur} a confirmé la commande {numero}"
        elif action_brute in {"valider", "valider_facture"}:
            phrase = f"{acteur} a validé {str(activite['entite']).casefold()}"
        elif action_brute in {"creer", "creation", "creer_opportunite"}:
            phrase = f"{acteur} a créé {str(activite['entite']).casefold()}"
        elif action_brute.startswith("modifier"):
            phrase = f"{acteur} a modifié {str(activite['entite']).casefold()}"
        else:
            phrase = f"{acteur} · {str(activite['module']).capitalize()} · {action_brute.replace('_', ' ')} · {str(activite['entite']).casefold()}"
        st.markdown(f"`{date_affichee}` · {phrase}")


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
    route = st.session_state.get("route_a_ouvrir")
    if isinstance(route, dict) and route.get("module") == module.id:
        st.session_state[f"menu_{module.id}"] = route.get("menu")
        st.session_state.pop("route_a_ouvrir", None)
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
    appliquer_style(obtenir_theme_utilisateur(st.session_state.get("utilisateur_id")))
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
        afficher_selecteur_theme(utilisateur.id)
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
