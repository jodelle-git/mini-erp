"""Composants visuels partagés de Phronesis."""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal
from html import escape

import streamlit as st
from streamlit.delta_generator import DeltaGenerator


PALETTE_GRAPHIQUES = ["#0F4C5C", "#397889", "#E0A458", "#739A9A", "#B7C7BE", "#8D7B68"]

DESCRIPTIONS_MODULES = {
    "noyau": "Contacts, produits et accès de l’entreprise.",
    "ventes": "Devis, commandes clients et livraisons.",
    "achats": "Demandes, fournisseurs et réceptions.",
    "stocks": "Niveaux, mouvements et alertes de stock.",
    "facturation": "Factures, paiements et échéances.",
    "crm": "Opportunités commerciales et activités.",
    "rh": "Équipes, employés et congés.",
    "analytics": "Indicateurs, graphiques et prévisions.",
}

DESCRIPTIONS_ACCUEIL_PUBLIC = {
    "noyau": "Contacts, produits et utilisateurs",
    "ventes": "Devis, commandes et livraisons",
    "achats": "Fournisseurs, commandes et réceptions",
    "stocks": "Niveaux, mouvements et alertes",
    "facturation": "Factures, paiements et relances",
    "crm": "Opportunités et suivi commercial",
    "rh": "Employés et congés",
    "analytics": "Indicateurs et prévisions",
}


