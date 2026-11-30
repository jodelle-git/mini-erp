"""Crée le schéma SQL et affiche les tables enregistrées."""

from core.base import Base
from core.database import charger_modeles, creer_tables
from core.tenancy import creer_tables_registre, creer_moteur_entreprise, lister_entreprises


def main() -> None:
    """Crée toutes les tables puis affiche leur nombre et leur nom."""
    creer_tables_registre()
    entreprises = lister_entreprises()
    charger_modeles()
    noms_tables = sorted(Base.metadata.tables)
    for entreprise in entreprises:
        creer_tables(creer_moteur_entreprise(entreprise.identifiant, entreprise.emplacement))
        print(f"{entreprise.nom} ({entreprise.identifiant}) — tables : {len(noms_tables)}")
        for nom in noms_tables:
            print(f"- {nom}")


if __name__ == "__main__":
    main()
