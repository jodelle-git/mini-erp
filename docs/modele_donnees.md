# Modèle de données de Phronesis

Modèle relationnel validé, avant implémentation des services. Les identifiants
des entités sont des UUID (PostgreSQL `UUID`, SQLite `CHAR(36)`). Chaque entité
hérite aussi des horodatages `cree_le` et `modifie_le`, sauf les tables
d'association qui ont une clé composée.

**Référentiels partagés :** `contacts` (Noyau, Ventes, Achats, CRM,
Facturation), `produits` (Noyau, Ventes, Achats, Stocks, Facturation) et
`employes` (RH, Ventes, Achats, CRM). `entrepots` est partagé par Stocks,
Ventes et Achats.

## Noyau

| Table | Colonnes (type) | Clés et contraintes |
|---|---|---|
| `utilisateurs` | `id UUID`, `nom_utilisateur VARCHAR(80)`, `email VARCHAR(254)`, `mot_de_passe_hash VARCHAR(255)`, `actif BOOLEAN` | PK `id`; nom d'utilisateur et email uniques et obligatoires |
| `roles` | `id UUID`, `code VARCHAR(40)`, `libelle VARCHAR(100)` | PK `id`; `code` unique |
| `utilisateur_roles` | `utilisateur_id UUID`, `role_id UUID` | PK composée; FKs vers utilisateurs et rôles; suppression en cascade |
| `permissions_role` | `role_id UUID`, `module VARCHAR(40)`, `action VARCHAR(20)` | PK composée; FK rôle; action parmi `lire`, `creer`, `modifier`, `supprimer` |
| **`contacts` 🔗** | `id UUID`, `nom VARCHAR(160)`, `email VARCHAR(254) NULL`, `telephone VARCHAR(40) NULL`, `adresse TEXT NULL`, `actif BOOLEAN` | PK `id`; email unique quand renseigné |
| `types_contact` | `contact_id UUID`, `type VARCHAR(20)` | PK composée; FK contact; type `client` ou `fournisseur` |
| `categories_produit` | `id UUID`, `nom VARCHAR(100)`, `parent_id UUID NULL` | PK `id`; FK parent autoréférente |
| **`produits` 🔗** | `id UUID`, `reference VARCHAR(60)`, `nom VARCHAR(160)`, `categorie_id UUID NULL`, `unite VARCHAR(20)`, `prix_vente NUMERIC(12,2)`, `cout_achat NUMERIC(12,2)`, `taux_tva NUMERIC(5,2)`, `actif BOOLEAN` | PK `id`; référence unique; FK catégorie; montants non négatifs; TVA entre 0 et 100 |
| `journal_audit` | `id UUID`, `utilisateur_id UUID NULL`, `action VARCHAR(40)`, `module VARCHAR(40)`, `type_entite VARCHAR(60)`, `entite_id UUID`, `horodatage TIMESTAMP`, `details JSON/TEXT NULL` | PK `id`; FK utilisateur facultative; `entite_id` est polymorphe et logique |

## Ventes

| Table | Colonnes (type) | Clés et contraintes |
|---|---|---|
| `devis` | `id UUID`, `numero VARCHAR(40)`, `client_id UUID`, `opportunite_id UUID NULL`, `cree_par UUID`, `date_devis DATE`, `valide_jusqu_au DATE NULL`, `statut VARCHAR(20)`, `devise CHAR(3)` | PK; numéro unique; FKs contact, opportunité, employé; statut CHECK ci-dessous |
| `lignes_devis` | `id UUID`, `devis_id UUID`, `produit_id UUID`, `description VARCHAR(255)`, `quantite NUMERIC(12,3)`, `prix_unitaire NUMERIC(12,2)`, `taux_tva NUMERIC(5,2)`, `remise_pct NUMERIC(5,2)` | PK; FKs obligatoires vers devis et produit; quantité > 0; prix ≥ 0; TVA/remise dans [0,100] |
| `commandes_vente` | `id UUID`, `numero VARCHAR(40)`, `devis_id UUID NULL`, `client_id UUID`, `vendeur_id UUID`, `date_commande DATE`, `statut VARCHAR(20)` | PK; numéro unique; FKs devis, contact, employé; devis unique si présent |
| `lignes_commande_vente` | `id UUID`, `commande_id UUID`, `produit_id UUID`, `description VARCHAR(255)`, `quantite NUMERIC(12,3)`, `prix_unitaire NUMERIC(12,2)`, `taux_tva NUMERIC(5,2)`, `remise_pct NUMERIC(5,2)` | PK; FKs obligatoires; quantité > 0; prix ≥ 0; TVA/remise dans [0,100] |
| `livraisons` | `id UUID`, `numero VARCHAR(40)`, `commande_id UUID`, `entrepot_id UUID`, `date_livraison DATE`, `statut VARCHAR(20)` | PK; numéro unique; FKs obligatoires vers commande et entrepôt |
| `lignes_livraison` | `id UUID`, `livraison_id UUID`, `ligne_commande_id UUID`, `quantite NUMERIC(12,3)` | PK; FKs obligatoires; quantité > 0 |

