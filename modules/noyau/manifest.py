"""Manifeste du noyau et droits initiaux du référentiel partagé."""

MANIFEST = {
    "id": "noyau", "nom": "Noyau", "icone": "home",
    "menus": [
        {"id": "contacts", "libelle": "Contacts"},
        {"id": "produits", "libelle": "Produits"},
        {"id": "categories", "libelle": "Catégories de produits"},
        {"id": "utilisateurs", "libelle": "Utilisateurs et rôles"},
    ],
    "permissions": {
        "admin": ["lire", "creer", "modifier", "supprimer"],
        "vendeur": ["lire", "creer", "modifier"],
        "acheteur": ["lire", "creer", "modifier"],
        "magasinier": ["lire"], "comptable": ["lire"], "manager_rh": ["lire"],
        "direction": ["lire"],
    },
}
