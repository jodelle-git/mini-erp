"""Générateur Streamlit de listes, formulaires et suppressions SQLAlchemy."""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from collections.abc import Callable
from typing import Any
from uuid import UUID

import streamlit as st
from sqlalchemy import Boolean, Date, DateTime, Integer, Numeric, String, inspect, select
from sqlalchemy.orm import Session

from core.audit import enregistrer_audit
from core.auth import hacher_mot_de_passe
from core.permissions import a_permission
from core.ui import nom_colonne, notifier_action


def _colonnes_editables(modele: type[Any], inclure_secret: bool = False) -> list[Any]:
    """Retourne les colonnes applicatives hors identifiants et horodatages."""
    exclues = {"id", "cree_le", "modifie_le"}
    if not inclure_secret:
        exclues.update({"mot_de_passe_hash", "secret", "token_secret"})
    return [
        colonne
        for colonne in inspect(modele).columns
        if colonne.key not in exclues
    ]


def _valeur_etrangere(
    session: Session,
    colonne: Any,
    valeur_actuelle: object | None,
    cle_widget: str,
) -> object | None:
    """Affiche une sélection lisible des valeurs disponibles pour une FK."""
    reference = next(iter(colonne.foreign_keys), None)
    if reference is None:
        return None
    table_cible = reference.column.table
    lignes = list(session.execute(select(table_cible)).mappings().all())
    if not lignes and not colonne.nullable:
        return None

    def libelle(ligne: Any) -> str:
        """Construit une étiquette de sélection sans exposer de secrets."""
        for attribut in ("nom", "libelle", "reference", "code", "email", "numero"):
            valeur = ligne.get(attribut)
            if valeur and attribut not in {"mot_de_passe_hash", "secret"}:
                return str(valeur)
        return str(ligne[reference.column.key])

    valeurs = [ligne[reference.column.key] for ligne in lignes]
    etiquettes = {ligne[reference.column.key]: libelle(ligne) for ligne in lignes}
    if colonne.nullable:
        valeurs.insert(0, None)
        etiquettes[None] = "— Aucun —"
    index = valeurs.index(valeur_actuelle) if valeur_actuelle in valeurs else 0
    choix = st.selectbox(
        colonne.name.replace("_", " ").capitalize(),
        valeurs,
        index=index,
        format_func=lambda element: etiquettes[element],
        key=cle_widget,
    )
    return choix


def _champ_formulaire(
    session: Session,
    colonne: Any,
    valeur_actuelle: object | None,
    prefixe: str,
) -> object | None:
    """Affiche le widget adapté au type SQLAlchemy et retourne sa valeur."""
    cle = f"{prefixe}_{colonne.key}"
    etiquette = colonne.name.replace("_", " ").capitalize()
    type_sql = colonne.type
    if colonne.foreign_keys:
        return _valeur_etrangere(session, colonne, valeur_actuelle, cle)
    if colonne.key == "mot_de_passe_hash":
        saisie = st.text_input("Mot de passe", type="password", key=cle)
        if saisie:
            return hacher_mot_de_passe(saisie)
        return valeur_actuelle
    if isinstance(type_sql, Boolean):
        return st.checkbox(etiquette, value=bool(valeur_actuelle) if valeur_actuelle is not None else False, key=cle)
    if isinstance(type_sql, Numeric):
        if colonne.nullable and not st.checkbox(
            f"Renseigner {etiquette}", value=valeur_actuelle is not None, key=f"{cle}_present"
        ):
            return None
        decimales = type_sql.scale or 0
        valeur = float(valeur_actuelle) if valeur_actuelle is not None else 0.0
        etape = 10 ** (-decimales) if decimales else 1.0
        sortie = st.number_input(etiquette, value=valeur, step=etape, format=f"%.{decimales}f", key=cle)
        return Decimal(str(sortie))
    if isinstance(type_sql, Integer):
        if colonne.nullable and not st.checkbox(
            f"Renseigner {etiquette}", value=valeur_actuelle is not None, key=f"{cle}_present"
        ):
            return None
        valeur = int(valeur_actuelle) if valeur_actuelle is not None else 0
        return st.number_input(etiquette, value=valeur, step=1, key=cle)
    if isinstance(type_sql, DateTime):
        if colonne.nullable and not st.checkbox(
            f"Renseigner {etiquette}", value=valeur_actuelle is not None, key=f"{cle}_present"
        ):
            return None
        valeur = valeur_actuelle if isinstance(valeur_actuelle, datetime) else datetime.now(timezone.utc).replace(microsecond=0)
        saisie = st.text_input(etiquette + " (AAAA-MM-JJ HH:MM)", value=valeur.strftime("%Y-%m-%d %H:%M"), key=cle)
        try:
            parsed = datetime.fromisoformat(saisie)
            return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed
        except ValueError:
            st.caption("Date/heure attendue : AAAA-MM-JJ HH:MM.")
            return valeur
    if isinstance(type_sql, Date):
        if colonne.nullable and not st.checkbox(
            f"Renseigner {etiquette}", value=valeur_actuelle is not None, key=f"{cle}_present"
        ):
            return None
        valeur = valeur_actuelle if isinstance(valeur_actuelle, date) else date.today()
        return st.date_input(etiquette, value=valeur, key=cle)
    if isinstance(type_sql, String) and colonne.key in {"details", "adresse", "motif", "motif_perte"}:
        valeur = str(valeur_actuelle) if valeur_actuelle is not None else ""
        sortie = st.text_area(etiquette, value=valeur, key=cle)
    else:
        valeur = str(valeur_actuelle) if valeur_actuelle is not None else ""
        sortie = st.text_input(etiquette, value=valeur, key=cle)
    if colonne.nullable and not sortie.strip():
        return None
    return sortie


