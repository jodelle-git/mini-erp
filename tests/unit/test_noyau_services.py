"""Tests unitaires des services métier du module Noyau."""

from __future__ import annotations

import unittest
from decimal import Decimal

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from core.auth import verifier_mot_de_passe
from core.base import Base
from core.database import charger_modeles
from modules.noyau import services
from modules.noyau.models import JournalAudit, Role, Utilisateur, permissions_role, utilisateur_roles


class TestsServicesNoyau(unittest.TestCase):
    """Vérifie les écritures métier, les permissions et le journal d'audit."""

    def setUp(self) -> None:
        """Crée une base SQLite isolée avec un admin et un vendeur."""
        charger_modeles()
        self.moteur = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.moteur)
        self.session = Session(self.moteur, expire_on_commit=False)
        role_admin = Role(code="admin", libelle="Administrateur")
        role_vendeur = Role(code="vendeur", libelle="Vendeur")
        self.admin = Utilisateur(
            nom_utilisateur="admin-test", email="admin-test@example.test",
            mot_de_passe_hash="hachage-test", actif=True,
        )
        self.vendeur = Utilisateur(
            nom_utilisateur="vendeur-test", email="vendeur-test@example.test",
            mot_de_passe_hash="hachage-test", actif=True,
        )
        self.session.add_all([role_admin, role_vendeur, self.admin, self.vendeur])
        self.session.flush()
        self.session.execute(
            utilisateur_roles.insert(),
            [
                {"utilisateur_id": self.admin.id, "role_id": role_admin.id},
                {"utilisateur_id": self.vendeur.id, "role_id": role_vendeur.id},
            ],
        )
        droits = []
        for action in ("lire", "creer", "modifier", "supprimer"):
            droits.append({"role_id": role_admin.id, "module": "noyau", "action": action})
        for action in ("lire", "creer", "modifier"):
            droits.append({"role_id": role_vendeur.id, "module": "noyau", "action": action})
        self.session.execute(permissions_role.insert(), droits)
        self.session.commit()

    def tearDown(self) -> None:
        """Ferme la session et libère le moteur de test."""
        self.session.close()
        self.moteur.dispose()

    def test_contact_peut_avoir_les_deux_types_et_est_audite(self) -> None:
        """Le service conserve les deux rôles et écrit une trace d'audit."""
        contact = services.creer_contact(
            self.session, self.admin.id, "Client fournisseur", {"client", "fournisseur"},
            "contact@example.test", "555-0101", "Adresse test",
        )
        self.assertEqual(
            services.types_du_contact(self.session, self.admin.id, contact.id),
            frozenset({"client", "fournisseur"}),
        )
        services.modifier_contact(
            self.session, self.admin.id, contact.id, "Contact renommé", {"client"},
            "contact@example.test", "555-0102", "Nouvelle adresse",
        )
        self.assertEqual(services.types_du_contact(self.session, self.admin.id, contact.id), {"client"})
        nombre = self.session.scalar(select(func.count(JournalAudit.id)))
        self.assertEqual(nombre, 2)

    def test_desactivation_contact_plutot_que_suppression(self) -> None:
        """Le contact reste en base et sa désactivation est auditée."""
        contact = services.creer_contact(self.session, self.admin.id, "À désactiver", {"client"})
        services.desactiver_contact(self.session, self.admin.id, contact.id)
        self.assertIsNotNone(self.session.get(type(contact), contact.id))
        self.assertFalse(self.session.get(type(contact), contact.id).actif)
        self.assertEqual(
            services.lister_contacts(self.session, self.admin.id, actifs_seulement=True), []
        )

    def test_categorie_hierarchique_refuse_un_cycle(self) -> None:
        """Une catégorie enfant ne peut pas devenir l'ancêtre de son parent."""
        racine = services.creer_categorie(self.session, self.admin.id, "Racine")
        enfant = services.creer_categorie(self.session, self.admin.id, "Enfant", racine.id)
        with self.assertRaises(ValueError):
            services.modifier_categorie(self.session, self.admin.id, racine.id, "Racine", enfant.id)

    def test_produit_filtre_par_categorie_et_valide_tva(self) -> None:
        """La recherche renvoie les produits de la catégorie et refuse une TVA invalide."""
        categorie = services.creer_categorie(self.session, self.admin.id, "Boissons")
        produit = services.creer_produit(
            self.session, self.admin.id, "BOIS-01", "Boisson", "unite",
            Decimal("3.50"), Decimal("1.20"), Decimal("18"), categorie.id,
        )
        resultat = services.lister_produits(self.session, self.admin.id, "bois", categorie.id)
        self.assertEqual([element.id for element in resultat], [produit.id])
        with self.assertRaises(ValueError):
            services.creer_produit(
                self.session, self.admin.id, "BOIS-02", "Autre", "unite",
                Decimal("1"), Decimal("1"), Decimal("101"), categorie.id,
            )

    def test_creation_et_reinitialisation_compte_admin_seulement(self) -> None:
        """Le vendeur est refusé; l'admin crée et réinitialise un mot de passe haché."""
        with self.assertRaises(PermissionError):
            services.creer_utilisateur(
                self.session, self.vendeur.id, "nouveau", "nouveau@example.test",
                "MotDePasseInitial!", {"vendeur"},
            )
        compte = services.creer_utilisateur(
            self.session, self.admin.id, "nouveau", "nouveau@example.test",
            "MotDePasseInitial!", {"vendeur"},
        )
        self.assertTrue(verifier_mot_de_passe("MotDePasseInitial!", compte.mot_de_passe_hash))
        services.reinitialiser_mot_de_passe(
            self.session, self.admin.id, compte.id, "MotDePasseNouveau!"
        )
        compte = self.session.get(Utilisateur, compte.id)
        self.assertTrue(verifier_mot_de_passe("MotDePasseNouveau!", compte.mot_de_passe_hash))
        self.assertFalse(verifier_mot_de_passe("MotDePasseInitial!", compte.mot_de_passe_hash))


if __name__ == "__main__":
    unittest.main()
