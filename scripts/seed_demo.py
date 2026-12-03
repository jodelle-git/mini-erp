"""Recrée un jeu de démonstration cohérent pour TechDistrib Cameroun."""

from __future__ import annotations

import os
import random
from calendar import monthrange
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Any
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from core.audit import enregistrer_audit
from core.auth import hacher_mot_de_passe
from core.base import Base
from core.permissions import ROLES_AUTORISES
from core.registry import charger_registre
from modules.noyau.models import (
    CategorieProduit,
    Contact,
    Entreprise,
    Produit,
    Role,
    Utilisateur,
    permissions_role,
    types_contact,
    utilisateur_roles,
)
from modules.achats import services as services_achats
from modules.crm import services as services_crm
from modules.rh import services as services_rh
from modules.rh.models import Departement, Employe
from modules.stocks import services as services_stocks
from modules.stocks.models import Entrepot, MouvementStock
from modules.ventes import services as services_ventes
from modules.ventes.services import LigneDevisSaisie


ENTREPRISE = "TechDistrib Cameroun"
MOT_DE_PASSE_ENV = "ERP_DEMO_PASSWORD"
ALEA = random.Random(20261130)
TVA = Decimal("19.25")

COMPTES_DEMO: dict[str, tuple[str, str, str]] = {
    "admin": ("admin@techdistrib.cm", "Aline", "Tchana"),
    "vendeur": ("vendeur@techdistrib.cm", "Mireille", "Nguema"),
    "vendeur2": ("vendeur2@techdistrib.cm", "Armand", "Fouda"),
    "vendeur3": ("vendeur3@techdistrib.cm", "Nadia", "Biloa"),
    "direction": ("direction@techdistrib.cm", "Directeur", "Général"),
    "visiteur": ("visiteur@techdistrib.cm", "Visiteur", "Démo"),
    "magasinier": ("magasinier@techdistrib.cm", "Samuel", "Nkoa"),
    "comptable": ("comptable@techdistrib.cm", "Clarisse", "Mbarga"),
    "manager_rh": ("manager.rh@techdistrib.cm", "Ruth", "Manga"),
}

DEPARTEMENTS = [
    ("COM", "Commercial"),
    ("LOG", "Logistique"),
    ("FIN", "Finance"),
]

CATEGORIES = [
    "Ordinateurs portables",
    "Composants",
    "Périphériques",
    "Réseau",
    "Consommables",
]

