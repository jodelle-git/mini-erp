"""Découverte, validation et filtrage des manifestes de modules."""

from __future__ import annotations

from dataclasses import dataclass
from importlib import import_module
from typing import Mapping
from uuid import UUID

from sqlalchemy.orm import Session

from core.permissions import ACTIONS_AUTORISEES, a_permission

MODULES_APPLICATION = (
    "noyau", "ventes", "achats", "stocks", "facturation", "crm", "rh", "analytics",
)


@dataclass(frozen=True)
class MenuModule:
    """Entrée de navigation déclarée par un module."""

    id: str
    libelle: str


@dataclass(frozen=True)
class ManifesteModule:
    """Métadonnées et droits par défaut d'un module métier."""

    id: str
    nom: str
    icone: str
    menus: tuple[MenuModule, ...]
    permissions: Mapping[str, frozenset[str]]


def _valider_manifeste(module: str, donnees: object) -> ManifesteModule:
    """Valide et transforme un dictionnaire MANIFEST en objet typé."""
    if not isinstance(donnees, dict):
        raise ValueError(f"Le manifeste de '{module}' doit être un dictionnaire.")
    identifiant = donnees.get("id")
    nom = donnees.get("nom")
    icone = donnees.get("icone")
    menus_bruts = donnees.get("menus")
    permissions_brutes = donnees.get("permissions")
    if identifiant != module or not isinstance(nom, str) or not isinstance(icone, str):
        raise ValueError(f"Identité ou icône invalide dans le manifeste '{module}'.")
    if not isinstance(menus_bruts, (tuple, list)) or not menus_bruts:
        raise ValueError(f"Le manifeste '{module}' doit déclarer au moins un menu.")
    menus: list[MenuModule] = []
    for entree in menus_bruts:
        if not isinstance(entree, dict) or not entree.get("id") or not entree.get("libelle"):
            raise ValueError(f"Entrée de menu invalide dans le manifeste '{module}'.")
        menus.append(MenuModule(str(entree["id"]), str(entree["libelle"])))
    permissions: dict[str, frozenset[str]] = {}
    if not isinstance(permissions_brutes, dict):
        raise ValueError(f"Le manifeste '{module}' doit déclarer ses permissions.")
    for role, actions in permissions_brutes.items():
        droits = frozenset(actions)
        inconnues = droits - ACTIONS_AUTORISEES
        if inconnues:
            raise ValueError(f"Actions inconnues pour {role}/{module}: {sorted(inconnues)}")
        permissions[str(role)] = droits
    return ManifesteModule(module, nom, icone, tuple(menus), permissions)


def charger_registre() -> dict[str, ManifesteModule]:
    """Charge tous les manifestes des huit modules de l'application."""
    registre: dict[str, ManifesteModule] = {}
    for module in MODULES_APPLICATION:
        import_module(f"modules.{module}")
        module_manifeste = import_module(f"modules.{module}.manifest")
        manifeste = _valider_manifeste(module, getattr(module_manifeste, "MANIFEST", None))
        if manifeste.id in registre:
            raise ValueError(f"Identifiant de module dupliqué : {manifeste.id}.")
        registre[manifeste.id] = manifeste
    return registre


def modules_autorises(
    session: Session,
    utilisateur_id: UUID,
    registre: Mapping[str, ManifesteModule] | None = None,
) -> tuple[ManifesteModule, ...]:
    """Retourne les modules où l'utilisateur possède le droit de lecture."""
    manifestes = registre if registre is not None else charger_registre()
    return tuple(
        manifeste
        for identifiant, manifeste in manifestes.items()
        if a_permission(session, utilisateur_id, identifiant, "lire")
    )
