"""Création des entrées du journal d'audit dans la transaction courante."""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from modules.noyau.models import JournalAudit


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
