"""Réinitialise le mot de passe d'un compte dans l'espace d'une entreprise.

Usage : python -m scripts.reset_password [identifiant_entreprise] [nom_utilisateur]
Exemple : python -m scripts.reset_password techdistrib admin
"""

from __future__ import annotations

import sys
from getpass import getpass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select  # noqa: E402

from core.auth import hacher_mot_de_passe  # noqa: E402
from core.tenancy import creer_session_entreprise  # noqa: E402
from modules.noyau.models import Utilisateur  # noqa: E402


def main() -> None:
    identifiant_entreprise = sys.argv[1] if len(sys.argv) > 1 else "techdistrib"
    nom_utilisateur = sys.argv[2] if len(sys.argv) > 2 else "admin"

    nouveau = getpass(f"Nouveau mot de passe pour {nom_utilisateur} ({identifiant_entreprise}) : ")
    if len(nouveau) < 12:
        raise SystemExit("Mot de passe trop court : 12 caractères minimum.")
    if nouveau != getpass("Confirmez le mot de passe : "):
        raise SystemExit("Les deux mots de passe ne correspondent pas.")

    with creer_session_entreprise(identifiant_entreprise) as session:
        compte = session.scalar(
            select(Utilisateur).where(Utilisateur.nom_utilisateur == nom_utilisateur)
        )
        if compte is None:
            raise SystemExit(f"Compte « {nom_utilisateur} » introuvable dans {identifiant_entreprise}.")
        compte.mot_de_passe_hash = hacher_mot_de_passe(nouveau)
        compte.actif = True
        session.commit()
    print(f"Mot de passe de {nom_utilisateur} mis à jour.")


if __name__ == "__main__":
    main()