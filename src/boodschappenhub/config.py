"""Centrale, gevalideerde configuratie (CONTRIBUTING §9)."""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Final

SERVICE: Final = "boodschappenhub"
HOST: Final = "127.0.0.1"


class ConfiguratieError(ValueError):
    """Configuratie is ongeldig; de melding bevat nooit de ingevoerde waarde."""


@dataclass(frozen=True, slots=True)
class Configuratie:
    """Procesconfiguratie, zonder geheime instellingen of importbijwerkingen."""

    datamap: Path
    omgeving: str = "ontwikkeling"
    logniveau: str = "INFO"
    poort: int = 8765

    def __post_init__(self) -> None:
        """Weiger ongeldige waarden voordat opslag of server wordt geopend."""
        if not isinstance(self.datamap, Path) or not self.datamap.is_absolute():
            raise ConfiguratieError("Datamap moet een absoluut pad zijn.")
        if self.omgeving not in {"ontwikkeling", "test", "productie"}:
            raise ConfiguratieError("Ongeldige omgeving.")
        if self.logniveau not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
            raise ConfiguratieError("Ongeldig logniveau.")
        if self.omgeving == "productie" and self.logniveau == "DEBUG":
            raise ConfiguratieError("DEBUG is niet toegestaan in productie.")
        if type(self.poort) is not int or not 1024 <= self.poort <= 65535:
            raise ConfiguratieError("Poort moet tussen 1024 en 65535 liggen.")

    @property
    def databasepad(self) -> Path:
        """Geef het enige databasepad voor deze service."""
        return self.datamap / "boodschappenhub.sqlite3"


def lees_configuratie(waarden: Mapping[str, str] | None = None) -> Configuratie:
    """Lees de omgeving bij startup; valideer zonder geheimen te tonen."""
    bron = os.environ if waarden is None else waarden
    try:
        datamap = Path(bron.get("BH_DATAMAP", str(Path.cwd() / "var")))
        poort = int(bron.get("BH_POORT", "8765"))
    except (ValueError, TypeError) as fout:
        raise ConfiguratieError("Ongeldige configuratie.") from fout
    return Configuratie(
        datamap=datamap,
        omgeving=bron.get("BH_OMGEVING", "ontwikkeling"),
        logniveau=bron.get("BH_LOGNIVEAU", "INFO"),
        poort=poort,
    )
