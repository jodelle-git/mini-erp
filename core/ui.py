"""Composants visuels partagés de Phronesis."""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal
from html import escape

import streamlit as st
import plotly.graph_objects as go
from streamlit.delta_generator import DeltaGenerator


JETONS_THEMES = {
    "Orchidée": {
        "primaire": "#7B2D8E", "profondeur": "#3B1A4A", "accent": "#D6409F",
        "page": "#F7F2FA", "carte": "#FBEAF4", "texte": "#2A1B33", "or": "#E8B04A",
        "succes": "#2E9E6B", "attention": "#E8A33D", "danger": "#D93B3B",
        "information": "#4A6FD6", "brouillon": "#8A7F93", "bordure": "#E6DAEA",
        "encre_claire": "#F7F0FA", "survol_texte": "#FFFFFF",
    },
    "Magenta": {
        "primaire": "#922B67", "profondeur": "#45152F", "accent": "#D6409F",
        "page": "#FBF1F6", "carte": "#FBE7F1", "texte": "#321C2B", "or": "#E8B04A",
        "succes": "#2E9E6B", "attention": "#E8A33D", "danger": "#D93B3B",
        "information": "#4A6FD6", "brouillon": "#8A7F93", "bordure": "#E9D6E1",
        "encre_claire": "#FFF4FA", "survol_texte": "#FFFFFF",
    },
    "Lavande": {
        "primaire": "#6652A3", "profondeur": "#30264B", "accent": "#D6409F",
        "page": "#F4F1FA", "carte": "#EEE9FA", "texte": "#29243A", "or": "#E8B04A",
        "succes": "#2E9E6B", "attention": "#E8A33D", "danger": "#D93B3B",
        "information": "#4A6FD6", "brouillon": "#8A7F93", "bordure": "#DDD6EE",
        "encre_claire": "#F5F1FC", "survol_texte": "#FFFFFF",
    },
}

PALETTE_GRAPHIQUES = ["#7B2D8E", "#9255A3", "#B77AC2", "#D6409F", "#E87EBB", "#F2B4D8"]
ECHELLE_GRAPHIQUES = ["#3B1A4A", "#7B2D8E", "#B653A6", "#D6409F", "#F2B4D8"]
COULEURS_STATUT = {"brouillon": "#8A7F93", "validee": "#4A6FD6", "payee": "#2E9E6B",
                   "partielle": "#E8A33D", "en_retard": "#D93B3B", "annulee": "#8A7F93"}
COULEUR_ACCENT_COURANT = "#D6409F"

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


