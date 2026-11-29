"""Manifeste du module CRM."""

MANIFEST = {
    "id": "crm", "nom": "CRM", "icone": "🤝",
    "menus": [
        {"id": "opportunites", "libelle": "Opportunités"},
        {"id": "activites", "libelle": "Activités"},
    ],
    "permissions": {
        "admin": ["lire", "creer", "modifier", "supprimer"],
        "vendeur": ["lire", "creer", "modifier"],
    },
}
