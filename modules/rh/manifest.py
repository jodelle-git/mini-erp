"""Manifeste du module Ressources humaines."""

MANIFEST = {
    "id": "rh", "nom": "Ressources humaines", "icone": "groups",
    "menus": [
        {"id": "departements", "libelle": "Départements"},
        {"id": "employes", "libelle": "Employés"},
        {"id": "conges", "libelle": "Demandes de congé"},
    ],
    "permissions": {
        "admin": ["lire", "creer", "modifier", "supprimer"],
        "manager_rh": ["lire", "creer", "modifier"],
        "direction": ["lire"],
    },
}