def _valeurs_formulaire(
    session: Session,
    modele: type[Any],
    objet: object | None,
    prefixe: str,
) -> dict[str, object | None]:
    """Construit le dictionnaire des valeurs du formulaire d'édition."""
    return {
        colonne.key: _champ_formulaire(
            session,
            colonne,
            getattr(objet, colonne.key, None) if objet is not None else None,
            prefixe,
        )
        for colonne in _colonnes_editables(modele, inclure_secret=True)
    }


def _libelle_objet(objet: object) -> str:
    """Retourne une étiquette courte pour un objet de liste."""
    if getattr(objet, "prenom", None) or getattr(objet, "nom", None):
        return f"{getattr(objet, 'prenom', '')} {getattr(objet, 'nom', '')}".strip()
    if getattr(objet, "titre", None):
        return str(getattr(objet, "titre"))
    for attribut in ("nom", "libelle", "reference", "code", "email", "numero"):
        valeur = getattr(objet, attribut, None)
        if valeur:
            return str(valeur)
    return str(getattr(objet, "id", objet))


def _libelle_ligne_reference(ligne: Any) -> str:
    """Construit un libellé humain à partir d'une ligne référencée."""
    if ligne.get("prenom") or ligne.get("nom"):
        return f"{ligne.get('prenom', '')} {ligne.get('nom', '')}".strip()
    if ligne.get("reference") and ligne.get("nom"):
        return f"{ligne['reference']} — {ligne['nom']}"
    if ligne.get("code") and ligne.get("nom"):
        return f"{ligne['code']} — {ligne['nom']}"
    for cle in ("nom", "titre", "libelle", "reference", "numero", "nom_utilisateur", "code", "email"):
        valeur = ligne.get(cle)
        if valeur:
            return str(valeur)
    return "Référence"


def _afficher_liste(
    session: Session,
    modele: type[Any],
    utilisateur_id: UUID,
    service_lister: Callable[[Session, UUID, str, object | None], list[object]] | None,
    filtre_colonne: str | None,
    filtre_options: list[tuple[object, str]] | None,
) -> list[object]:
    """Affiche les enregistrements avec un filtre textuel côté serveur."""
    recherche = st.text_input("Rechercher", key=f"recherche_{modele.__tablename__}").strip().casefold()
    valeur_filtre: object | None = None
    if filtre_colonne and filtre_options is not None:
        options = [None, *(valeur for valeur, _ in filtre_options)]
        libelles = {valeur: libelle for valeur, libelle in filtre_options}
        libelles[None] = "Toutes les catégories"
        valeur_filtre = st.selectbox(
            "Filtrer par catégorie",
            options,
            format_func=lambda valeur: libelles[valeur],
            key=f"filtre_{modele.__tablename__}",
        )
    if service_lister is not None:
        objets = service_lister(session, utilisateur_id, recherche, valeur_filtre)
    else:
        requete = select(modele)
        if filtre_colonne and valeur_filtre is not None:
            requete = requete.where(getattr(modele, filtre_colonne) == valeur_filtre)
        objets = list(session.scalars(requete).all())
    colonnes = _colonnes_editables(modele)
    if recherche and service_lister is None:
        objets = [
            objet for objet in objets
            if any(recherche in str(getattr(objet, colonne.key, "") or "").casefold() for colonne in colonnes)
        ]
    references: dict[str, dict[object, str]] = {}
    colonnes_visibles = []
    for colonne in colonnes:
        if colonne.key == "id" or colonne.key.endswith("_id") and not colonne.foreign_keys:
            continue
        reference = next(iter(colonne.foreign_keys), None)
        if reference is not None:
            table = reference.column.table
            lignes_reference = session.execute(select(table)).mappings().all()
            references[colonne.key] = {
                ligne[reference.column.key]: _libelle_ligne_reference(ligne)
                for ligne in lignes_reference
            }
        colonnes_visibles.append((colonne, reference))
    lignes = []
    for objet in objets:
        ligne: dict[str, str] = {}
        for colonne, reference in colonnes_visibles:
            valeur = getattr(objet, colonne.key, None)
            if reference is not None:
                valeur_affichee = ("—" if valeur is None else
                                   references[colonne.key].get(valeur, "Référence indisponible"))
            else:
                valeur_affichee = str(valeur) if valeur is not None else ""
            ligne[nom_colonne(colonne.key)] = valeur_affichee
        lignes.append(ligne)
    st.dataframe(lignes, use_container_width=True, hide_index=True)
    return objets


