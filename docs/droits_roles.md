# Droits des rôles et comptes de démonstration

## Matrice des permissions

`scripts/seed_base.py` charge le registre des huit modules et ajoute dans `permissions_role` les actions déclarées par leurs manifestes. La matrice ci-dessous reprend ces déclarations. Une case `—` signifie qu'aucune action n'est accordée pour ce rôle et ce module.

| Rôle | Noyau | Ventes | Achats | Stocks | Facturation | CRM | RH | Analytics |
|---|---|---|---|---|---|---|---|---|
| **admin** | lire, créer, modifier, supprimer | lire, créer, modifier, supprimer | lire, créer, modifier, supprimer | lire, créer, modifier, supprimer | lire, créer, modifier, supprimer | lire, créer, modifier, supprimer | lire, créer, modifier, supprimer | lire, créer, modifier, supprimer |
| **vendeur** | lire, créer, modifier | lire, créer, modifier | — | lire | lire | lire, créer, modifier | — | lire, créer |
| **acheteur** | lire, créer, modifier | — | lire, créer, modifier | lire | — | — | — | lire, créer |
| **magasinier** | lire | lire | lire | lire, créer, modifier | — | — | — | lire, créer |
| **comptable** | lire | — | — | — | lire, créer, modifier | — | — | lire, créer |
| **manager RH** (`manager_rh`) | lire | — | — | — | — | — | lire, créer, modifier | lire, créer |
| **direction** | lire (sans « Utilisateurs et rôles ») | lire | lire | lire | lire | lire | lire | lire |

Les actions sont propres à chaque module. Les restrictions de portée métier, par exemple la visibilité des congés d'équipe pour un manager RH, sont également appliquées par les services.

> Sur une base existante, `seed_base.py` ajoute les permissions manquantes et retire à `direction` les droits de création, modification et suppression.

## Comptes de démonstration

`scripts/seed_demo.py` assure les comptes ci-dessous : il les crée s'ils n'existent pas, leur attribue le rôle indiqué et réactive les comptes inactifs. Il ne remplace pas le mot de passe d'un compte existant. Pour les nouveaux comptes, le mot de passe provient de la variable d'environnement `ERP_DEMO_PASSWORD`.

| Identifiant | Nom de démonstration | Email lors de la création | Rôle |
|---|---|---|---|
| `admin` | Aline Tchana | `admin@techdistrib.cm` | admin |
| `vendeur` | Mireille Nguema | `vendeur@techdistrib.cm` | vendeur |
| `vendeur2` | Armand Fouda | `vendeur2@techdistrib.cm` | vendeur |
| `vendeur3` | Nadia Biloa | `vendeur3@techdistrib.cm` | vendeur |
| `direction` | Directeur Général | `direction@techdistrib.cm` | direction |
| `visiteur` | Visiteur Démo | `visiteur@techdistrib.cm` | direction (lecture seule) |
| `magasinier` | Samuel Nkoa | `magasinier@techdistrib.cm` | magasinier |
| `comptable` | Clarisse Mbarga | `comptable@techdistrib.cm` | comptable |
| `manager_rh` | Ruth Manga | `manager.rh@techdistrib.cm` | manager RH |

Le compte `direction` est lié à une fiche employé intitulée « Directeur Général » dans le département Commercial. Son mot de passe initial suit la même règle `ERP_DEMO_PASSWORD` que les autres comptes de démonstration.
