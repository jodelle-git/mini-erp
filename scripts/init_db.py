"""Crée le schéma SQL et affiche les tables enregistrées."""

from core.base import Base
from core.database import charger_modeles, creer_tables, moteur


def main() -> None:
    """Crée toutes les tables puis affiche leur nombre et leur nom."""
    charger_modeles()
    creer_tables(moteur)
    noms_tables = sorted(Base.metadata.tables)
    print(f"Tables créées : {len(noms_tables)}")
    for nom in noms_tables:
        print(f"- {nom}")


if __name__ == "__main__":
    main()