def appliquer_style(theme: str = "Orchidée") -> None:
    """Applique les règles visuelles communes aux pages Streamlit."""
    global COULEUR_ACCENT_COURANT
    jetons = JETONS_THEMES.get(theme, JETONS_THEMES["Orchidée"])
    COULEUR_ACCENT_COURANT = jetons["accent"]
    PALETTE_GRAPHIQUES[:] = [jetons["profondeur"], jetons["primaire"], "#B653A6",
                            jetons["accent"], "#E87EBB", "#F2B4D8"]
    ECHELLE_GRAPHIQUES[:] = [jetons["profondeur"], jetons["primaire"], "#B653A6",
                            jetons["accent"], "#F2B4D8"]
    variables = " ".join(f"--phr-{cle.replace('_', '-')}: {valeur};" for cle, valeur in jetons.items())
    COULEURS_STATUT.update({
        "brouillon": jetons["brouillon"], "validee": jetons["information"],
        "payee": jetons["succes"], "partielle": jetons["attention"],
        "en_retard": jetons["danger"], "annulee": jetons["brouillon"],
    })
    style = """
        <style>
        :root { __JETONS__ --phr-primary: var(--phr-primaire); --phr-depth: var(--phr-profondeur);
                --phr-sand: var(--phr-or); --phr-ink: var(--phr-texte); --phr-paper: var(--phr-page);
                --phr-border: var(--phr-bordure); --phr-card: var(--phr-carte); }
        [data-testid="stAppViewContainer"] { background: var(--phr-paper); color: var(--phr-ink); }
        [data-testid="stAppViewContainer"] > .main .block-container { max-width: 1440px; padding-top: 1.4rem; }
        [data-testid="stSidebar"] { background: var(--phr-depth); border-right: 1px solid var(--phr-primary); }
        [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p,
        [data-testid="stSidebar"] label { color: var(--phr-encre-claire) !important; }
        [data-testid="stSidebar"] [data-testid="stRadio"] label { color: var(--phr-encre-claire) !important; }
        [data-testid="stSidebar"] [data-baseweb="select"] * { color: var(--phr-encre-claire) !important; }
        [data-testid="stSidebar"] [data-baseweb="select"] > div { background: var(--phr-depth); }
        [data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked),
        [data-testid="stSidebar"] [role="radio"][aria-checked="true"] {
            background: var(--phr-primary); border-left: 3px solid var(--phr-or); border-radius: 8px;
            padding: .45rem .6rem; color: #FFFFFF !important; }
        h1, h2, h3 { color: var(--phr-primary); letter-spacing: -0.025em; }
        [data-testid="stMetric"] { background: var(--phr-card); border: 1px solid var(--phr-border);
            border-radius: 14px; padding: 16px 18px; min-height: 112px;
            box-shadow: 0 2px 8px rgba(15,76,92,.045); }
        [data-testid="stMetricLabel"] { color: var(--phr-texte); opacity: .75; }
        [data-testid="stMetricValue"] { color: var(--phr-primary); font-size: 1.35rem !important; line-height: 1.2; }
        [data-testid="stMetricValue"] div, [data-testid="stMetricValue"] span {
            font-size: 1.35rem !important; line-height: 1.2; }
        div.stButton > button { border-radius: 10px; border-color: var(--phr-border); min-height: 2.7rem;
            transition: background-color 150ms ease, color 150ms ease, box-shadow 150ms ease,
                        transform 150ms ease, border-color 150ms ease; }
        div.stButton > button:has([data-testid="stIconMaterial"]) {
            height: 148px; display: flex; flex-direction: column; align-items: center;
            justify-content: center; gap: .55rem; text-align: center;
            border-radius: 16px; border-color: var(--phr-border); background: var(--phr-card); font-weight: 700; }
        div.stButton > button:has([data-testid="stIconMaterial"]) [data-testid="stIconMaterial"] {
            color: #FFFFFF !important; background: var(--phr-primary); font-size: 1.8rem !important;
            border-radius: 16px; width: 54px; height: 54px; padding: 13px; box-sizing: border-box; }
        div.stButton > button:hover { border-color: var(--phr-accent); box-shadow: 0 8px 22px rgba(123,45,142,.12);
            transform: translateY(-1px); }
        div.stButton > button[kind="primary"], div.stFormSubmitButton > button[kind="primary"] {
            background: var(--phr-primary); border-color: var(--phr-primary); color: white; }
        .st-key-public_creer button, .st-key-public_demo button[kind="primary"],
        .phr-action-primary button { background: var(--phr-accent) !important;
            border-color: var(--phr-accent) !important; color: white !important; }
        div.stButton > button[kind="secondary"] { background: transparent; border: 1px solid var(--phr-primary); }
        div.stButton > button:hover { background-color: var(--phr-accent); color: #FFFFFF; }
        div.stButton > button[kind="secondary"]:hover { border-color: var(--phr-accent); color: var(--phr-texte); }
        [data-testid="stDataFrame"] { border: 1px solid var(--phr-border); border-radius: 10px; }
        .phr-page-rule { border: 0; border-top: 1px solid var(--phr-border); margin: .3rem 0 1rem; }
        .phr-topbar { position: sticky; top: 0; z-index: 1000; display: flex; align-items: center;
            justify-content: space-between; gap: 1rem; margin: -1.4rem -1rem 1.2rem;
            padding: .8rem 1.4rem; background: rgba(255,255,255,.97); border-bottom: 1px solid var(--phr-border);
            box-shadow: 0 2px 10px rgba(59,26,74,.07); }
        .phr-topbar-left, .phr-topbar-right { display: flex; align-items: center; gap: 1.1rem; }
        .phr-topbar-brand { color: var(--phr-primary); text-decoration: none; font-size: 1.2rem;
            font-weight: 800; letter-spacing: -.04em; }
        .phr-topbar-company { color: var(--phr-texte); font-weight: 600; }
        .phr-topbar-user { color: var(--phr-texte); }
        .phr-topbar-logout { color: var(--phr-primary); text-decoration: none; font-weight: 650;
            border: 1px solid var(--phr-border); border-radius: 9px; padding: .45rem .7rem; }
        .phr-topbar-logout:hover { border-color: var(--phr-accent); background: var(--phr-card); }
        .phr-wizard-step { padding: .8rem .6rem; text-align: center; color: var(--phr-brouillon);
            border-bottom: 3px solid var(--phr-border); font-weight: 650; }
        .phr-wizard-step.active { color: var(--phr-primary); border-color: var(--phr-or); }
        [data-testid="stForm"] { max-width: 900px; margin: 0 auto; border-color: var(--phr-border); border-radius: 16px; }
        .phr-welcome { display: grid; grid-template-columns: minmax(0, 1fr) 300px; align-items: center;
            gap: 2.5rem; background: linear-gradient(125deg, var(--phr-depth), var(--phr-primary)); color: #FFFFFF;
            border-radius: 20px; padding: 2.4rem 2.7rem; margin: .5rem 0 1.5rem; }
        .phr-welcome h1 { color: #FFFFFF; font-size: 2.8rem; margin: 0 0 .65rem; }
        .phr-welcome .phr-slogan { color: #FFFFFF; font-size: 1.55rem; font-weight: 720; line-height: 1.25; margin-bottom: .8rem; }
        .phr-welcome p { color: #F5F3ED; font-size: 1rem; line-height: 1.6; margin: .35rem 0; }
        .phr-welcome-facts { display: grid; gap: .75rem; }
        .phr-welcome-fact { padding: .8rem .95rem; border: 1px solid var(--phr-or);
            border-radius: 12px; color: var(--phr-or); font-weight: 700; font-size: 1.05rem;
            background: rgba(59,26,74,.18); }
        [data-testid="stVerticalBlockBorderWrapper"]:has(.phr-app-name) { height: 220px; min-height: 220px;
            border-radius: 16px; box-shadow: 0 3px 12px rgba(15,76,92,.07);
            transition: transform .18s ease, box-shadow .18s ease; }
        [data-testid="stVerticalBlockBorderWrapper"]:has(.phr-app-name):hover {
            transform: translateY(-3px); box-shadow: 0 10px 22px rgba(15,76,92,.14); }
        [data-testid="stVerticalBlockBorderWrapper"]:has(.phr-app-name)
            [data-testid="stIconMaterial"] { color: #FFFFFF !important; background: var(--phr-primary);
            font-size: 1.55rem !important; border-radius: 14px; width: 48px; height: 48px;
            padding: 11px; box-sizing: border-box; }
        .phr-app-name { color: var(--phr-ink); font-weight: 750; font-size: 1.05rem; margin-top: .5rem; }
        .phr-app-description { color: var(--phr-texte); opacity: .76; font-size: .9rem; line-height: 1.4; margin-top: .35rem; }
        .phr-grid-actions-spacer { height: 32px; }
        .phr-public-footer { margin-top: 2.2rem; padding: 1rem 0 .4rem; border-top: 1px solid var(--phr-border);
            color: var(--phr-texte); opacity: .7; font-size: .85rem; text-align: center; }
        .st-key-public_creer button { font-weight: 700; }
        .phr-status { display: inline-block; padding: .2rem .55rem; border-radius: 999px;
            font-size: .82rem; font-weight: 700; background: var(--phr-status-bg); color: var(--phr-status-fg); }
        .phr-status-brouillon { --phr-status-bg: color-mix(in srgb, var(--phr-brouillon) 16%, white);
            --phr-status-fg: var(--phr-brouillon); }
        .phr-status-validee { --phr-status-bg: color-mix(in srgb, var(--phr-information) 15%, white);
            --phr-status-fg: var(--phr-information); }
        .phr-status-payee { --phr-status-bg: color-mix(in srgb, var(--phr-succes) 15%, white);
            --phr-status-fg: var(--phr-succes); }
        .phr-status-partielle { --phr-status-bg: color-mix(in srgb, var(--phr-attention) 18%, white);
            --phr-status-fg: #8A5815; }
        .phr-status-en-retard { --phr-status-bg: color-mix(in srgb, var(--phr-danger) 13%, white);
            --phr-status-fg: var(--phr-danger); }
        .phr-status-annulee { --phr-status-bg: color-mix(in srgb, var(--phr-brouillon) 16%, white);
            --phr-status-fg: var(--phr-brouillon); }
        .phr-empty { padding: 1.4rem; text-align: center; border: 1px dashed var(--phr-border);
            border-radius: 14px; background: var(--phr-card); color: var(--phr-texte); }
        .phr-empty p { margin: .35rem 0 0; opacity: .75; }
        .phr-empty-icon { color: var(--phr-primaire); font-size: 2rem; margin-bottom: .4rem; }
        @media (max-width: 760px) {
            .phr-welcome { grid-template-columns: 1fr; gap: 1.2rem; padding: 1.6rem; }
            .phr-welcome .phr-slogan { font-size: 1.3rem; }
        }
        </style>
        """
    st.markdown(style.replace("__JETONS__", variables), unsafe_allow_html=True)


