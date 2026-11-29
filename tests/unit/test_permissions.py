"""Tests unitaires des droits stockés dans les tables de rôles."""

from __future__ import annotations

import unittest
from uuid import UUID

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from core.base import Base
from core.database import charger_modeles
from core.permissions import (
    ACTIONS_AUTORISEES,
    a_permission,
    actions_autorisees,
    exiger_permission,
    roles_utilisateur,
)
from modules.noyau.models import Role, Utilisateur, permissions_role, utilisateur_roles


class TestsPermissions(unittest.TestCase):
    """Vérifie les permissions effectives combinées de plusieurs rôles."""

    def setUp(self) -> None:
        """Prépare un schéma SQLite isolé et deux utilisateurs de test."""
        charger_modeles()
        self.moteur = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.moteur)
        self.session = Session(self.moteur)
        vendeur = Role(code="vendeur", libelle="Vendeur")
        lecteur = Role(code="lecteur_test", libelle="Lecteur test")
        sans_droit = Role(code="sans_droit_test", libelle="Sans droit")
        self.vendeur = Utilisateur(
            nom_utilisateur="test-vendeur",
            email="vendeur@example.test",
            mot_de_passe_hash="non-utilise",
            actif=True,
        )
        self.inactif = Utilisateur(
            nom_utilisateur="test-inactif",
            email="inactif@example.test",
            mot_de_passe_hash="non-utilise",
            actif=True,
        )
        self.session.add_all([vendeur, lecteur, sans_droit, self.vendeur, self.inactif])
        self.session.flush()
        self.session.execute(
            utilisateur_roles.insert(),
            [
                {"utilisateur_id": self.vendeur.id, "role_id": vendeur.id},
                {"utilisateur_id": self.vendeur.id, "role_id": lecteur.id},
                {"utilisateur_id": self.inactif.id, "role_id": sans_droit.id},
            ],
        )
        self.session.execute(
            permissions_role.insert(),
            [
                {"role_id": vendeur.id, "module": "ventes", "action": "lire"},
                {"role_id": vendeur.id, "module": "ventes", "action": "creer"},
                {"role_id": lecteur.id, "module": "achats", "action": "lire"},
            ],
        )
        self.session.commit()

    def tearDown(self) -> None:
        """Ferme la session et détruit la base SQLite de test."""
        self.session.close()
        self.moteur.dispose()

    def test_actions_du_role_sur_son_module(self) -> None:
        """Le vendeur lit et crée dans Ventes, mais ne peut pas supprimer."""
        self.assertTrue(a_permission(self.session, self.vendeur.id, "ventes", "lire"))
        self.assertTrue(a_permission(self.session, self.vendeur.id, "ventes", "creer"))
        self.assertFalse(a_permission(self.session, self.vendeur.id, "ventes", "supprimer"))

    def test_droits_de_plusieurs_roles_sont_unis(self) -> None:
        """Les droits de lecture de deux rôles couvrent deux modules distincts."""
        self.assertTrue(a_permission(self.session, self.vendeur.id, "achats", "lire"))
        self.assertEqual(
            actions_autorisees(self.session, self.vendeur.id, "ventes"),
            frozenset({"lire", "creer"}),
        )

    def test_aucun_droit_par_defaut(self) -> None:
        """Un rôle sans permission explicite ne reçoit aucun accès implicite."""
        self.assertFalse(a_permission(self.session, self.inactif.id, "ventes", "lire"))
        self.assertEqual(roles_utilisateur(self.session, self.inactif.id), {"sans_droit_test"})

    def test_action_inconnue_refusee(self) -> None:
        """Une action hors de la liste autorisée ne donne jamais accès."""
        self.assertFalse(a_permission(self.session, self.vendeur.id, "ventes", "exporter"))
        with self.assertRaises(PermissionError):
            exiger_permission(self.session, self.vendeur.id, "ventes", "supprimer")

    def test_liste_des_actions_connues(self) -> None:
        """La liste des actions couvre lecture, création, modification, suppression."""
        self.assertEqual(ACTIONS_AUTORISEES, {"lire", "creer", "modifier", "supprimer"})


if __name__ == "__main__":
    unittest.main()
