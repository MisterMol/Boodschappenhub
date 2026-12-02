"""Eigen SQLite-opslag, schema, transacties en lokaal beheer (standaard §8/11)."""

import logging
import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from time import monotonic
from typing import Final

from .audit import AuditDetails, AuditGebeurtenis, registreer_auditgebeurtenis

logger = logging.getLogger(__name__)
SCHEMA_VERSIE: Final = 1
_SCHEMA: Final = {
    "audit_gebeurtenissen": """CREATE TABLE audit_gebeurtenissen (
        schema_versie INTEGER NOT NULL CHECK(schema_versie = 1),
        audit_id TEXT PRIMARY KEY NOT NULL,
        tijdstip_utc TEXT NOT NULL,
        correlatie_id TEXT NOT NULL,
        uitvoering_id TEXT,
        actor_type TEXT NOT NULL CHECK(actor_type IN ('gebruiker','service','systeem')),
        actor_id TEXT NOT NULL,
        actie TEXT NOT NULL,
        object_type TEXT NOT NULL,
        object_id TEXT NOT NULL,
        uitkomst TEXT NOT NULL CHECK(uitkomst IN ('geslaagd','mislukt','geweigerd')),
        reden_code TEXT,
        details TEXT NOT NULL CHECK(json_valid(details))
    )""",
    "audit_tijdstip_idx": """CREATE INDEX audit_tijdstip_idx
        ON audit_gebeurtenissen(tijdstip_utc)""",
    "audit_geen_update": """CREATE TRIGGER audit_geen_update
        BEFORE UPDATE ON audit_gebeurtenissen
        BEGIN SELECT RAISE(ABORT, 'Audit is append-only'); END""",
    "audit_geen_delete": """CREATE TRIGGER audit_geen_delete
        BEFORE DELETE ON audit_gebeurtenissen
        WHEN audit_opschoning_toegestaan() != 1
        BEGIN SELECT RAISE(ABORT, 'Audit is append-only'); END""",
}


class OpslagError(RuntimeError):
    """Database of schema is niet bruikbaar."""


