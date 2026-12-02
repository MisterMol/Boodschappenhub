"""Getypeerde, transactionele auditregistratie (CONTRIBUTING §7–8)."""

import json
import logging
import sqlite3
from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .logging_config import correlatie_id as huidige_correlatie_id

logger = logging.getLogger(__name__)


class AuditOpslagError(RuntimeError):
    """Verplichte auditopslag is niet beschikbaar; rollback is noodzakelijk."""


class AuditConflictError(ValueError):
    """Een audit-ID is al gebruikt voor een inhoudelijk andere gebeurtenis."""


class AuditDetails(BaseModel):
    """Begrensde feiten, zonder vrije tekst of geheime waarden."""

    model_config = ConfigDict(
        frozen=True, extra="forbid", strict=True, hide_input_in_errors=True
    )
    instelling: Literal["logniveau", "retentie_dagen", "voorbeeld"] | None = None
    aantal_regels: Annotated[int, Field(ge=0, le=2**63 - 1)] | None = None
    retentie_dagen: Annotated[int, Field(ge=1, le=3650)] | None = None


class AuditGebeurtenis(BaseModel):
    """Auditcontract v1; bewaar dezelfde identiteit en inhoud bij een retry."""

    model_config = ConfigDict(
        frozen=True, extra="forbid", strict=True, hide_input_in_errors=True
    )
    schema_versie: Literal[1] = 1
    audit_id: UUID = Field(default_factory=uuid4)
    tijdstip_utc: datetime = Field(default_factory=lambda: datetime.now(UTC))
    correlatie_id: UUID = Field(
        default_factory=lambda: huidige_correlatie_id.get() or uuid4()
    )
    uitvoering_id: UUID | None = None
    actor_type: Literal["gebruiker", "service", "systeem"]
    actor_id: UUID | Literal["boodschappenhub", "lokaal_beheer"]
    actie: Literal[
        "configuratie_gewijzigd",
        "toegang_geweigerd",
        "audit_bewaard",
        "audit_opgeschoond",
    ]
    object_type: Literal["instelling", "audit", "opslag"]
    object_id: UUID | Literal["logging", "audit", "database", "voorbeeld"]
    uitkomst: Literal["geslaagd", "mislukt", "geweigerd"]
    reden_code: (
        Literal[
            "bevestiging_ontbreekt",
            "niet_bevoegd",
            "opslag_onbeschikbaar",
            "interne_fout",
        ]
        | None
    ) = None
    details: AuditDetails = Field(default_factory=AuditDetails)

    @model_validator(mode="after")
    def valideer_contract(self) -> "AuditGebeurtenis":
        """Valideer tijd, actor, uitkomst en de details per gebeurtenis."""
        if self.tijdstip_utc.utcoffset() is None:
            raise ValueError("Audittijd moet een tijdzone hebben.")
        if self.actor_type == "gebruiker" and not isinstance(self.actor_id, UUID):
            raise ValueError("Gebruikersactor vereist een UUID.")
        if self.actor_type == "service" and self.actor_id != "boodschappenhub":
            raise ValueError("Onbekende serviceactor.")
        if self.actor_type == "systeem" and self.actor_id != "lokaal_beheer":
            raise ValueError("Onbekende systeemactor.")
        if (self.uitkomst == "geslaagd") != (self.reden_code is None):
            raise ValueError("Afwijkingen vereisen een veilige reden_code.")
        if self.actie == "toegang_geweigerd" and self.uitkomst != "geweigerd":
            raise ValueError("Toegangsweigering vereist uitkomst geweigerd.")
        velden = set(self.details.model_dump(exclude_none=True))
        verwacht = {
            "configuratie_gewijzigd": {"instelling"},
            "toegang_geweigerd": set(),
            "audit_bewaard": {"aantal_regels"},
            "audit_opgeschoond": {"aantal_regels", "retentie_dagen"},
        }[self.actie]
        if velden != verwacht:
            raise ValueError("Details passen niet bij de auditactie.")
        if self.actie == "configuratie_gewijzigd" and self.object_type != "instelling":
            raise ValueError("Configuratieactie vereist een instelling.")
        if self.actie in {"audit_bewaard", "audit_opgeschoond"} and (
            self.object_type != "audit" or self.object_id != "audit"
        ):
            raise ValueError("Auditbeheer vereist het auditobject.")
        return self


def registreer_auditgebeurtenis(
    verbinding: sqlite3.Connection, gebeurtenis: AuditGebeurtenis
) -> bool:
    """Schrijf binnen de transactie van de caller; commit nooit zelfstandig.

    Retourneer True bij insert, False bij exact dezelfde bestaande gebeurtenis.
    Hergebruik bij retries dezelfde event-inhoud. Voer een bijbehorende mutatie
    uitsluitend bij True uit. Elke opslagfout moet de hele transactie afbreken.
    """
    if not verbinding.in_transaction:
        raise AuditOpslagError("Audit vereist een actieve transactie.")
    # Maak ook expliciet geconstrueerde Pydantic-modellen opnieuw valideerbaar.
    gebeurtenis = AuditGebeurtenis.model_validate(
        gebeurtenis.model_dump(warnings=False)
    )
    gegevens = gebeurtenis.model_dump(mode="json")
    gegevens["tijdstip_utc"] = gebeurtenis.tijdstip_utc.astimezone(UTC).isoformat(
        timespec="microseconds"
    )
    gegevens["details"] = json.dumps(
        gebeurtenis.details.model_dump(exclude_none=True),
        sort_keys=True,
        separators=(",", ":"),
    )
    velden = tuple(gegevens)
    placeholders = ", ".join("?" for _ in velden)
    try:
        cursor = verbinding.execute(
            f"INSERT INTO audit_gebeurtenissen ({', '.join(velden)}) "
            f"VALUES ({placeholders}) ON CONFLICT(audit_id) DO NOTHING",
            tuple(gegevens.values()),
        )
        if cursor.rowcount == 1:
            return True
        bestaand = verbinding.execute(
            f"SELECT {', '.join(velden)} FROM audit_gebeurtenissen WHERE audit_id = ?",
            (str(gebeurtenis.audit_id),),
        ).fetchone()
        if bestaand is not None and tuple(bestaand) == tuple(gegevens.values()):
            return False
        raise AuditConflictError("Audit-ID heeft al een andere inhoud.")
    except sqlite3.Error as fout:
        logger.critical(
            "Verplichte auditopslag mislukt",
            extra={
                "gebeurtenis": "audit_opslag_mislukt",
                "context": {"foutcode": "audit_opslag_mislukt"},
            },
            exc_info=True,
        )
        raise AuditOpslagError("Auditinsert mislukt.") from fout