def appliquer_style() -> None:
    """Applique les règles visuelles communes aux pages Streamlit."""
    st.markdown(
        """
        <style>
        :root { --phr-primary: #0F4C5C; --phr-sand: #E0A458; --phr-ink: #21333A;
                --phr-paper: #F7F5F0; --phr-border: #E7E2D8; }
        [data-testid="stAppViewContainer"] { background: var(--phr-paper); color: var(--phr-ink); }
        [data-testid="stAppViewContainer"] > .main .block-container { max-width: 1440px; padding-top: 1.4rem; }
        [data-testid="stSidebar"] { background: #0A3945; border-right: 1px solid #174E5A; }
        [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p,
        [data-testid="stSidebar"] label { color: #EAF0EF !important; }
        [data-testid="stSidebar"] [data-testid="stRadio"] label { color: #EAF0EF !important; }
        [data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked),
        [data-testid="stSidebar"] [role="radio"][aria-checked="true"] {
            background: #246879; border-left: 3px solid #E0A458; border-radius: 8px;
            padding: .45rem .6rem; color: #FFFFFF !important; }
        h1, h2, h3 { color: var(--phr-primary); letter-spacing: -0.025em; }
        [data-testid="stMetric"] { background: #FFFFFF; border: 1px solid var(--phr-border);
            border-radius: 14px; padding: 16px 18px; min-height: 112px;
            box-shadow: 0 2px 8px rgba(15,76,92,.045); }
        [data-testid="stMetricLabel"] { color: #53666A; }
        [data-testid="stMetricValue"] { color: var(--phr-primary); font-size: 1.35rem !important; line-height: 1.2; }
        [data-testid="stMetricValue"] div, [data-testid="stMetricValue"] span {
            font-size: 1.35rem !important; line-height: 1.2; }
        div.stButton > button { border-radius: 10px; border-color: #D8DED9; min-height: 2.7rem;
            transition: box-shadow .18s ease, transform .18s ease, border-color .18s ease; }
        div.stButton > button:has([data-testid="stIconMaterial"]) {
            height: 148px; display: flex; flex-direction: column; align-items: center;
            justify-content: center; gap: .55rem; text-align: center;
            border-radius: 16px; border-color: var(--phr-border); background: #FFFFFF; font-weight: 700; }
        div.stButton > button:has([data-testid="stIconMaterial"]) [data-testid="stIconMaterial"] {
            color: #FFFFFF !important; background: var(--phr-primary); font-size: 1.8rem !important;
            border-radius: 16px; width: 54px; height: 54px; padding: 13px; box-sizing: border-box; }
        div.stButton > button:hover { border-color: var(--phr-sand); box-shadow: 0 8px 22px rgba(15,76,92,.12);
            transform: translateY(-1px); }
        div.stButton > button[kind="primary"], div.stFormSubmitButton > button[kind="primary"] {
            background: var(--phr-primary); border-color: var(--phr-primary); color: white; }
        div.stButton > button[kind="secondary"]:hover { border-color: var(--phr-sand); color: var(--phr-primary); }
        [data-testid="stDataFrame"] { border: 1px solid var(--phr-border); border-radius: 10px; }
        .phr-page-rule { border: 0; border-top: 1px solid var(--phr-border); margin: .3rem 0 1rem; }
        .phr-topbar { position: sticky; top: 0; z-index: 1000; display: flex; align-items: center;
            justify-content: space-between; gap: 1rem; margin: -1.4rem -1rem 1.2rem;
            padding: .8rem 1.4rem; background: rgba(255,255,255,.97); border-bottom: 1px solid var(--phr-border);
            box-shadow: 0 2px 10px rgba(15,76,92,.07); }
        .phr-topbar-left, .phr-topbar-right { display: flex; align-items: center; gap: 1.1rem; }
        .phr-topbar-brand { color: var(--phr-primary); text-decoration: none; font-size: 1.2rem;
            font-weight: 800; letter-spacing: -.04em; }
        .phr-topbar-company { color: #53666A; font-weight: 600; }
        .phr-topbar-user { color: #33474E; }
        .phr-topbar-logout { color: var(--phr-primary); text-decoration: none; font-weight: 650;
            border: 1px solid var(--phr-border); border-radius: 9px; padding: .45rem .7rem; }
        .phr-topbar-logout:hover { border-color: var(--phr-sand); background: #FBF8F0; }
        .phr-wizard-step { padding: .8rem .6rem; text-align: center; color: #66777A;
            border-bottom: 3px solid var(--phr-border); font-weight: 650; }
        .phr-wizard-step.active { color: var(--phr-primary); border-color: var(--phr-sand); }
        [data-testid="stForm"] { max-width: 900px; margin: 0 auto; border-color: var(--phr-border); border-radius: 16px; }
        .phr-welcome { display: grid; grid-template-columns: minmax(0, 1fr) 300px; align-items: center;
            gap: 2.5rem; background: linear-gradient(125deg, #0F4C5C, #246879); color: #FFFFFF;
            border-radius: 20px; padding: 2.4rem 2.7rem; margin: .5rem 0 1.5rem; }
        .phr-welcome h1 { color: #FFFFFF; font-size: 2.8rem; margin: 0 0 .65rem; }
        .phr-welcome .phr-slogan { color: #FFFFFF; font-size: 1.55rem; font-weight: 720; line-height: 1.25; margin-bottom: .8rem; }
        .phr-welcome p { color: #F5F3ED; font-size: 1rem; line-height: 1.6; margin: .35rem 0; }
        .phr-welcome-facts { display: grid; gap: .75rem; }
        .phr-welcome-fact { padding: .8rem .95rem; border: 1px solid rgba(224,164,88,.42);
            border-radius: 12px; color: #E0A458; font-weight: 700; font-size: 1.05rem;
            background: rgba(5,42,51,.18); }
        [data-testid="stVerticalBlockBorderWrapper"]:has(.phr-app-name) { height: 220px; min-height: 220px;
            border-radius: 16px; box-shadow: 0 3px 12px rgba(15,76,92,.07);
            transition: transform .18s ease, box-shadow .18s ease; }
        [data-testid="stVerticalBlockBorderWrapper"]:has(.phr-app-name):hover {
            transform: translateY(-3px); box-shadow: 0 10px 22px rgba(15,76,92,.14); }
        [data-testid="stVerticalBlockBorderWrapper"]:has(.phr-app-name)
            [data-testid="stIconMaterial"] { color: #FFFFFF !important; background: #0F4C5C;
            font-size: 1.55rem !important; border-radius: 14px; width: 48px; height: 48px;
            padding: 11px; box-sizing: border-box; }
        .phr-app-name { color: var(--phr-ink); font-weight: 750; font-size: 1.05rem; margin-top: .5rem; }
        .phr-app-description { color: #69777A; font-size: .9rem; line-height: 1.4; margin-top: .35rem; }
        .phr-grid-actions-spacer { height: 32px; }
        .phr-public-footer { margin-top: 2.2rem; padding: 1rem 0 .4rem; border-top: 1px solid var(--phr-border);
            color: #738085; font-size: .85rem; text-align: center; }
        .st-key-public_creer button { background: #E0A458 !important; border-color: #E0A458 !important;
            color: #21333A !important; font-weight: 700; }
        .st-key-public_creer button:hover { background: #D3953E !important; border-color: #D3953E !important; }
        @media (max-width: 760px) {
            .phr-welcome { grid-template-columns: 1fr; gap: 1.2rem; padding: 1.6rem; }
            .phr-welcome .phr-slogan { font-size: 1.3rem; }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def masquer_barre_laterale() -> None:
    """Masque la navigation latérale sur les pages publiques et l'assistant."""
    st.markdown(
        '<style>[data-testid="stSidebar"]{display:none!important;}'
        '[data-testid="stAppViewContainer"] > .main .block-container{max-width:1120px;margin:auto;}</style>',
        unsafe_allow_html=True,
    )


def afficher_barre_superieure(nom_entreprise: str, nom_utilisateur: str) -> None:
    """Affiche la barre supérieure fixe de l'espace connecté."""
    nom = escape(nom_entreprise)
    utilisateur = escape(nom_utilisateur)
    st.markdown(
        '<header class="phr-topbar"><div class="phr-topbar-left">'
        '<a class="phr-topbar-brand" href="?phronesis_action=home">Phronesis</a>'
        f'<span class="phr-topbar-company">{nom}</span></div>'
        '<div class="phr-topbar-right">'
        f'<span class="phr-topbar-user">{utilisateur}</span>'
        '<a class="phr-topbar-logout" href="?phronesis_action=logout">Se déconnecter</a>'
        '</div></header>',
        unsafe_allow_html=True,
    )


def afficher_indicateur_etapes(etape_active: int) -> None:
    """Affiche l'avancement en trois étapes de l'assistant d'entreprise."""
    noms = ("Entreprise", "Administrateur", "Démarrage")
    colonnes = st.columns(3)
    for index, (colonne, nom) in enumerate(zip(colonnes, noms), start=1):
        with colonne:
            classe = "phr-wizard-step active" if index == etape_active else "phr-wizard-step"
            st.markdown(f'<div class="{classe}">{index}. {nom}</div>', unsafe_allow_html=True)


def formater_fcfa_compact(montant: Decimal | float | int | None) -> str:
    """Formate un montant FCFA compact avec une virgule décimale française."""
    valeur = float(montant or 0)
    if abs(valeur) >= 1_000_000_000:
        nombre, suffixe = valeur / 1_000_000_000, "Md"
    elif abs(valeur) >= 1_000_000:
        nombre, suffixe = valeur / 1_000_000, "M"
    elif abs(valeur) >= 1_000:
        nombre, suffixe = valeur / 1_000, "k"
    else:
        return f"{_nombre_francais(valeur, 0)} FCFA"
    return f"{_nombre_francais(nombre, 2)} {suffixe} FCFA"


def _nombre_francais(valeur: float, decimales: int) -> str:
    """Ajoute des espaces de milliers et la virgule décimale française."""
    texte = f"{valeur:,.{decimales}f}"
    return texte.replace(",", " ").replace(".", ",")


def afficher_carte_fcfa(
    titre: str, montant: Decimal | float | int | None, delta: str | None = None
) -> None:
    """Affiche un indicateur monétaire compact avec sa valeur exacte en aide."""
    valeur = float(montant or 0)
    st.metric(
        titre,
        formater_fcfa_compact(valeur),
        delta,
        help=f"Valeur exacte : {_nombre_francais(valeur, 2)} FCFA",
    )


def afficher_entete_page(
    icone: str,
    titre: str,
    fil_ariane: str,
    action: Callable[[DeltaGenerator], None] | None = None,
) -> None:
    """Dessine l'unique en-tête de page avec son fil d'Ariane et sa zone d'action."""
    icone_markdown = icone if ":material/" in icone else f":material/{icone}:"
    gauche, droite = st.columns([7, 2])
    with gauche:
        st.caption(fil_ariane)
        st.markdown(f"## {icone_markdown} {titre}")
    with droite:
        zone_action = st.container()
        if action is not None:
            action(zone_action)
    st.markdown('<hr class="phr-page-rule">', unsafe_allow_html=True)


def afficher_icone_application(icone: str) -> None:
    """Affiche une icône Material monochrome dans son carré d'application."""
    st.markdown(f":material/{icone}:")


def nom_colonne(colonne: str) -> str:
    """Convertit une clé technique de table en en-tête français lisible."""
    libelles = {
        "entrepot_id": "Entrepôt", "produit_id": "Produit", "client_id": "Client",
        "fournisseur_id": "Fournisseur", "responsable_id": "Responsable",
        "employe_id": "Employé", "vendeur_id": "Vendeur", "manager_id": "Manager",
        "departement_id": "Département", "categorie_id": "Catégorie",
        "contact_id": "Contact", "demande_id": "Demande d’achat",
        "commande_id": "Commande", "commande_achat_id": "Commande fournisseur",
        "commande_vente_id": "Commande client", "reception_id": "Réception",
        "devis_id": "Devis", "facture_id": "Facture", "facture_origine_id": "Facture d’origine",
        "opportunite_id": "Opportunité", "type_conge_id": "Type de congé",
        "execution_id": "Exécution", "utilisateur_id": "Compte",
        "date_devis": "Date du devis", "date_commande": "Date de commande",
        "date_emission": "Date d’émission", "date_echeance": "Date d’échéance",
        "date_reception": "Date de réception", "date_livraison": "Date de livraison",
        "cree_le": "Créé le", "modifie_le": "Modifié le", "est_par_defaut": "Par défaut",
        "prix_vente": "Prix de vente", "cout_achat": "Coût d’achat", "taux_tva": "TVA %",
        "stock_minimum": "Seuil de stock", "quantite": "Quantité", "numero": "Numéro",
        "statut": "Statut", "reference": "Référence", "nom": "Nom", "code": "Code",
        "libelle": "Libellé", "actif": "Actif", "adresse": "Adresse",
    }
    if colonne in libelles:
        return libelles[colonne]
    return colonne.replace("_", " ").capitalize()
