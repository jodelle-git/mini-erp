"""Crée le schéma SQL et affiche les tables enregistrées."""

from core.base import Base
from core.database import charger_modeles
from core.tenancy import assurer_espace_entreprise


def main() -> None:
    """Crée les tables de l'espace cible puis affiche leur nombre et leur nom."""
    entreprise = assurer_espace_entreprise()
    charger_modeles()
    noms_tables = sorted(Base.metadata.tables)
    print(f"{entreprise.nom} ({entreprise.identifiant}) — tables : {len(noms_tables)}")
    for nom in noms_tables:
        print(f"- {nom}")


if __name__ == "__main__":
    main()