def obtenir_theme_utilisateur(identifiant_utilisateur: object | None) -> str:
    """Retourne le thème mémorisé pour l'utilisateur courant dans la session Streamlit."""
    if identifiant_utilisateur is None:
        return "Orchidée"
    themes = st.session_state.get("themes_par_utilisateur", {})
    if not isinstance(themes, dict):
        return "Orchidée"
    theme = themes.get(str(identifiant_utilisateur), "Orchidée")
    return theme if theme in JETONS_THEMES else "Orchidée"


def afficher_selecteur_theme(identifiant_utilisateur: object) -> str:
    """Affiche le sélecteur de thème et conserve le choix par utilisateur en session."""
    identifiant = str(identifiant_utilisateur)
    themes = st.session_state.setdefault("themes_par_utilisateur", {})
    if not isinstance(themes, dict):
        themes = {}
        st.session_state["themes_par_utilisateur"] = themes
    theme_initial = themes.get(identifiant, "Orchidée")
    if theme_initial not in JETONS_THEMES:
        theme_initial = "Orchidée"
    with st.sidebar:
        st.markdown("#### Apparence")
        theme = st.selectbox(
            "Thème", tuple(JETONS_THEMES), index=tuple(JETONS_THEMES).index(theme_initial),
            key=f"theme_{identifiant}", label_visibility="collapsed",
        )
    themes[identifiant] = theme
    appliquer_style(theme)
    return theme


