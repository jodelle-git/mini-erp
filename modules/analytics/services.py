"""Calcul des indicateurs et prévisions explicables du tableau Analytics."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session
from sklearn.linear_model import LinearRegression

from core.audit import enregistrer_audit
from core.permissions import exiger_permission
from modules.analytics.models import ExecutionPrevision, PrevisionVente


@dataclass(frozen=True)
class DonneesTableau:
    """Séries et indicateurs préparés pour les composants de visualisation."""

    kpi: dict[str, Decimal | int]
    kpi_precedent: dict[str, Decimal | int]
    lignes: list[dict[str, Any]]
    lignes_recentes: list[dict[str, Any]]
    stocks: list[dict[str, object]]
    referentiel: dict[str, dict[UUID, object]]


def _lignes(session: Session, utilisateur_id: UUID, debut: date, fin: date) -> list[dict[str, object]]:
    """Charge les lignes commerciales par les services propriétaires des modules."""
    from modules.ventes.services import donnees_commandes_analytiques

    return donnees_commandes_analytiques(session, utilisateur_id, debut, fin)


def _kpi(lignes: list[dict[str, object]], referentiel: dict[str, dict[UUID, object]]) -> dict[str, Decimal | int]:
    """Calcule le CA HT, la marge brute HT, le panier moyen et les commandes."""
    ca = Decimal("0")
    marge = Decimal("0")
    commandes: set[UUID] = set()
    for ligne in lignes:
        montant = Decimal(str(ligne["montant_ht"]))
        produit = referentiel["produits"].get(ligne["produit_id"], {})
        cout = Decimal(str(produit.get("cout_achat", 0))) * Decimal(str(ligne["quantite"]))
        ca += montant
        marge += montant - cout
        commandes.add(ligne["commande_id"])
    nombre = len(commandes)
    return {"ca": ca, "marge": marge, "panier": ca / nombre if nombre else Decimal("0"),
            "commandes": nombre}


def construire_tableau(
    session: Session, utilisateur_id: UUID, debut: date, fin: date
) -> DonneesTableau:
    """Prépare KPIs comparatifs, lignes analytiques et photographie du stock."""
    exiger_permission(session, utilisateur_id, "analytics", "lire")
    if debut > fin:
        raise ValueError("La date de début doit précéder la date de fin.")
    from modules.noyau.services import referentiel_analytics
    from modules.stocks.services import niveaux_analytics
    from modules.rh.services import referentiel_employes_analytics

    duree = (fin - debut).days + 1
    precedent_fin = debut - timedelta(days=1)
    precedent_debut = precedent_fin - timedelta(days=duree - 1)
    courant = _lignes(session, utilisateur_id, debut, fin)
    precedent = _lignes(session, utilisateur_id, precedent_debut, precedent_fin)
    recentes = _lignes(session, utilisateur_id, date.today() - timedelta(days=90), date.today())
    referentiel = referentiel_analytics(session, utilisateur_id)
    referentiel["employes"] = referentiel_employes_analytics(session, utilisateur_id)
    stocks = niveaux_analytics(session, utilisateur_id)
    return DonneesTableau(_kpi(courant, referentiel), _kpi(precedent, referentiel),
                         courant, recentes, stocks, referentiel)


def _serie_mensuelle(session: Session, utilisateur_id: UUID, mois: int = 24) -> tuple[list[date], list[float]]:
    """Retourne une série mensuelle continue, avec les mois sans vente à zéro."""
    fin = date.today().replace(day=1)
    index_fin = fin.year * 12 + fin.month - 1
    index_debut = index_fin - mois + 1
    debut = date(index_debut // 12, index_debut % 12 + 1, 1)
    lignes = _lignes(session, utilisateur_id, debut, date.today())
    par_mois: dict[date, float] = {}
    for ligne in lignes:
        jour = ligne["date"]
        cle = date(jour.year, jour.month, 1)
        par_mois[cle] = par_mois.get(cle, 0.0) + float(ligne["montant_ht"])
    dates = [date((index_debut + i) // 12, (index_debut + i) % 12 + 1, 1)
             for i in range(mois)]
    return dates, [par_mois.get(jour, 0.0) for jour in dates]


def _caracteristiques(indices: np.ndarray) -> np.ndarray:
    """Encode tendance linéaire et saisonnalité annuelle sinusoïdale."""
    mois = indices % 12
    return np.column_stack((indices, np.sin(2 * np.pi * mois / 12),
                            np.cos(2 * np.pi * mois / 12)))


def _predire_periode(
    nom_modele: str,
    historique: np.ndarray,
    indices_historiques: np.ndarray,
    indice_cible: int,
) -> float:
    """Prévoit une période avec l'un des trois modèles comparés."""
    if nom_modele == "Moyenne mobile sur 3 mois":
        return float(np.mean(historique[-3:]))
    if nom_modele == "Régression tendance + saisonnalité":
        modele = LinearRegression().fit(_caracteristiques(indices_historiques), historique)
        return max(0.0, float(modele.predict(_caracteristiques(np.asarray([indice_cible])))[0]))
    modele = LinearRegression().fit(
        _caracteristiques(indices_historiques), np.log1p(historique)
    )
    valeur_log = float(modele.predict(_caracteristiques(np.asarray([indice_cible])))[0])
    plafond_log = float(np.log1p(max(float(np.max(historique)) * 100, 1.0)))
    return float(np.expm1(np.clip(valeur_log, 0.0, plafond_log)))


