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
streamlit run app.py
```

À la première ouverture, Phronesis crée le registre global puis affiche la page
de bienvenue. Les scripts `python -m scripts.init_db` et
`python -m scripts.seed_base` restent disponibles pour l'initialisation
manuelle des espaces configurés.

## Créer une nouvelle entreprise

Depuis la page de bienvenue, choisissez **Créer mon entreprise**. L'assistant
demande le nom et l'identifiant court de l'entreprise, son emplacement, sa
devise, le taux de TVA par défaut, puis l'identifiant et le mot de passe masqué
du compte administrateur. La création est possible même si d'autres entreprises
sont déjà enregistrées.

Chaque entreprise utilise un espace de données isolé : un fichier
`data/<identifiant>.db` en local, ou un schéma PostgreSQL dédié lorsque
`DATABASE_URL` pointe vers PostgreSQL. Le registre global mémorise le nom,
l'identifiant, l'emplacement de l'espace et la date de création. À la validation,
Phronesis crée les tables, les rôles et permissions, le compte administrateur,
un entrepôt par défaut et les catégories initiales, puis ouvre une session dans
ce nouvel espace. Le mot de passe n'est pas stocké en clair. Le formulaire de
connexion commence par le choix de l'entreprise.

L'ancien espace **TechDistrib Cameroun** est migré et enregistré au premier
lancement si l'installation contient encore son ancienne base mono-entreprise.
Le bouton **Explorer la démo** ouvre directement l'espace TechDistrib avec le
compte `visiteur` en lecture seule.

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
