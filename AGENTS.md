# Projet : mini-ERP inspiré d'Odoo (projet individuel M1 Data Science)

## Objectif
Construire un petit ERP modulaire, intégré et hébergé en ligne, inspiré
d'Odoo : un noyau commun, des modules métiers qui partagent les mêmes données
et communiquent par des flux (commande -> stock -> facture).

## Stack
- Python 3.11, Streamlit (interface), SQLAlchemy 2.x (accès base), Pandas,
  Plotly, Faker, statsmodels/scikit-learn (prévision)
- Base : SQLite en local, PostgreSQL (Neon) en production
- La connexion se fait via la variable d'environnement DATABASE_URL
  (st.secrets en production)

## Modules (8)
1. Noyau : utilisateurs, rôles, contacts (clients/fournisseurs dans une seule
   table), produits, catégories, journal d'audit
2. Ventes : devis -> commande -> livraison
3. Achats : demande d'achat -> commande fournisseur -> réception
4. Stocks : entrepôts, mouvements, niveaux, alertes de rupture
5. Facturation : factures clients/fournisseurs, paiements, TVA
6. CRM : opportunités, pipeline, activités
7. RH : départements, employés, congés
8. Analytics : KPI, dashboards, prévision des ventes

## Architecture
- core/ : socle (modèle de base, registre de modules, authentification,
  droits, générateur de pages CRUD, journal d'audit)
- modules/<nom>/ : models.py, services.py, views.py, manifest.py
- scripts/ : init_db.py, seed_demo.py
- tests/ : tests automatisés
- app.py : point d'entrée Streamlit, construit la navigation depuis le registre

## Règles d'architecture
- La logique métier est dans services.py, JAMAIS dans views.py
- views.py ne contient que de l'affichage et appelle les services
- Un module ne lit pas directement les tables d'un autre module : il passe
  par les services de ce module
- Chaque module s'enregistre via son manifest (nom, menus, modèles,
  permissions)
- Toutes les opérations qui touchent plusieurs modules se font dans UNE
  transaction (rollback complet en cas d'erreur)
- Le niveau de stock est calculé à partir des mouvements, jamais saisi à la main

## Rôles
admin, vendeur, acheteur, magasinier, comptable, manager RH.
Le menu n'affiche que les modules autorisés pour le rôle connecté.
Droits par module et par action (lire, créer, modifier, supprimer).

## Flux à garantir
1. Commande confirmée -> vérification du stock -> sortie de stock -> facture
   brouillon
2. Réception fournisseur -> entrée de stock -> facture fournisseur
3. Stock sous le seuil -> demande d'achat suggérée
4. Paiement enregistré -> statut de la facture mis à jour
5. Toute modification -> ligne dans le journal d'audit
6. Opportunité gagnée -> devis brouillon dans Ventes
7. Commande confirmée -> rattachée à l'employé vendeur

## Règles métier
- Une facture validée n'est plus modifiable (annulation par avoir simplifié)
- Les montants HT/TVA/TTC sont calculés automatiquement
- Un manager RH ne voit et ne valide que les congés de son équipe
- Un motif de perte est obligatoire pour une opportunité perdue

## Conventions de code
- Code et commentaires en français, docstrings sur toute fonction publique
- Typage Python partout
- Aucun secret dans le code
- Ne pas ajouter de dépendance sans me le signaler
- Après chaque tâche : lister les fichiers modifiés et expliquer comment tester
- Faire des changements petits et vérifiables
