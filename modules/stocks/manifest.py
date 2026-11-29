"""Manifeste du module Stocks."""

MANIFEST = {
    "id": "stocks", "nom": "Stocks", "icone": "📦",
    "menus": [
        {"id": "entrepots", "libelle": "Entrepôts"},
        {"id": "mouvements", "libelle": "Mouvements"},
        {"id": "alertes", "libelle": "Alertes de rupture"},
    ],
    "permissions": {
        "admin": ["lire", "creer", "modifier", "supprimer"],
        "magasinier": ["lire", "creer", "modifier"],
        "acheteur": ["lire"], "vendeur": ["lire"],
    },
}