À la confirmation d'une commande, le futur service crée dans la même
transaction une livraison depuis l'entrepôt marqué par défaut, la valide
(`statut = livree`) et crée les mouvements de sortie correspondants. La base
garantit au plus un entrepôt par défaut via un index unique partiel; l'existence
d'un entrepôt par défaut doit être assurée par la configuration initiale.

## Achats et Stocks

| Table | Colonnes (type) | Clés et contraintes |
|---|---|---|
| `demandes_achat` | `id UUID`, `numero VARCHAR(40)`, `demandeur_id UUID`, `date_demande DATE`, `statut VARCHAR(30)` | PK; numéro unique; FK employé; statut CHECK |
| `lignes_demande_achat` | `id UUID`, `demande_id UUID`, `produit_id UUID`, `quantite NUMERIC(12,3)`, `motif TEXT NULL` | PK; FKs obligatoires; quantité > 0 |
| `commandes_achat` | `id UUID`, `numero VARCHAR(40)`, `fournisseur_id UUID`, `demande_id UUID NULL`, `date_commande DATE`, `statut VARCHAR(20)` | PK; numéro unique; FK contact et demande; statut CHECK |
| `lignes_commande_achat` | `id UUID`, `commande_achat_id UUID`, `produit_id UUID`, `quantite NUMERIC(12,3)`, `cout_unitaire NUMERIC(12,2)` | PK; FKs obligatoires; quantité > 0; coût ≥ 0; commande à une ou plusieurs lignes (invariant applicatif) |
| `receptions` | `id UUID`, `numero VARCHAR(40)`, `commande_achat_id UUID`, `entrepot_id UUID`, `date_reception DATE`, `statut VARCHAR(20)` | PK; numéro unique; FKs obligatoires vers commande et entrepôt |
| `lignes_reception` | `id UUID`, `reception_id UUID`, `ligne_commande_achat_id UUID`, `quantite NUMERIC(12,3)` | PK; FKs obligatoires; quantité > 0 |
| `entrepots` | `id UUID`, `code VARCHAR(30)`, `nom VARCHAR(100)`, `adresse VARCHAR(500) NULL`, `actif BOOLEAN`, `est_par_defaut BOOLEAN` | PK; code unique; index unique partiel n'autorisant qu'un entrepôt par défaut |
| `seuils_stock` | `id UUID`, `entrepot_id UUID`, `produit_id UUID`, `stock_minimum NUMERIC(12,3)` | PK; FKs; unique (`entrepot_id`, `produit_id`); seuil ≥ 0 |
| `mouvements_stock` | `id UUID`, `produit_id UUID`, `entrepot_id UUID`, `type VARCHAR(20)`, `sens VARCHAR(10)`, `quantite NUMERIC(12,3)`, `date_mouvement TIMESTAMP`, `origine_type VARCHAR(40)`, `origine_id UUID`, `cree_par UUID NULL` | PK; FKs produit, entrepôt, utilisateur; type parmi `vente`, `achat`, `ajustement`, `transfert`; sens `entree` ou `sortie`; quantité > 0 |

Le stock se calcule par produit et entrepôt : somme des quantités `entree`
moins somme des quantités `sortie`. Tout ajustement garde une quantité positive
et indique son sens. Le stock initial est un mouvement d'ajustement entrant.
Les alertes et suggestions d'achat comparent ce solde calculé au seuil.

## Facturation

| Table | Colonnes (type) | Clés et contraintes |
|---|---|---|
| `factures` | `id UUID`, `numero VARCHAR(40)`, `type VARCHAR(20)`, `contact_id UUID`, `commande_vente_id UUID NULL`, `commande_achat_id UUID NULL`, `facture_origine_id UUID NULL`, `date_emission DATE`, `date_echeance DATE NULL`, `statut VARCHAR(30)`, `devise CHAR(3)` | PK; numéro unique; FKs contact, commandes et facture d'origine; type `client`, `fournisseur`, `avoir`; au plus une commande source; avoir lié à une facture d'origine |
| `lignes_facture` | `id UUID`, `facture_id UUID`, `produit_id UUID NULL`, `description VARCHAR(255)`, `quantite NUMERIC(12,3)`, `prix_unitaire NUMERIC(12,2)`, `taux_tva NUMERIC(5,2)`, `remise_pct NUMERIC(5,2)` | PK; FK facture obligatoire et produit facultatif; quantité > 0; prix ≥ 0; TVA/remise dans [0,100] |
| `paiements` | `id UUID`, `facture_id UUID`, `date_paiement DATE`, `montant NUMERIC(12,2)`, `moyen VARCHAR(30)`, `reference VARCHAR(100) NULL` | PK; FK facture; montant > 0 |