# Référence, désignation, prix de vente et coût d'achat en FCFA.
PRODUITS: list[tuple[str, str, int, int]] = [
    ("PC-HP-450G10", "HP ProBook 450 G10, Core i5, 16 Go, 512 Go", 685000, 552000),
    ("PC-LEN-E14G5", "Lenovo ThinkPad E14 Gen 5, Core i5, 16 Go", 745000, 602000),
    ("PC-DELL-L5440", "Dell Latitude 5440, Core i5, 16 Go, 512 Go", 895000, 728000),
    ("PC-ASU-B1502", "Asus ExpertBook B1, Core i5, 8 Go, 512 Go", 598000, 482000),
    ("PC-HP-255G10", "HP 255 G10, Ryzen 5, 8 Go, 512 Go", 465000, 374000),
    ("PC-LEN-V15G4", "Lenovo V15 Gen 4, Core i3, 8 Go, 256 Go", 398000, 321000),
    ("PC-DEL-VOST3520", "Dell Vostro 3520, Core i5, 8 Go, 512 Go", 585000, 472000),
    ("PC-ACER-ASPIRE5", "Acer Aspire 5, Core i5, 16 Go, 512 Go", 625000, 505000),
    ("CMP-RAM8-DDR4", "Mémoire vive DDR4 8 Go pour ordinateur portable", 24500, 16800),
    ("CMP-RAM16-DDR4", "Mémoire vive DDR4 16 Go pour ordinateur portable", 42000, 29800),
    ("CMP-SSD256-SATA", "SSD SATA 2,5 pouces 256 Go", 28500, 19600),
    ("CMP-SSD512-NVME", "SSD NVMe M.2 512 Go", 48500, 33900),
    ("CMP-SSD1T-NVME", "SSD NVMe M.2 1 To", 89500, 64200),
    ("CMP-HDD1T-25", "Disque dur externe 1 To USB 3.0", 49500, 35200),
    ("CMP-CHG-65W-USBC", "Chargeur USB-C 65 W pour ordinateur portable", 32500, 21800),
    ("CMP-BAT-HP-PRO", "Batterie de remplacement HP ProBook", 58500, 41200),
    ("PER-ECR-24-FHD", "Écran professionnel 24 pouces Full HD", 148000, 116000),
    ("PER-ECR-27-QHD", "Écran professionnel 27 pouces QHD", 248000, 198000),
    ("PER-CLAV-AZERTY", "Clavier filaire USB AZERTY", 12500, 7600),
    ("PER-CLAV-SANSFIL", "Clavier sans fil AZERTY avec pavé numérique", 24500, 15900),
    ("PER-SOURIS-USB", "Souris optique filaire USB", 6500, 3700),
    ("PER-SOURIS-SF", "Souris sans fil avec récepteur USB", 14500, 8900),
    ("PER-CASQUE-USB", "Casque avec microphone et connexion USB", 28500, 18200),
    ("PER-WEBCAM-FHD", "Webcam USB Full HD avec microphone", 38500, 26700),
    ("NET-ROUTEUR-AC", "Routeur Wi-Fi double bande AC1200", 38500, 25800),
    ("NET-ROUTEUR-AX", "Routeur Wi-Fi 6 AX1800", 78500, 56200),
    ("NET-SWITCH-8G", "Commutateur réseau Gigabit 8 ports", 32500, 21200),
    ("NET-SWITCH-24G", "Commutateur administrable Gigabit 24 ports", 198000, 154000),
    ("NET-AP-AC1200", "Point d'accès Wi-Fi AC1200", 68500, 47800),
    ("NET-CAT6-305", "Câble réseau Cat 6, boîte de 305 mètres", 89500, 63500),
    ("NET-RJ45-100", "Connecteurs RJ45 Cat 6, sachet de 100", 12500, 7600),
    ("NET-OND-1200", "Onduleur line-interactive 1200 VA", 98500, 73500),
    ("CON-TONER-HP85A", "Toner noir compatible HP LaserJet 85A", 28500, 17200),
    ("CON-TONER-CAN725", "Toner noir compatible Canon 725", 26500, 15900),
    ("CON-ENCRE-HP305", "Cartouche d'encre HP 305 noire", 14500, 8500),
    ("CON-PAPIER-A4-5", "Papier blanc A4 80 g, ramette de 500 feuilles", 3500, 2250),
    ("CON-PAPIER-A4-10", "Papier blanc A4 80 g, carton de 10 ramettes", 31500, 21800),
    ("CON-USB32-64", "Clé USB 3.2 de 64 Go", 8500, 5200),
    ("CON-USB32-128", "Clé USB 3.2 de 128 Go", 14500, 9300),
    ("CON-MULTIPRISE-6", "Multiprise parafoudre 6 prises", 18500, 11900),
]

CLIENTS = [
    "Société Générale de Distribution du Cameroun", "Cabinet Kema Conseil", "Bâtir Yaoundé SA",
    "AgroPlus Centre", "Transit Mfoundi", "Horizon BTP Cameroun", "Groupe Sawa Services",
    "Clinique La Grâce de Yaoundé", "Laboratoire Médical du Centre", "Institut Supérieur du Sahel",
    "Université des Montagnes - Yaoundé", "École Bilingue Les Pionniers", "Imprimerie du Mfoundi",
    "Cabinet d'architecture Nlonako", "Camtel Services région Centre", "Afriland Microfinance Centre",
    "Mutuelle des Enseignants du Centre", "Électricité et Froid du Cameroun", "Cabinet JurisLex Yaoundé",
    "Pharmacie du Rond-Point", "Média Horizon Cameroun", "Coopérative agricole du Mbam",
    "Fonds Régional de Développement", "Mairie de Yaoundé II", "Délégation régionale du Commerce Centre",
    "Hôpital de District de Biyem-Assi", "Société Camerounaise des Eaux - Centre", "Résidences Mont Fébé",
    "Transport Express Nyong", "Association Numérique pour Tous",
]

FOURNISSEURS = [
    "Camtel Distribution IT", "Africa Tech Supply", "Sawa Informatique Douala", "Global Computer Parts",
    "BureauPro Cameroun", "Réseaux & Solutions SARL", "LaserPrint Afrique", "Logistique Numérique Centrale",
]


def _date_mois(date_reference: date, decalage: int, jour: int = 1) -> date:
    """Retourne une date dans un mois relatif, en bornant le jour au calendrier."""
    index = date_reference.year * 12 + date_reference.month - 1 + decalage
    annee, mois_zero = divmod(index, 12)
    mois = mois_zero + 1
    return date(annee, mois, min(jour, monthrange(annee, mois)[1]))