def afficher_badge_statut(statut: str) -> None:
    """Affiche un badge cohérent pour les statuts de facture usuels."""
    code = statut.casefold().replace("é", "e").replace("è", "e").replace(" ", "_")
    alias = {"validee": "validee", "valide": "validee", "partiellement_payee": "partielle",
             "partielle": "partielle", "en_retard_(calcule)": "en_retard", "en_retard": "en_retard"}
    classe = alias.get(code, code if code in COULEURS_STATUT else "brouillon")
    libelle = escape(statut.replace("_", " "))
    st.markdown(f'<span class="phr-status phr-status-{classe}">{libelle}</span>', unsafe_allow_html=True)


def styliser_statuts_tableau(tableau: object) -> object:
    """Applique les couleurs de badge à la colonne Statut d'un tableau pandas."""
    if not hasattr(tableau, "columns") or "Statut" not in tableau.columns:
        return tableau

    def style_cellule(statut: object) -> str:
        code = str(statut).casefold().replace("é", "e").replace("è", "e").replace(" ", "_")
        if code.startswith("en_retard"):
            code = "en_retard"
        elif code == "partiellement_payee":
            code = "partielle"
        elif code == "validee":
            code = "validee"
        couleur = COULEURS_STATUT.get(code, COULEURS_STATUT["brouillon"])
        return f"background-color: color-mix(in srgb, {couleur} 16%, white); color: {couleur}; font-weight: 700; border-radius: 999px;"

    style = tableau.style
    appliquer = getattr(style, "map", None) or style.applymap
    return appliquer(style_cellule, subset=["Statut"])