Statuts facture persistés : `brouillon`, `validee`, `partiellement_payee`,
`payee`, `annulee`. `en_retard` n'est pas stocké; le service le calcule à
partir de `date_echeance` et de l'état de paiement. Les montants sont calculés
à partir des lignes; une facture validée est verrouillée. Un avoir est une
facture de type `avoir` reliée par `facture_origine_id`.

## CRM, RH et Analytics

| Table | Colonnes (type) | Clés et contraintes |
|---|---|---|
| `opportunites` | `id UUID`, `titre VARCHAR(160)`, `contact_id UUID`, `responsable_id UUID`, `etape VARCHAR(30)`, `probabilite SMALLINT`, `montant_estime NUMERIC(12,2) NULL`, `date_cloture_prevue DATE NULL`, `date_cloture_reelle DATE NULL`, `motif_perte TEXT NULL` | PK; FK contact/employé; étape dans `nouvelle`, `qualification`, `proposition`, `negociation`, `gagnee`, `perdue`; probabilité dans [0,100]; motif requis si perdue |
| `activites_crm` | `id UUID`, `opportunite_id UUID`, `responsable_id UUID`, `type VARCHAR(30)`, `sujet VARCHAR(160)`, `echeance TIMESTAMP NULL`, `terminee BOOLEAN` | PK; FKs opportunité et employé |
| `departements` | `id UUID`, `code VARCHAR(30)`, `nom VARCHAR(100)`, `responsable_id UUID NULL` | PK; code unique; FK responsable employé |
| **`employes` 🔗** | `id UUID`, `utilisateur_id UUID NULL`, `departement_id UUID NULL`, `manager_id UUID NULL`, `nom VARCHAR(100)`, `prenom VARCHAR(100)`, `email VARCHAR(254)`, `date_embauche DATE`, `actif BOOLEAN` | PK; FKs utilisateur, département, manager; utilisateur et email uniques |
| `types_conge` | `code VARCHAR(30)`, `libelle VARCHAR(100)`, `deduit_du_solde BOOLEAN` | PK `code` |
| `allocations_conge` | `employe_id UUID`, `type_conge_id VARCHAR(30)`, `annee SMALLINT`, `jours_alloues NUMERIC(6,2)` | PK composée; FKs employé/type; jours ≥ 0 |
| `demandes_conge` | `id UUID`, `employe_id UUID`, `type_conge_id VARCHAR(30)`, `date_debut DATE`, `date_fin DATE`, `motif TEXT NULL`, `statut VARCHAR(20)`, `valide_par UUID NULL`, `date_decision TIMESTAMP NULL` | PK; FKs employé, type, validateur; date début ≤ fin; statut CHECK |
| `executions_prevision` | `id UUID`, `cree_le TIMESTAMP`, `horizon_mois SMALLINT`, `methode VARCHAR(60)`, `parametres JSON/TEXT NULL` | PK; horizon > 0 |
| `previsions_vente` | `id UUID`, `execution_id UUID`, `periode DATE`, `montant_prevu NUMERIC(14,2)`, `borne_basse NUMERIC(14,2) NULL`, `borne_haute NUMERIC(14,2) NULL` | PK; FK exécution; période unique par exécution; borne basse ≤ haute |

Le solde de congé = jours alloués pour l'année et le type − jours ouvrés des
demandes approuvées dont le type a `deduit_du_solde = true`. Les demandes
refusées ou annulées ne sont pas déduites. Le décompte des jours ouvrés et
fériés est une règle applicative à définir; une demande couvrant plusieurs
années est répartie entre les allocations annuelles.

## Valeurs des statuts

| Colonne | Valeurs |
|---|---|
| `devis.statut` | `brouillon`, `envoye`, `accepte`, `refuse`, `expire`, `converti` |
| `commandes_vente.statut` | `brouillon`, `confirmee`, `en_cours`, `livree`, `annulee` |
| `commandes_achat.statut` | `brouillon`, `confirmee`, `partiellement_recue`, `recue`, `annulee` |
| `livraisons.statut` | `brouillon`, `preparee`, `expediee`, `livree`, `annulee` |
| `receptions.statut` | `brouillon`, `partielle`, `terminee`, `annulee` |
| `factures.statut` | `brouillon`, `validee`, `partiellement_payee`, `payee`, `annulee` |
| `demandes_achat.statut` | `brouillon`, `soumise`, `approuvee`, `refusee`, `partiellement_commandee`, `commandee`, `annulee` |
| `demandes_conge.statut` | `brouillon`, `soumise`, `approuvee`, `refusee`, `annulee` |