def _auditer_creation(
    session: Session, utilisateur_id: UUID, module: str, entite: object, details: dict[str, Any]
) -> None:
    """Ajoute l'audit d'une création directe réalisée par cette seed."""
    enregistrer_audit(session, utilisateur_id, module, "seed_creer", entite, details)


def _charger_comptes_et_roles(session: Session) -> tuple[dict[str, Utilisateur], dict[str, Role]]:
    """Assure les rôles, droits et comptes de démonstration sans toucher aux comptes existants."""
    registre = charger_registre()
    roles: dict[str, Role] = {}
    for code, libelle in ROLES_AUTORISES.items():
        role = session.scalar(select(Role).where(Role.code == code))
        if role is None:
            role = Role(code=code, libelle=libelle)
            session.add(role)
            session.flush()
        roles[code] = role

    for module, manifeste in registre.items():
        for code_role, actions in manifeste.permissions.items():
            role = roles[code_role]
            for action in actions:
                existe = session.execute(
                    select(permissions_role.c.role_id).where(
                        permissions_role.c.role_id == role.id,
                        permissions_role.c.module == module,
                        permissions_role.c.action == action,
                    )
                ).first()
                if existe is None:
                    session.execute(permissions_role.insert().values(
                        role_id=role.id, module=module, action=action
                    ))

    session.execute(delete(permissions_role).where(
        permissions_role.c.role_id == roles["direction"].id,
        permissions_role.c.action.in_(["creer", "modifier", "supprimer"]),
    ))

    manquant = [nom for nom in COMPTES_DEMO if session.scalar(
        select(Utilisateur.id).where(Utilisateur.nom_utilisateur == nom)
    ) is None]
    mot_de_passe = os.environ.get(MOT_DE_PASSE_ENV, "")
    if manquant and not mot_de_passe:
        raise RuntimeError(
            f"Variable {MOT_DE_PASSE_ENV} obligatoire pour créer les comptes manquants : "
            + ", ".join(manquant)
        )

    utilisateurs: dict[str, Utilisateur] = {}
    for nom, (email, prenom, nom_famille) in COMPTES_DEMO.items():
        compte = session.scalar(select(Utilisateur).where(Utilisateur.nom_utilisateur == nom))
        cree = compte is None
        if compte is None:
            compte = Utilisateur(
                nom_utilisateur=nom,
                email=email,
                mot_de_passe_hash=hacher_mot_de_passe(mot_de_passe),
                actif=True,
            )
            session.add(compte)
            session.flush()
        elif not compte.actif:
            compte.actif = True

        role = roles[
            "vendeur" if nom in {"vendeur", "vendeur2", "vendeur3"}
            else "direction" if nom == "visiteur" else nom
        ]
        if nom == "visiteur":
            session.execute(delete(utilisateur_roles).where(
                utilisateur_roles.c.utilisateur_id == compte.id
            ))
        association = session.execute(select(utilisateur_roles.c.utilisateur_id).where(
            utilisateur_roles.c.utilisateur_id == compte.id,
            utilisateur_roles.c.role_id == role.id,
        )).first()
        if association is None:
            session.execute(utilisateur_roles.insert().values(
                utilisateur_id=compte.id, role_id=role.id
            ))
        utilisateurs[nom] = compte
        if cree:
            _auditer_creation(session, utilisateurs.get("admin", compte).id, "noyau", compte,
                              {"nom_utilisateur": nom, "role": role.code})

    # L'administrateur peut avoir été créé après les autres comptes dans une future évolution.
    administrateur = utilisateurs["admin"]
    for nom, compte in utilisateurs.items():
        if nom != "admin":
            _auditer_creation(session, administrateur.id, "noyau", compte,
                              {"role_demo": nom, "association_role": True})
    return utilisateurs, roles


def _vider_donnees_metier(session: Session) -> dict[str, int]:
    """Vide les tables métier en gardant les utilisateurs, rôles et leurs associations."""
    tables_protegees = {"utilisateurs", "roles", "permissions_role", "utilisateur_roles"}
    tables = [table for table in reversed(Base.metadata.sorted_tables)
              if table.name not in tables_protegees]

    # La relation responsable-département forme un cycle avec employes.departement_id.
    departements = Base.metadata.tables.get("departements")
    if departements is not None:
        session.execute(departements.update().values(responsable_id=None))

    compteurs: dict[str, int] = {}
    for table in tables:
        resultat = session.execute(table.delete())
        compteurs[table.name] = max(resultat.rowcount or 0, 0)
    session.flush()
    return compteurs


