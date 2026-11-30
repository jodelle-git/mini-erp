"""Manifeste du module Analytics."""

MANIFEST = {
    "id": "analytics", "nom": "Analytics", "icone": "query_stats",
    "menus": [
        {"id": "tableau_bord", "libelle": "Tableau de bord"},
        {"id": "previsions", "libelle": "Prévisions"},
    ],
    "permissions": {
        "admin": ["lire", "creer", "modifier", "supprimer"],
        "vendeur": ["lire", "creer"], "acheteur": ["lire", "creer"],
        "magasinier": ["lire", "creer"], "comptable": ["lire", "creer"],
        "manager_rh": ["lire", "creer"],
        "direction": ["lire"],
    },
}
