"""Manifeste du module Facturation."""

MANIFEST = {
    "id": "facturation", "nom": "Facturation", "icone": "receipt_long",
    "menus": [
        {"id": "factures", "libelle": "Factures"},
        {"id": "paiements", "libelle": "Paiements"},
    ],
    "permissions": {
        "admin": ["lire", "creer", "modifier", "supprimer"],
        "comptable": ["lire", "creer", "modifier"], "vendeur": ["lire"],
        "direction": ["lire"],
    },
}