def _creer_referentiels(session: Session, utilisateurs: dict[str, Utilisateur]) -> dict[str, Any]:
    """Crée départements, employés, contacts, catégories et produits du distributeur."""
    admin_id = utilisateurs["admin"].id
    entreprise = Entreprise(
        singleton=1,
        nom=ENTREPRISE,
        ville="Yaoundé",
        pays="Cameroun",
        devise="FCFA",
        tva_par_defaut=TVA,
    )
    session.add(entreprise)
    session.flush()
    _auditer_creation(session, admin_id, "noyau", entreprise,
                      {"nom": entreprise.nom, "ville": entreprise.ville,
                       "pays": entreprise.pays, "devise": entreprise.devise,
                       "tva_par_defaut": str(entreprise.tva_par_defaut)})

    departements: dict[str, Departement] = {}
    for code, nom in DEPARTEMENTS:
        departement = Departement(code=code, nom=nom)
        session.add(departement)
        session.flush()
        departements[code] = departement
        _auditer_creation(session, admin_id, "rh", departement, {"entreprise": ENTREPRISE, "nom": nom})

    fiches = [
        ("admin", "Aline", "Tchana", "COM"),
        ("vendeur", "Mireille", "Nguema", "COM"),
        ("magasinier", "Samuel", "Nkoa", "LOG"),
        ("comptable", "Clarisse", "Mbarga", "FIN"),
        (None, "François", "Etoa", "LOG"),
        ("manager_rh", "Ruth", "Manga", "FIN"),
        ("vendeur2", "Armand", "Fouda", "COM"),
        ("vendeur3", "Nadia", "Biloa", "COM"),
        ("direction", "Directeur", "Général", "COM"),
        ("visiteur", "Visiteur", "Démo", "COM"),
    ]
    employes: list[Employe] = []
    for index, (compte_nom, prenom, nom, code_departement) in enumerate(fiches, start=1):
        email_local = (compte_nom or f"equipe{index}").replace("_", ".")
        employe = Employe(
            utilisateur_id=utilisateurs[compte_nom].id if compte_nom else None,
            departement_id=departements[code_departement].id,
            nom=nom,
            prenom=prenom,
            email=f"{email_local}.rh@techdistrib.cm",
            date_embauche=date.today() - timedelta(days=365 * (index + 1)),
            actif=True,
        )
        session.add(employe)
        session.flush()
        employes.append(employe)
        _auditer_creation(session, admin_id, "rh", employe,
                          {"prenom": prenom, "nom": nom, "departement": code_departement,
                           "utilisateur_id": employe.utilisateur_id})

    manager_rh = employes[5]
    for employe in employes[:5] + employes[6:8]:
        employe.manager_id = manager_rh.id
        _auditer_creation(session, admin_id, "rh", employe,
                          {"manager_id": manager_rh.id, "manager": manager_rh.prenom})
    responsables = {"COM": employes[1], "LOG": employes[2], "FIN": manager_rh}
    for code, responsable in responsables.items():
        departement = departements[code]
        departement.responsable_id = responsable.id
        _auditer_creation(session, admin_id, "rh", departement,
                          {"responsable_id": responsable.id, "responsable": responsable.prenom})

    categories: dict[str, CategorieProduit] = {}
    for nom in CATEGORIES:
        categorie = CategorieProduit(nom=nom)
        session.add(categorie)
        session.flush()
        categories[nom] = categorie
        _auditer_creation(session, admin_id, "noyau", categorie, {"nom": nom})

    clients: list[Contact] = []
    for index, nom in enumerate(CLIENTS, start=1):
        contact = Contact(
            nom=nom,
            email=f"achats{index:02d}@client-techdistrib.cm",
            telephone=f"+237 6{50 + index:02d} {index:03d} {index * 17 % 100:02d} {index * 31 % 100:02d}",
            adresse=f"Yaoundé, Région du Centre, Cameroun — compte client {index:02d}",
            actif=True,
        )
        session.add(contact)
        session.flush()
        session.execute(types_contact.insert().values(contact_id=contact.id, type="client"))
        clients.append(contact)
        _auditer_creation(session, admin_id, "noyau", contact,
                          {"types_contact": ["client"], "entreprise": ENTREPRISE})

    fournisseurs: list[Contact] = []
    for index, nom in enumerate(FOURNISSEURS, start=1):
        contact = Contact(
            nom=nom,
            email=f"commercial{index:02d}@fournisseur-tech.cm",
            telephone=f"+237 6{70 + index:02d} {index * 13 % 1000:03d} {index * 23 % 100:02d} {index * 41 % 100:02d}",
            adresse=("Douala, Région du Littoral" if index % 2 == 0 else "Yaoundé, Région du Centre"),
            actif=True,
        )
        session.add(contact)
        session.flush()
        session.execute(types_contact.insert().values(contact_id=contact.id, type="fournisseur"))
        fournisseurs.append(contact)
        _auditer_creation(session, admin_id, "noyau", contact,
                          {"types_contact": ["fournisseur"], "entreprise": ENTREPRISE})

    produits: list[Produit] = []
    for index, (reference, nom, prix_vente, cout_achat) in enumerate(PRODUITS):
        categorie = categories[CATEGORIES[index // 8]]
        produit = Produit(
            reference=reference,
            nom=nom,
            categorie_id=categorie.id,
            unite="unite",
            prix_vente=Decimal(prix_vente),
            cout_achat=Decimal(cout_achat),
            taux_tva=TVA,
            actif=True,
        )
        session.add(produit)
        session.flush()
        produits.append(produit)
        _auditer_creation(session, admin_id, "noyau", produit,
                          {"reference": reference, "categorie": categorie.nom,
                           "prix_vente_fcfa": prix_vente, "cout_achat_fcfa": cout_achat,
                           "taux_tva": str(TVA)})

    session.commit()
    return {
        "entreprise": entreprise,
        "departements": departements,
        "employes": employes,
        "categories": categories,
        "clients": clients,
        "fournisseurs": fournisseurs,
        "produits": produits,
    }


def _creer_stocks_initiaux(
    session: Session,
    utilisateur_id: UUID,
    produits: list[Produit],
) -> tuple[Entrepot, Entrepot]:
    """Crée les deux sites, leurs seuils et les entrées de stock d'ouverture."""
    yaounde = services_stocks.creer_entrepot(
        session, utilisateur_id, "YDE", "Yaoundé", "Zone industrielle de Bassa, Yaoundé", True
    )
    douala = services_stocks.creer_entrepot(
        session, utilisateur_id, "DLA", "Douala", "Zone portuaire de Douala", False
    )
    for index, produit in enumerate(produits):
        seuil_yde = Decimal("15")
        seuil_douala = Decimal("8")
        services_stocks.definir_seuil(session, utilisateur_id, yaounde.id, produit.id, seuil_yde)
        services_stocks.definir_seuil(session, utilisateur_id, douala.id, produit.id, seuil_douala)

        quantite_yde = Decimal("6") if index < 3 else Decimal(str(150 + index % 6 * 10))
        quantite_douala = Decimal("4") if index in {3, 4} else Decimal(str(45 + index % 5 * 5))
        services_stocks.enregistrer_ajustement(
            session, utilisateur_id, yaounde.id, produit.id, "entree", quantite_yde,
            "Stock initial de démonstration TechDistrib Cameroun",
        )
        services_stocks.enregistrer_ajustement(
            session, utilisateur_id, douala.id, produit.id, "entree", quantite_douala,
            "Stock initial de démonstration TechDistrib Cameroun",
        )
    # Les stocks d'ouverture précèdent les deux années de commandes historiques.
    date_ouverture = _date_mois(date.today().replace(day=1), -24)
    mouvements_initiaux = list(session.scalars(select(MouvementStock).where(
        MouvementStock.type == "ajustement",
        MouvementStock.origine_type == "ajustement_manuel",
    )).all())
    for mouvement in mouvements_initiaux:
        avant = mouvement.date_mouvement
        mouvement.date_mouvement = datetime.combine(date_ouverture, time(8), tzinfo=timezone.utc)
        enregistrer_audit(session, utilisateur_id, "stocks", "seed_historiser", mouvement,
                          {"date_ouverture": date_ouverture, "date_avant": avant})
    session.commit()
    return yaounde, douala


def _historiser_documents(
    session: Session,
    admin_id: UUID,
    commande: Any,
    livraison: Any,
    facture: Any,
    date_commande: date,
) -> None:
    """Affecte une date historique aux documents générés par les services Ventes."""
    devis = session.get(services_ventes.Devis, commande.devis_id)
    if devis is None:
        raise RuntimeError("Le devis source de la commande est introuvable.")
    avant = {
        "devis": devis.date_devis,
        "commande": commande.date_commande,
        "livraison": livraison.date_livraison,
        "facture": facture.date_emission,
        "echeance": facture.date_echeance,
    }
    devis.date_devis = date_commande
    commande.date_commande = date_commande
    livraison.date_livraison = date_commande
    facture.date_emission = date_commande
    facture.date_echeance = date_commande + timedelta(days=30)
    mouvements = list(session.scalars(select(MouvementStock).where(
        MouvementStock.origine_type == "livraison",
        MouvementStock.origine_id == livraison.id,
    )).all())
    for mouvement in mouvements:
        mouvement.date_mouvement = datetime.combine(date_commande, time(14), tzinfo=timezone.utc)
    session.flush()
    for module, entite, nom in (
        ("ventes", devis, "devis"),
        ("ventes", commande, "commande"),
        ("ventes", livraison, "livraison"),
        ("facturation", facture, "facture"),
    ):
        enregistrer_audit(session, admin_id, module, "seed_historiser", entite,
                          {"document": nom, "date": date_commande, "date_avant": avant[nom]})
    for mouvement in mouvements:
        enregistrer_audit(session, admin_id, "stocks", "seed_historiser", mouvement,
                          {"date_mouvement": date_commande, "livraison_id": livraison.id})
    session.commit()


def _creer_commandes_historiques(
    session: Session,
    vendeurs: list[Utilisateur],
    utilisateur_comptable_id: UUID,
    admin_id: UUID,
    clients: list[Contact],
    produits: list[Produit],
) -> tuple[int, int, int, int]:
    """Génère vingt-quatre cohortes mensuelles réparties entre trois vendeurs."""
    commandes_creees = 0
    factures_validees = 0
    paiements_crees = 0
    retards_sans_paiement = 0
    factures_anciennes = 0
    aujourd_hui = date.today()
    mois_courant = aujourd_hui.replace(day=1)
    produits_vendables = produits[5:]  # Les cinq références sous le seuil restent intactes.

    for index_mois in range(24):
        debut_mois = _date_mois(mois_courant, index_mois - 23)
        nb_commandes = 4 + index_mois // 6
        if debut_mois.month == 9:
            nb_commandes += 5
        for index_commande in range(nb_commandes):
            jour = ALEA.randint(1, monthrange(debut_mois.year, debut_mois.month)[1])
            date_commande = date(debut_mois.year, debut_mois.month, jour)
            if date_commande > aujourd_hui:
                date_commande = aujourd_hui
            selection = ALEA.sample(produits_vendables, k=ALEA.randint(2, 3))
            lignes = [
                LigneDevisSaisie(
                    produit_id=produit.id,
                    quantite=Decimal(ALEA.randint(1, 4)),
                    remise_pct=Decimal("5.00") if ALEA.random() < 0.15 else Decimal("0.00"),
                )
                for produit in selection
            ]
            client = ALEA.choice(clients)
            vendeur = vendeurs[commandes_creees % len(vendeurs)]
            devis = services_ventes.creer_devis(
                session,
                vendeur.id,
                client.id,
                lignes,
                valide_jusqu_au=aujourd_hui + timedelta(days=30),
            )
            # Le code monétaire de la zone CEMAC est XAF (FCFA), pas XOF.
            devis.devise = "XAF"
            enregistrer_audit(session, admin_id, "ventes", "seed_devise", devis,
                              {"devise": "XAF", "libelle": "FCFA"})
            session.commit()
            resultat = services_ventes.confirmer_devis(session, vendeur.id, devis.id)
            facture = resultat.facture
            _historiser_documents(
                session, admin_id, resultat.commande, resultat.livraison, facture, date_commande
            )

            from modules.facturation import services as services_facturation

            services_facturation.valider_facture(session, utilisateur_comptable_id, facture.id)
            factures_validees += 1
            etat = services_facturation.obtenir_etat_facture(session, facture)
            age_facture = (aujourd_hui - date_commande).days
            if age_facture < 30:
                # Une facture récente reste validée, sans paiement et non échue.
                facture.date_echeance = date_commande + timedelta(days=30)
                commandes_creees += 1
                continue

            if age_facture > 60:
                scenario_paiement = factures_anciennes % 100
                factures_anciennes += 1
                if scenario_paiement < 70:
                    ratio = Decimal("1")
                elif scenario_paiement < 85:
                    ratio = Decimal("0.40")
                    # Paiement partiel avec délai renégocié : pas encore en retard.
                    facture.date_echeance = aujourd_hui + timedelta(days=15)
                elif scenario_paiement < 92:
                    ratio = Decimal("0")
                else:
                    # Facture ancienne non échue après prolongation de délai.
                    facture.date_echeance = aujourd_hui + timedelta(days=15)
                    ratio = Decimal("0")
            else:
                # Les factures de 30 à 60 jours gardent une échéance future.
                facture.date_echeance = aujourd_hui + timedelta(days=15)
                scenario_paiement = commandes_creees % 5
                ratio = (
                    Decimal("1") if scenario_paiement == 0
                    else Decimal("0.40") if scenario_paiement == 1
                    else Decimal("0.65") if scenario_paiement == 3
                    else Decimal("0")
                )

            if ratio > 0:
                montant = (etat.total_ttc * ratio).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                services_facturation.enregistrer_paiement(
                    session,
                    utilisateur_comptable_id,
                    facture.id,
                    montant,
                    "virement" if ratio == Decimal("1") else "cheque",
                    reference=f"TDC-DEMO-{commandes_creees + 1:04d}",
                    date_paiement=min(date_commande + timedelta(days=18), aujourd_hui),
                )
                paiements_crees += 1
            else:
                if age_facture > 60 and scenario_paiement < 92:
                    retards_sans_paiement += 1
            commandes_creees += 1

    return commandes_creees, factures_validees, paiements_crees, retards_sans_paiement


def _creer_donnees_achats(
    session: Session,
    admin_id: UUID,
    fournisseurs: list[Contact],
    produits: list[Produit],
    entrepot: Entrepot,
) -> int:
    """Crée quatre demandes, commandes fournisseur et réceptions cohérentes."""
    nb_commandes = 0
    for index in range(4):
        demande = services_achats.creer_demande(session, admin_id, date.today())
        produits_cibles = [produits[8 + index * 2], produits[9 + index * 2]]
        for produit in produits_cibles:
            services_achats.ajouter_ligne_demande(
                session, admin_id, demande.id, produit.id,
                Decimal(18 + index * 3), f"Réapprovisionnement {ENTREPRISE}",
            )
        commande = services_achats.creer_commande_depuis_demande(
            session, admin_id, demande.id, fournisseurs[index].id
        )
        lignes_commande = services_achats.lister_lignes_commande(session, admin_id, commande.id)
        services_achats.recevoir_commande(
            session,
            admin_id,
            commande.id,
            entrepot.id,
            [(ligne.id, ligne.quantite) for ligne in lignes_commande],
            date.today(),
        )
        nb_commandes += 1
    return nb_commandes


def _creer_opportunites(
    session: Session,
    vendeur_id: UUID,
    employe_vendeur: Employe,
    clients: list[Contact],
    produits: list[Produit],
) -> tuple[int, int]:
    """Crée 60 opportunités réparties sur les six étapes CRM."""
    aujourd_hui = date.today()
    nombre_gagnees = 0
    stages_ouverts = [
        ("nouvelle", 10), ("qualification", 25),
        ("proposition", 50), ("negociation", 75),
    ]
    for index in range(60):
        if index < 12:
            etape, probabilite = stages_ouverts[0]
        elif index < 24:
            etape, probabilite = stages_ouverts[1]
        elif index < 36:
            etape, probabilite = stages_ouverts[2]
        elif index < 44:
            etape, probabilite = stages_ouverts[3]
        elif index < 52:
            etape, probabilite = "perdue", 0
        else:
            etape, probabilite = "negociation", 80
        client = clients[index % len(clients)]
        opportunite = services_crm.creer_opportunite(
            session,
            vendeur_id,
            titre=f"{client.nom} — renouvellement informatique {index + 1:02d}",
            contact_id=client.id,
            responsable_id=employe_vendeur.id,
            etape=etape,
            probabilite=probabilite,
            montant_estime=Decimal(850000 + index * 72500),
            date_cloture_prevue=aujourd_hui + timedelta(days=20 + index % 80),
            motif_perte=("Budget reporté à l'exercice suivant" if etape == "perdue" else None),
        )
        if index >= 52:
            produit = produits[8 + index % 30]
            services_crm.gagner_opportunite_avec_devis(
                session, vendeur_id, opportunite.id, produit.id,
                Decimal(1 + index % 3), Decimal("0.00"),
            )
            nombre_gagnees += 1
    return 60, nombre_gagnees


def _creer_donnees_rh(
    session: Session,
    admin_id: UUID,
    manager_rh_id: UUID,
    employes: list[Employe],
) -> int:
    """Crée les types, allocations et demandes de congé RH de démonstration."""
    services_rh.creer_type_conge(session, admin_id, "ANNUEL", "Congé annuel", True)
    services_rh.creer_type_conge(session, admin_id, "MALADIE", "Congé maladie", False)
    services_rh.creer_type_conge(session, admin_id, "EXCEPTIONNEL", "Congé exceptionnel", True)
    annees = {date.today().year, date.today().year - 1}
    for employe in employes:
        for annee in annees:
            services_rh.definir_allocation_conge(
                session, admin_id, employe.id, "ANNUEL", annee, Decimal("25.00")
            )
            services_rh.definir_allocation_conge(
                session, admin_id, employe.id, "EXCEPTIONNEL", annee, Decimal("5.00")
            )

    demandes_creees = 0
    aujourd_hui = date.today()
    for index in range(18):
        employe = employes[index % 5]  # Les cinq fiches hors manager forment son équipe.
        debut = aujourd_hui - timedelta(days=20 + index * 11)
        demande = services_rh.creer_demande_conge(
            session, manager_rh_id, employe.id, "ANNUEL", debut,
            debut + timedelta(days=1 + index % 2),
            f"Demande de congé de démonstration {index + 1:02d}",
        )
        decision = index % 3
        if decision == 0:
            services_rh.traiter_demande_conge(session, manager_rh_id, demande.id, True)
        elif decision == 1:
            services_rh.traiter_demande_conge(session, manager_rh_id, demande.id, False)
        demandes_creees += 1
    return demandes_creees


def initialiser_demo() -> dict[str, int]:
    """Réinitialise les données métier et recrée le jeu TechDistrib Cameroun."""
    from core.tenancy import (
        assurer_espace_entreprise,
        creer_session_entreprise,
        obtenir_identifiant_entreprise,
    )

    identifiant_entreprise = obtenir_identifiant_entreprise()
    entreprise_registre = assurer_espace_entreprise(identifiant_entreprise)
    with creer_session_entreprise(entreprise_registre.identifiant) as session:
        utilisateurs, _ = _charger_comptes_et_roles(session)
        lignes_supprimees = _vider_donnees_metier(session)
        session.commit()

        donnees = _creer_referentiels(session, utilisateurs)
        entrepot_yde, entrepot_douala = _creer_stocks_initiaux(
            session, utilisateurs["admin"].id, donnees["produits"]
        )
        commandes_crm, opportunites_gagnees = _creer_opportunites(
            session, utilisateurs["vendeur"].id, donnees["employes"][1],
            donnees["clients"], donnees["produits"],
        )
        demandes_conge = _creer_donnees_rh(
            session, utilisateurs["admin"].id, utilisateurs["manager_rh"].id,
            donnees["employes"],
        )
        commandes, factures, paiements, retards = _creer_commandes_historiques(
            session,
            [utilisateurs["vendeur"], utilisateurs["vendeur2"], utilisateurs["vendeur3"]],
            utilisateurs["comptable"].id,
            utilisateurs["admin"].id,
            donnees["clients"],
            donnees["produits"],
        )
        commandes_achat = _creer_donnees_achats(
            session, utilisateurs["admin"].id, donnees["fournisseurs"],
            donnees["produits"], entrepot_yde,
        )

        return {
            "comptes_conserves_ou_crees": len(utilisateurs),
            "departements": len(donnees["departements"]),
            "employes": len(donnees["employes"]),
            "entrepots": 2,
            "categories": len(donnees["categories"]),
            "produits": len(donnees["produits"]),
            "clients": len(donnees["clients"]),
            "fournisseurs": len(donnees["fournisseurs"]),
            "commandes_achat_receptionnees": commandes_achat,
            "opportunites": commandes_crm,
            "opportunites_gagnees_avec_devis": opportunites_gagnees,
            "demandes_conge": demandes_conge,
            "commandes_vente": commandes,
            "factures_validees": factures,
            "paiements": paiements,
            "factures_en_retard_sans_paiement": retards,
            "mouvements_stock": int(session.scalar(select(func.count()).select_from(MouvementStock)) or 0),
            "lignes_metier_purgees": sum(lignes_supprimees.values()),
            "yaounde_entrepot_par_defaut": int(entrepot_yde.est_par_defaut),
            "entrepot_douala_cree": int(entrepot_douala.id is not None),
        }


def main() -> None:
    """Lance la seed et affiche un résumé sans révéler les mots de passe."""
    resume = initialiser_demo()
    print(f"Jeu de démonstration créé pour {ENTREPRISE} — Yaoundé, Cameroun")
    for nom, valeur in resume.items():
        print(f"- {nom.replace('_', ' ').capitalize()} : {valeur}")
    print("Comptes : admin, vendeur, vendeur2, vendeur3, direction, visiteur, magasinier, comptable, manager_rh")
    print(f"Mot de passe des comptes créés : variable d'environnement {MOT_DE_PASSE_ENV}")


if __name__ == "__main__":
    main()
