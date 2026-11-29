"""Manifeste du module Analytics."""

MANIFEST = {
    "id": "analytics", "nom": "Analytics", "icone": "📊",
    "menus": [
        {"id": "tableau_bord", "libelle": "Tableau de bord"},
        {"id": "previsions", "libelle": "Prévisions"},
    ],
    "permissions": {
        "admin": ["lire", "creer", "modifier", "supprimer"],
        "vendeur": ["lire"], "acheteur": ["lire"], "magasinier": ["lire"],
        "comptable": ["lire"], "manager_rh": ["lire"],
    },
}