class Opslag:
    """Open korte verbindingen; deel nooit een globale SQLite-verbinding."""

    def __init__(self, databasepad: Path) -> None:
        """Bewaar alleen het pad; maak geen database aan bij constructie."""
        self.databasepad = databasepad

    def _controleer_rechten(self) -> None:
        # Bescherm eigen runtimebestanden; geen chmod op bestaande bestanden.
        for pad in (self.databasepad.parent, self.databasepad):
            if pad.is_symlink() or pad.stat().st_mode & 0o077:
                raise OpslagError("Datamap of database heeft onveilige rechten.")
            if pad.stat().st_uid != os.getuid():
                raise OpslagError("Datamap of database heeft een andere eigenaar.")
        if not self.databasepad.is_file():
            raise OpslagError("Database is geen regulier bestand.")

    @contextmanager
    def _verbinding(self, *, opschoning: bool = False) -> Iterator[sqlite3.Connection]:
        self._controleer_rechten()
        verbinding = sqlite3.connect(
            self.databasepad.as_uri() + "?mode=rw",
            uri=True,
            timeout=2.0,
            isolation_level=None,
        )
        try:
            verbinding.execute("PRAGMA foreign_keys=ON")
            verbinding.execute("PRAGMA recursive_triggers=ON")
            verbinding.execute("PRAGMA synchronous=FULL")
            # Triggers blokkeren gewone wijzigingen; de lokale DB-eigenaar kan
            # dit omzeilen. Dit is geen forensisch onveranderbare opslag.
            verbinding.create_function(
                "audit_opschoning_toegestaan", 0, lambda: int(opschoning)
            )
            yield verbinding
        finally:
            verbinding.close()

    def _controleer_schema(self, verbinding: sqlite3.Connection) -> None:
        versie = verbinding.execute("PRAGMA user_version").fetchone()[0]
        if versie != SCHEMA_VERSIE:
            raise OpslagError("Onbekende of ontbrekende schemaversie.")
        for naam, sql in _SCHEMA.items():
            rij = verbinding.execute(
                "SELECT sql FROM sqlite_master WHERE name = ?", (naam,)
            ).fetchone()
            if rij is None or " ".join(rij[0].split()) != " ".join(sql.split()):
                raise OpslagError("Vereist schema of audittrigger wijkt af.")

    def initialiseer(self) -> None:
        """Maak schema v1 expliciet aan; bestaande databases nooit overschrijven."""
        pad = self.databasepad
        pad.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if pad.parent.is_symlink() or pad.parent.stat().st_mode & 0o077:
            raise OpslagError("Datamap moet privé zijn (0700).")
        try:
            descriptor = os.open(pad, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            with self._verbinding() as verbinding:
                self._controleer_schema(verbinding)
            return
        os.close(descriptor)
        # Een mislukte initialisatie blijft zichtbaar; verwijder nooit stil.
        with self._verbinding() as verbinding:
            verbinding.execute("BEGIN IMMEDIATE")
            for sql in _SCHEMA.values():
                verbinding.execute(sql)
            verbinding.execute(f"PRAGMA user_version={SCHEMA_VERSIE}")
            verbinding.commit()
            self._controleer_schema(verbinding)
        logger.info("Opslag gereed", extra={"gebeurtenis": "opslag_geinitialiseerd"})

    @contextmanager
    def transactie(self) -> Iterator[sqlite3.Connection]:
        """Commit samen of rollback bij iedere fout; geen impliciete migraties."""
        with self._verbinding() as verbinding:
            verbinding.execute("BEGIN IMMEDIATE")
            try:
                self._controleer_schema(verbinding)
                yield verbinding
                verbinding.commit()
            except BaseException:
                verbinding.rollback()
                raise

    def controleer_beschikbaarheid(self) -> bool:
        """Controleer schema en auditinsert met rollback; bewaar geen testevent."""
        try:
            with self._verbinding() as verbinding:
                verbinding.execute("BEGIN IMMEDIATE")
                try:
                    self._controleer_schema(verbinding)
                    registreer_auditgebeurtenis(
                        verbinding,
                        AuditGebeurtenis(
                            actor_type="service",
                            actor_id="boodschappenhub",
                            actie="audit_bewaard",
                            object_type="audit",
                            object_id="audit",
                            uitkomst="geslaagd",
                            details=AuditDetails(aantal_regels=0),
                        ),
                    )
                finally:
                    verbinding.rollback()
        except (OSError, sqlite3.Error, RuntimeError):
            return False
        return True

    def maak_backup(self, bestemming: Path) -> None:
        """Maak een consistente, nieuwe SQLite-back-up; nooit een bestand vervangen.

        Alleen voor lokaal beheer. De back-up bevat het snapshot vóór registratie
        van de beheeractie. Bij een auditfout wordt de nieuwe back-up verwijderd.
        """
        if bestemming.resolve() == self.databasepad.resolve():
            raise OpslagError("Back-up mag niet de bron zijn.")
        if bestemming.parent.stat().st_mode & 0o077:
            raise OpslagError("Back-upmap moet privé zijn (0700).")
        descriptor = os.open(bestemming, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(descriptor)
        try:
            with self._verbinding() as bron:
                self._controleer_schema(bron)
                doel = sqlite3.connect(bestemming)
                try:
                    deadline = monotonic() + 10

                    def bewaak_backup(status: int, resterend: int, totaal: int) -> None:
                        if monotonic() > deadline:
                            raise OpslagError("Back-up heeft tijdslimiet bereikt.")

                    bron.backup(doel, pages=128, progress=bewaak_backup, sleep=0.1)
                    self._controleer_schema(doel)
                    if doel.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                        raise OpslagError("Back-upintegriteit mislukt.")
                    aantal = doel.execute(
                        "SELECT COUNT(*) FROM audit_gebeurtenissen"
                    ).fetchone()[0]
                finally:
                    doel.close()
            with self.transactie() as verbinding:
                registreer_auditgebeurtenis(
                    verbinding,
                    AuditGebeurtenis(
                        actor_type="systeem",
                        actor_id="lokaal_beheer",
                        actie="audit_bewaard",
                        object_type="audit",
                        object_id="audit",
                        uitkomst="geslaagd",
                        details=AuditDetails(aantal_regels=aantal),
                    ),
                )
        except BaseException:
            bestemming.unlink(missing_ok=True)
            raise

    def schoon_audit_op(
        self, dagen: int, *, bevestigd: bool, nu: datetime | None = None
    ) -> int:
        """Verwijder uitsluitend oudere auditregels als expliciete lokale beheeractie.

        Geen scheduler. OS-bestandsrechten zijn de autorisatiegrens; bevestigd
        is een extra bedieningsbeveiliging, geen authenticatiebewijs.
        """
        if type(dagen) is not int or not 1 <= dagen <= 3650:
            raise ValueError("Retentie moet 1 tot 3650 dagen zijn.")
        if bevestigd is not True:
            with self.transactie() as verbinding:
                registreer_auditgebeurtenis(
                    verbinding,
                    AuditGebeurtenis(
                        actor_type="systeem",
                        actor_id="lokaal_beheer",
                        actie="toegang_geweigerd",
                        object_type="audit",
                        object_id="audit",
                        uitkomst="geweigerd",
                        reden_code="bevestiging_ontbreekt",
                    ),
                )
            raise PermissionError("Bevestiging voor auditopschoning ontbreekt.")
        tijdstip = datetime.now(UTC) if nu is None else nu
        if tijdstip.utcoffset() is None:
            raise ValueError("Tijdstip vereist een tijdzone.")
        grens = (tijdstip.astimezone(UTC) - timedelta(days=dagen)).isoformat(
            timespec="microseconds"
        )
        with self._verbinding(opschoning=True) as verbinding:
            verbinding.execute("BEGIN IMMEDIATE")
            try:
                self._controleer_schema(verbinding)
                aantal = verbinding.execute(
                    "DELETE FROM audit_gebeurtenissen WHERE tijdstip_utc < ?",
                    (grens,),
                ).rowcount
                registreer_auditgebeurtenis(
                    verbinding,
                    AuditGebeurtenis(
                        actor_type="systeem",
                        actor_id="lokaal_beheer",
                        actie="audit_opgeschoond",
                        object_type="audit",
                        object_id="audit",
                        tijdstip_utc=tijdstip,
                        uitkomst="geslaagd",
                        details=AuditDetails(
                            aantal_regels=aantal, retentie_dagen=dagen
                        ),
                    ),
                )
                verbinding.commit()
            except BaseException:
                verbinding.rollback()
                raise
        logger.info(
            "Auditopschoning afgerond",
            extra={
                "gebeurtenis": "audit_opgeschoond",
                "context": {"aantal_regels": aantal},
            },
        )
        return aantal