def afficher_carte_kpi(
    titre: str, valeur: str | int | float, tendance: list[float] | None = None,
    variation: float | None = None, *, prefixe: str = "", suffixe: str = "",
) -> None:
    """Affiche une carte KPI avec une mini-tendance sur six points et une variation colorée."""
    with st.container(border=True):
        st.metric(titre, f"{prefixe}{valeur}{suffixe}",
                  None if variation is None else f"{variation:+.1f} %",
                  delta_color="normal")
        serie = (tendance or [])[-6:]
        if serie:
            fig = go.Figure(go.Scatter(y=serie, mode="lines", line={"color": COULEUR_ACCENT_COURANT, "width": 2},
                                       fill="tozeroy", fillcolor="rgba(214,64,159,.12)"))
            fig.update_layout(height=58, margin={"l": 0, "r": 0, "t": 0, "b": 0},
                              xaxis={"visible": False}, yaxis={"visible": False},
                              showlegend=False, paper_bgcolor="rgba(0,0,0,0)",
                              plot_bgcolor="rgba(0,0,0,0)")
            st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False}, key=f"kpi_{titre}_{prefixe}{suffixe}")

def afficher_etat_vide(icone: str, titre: str, message: str) -> None:
    """Présente un état vide illustré et encourageant de manière homogène."""
    with st.container(border=True):
        st.markdown(f":material/{escape(icone)}:")
        st.markdown(f"**{escape(titre)}**")
        st.caption(message)


def notifier_action(message: str) -> None:
    """Affiche une notification discrète après une opération réussie."""
    st.toast(message, icon=":material/check_circle:")


def ouvrir_dialogue_creation(titre: str, contenu: Callable[[], None], cle: str) -> None:
    """Ouvre un formulaire de création dans une fenêtre modale sans quitter la page."""
    @st.dialog(titre)
    def dialogue() -> None:
        contenu()

    if st.button(f"+ {titre}", key=cle):
        dialogue()


def afficher_barre_progression(libelle: str, valeur: float, maximum: float) -> None:
    """Affiche une progression bornée avec son libellé et ses valeurs."""
    proportion = max(0.0, min(1.0, valeur / maximum)) if maximum > 0 else 0.0
    st.caption(f"{libelle} · {valeur:g} / {maximum:g}")
    st.progress(proportion)


def afficher_ligne_a_faire(
    titre: str, detail: str, module: str, menu: str, icone: str, cle: str,
) -> None:
    """Affiche une action navigable vers le module et la sous-page concernés."""
    with st.container(border=True):
        gauche, droite = st.columns([5, 1])
        with gauche:
            st.markdown(f"**:material/{icone}: {escape(titre)}**")
            st.caption(detail)
        with droite:
            if st.button("Ouvrir", key=cle, use_container_width=True):
                st.session_state["module_actif"] = module
                st.session_state["page_active"] = "module"
                st.session_state["route_a_ouvrir"] = {"module": module, "menu": menu}
                st.rerun()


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
