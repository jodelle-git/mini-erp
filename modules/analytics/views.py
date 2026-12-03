"""Présentation Streamlit des indicateurs, graphiques et prévisions."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any
from uuid import UUID

import pandas as pd
import plotly.express as px
import streamlit as st
from sqlalchemy.orm import Session

from core.permissions import a_permission
from core.ui import ECHELLE_GRAPHIQUES, PALETTE_GRAPHIQUES, afficher_carte_fcfa
from modules.analytics.services import (
    construire_tableau,
    derniere_prevision,
    generer_prevision,
)


def _table_lignes(lignes: list[dict[str, Any]], referentiel: dict[str, dict[UUID, object]]) -> pd.DataFrame:
    """Enrichit les lignes de vente avec des libellés et valeurs destinés aux graphiques."""
    produits = referentiel["produits"]
    contacts = referentiel["contacts"]
    employes = referentiel["employes"]
    resultat = []
    for ligne in lignes:
        produit = produits.get(ligne["produit_id"], {})
        categorie_id = produit.get("categorie_id")
        resultat.append({
            "date": ligne["date"], "commande_id": ligne["commande_id"],
            "client": contacts.get(ligne["client_id"], "Contact inconnu"),
            "vendeur": employes.get(ligne["vendeur_id"], "Vendeur inconnu"),
            "produit": produit.get("nom", "Produit inconnu"),
            "reference": produit.get("reference", ""),
            "categorie": referentiel["categories"].get(categorie_id, "Sans catégorie"),
            "quantite": float(ligne["quantite"]),
            "montant_ht": float(ligne["montant_ht"]),
        })
    return pd.DataFrame(resultat)


def _afficher_kpi(titre: str, valeur: float | int, precedente: float | int, formatage: str) -> None:
    """Affiche un indicateur avec son écart à la période précédente."""
    if precedente == 0:
        delta = "n/a"
    else:
        delta = f"{(float(valeur) - float(precedente)) / abs(float(precedente)) * 100:+.1f} %"
    if "FCFA" in formatage:
        afficher_carte_fcfa(titre, valeur, delta)
    else:
        st.metric(titre, formatage.format(valeur), delta)


def _graphique_ventes(df: pd.DataFrame) -> None:
    """Affiche les cinq graphiques commerciaux avec Plotly."""
    st.subheader("Évolution mensuelle des ventes")
    if df.empty:
        st.info("Aucune vente confirmée sur cette période.")
        return
    df = df.copy()
    df["mois"] = pd.to_datetime(df["date"]).dt.to_period("M").dt.to_timestamp()
    mensuel = df.groupby("mois", as_index=False)["montant_ht"].sum()
    st.plotly_chart(px.line(mensuel, x="mois", y="montant_ht", markers=True,
                           color_discrete_sequence=PALETTE_GRAPHIQUES,
                           labels={"mois": "Mois", "montant_ht": "Ventes HT (FCFA)"}),
                    use_container_width=True)
    gauche, droite = st.columns(2)
    with gauche:
        st.subheader("Top 10 produits")
        produits = df.groupby("produit", as_index=False)["montant_ht"].sum().nlargest(10, "montant_ht")
        st.plotly_chart(px.bar(produits.sort_values("montant_ht"), x="montant_ht", y="produit",
                               color="montant_ht", color_continuous_scale=ECHELLE_GRAPHIQUES,
                               orientation="h", labels={"montant_ht": "Ventes HT", "produit": "Produit"}),
                        use_container_width=True)
        st.subheader("Répartition par catégorie")
        categories = df.groupby("categorie", as_index=False)["montant_ht"].sum()
        st.plotly_chart(px.pie(categories, names="categorie", values="montant_ht",
                               color_discrete_sequence=PALETTE_GRAPHIQUES), use_container_width=True)
    with droite:
        st.subheader("Top clients")
        clients = df.groupby("client", as_index=False)["montant_ht"].sum().nlargest(10, "montant_ht")
        st.plotly_chart(px.bar(clients.sort_values("montant_ht"), x="montant_ht", y="client",
                               color="montant_ht", color_continuous_scale=ECHELLE_GRAPHIQUES,
                               orientation="h", labels={"montant_ht": "Ventes HT", "client": "Client"}),
                        use_container_width=True)
        st.subheader("Classement des vendeurs")
        vendeurs = df.groupby("vendeur", as_index=False)["montant_ht"].sum().sort_values("montant_ht", ascending=False)
        st.plotly_chart(px.bar(vendeurs, x="vendeur", y="montant_ht",
                               color="montant_ht", color_continuous_scale=ECHELLE_GRAPHIQUES,
                               labels={"vendeur": "Vendeur", "montant_ht": "Ventes HT"}),
                        use_container_width=True)


def _afficher_stocks(donnees: Any) -> None:
    """Affiche la valeur du stock, les seuils dépassés et les produits dormants."""
    st.subheader("Stocks")
    stocks = donnees.stocks
    valeur = sum(float(ligne["quantite"]) * float(ligne["cout_achat"]) for ligne in stocks)
    alertes = [ligne for ligne in stocks if ligne["sous_seuil"]]
    actifs_recents = {ligne["produit_id"] for ligne in donnees.lignes_recentes}
    dormant = [ligne for ligne in stocks if ligne["quantite"] > 0
               and ligne["produit_id"] not in actifs_recents]
    a, b, c = st.columns(3)
    with a:
        afficher_carte_fcfa("Valeur du stock (coût d’achat)", valeur)
    b.metric("Produits sous le seuil", len({ligne["produit_id"] for ligne in alertes}))
    c.metric("Produits dormants (> 90 jours)", len({ligne["produit_id"] for ligne in dormant}))
    if alertes:
        st.markdown("**Alertes de seuil**")
        st.dataframe(pd.DataFrame([{k: l[k] for k in ("entrepot", "reference", "nom", "quantite", "seuil")}
                                   for l in alertes]), use_container_width=True, hide_index=True)
    if dormant:
        st.markdown("**Produits en stock sans vente depuis 90 jours**")
        st.dataframe(pd.DataFrame([{k: l[k] for k in ("entrepot", "reference", "nom", "quantite")}
                                   for l in dormant]), use_container_width=True, hide_index=True)


def _afficher_prevision(session: Session, utilisateur_id: UUID) -> None:
    """Lance et affiche la dernière prévision, ses métriques et son intervalle."""
    st.caption("Trois modèles sont comparés par validation glissante sur les 6 derniers mois; "
               "l'intervalle affiché est approximatif à 95 %.")
    if a_permission(session, utilisateur_id, "analytics", "creer"):
        if st.button("Calculer une prévision sur 3 mois", type="primary"):
            try:
                generer_prevision(session, utilisateur_id, 3)
                st.success("Prévision calculée et enregistrée.")
                st.rerun()
            except ValueError as erreur:
                st.error(str(erreur))
    execution, predictions = derniere_prevision(session, utilisateur_id)
    if execution is None:
        st.info("Aucune prévision enregistrée. Lancez le calcul pour en créer une.")
        return
    parametres = execution.parametres or {}
    mape = parametres.get("mape_pct")
    nom_retenu = parametres.get("modele_retenu", execution.methode)
    st.success(f"Modèle retenu : **{nom_retenu}**")
    gauche, droite, detail = st.columns(3)
    with gauche:
        afficher_carte_fcfa("MAE · validation glissante", float(parametres.get("mae", 0)))
    droite.metric("MAPE · validation glissante", "Non calculable" if mape is None else f"{float(mape):.1f} %")
    detail.metric("Périodes prévues", execution.horizon_mois)
    comparaison = parametres.get("comparaison_modeles", [])
    if comparaison:
        st.markdown("**Comparaison des modèles**")
        st.dataframe(
            [{"Modèle": resultat["modele"],
              "MAE (FCFA)": f"{float(resultat['mae']):,.0f}",
              "MAPE": "n/a" if resultat["mape_pct"] is None else f"{float(resultat['mape_pct']):.1f} %",
              "Retenu": "✓" if resultat["modele"] == nom_retenu else ""}
             for resultat in comparaison],
            use_container_width=True, hide_index=True,
        )
    st.caption(f"Méthode retenue : {execution.methode}.")
    if predictions:
        df = pd.DataFrame([{"Mois": ligne.periode, "Prévision HT": float(ligne.montant_prevu),
                            "Borne basse": max(0.0, float(ligne.borne_basse or 0)),
                            "Borne haute": float(ligne.borne_haute or 0)} for ligne in predictions])
        mois_francais = ["janv.", "févr.", "mars", "avr.", "mai", "juin",
                         "juil.", "août", "sept.", "oct.", "nov.", "déc."]
        etiquettes_mois = [f"{mois_francais[mois.month - 1]} {mois.year}" for mois in df["Mois"]]
        figure = px.line(df, x="Mois", y="Prévision HT", markers=True,
                         error_y=(df["Borne haute"] - df["Prévision HT"]),
                         error_y_minus=(df["Prévision HT"] - df["Borne basse"]),
                         color_discrete_sequence=PALETTE_GRAPHIQUES,
                         labels={"value": "Montant HT (FCFA)"})
        figure.update_xaxes(tickmode="array", tickvals=df["Mois"], ticktext=etiquettes_mois)
        figure.update_yaxes(tickformat=",.0f", rangemode="tozero", title="Prévision HT (FCFA)")
        figure.update_traces(customdata=etiquettes_mois,
                             hovertemplate="%{customdata}<br>Prévision : %{y:,.0f} FCFA<extra></extra>")
        st.plotly_chart(figure, use_container_width=True)
        df_affichage = df.copy()
        df_affichage["Mois"] = etiquettes_mois
        for colonne in ("Prévision HT", "Borne basse", "Borne haute"):
            df_affichage[colonne] = df_affichage[colonne].map(lambda montant: f"{montant:,.0f} FCFA")
        st.dataframe(df_affichage, use_container_width=True, hide_index=True)


def afficher_analytics(session: Session, utilisateur_id: UUID, menu_id: str) -> None:
    """Affiche le tableau de bord filtré ou la page de prévision."""
    if menu_id == "previsions":
        _afficher_prevision(session, utilisateur_id)
        return
    aujourd_hui = date.today()
    debut_defaut = aujourd_hui.replace(day=1) - timedelta(days=365)
    periode = st.date_input("Période des ventes", (debut_defaut, aujourd_hui),
                            key="analytics_periode")
    if not isinstance(periode, tuple) or len(periode) != 2:
        st.info("Sélectionnez une date de début et une date de fin.")
        return
    debut, fin = periode
    try:
        donnees = construire_tableau(session, utilisateur_id, debut, fin)
    except ValueError as erreur:
        st.error(str(erreur))
        return
    st.caption("Montants commerciaux hors taxes; comparaison avec la période immédiatement précédente de même durée.")
    colonnes = st.columns(4)
    definitions = [("Chiffre d’affaires HT", "ca", "{:,.0f} FCFA"),
                   ("Marge brute estimée", "marge", "{:,.0f} FCFA"),
                   ("Panier moyen HT", "panier", "{:,.0f} FCFA"),
                   ("Commandes", "commandes", "{:,.0f}")]
    for colonne, (titre, cle, formatage) in zip(colonnes, definitions):
        with colonne:
            _afficher_kpi(titre, donnees.kpi[cle], donnees.kpi_precedent[cle], formatage)
    st.divider()
    _graphique_ventes(_table_lignes(donnees.lignes, donnees.referentiel))
    _afficher_stocks(donnees)
