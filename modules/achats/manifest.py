"""Manifeste du module Achats."""

MANIFEST = {
    "id": "achats", "nom": "Achats", "icone": "🧾",
    "menus": [
        {"id": "demandes", "libelle": "Demandes d'achat"},
        {"id": "commandes", "libelle": "Commandes fournisseurs"},
        {"id": "receptions", "libelle": "Réceptions"},
    ],
    "permissions": {
        "admin": ["lire", "creer", "modifier", "supprimer"],
        "acheteur": ["lire", "creer", "modifier"], "magasinier": ["lire"],
    },
}