def afficher_crud(
    session: Session,
    modele: type[Any],
    module: str,
    utilisateur_id: UUID,
    titre: str | None = None,
    service_creer: Callable[[Session, UUID, dict[str, object | None]], object] | None = None,
    service_modifier: Callable[[Session, UUID, UUID, dict[str, object | None]], object] | None = None,
    service_supprimer: Callable[[Session, UUID, UUID], None] | None = None,
    service_lister: Callable[[Session, UUID, str, object | None], list[object]] | None = None,
    filtre_colonne: str | None = None,
    filtre_options: list[tuple[object, str]] | None = None,
    suppression_autorisee: bool = True,
    creation_autorisee: bool = True,
    modification_autorisee: bool = True,
) -> None:
    """Affiche le CRUD autorisé et délègue les écritures aux services fournis."""
    if not a_permission(session, utilisateur_id, module, "lire"):
        st.error("Vous n'avez pas le droit de consulter ces données.")
        return
    objets = _afficher_liste(
        session, modele, utilisateur_id, service_lister, filtre_colonne, filtre_options
    )
    peut_creer = creation_autorisee and a_permission(session, utilisateur_id, module, "creer")
    peut_modifier = modification_autorisee and a_permission(session, utilisateur_id, module, "modifier")
    peut_supprimer = suppression_autorisee and a_permission(session, utilisateur_id, module, "supprimer")

    onglets: list[str] = ["Liste"]
    if peut_creer:
        onglets.append("Créer")
    if peut_modifier and objets:
        onglets.append("Modifier")
    if peut_supprimer and objets:
        onglets.append("Supprimer")
    panneaux = st.tabs(onglets)
    index = 1
    if peut_creer:
        with panneaux[index]:
            with st.form(f"creer_{module}_{modele.__tablename__}"):
                valeurs = _valeurs_formulaire(session, modele, None, f"creer_{modele.__tablename__}")
                soumettre = st.form_submit_button("Créer")
            if soumettre:
                try:
                    if service_creer is not None:
                        service_creer(session, utilisateur_id, valeurs)
                    else:
                        objet = modele(**valeurs)
                        session.add(objet)
                        session.flush()
                        details = {
                            cle: str(valeur) if valeur is not None else None
                            for cle, valeur in valeurs.items()
                            if cle != "mot_de_passe_hash"
                        }
                        enregistrer_audit(session, utilisateur_id, module, "creer", objet, details)
                        session.commit()
                    st.success("Enregistrement créé.")
                    notifier_action("Enregistrement créé.")
                except Exception as erreur:
                    session.rollback()
                    st.error(f"Création impossible : {erreur}")
        index += 1
    if peut_modifier and objets:
        with panneaux[index]:
            selection = st.selectbox(
                "Enregistrement à modifier", objets, format_func=_libelle_objet,
                key=f"modifier_selection_{modele.__tablename__}",
            )
            avant = {col.key: getattr(selection, col.key) for col in _colonnes_editables(modele)}
            prefixe_modification = f"modifier_{modele.__tablename__}_{selection.id}"
            with st.form(prefixe_modification):
                valeurs = _valeurs_formulaire(session, modele, selection, prefixe_modification)
                soumettre = st.form_submit_button("Enregistrer les modifications")
            if soumettre:
                try:
                    if service_modifier is not None:
                        service_modifier(session, utilisateur_id, selection.id, valeurs)
                    else:
                        for nom, valeur in valeurs.items():
                            setattr(selection, nom, valeur)
                        session.flush()
                        apres = {
                            nom: str(valeur) if valeur is not None else None
                            for nom, valeur in valeurs.items()
                            if nom != "mot_de_passe_hash"
                        }
                        details = {"avant": {nom: str(valeur) if valeur is not None else None for nom, valeur in avant.items()}, "apres": apres}
                        enregistrer_audit(session, utilisateur_id, module, "modifier", selection, details)
                        session.commit()
                    st.success("Enregistrement modifié.")
                    notifier_action("Modifications enregistrées.")
                except Exception as erreur:
                    session.rollback()
                    st.error(f"Modification impossible : {erreur}")
        index += 1
    if peut_supprimer and objets:
        with panneaux[index]:
            selection = st.selectbox(
                "Enregistrement à supprimer", objets, format_func=_libelle_objet,
                key=f"supprimer_selection_{modele.__tablename__}",
            )
            confirmer = st.checkbox("Confirmer la suppression", key=f"confirmer_{modele.__tablename__}")
            if st.button("Supprimer", disabled=not confirmer, key=f"supprimer_{modele.__tablename__}"):
                details = {"avant": {col.key: str(getattr(selection, col.key, None)) for col in _colonnes_editables(modele)}}
                try:
                    if service_supprimer is not None:
                        service_supprimer(session, utilisateur_id, selection.id)
                    else:
                        enregistrer_audit(session, utilisateur_id, module, "supprimer", selection, details)
                        session.delete(selection)
                        session.commit()
                    st.success("Enregistrement supprimé.")
                    notifier_action("Enregistrement supprimé.")
                except Exception as erreur:
                    session.rollback()
                    st.error(f"Suppression impossible : {erreur}")