def generer_prevision(session: Session, utilisateur_id: UUID, horizon_mois: int = 3) -> ExecutionPrevision:
    """Compare trois méthodes sur six fenêtres glissantes et sauvegarde le meilleur modèle."""
    exiger_permission(session, utilisateur_id, "analytics", "creer")
    if horizon_mois != 3:
        raise ValueError("La prévision essentielle est configurée sur un horizon de 3 mois.")
    dates, valeurs = _serie_mensuelle(session, utilisateur_id, 24)
    if len(valeurs) < 9 or sum(1 for valeur in valeurs if valeur != 0) < 6:
        raise ValueError("Prévision impossible : il faut au moins 9 mois d'historique et 6 mois avec des ventes.")
    y = np.asarray(valeurs, dtype=float)
    indices = np.arange(len(y))
    taille_test = 6
    noms_modeles = (
        "Moyenne mobile sur 3 mois",
        "Régression tendance + saisonnalité",
        "Régression sur le logarithme des ventes",
    )
    resultats_modeles: list[dict[str, Any]] = []
    predictions_modeles: dict[str, list[float]] = {}
    for nom_modele in noms_modeles:
        predictions_test: list[float] = []
        for indice_test in range(len(y) - taille_test, len(y)):
            historique = y[:indice_test]
            indices_historique = indices[:indice_test]
            predictions_test.append(_predire_periode(
                nom_modele, historique, indices_historique, indice_test
            ))
        predictions_modeles[nom_modele] = predictions_test
        erreurs_modele = y[-taille_test:] - np.asarray(predictions_test)
        actifs = y[-taille_test:] != 0
        mae_modele = float(np.mean(np.abs(erreurs_modele)))
        mape_modele = (
            float(np.mean(np.abs(erreurs_modele[actifs] / y[-taille_test:][actifs])) * 100)
            if actifs.any() else None
        )
        resultats_modeles.append({"modele": nom_modele, "mae": mae_modele,
                                  "mape_pct": mape_modele})

    eligibles_mape = [resultat for resultat in resultats_modeles if resultat["mape_pct"] is not None]
    if eligibles_mape:
        meilleur = min(eligibles_mape, key=lambda resultat: resultat["mape_pct"])
    else:
        meilleur = min(resultats_modeles, key=lambda resultat: resultat["mae"])
    nom_retenu = str(meilleur["modele"])
    erreurs = y[-taille_test:] - np.asarray(predictions_modeles[nom_retenu])
    mae = float(meilleur["mae"])
    mape = meilleur["mape_pct"]
    ecart = float(np.std(erreurs, ddof=1)) if len(erreurs) > 1 else mae

    montants: list[float] = []
    historique_complet = y.copy()
    for indice_futur in range(len(y), len(y) + horizon_mois):
        montant = _predire_periode(nom_retenu, historique_complet, indices[:len(historique_complet)], indice_futur)
        montants.append(max(0.0, montant))
        if nom_retenu == "Moyenne mobile sur 3 mois":
            historique_complet = np.append(historique_complet, montant)
    futurs = np.arange(len(y), len(y) + horizon_mois)

    execution = ExecutionPrevision(
        horizon_mois=horizon_mois, methode=nom_retenu,
        parametres={"mois_historiques": len(y), "mois_test": taille_test,
                    "mae": mae, "mape_pct": mape, "niveau_intervalle_pct": 95,
                    "modele_retenu": nom_retenu,
                    "comparaison_modeles": resultats_modeles,
                    "demarrage_periode": dates[0].isoformat(),
                    "fin_periode": dates[-1].isoformat(),
                    "validation": "glissante, origine ré-entrainée chaque mois, six dernières périodes"},
    )
    session.add(execution)
    try:
        session.flush()
        for indice, montant in zip(futurs, montants):
            periode_index = dates[-1].year * 12 + dates[-1].month - 1 + int(indice - len(y) + 1)
            periode = date(periode_index // 12, periode_index % 12 + 1, 1)
            session.add(PrevisionVente(execution_id=execution.id, periode=periode,
                montant_prevu=Decimal(str(round(float(montant), 2))),
                borne_basse=Decimal(str(round(max(0, float(montant) - 1.96 * ecart), 2))),
                borne_haute=Decimal(str(round(float(montant) + 1.96 * ecart, 2)))))
        enregistrer_audit(session, utilisateur_id, "analytics", "generer_prevision", execution,
                          {"mae": mae, "mape_pct": mape, "horizon_mois": horizon_mois})
        session.commit()
    except Exception:
        session.rollback()
        raise
    return execution


def derniere_prevision(session: Session, utilisateur_id: UUID) -> tuple[ExecutionPrevision | None, list[PrevisionVente]]:
    """Retourne la dernière exécution sauvegardée et ses périodes prédites."""
    exiger_permission(session, utilisateur_id, "analytics", "lire")
    execution = session.scalar(select(ExecutionPrevision).order_by(ExecutionPrevision.cree_le.desc()))
    if execution is None:
        return None, []
    predictions = list(session.scalars(select(PrevisionVente).where(
        PrevisionVente.execution_id == execution.id).order_by(PrevisionVente.periode)).all())
    return execution, predictions
