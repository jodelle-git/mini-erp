# Phronesis

ERP modulaire inspiré d'Odoo, réalisé avec Python et Streamlit.

## Prérequis

- Python 3.11
- `pip`

## Installation et lancement

Depuis la racine du projet, créez puis activez un environnement virtuel :

```powershell
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
```

Installez les dépendances et démarrez l'application :

```powershell
python -m pip install -r requirements.txt
python -m scripts.init_db
python -m scripts.seed_base
streamlit run app.py
```

Phronesis affiche l'écran de connexion; après initialisation des données,
connectez-vous avec le compte admin de démonstration.
La commande `python -m scripts.init_db` crée le schéma local SQLite et affiche
le nombre et le nom de chaque table.
`python -m scripts.seed_base` ajoute les six rôles, leurs permissions et un
compte `admin`. Le script demande un mot de passe masqué si
`ERP_ADMIN_PASSWORD` n'est pas défini; le mot de passe n'est jamais inscrit en
clair dans les fichiers du projet.

Le sous-titre de l'application est « ERP modulaire ». Les écrans essentiels
disponibles sont le Noyau, les Stocks, les Ventes et la Facturation.

Les tests unitaires des services Noyau et des permissions se lancent avec la
bibliothèque standard :

```powershell
python -m unittest discover -s tests/unit -p "test_*.py" -v
```

## Configuration

Copiez `.env.example` vers `.env` pour préparer la configuration locale de la
base. Le fichier `.env` est ignoré par Git. En production, les secrets doivent
être configurés dans l'environnement d'hébergement (par exemple dans
`.streamlit/secrets.toml`, également ignoré par Git).

## Organisation

- `core/` : emplacement des composants communs et du registre des modules.
- `modules/` : un sous-dossier par domaine métier.
- `scripts/` : scripts d'initialisation et de démonstration.
- `tests/` : emplacement des tests automatisés.
