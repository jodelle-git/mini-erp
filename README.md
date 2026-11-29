# Mini-ERP

Squelette d'un mini-ERP modulaire inspiré d'Odoo, réalisé avec Python et Streamlit.
Les dossiers métier sont préparés; la logique métier n'est pas encore implémentée.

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
streamlit run app.py
```

L'application de départ affiche « ERP démarré » dans le navigateur.
La commande `python -m scripts.init_db` crée le schéma local SQLite et affiche
le nombre et le nom de chaque table.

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
