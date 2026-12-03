"""Création des entrées du journal d'audit dans la transaction courante."""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from core.permissions import exiger_permission
from modules.noyau.models import JournalAudit
from modules.noyau.models import Utilisateur


def enregistrer_audit(
    session: Session,
    utilisateur_id: UUID | None,
    module: str,
    action: str,
    entite: object,
    details: dict[str, Any] | None = None,
) -> JournalAudit:
    """Ajoute une trace de modification sans valider la transaction appelante."""
    entite_id = getattr(entite, "id", None)
    if not isinstance(entite_id, UUID):
        raise ValueError("L'entité auditée doit posséder un identifiant UUID.")
    entree = JournalAudit(
        utilisateur_id=utilisateur_id,
        action=action,
        module=module,
        type_entite=type(entite).__name__,
        entite_id=entite_id,
        details=json.loads(json.dumps(details, ensure_ascii=False, default=str)) if details is not None else None,
    )
    session.add(entree)
    return entree


def lister_activites_recentes(
    session: Session, utilisateur_connecte_id: UUID, limite: int = 8
) -> list[dict[str, object]]:
    """Retourne les événements récents du journal avec un libellé d'acteur."""
    exiger_permission(session, utilisateur_connecte_id, "noyau", "lire")
    lignes = session.execute(
        select(JournalAudit.horodatage, JournalAudit.module, JournalAudit.action,
               JournalAudit.type_entite, Utilisateur.nom_utilisateur, JournalAudit.details,
               JournalAudit.utilisateur_id)
        .outerjoin(Utilisateur, Utilisateur.id == JournalAudit.utilisateur_id)
        .order_by(JournalAudit.horodatage.desc())
        .limit(max(1, min(limite, 50)))
    ).all()
    return [{"horodatage": heure, "module": module, "action": action,
             "entite": entite, "acteur": acteur or "Système", "details": details or {},
             "acteur_id": acteur_id}
            for heure, module, action, entite, acteur, details, acteur_id in lignes]