## Diagramme ER

```mermaid
erDiagram
    UTILISATEURS ||--o{ UTILISATEUR_ROLES : recoit
    ROLES ||--o{ UTILISATEUR_ROLES : attribue
    ROLES ||--o{ PERMISSIONS_ROLE : definit
    CONTACTS ||--o{ TYPES_CONTACT : classe
    CATEGORIES_PRODUIT o|--o{ CATEGORIES_PRODUIT : parent_de
    CATEGORIES_PRODUIT o|--o{ PRODUITS : classe
    UTILISATEURS o|--o{ JOURNAL_AUDIT : effectue
    UTILISATEURS o|--o| EMPLOYES : compte_de
    DEPARTEMENTS o|--o{ EMPLOYES : rattache
    EMPLOYES o|--o{ EMPLOYES : encadre
    EMPLOYES o|--o{ DEPARTEMENTS : responsable
    EMPLOYES ||--o{ DEMANDES_CONGE : demande
    TYPES_CONGE ||--o{ DEMANDES_CONGE : categorise
    EMPLOYES ||--o{ ALLOCATIONS_CONGE : recoit
    TYPES_CONGE ||--o{ ALLOCATIONS_CONGE : alloue

    CONTACTS ||--o{ OPPORTUNITES : concerne
    EMPLOYES ||--o{ OPPORTUNITES : responsable
    OPPORTUNITES ||--o{ ACTIVITES_CRM : suivie_par
    OPPORTUNITES o|--o{ DEVIS : convertie_en
    CONTACTS ||--o{ DEVIS : client
    EMPLOYES ||--o{ DEVIS : redige
    DEVIS ||--o{ LIGNES_DEVIS : contient
    PRODUITS ||--o{ LIGNES_DEVIS : reference
    DEVIS o|--o| COMMANDES_VENTE : converti_en
    CONTACTS ||--o{ COMMANDES_VENTE : client
    EMPLOYES ||--o{ COMMANDES_VENTE : vendeur
    COMMANDES_VENTE ||--o{ LIGNES_COMMANDE_VENTE : contient
    PRODUITS ||--o{ LIGNES_COMMANDE_VENTE : reference
    COMMANDES_VENTE ||--o{ LIVRAISONS : donne_lieu_a
    ENTREPOTS ||--o{ LIVRAISONS : expedie_depuis
    LIVRAISONS ||--o{ LIGNES_LIVRAISON : contient
    LIGNES_COMMANDE_VENTE ||--o{ LIGNES_LIVRAISON : livree_par

    EMPLOYES ||--o{ DEMANDES_ACHAT : demande
    DEMANDES_ACHAT ||--o{ LIGNES_DEMANDE_ACHAT : contient
    PRODUITS ||--o{ LIGNES_DEMANDE_ACHAT : concerne
    CONTACTS ||--o{ COMMANDES_ACHAT : fournisseur
    DEMANDES_ACHAT o|--o{ COMMANDES_ACHAT : origine
    COMMANDES_ACHAT ||--|{ LIGNES_COMMANDE_ACHAT : contient
    PRODUITS ||--o{ LIGNES_COMMANDE_ACHAT : achete
    COMMANDES_ACHAT ||--o{ RECEPTIONS : recue_par
    ENTREPOTS ||--o{ RECEPTIONS : recue_dans
    RECEPTIONS ||--o{ LIGNES_RECEPTION : contient
    LIGNES_COMMANDE_ACHAT ||--o{ LIGNES_RECEPTION : recue_en
    ENTREPOTS ||--o{ SEUILS_STOCK : definit
    PRODUITS ||--o{ SEUILS_STOCK : seuil_de
    ENTREPOTS ||--o{ MOUVEMENTS_STOCK : enregistre
    PRODUITS ||--o{ MOUVEMENTS_STOCK : concerne

    CONTACTS ||--o{ FACTURES : contact
    COMMANDES_VENTE o|--o{ FACTURES : source_vente
    COMMANDES_ACHAT o|--o{ FACTURES : source_achat
    FACTURES o|--o{ FACTURES : avoir_de
    FACTURES ||--o{ LIGNES_FACTURE : contient
    PRODUITS o|--o{ LIGNES_FACTURE : produit_facultatif
    FACTURES ||--o{ PAIEMENTS : reglee_par
    EXECUTIONS_PREVISION ||--o{ PREVISIONS_VENTE : produit
```

Les règles de confirmation de commande, validation RH selon l'équipe,
immutabilité des factures validées et audit des modifications sont appliquées
par les services. L'obligation d'avoir au moins une ligne enfant est une
contrainte interligne; elle doit être garantie à la création/validation du
document dans une transaction.
