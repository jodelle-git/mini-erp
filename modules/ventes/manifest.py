"""Manifeste du module Ventes."""

MANIFEST = {
    "id": "ventes", "nom": "Ventes", "icone": "shopping_cart",
    "menus": [
        {"id": "devis", "libelle": "Devis"},
        {"id": "commandes", "libelle": "Commandes"},
        {"id": "livraisons", "libelle": "Livraisons"},
    ],
    "permissions": {
        "admin": ["lire", "creer", "modifier", "supprimer"],
        "vendeur": ["lire", "creer", "modifier"], "magasinier": ["lire"],
        "direction": ["lire"],
    },
}
