"""A01–A03: echte SQLite-transacties, auditfouten en herstel."""

import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from pydantic import ValidationError

from boodschappenhub.audit import (
    AuditConflictError,
    AuditDetails,
    AuditGebeurtenis,
    AuditOpslagError,
    registreer_auditgebeurtenis,
)
from boodschappenhub.logging_config import correlatie_id
from boodschappenhub.opslag import Opslag


@pytest.fixture
def opslag(tmp_path: Path) -> Opslag:
    """Maak alleen in een tijdelijke testmap een database en fictieve tabel."""
    store = Opslag(tmp_path / "var" / "test.sqlite3")
    store.initialiseer()
    with store.transactie() as verbinding:
        verbinding.execute("CREATE TABLE fictieve_instelling (waarde INTEGER NOT NULL)")
        verbinding.execute("INSERT INTO fictieve_instelling VALUES (0)")
    return store


def maak_gebeurtenis(**kwargs: object) -> AuditGebeurtenis:
    """Maak een voorbeeldgebeurtenis, uitsluitend voor tests."""
    waarden: dict[str, object] = {
        "actor_type": "service",
        "actor_id": "boodschappenhub",
        "actie": "configuratie_gewijzigd",
        "object_type": "instelling",
        "object_id": "voorbeeld",
        "uitkomst": "geslaagd",
        "details": AuditDetails(instelling="voorbeeld"),
    }
    waarden.update(kwargs)
    return AuditGebeurtenis.model_validate(waarden)


def tel_audit(store: Opslag) -> int:
    with store.transactie() as verbinding:
        rij = verbinding.execute("SELECT COUNT(*) FROM audit_gebeurtenissen").fetchone()
        return int(rij[0])


def test_atomair_en_idempotent(opslag: Opslag) -> None:
    gebeurtenis = maak_gebeurtenis()
    for _ in range(2):
        with opslag.transactie() as verbinding:
            if registreer_auditgebeurtenis(verbinding, gebeurtenis):
                verbinding.execute("UPDATE fictieve_instelling SET waarde = waarde + 1")
    with opslag.transactie() as verbinding:
        assert (
            verbinding.execute("SELECT waarde FROM fictieve_instelling").fetchone()[0]
            == 1
        )
    assert tel_audit(Opslag(opslag.databasepad)) == 1
    with pytest.raises(AuditConflictError), opslag.transactie() as verbinding:
        registreer_auditgebeurtenis(
            verbinding,
            gebeurtenis.model_copy(
                update={
                    "correlatie_id": uuid4(),
                }
            ),
        )
    assert tel_audit(opslag) == 1


def test_auditinsertfout_rollback(opslag: Opslag) -> None:
    with pytest.raises(AuditOpslagError), opslag.transactie() as verbinding:
        verbinding.execute("UPDATE fictieve_instelling SET waarde = 7")
        verbinding.execute(
            "CREATE TRIGGER test_fout BEFORE INSERT ON audit_gebeurtenissen "
            "BEGIN SELECT RAISE(ABORT, 'TEST_SECRET'); END"
        )
        registreer_auditgebeurtenis(verbinding, maak_gebeurtenis())
    with opslag.transactie() as verbinding:
        assert (
            verbinding.execute("SELECT waarde FROM fictieve_instelling").fetchone()[0]
            == 0
        )
        assert (
            verbinding.execute("SELECT COUNT(*) FROM audit_gebeurtenissen").fetchone()[
                0
            ]
            == 0
        )
    assert opslag.controleer_beschikbaarheid()


def test_domeinfout_rollback_en_afwijkingsaudit(opslag: Opslag) -> None:
    gebeurtenis = maak_gebeurtenis()
    with pytest.raises(RuntimeError), opslag.transactie() as verbinding:
        registreer_auditgebeurtenis(verbinding, gebeurtenis)
        verbinding.execute("UPDATE fictieve_instelling SET waarde = 9")
        raise RuntimeError("Domeinfout")
    assert tel_audit(opslag) == 0
    afwijking = maak_gebeurtenis(
        correlatie_id=gebeurtenis.correlatie_id,
        uitkomst="mislukt",
        reden_code="interne_fout",
    )
    with opslag.transactie() as verbinding:
        registreer_auditgebeurtenis(verbinding, afwijking)
    with opslag.transactie() as verbinding:
        assert (
            verbinding.execute("SELECT waarde FROM fictieve_instelling").fetchone()[0]
            == 0
        )
        assert (
            verbinding.execute("SELECT uitkomst FROM audit_gebeurtenissen").fetchone()[
                0
            ]
            == "mislukt"
        )


def test_validatie_en_actieve_transactie(opslag: Opslag) -> None:
    with pytest.raises(ValidationError):
        maak_gebeurtenis(actor_id="TEST_SECRET")
    with pytest.raises(ValidationError):
        maak_gebeurtenis(tijdstip_utc=datetime(2026, 12, 2))
    with pytest.raises(ValidationError):
        maak_gebeurtenis(details=AuditDetails(aantal_regels=1))
    with pytest.raises(ValidationError):
        AuditDetails.model_validate({"instelling": "voorbeeld", "token": "geheim"})
    with sqlite3.connect(opslag.databasepad) as verbinding:
        with pytest.raises(AuditOpslagError):
            registreer_auditgebeurtenis(verbinding, maak_gebeurtenis())


@pytest.mark.parametrize(
    "opdracht",
    [
        "UPDATE audit_gebeurtenissen SET uitkomst = 'mislukt'",
        "DELETE FROM audit_gebeurtenissen",
        (
            "INSERT OR REPLACE INTO audit_gebeurtenissen "
            "SELECT * FROM audit_gebeurtenissen"
        ),
    ],
)
def test_normale_audit_is_append_only(opslag: Opslag, opdracht: str) -> None:
    with opslag.transactie() as verbinding:
        registreer_auditgebeurtenis(verbinding, maak_gebeurtenis())
    with pytest.raises(sqlite3.IntegrityError), opslag.transactie() as verbinding:
        verbinding.execute(opdracht)
    assert tel_audit(opslag) == 1


def test_retentie_grens_en_bevestiging(opslag: Opslag) -> None:
    nu = datetime(2026, 12, 2, tzinfo=UTC)
    with opslag.transactie() as verbinding:
        for dagen in (91, 90, 89):
            registreer_auditgebeurtenis(
                verbinding,
                maak_gebeurtenis(
                    tijdstip_utc=nu - timedelta(days=dagen),
                ),
            )
    with pytest.raises(PermissionError):
        opslag.schoon_audit_op(90, bevestigd=False, nu=nu)
    assert tel_audit(opslag) == 4
    assert opslag.schoon_audit_op(90, bevestigd=True, nu=nu) == 1
    with opslag.transactie() as verbinding:
        acties = verbinding.execute(
            "SELECT actie FROM audit_gebeurtenissen ORDER BY actie"
        ).fetchall()
    assert acties == [
        ("audit_opgeschoond",),
        ("configuratie_gewijzigd",),
        ("configuratie_gewijzigd",),
        ("toegang_geweigerd",),
    ]


def test_retentie_rollback_bij_auditfout(opslag: Opslag) -> None:
    nu = datetime.now(UTC)
    with opslag.transactie() as verbinding:
        registreer_auditgebeurtenis(
            verbinding,
            maak_gebeurtenis(
                tijdstip_utc=nu - timedelta(days=100),
            ),
        )
        verbinding.execute(
            "CREATE TRIGGER test_fout BEFORE INSERT ON audit_gebeurtenissen "
            "BEGIN SELECT RAISE(ABORT, 'TEST_SECRET'); END"
        )
    assert not opslag.controleer_beschikbaarheid()
    with pytest.raises(AuditOpslagError):
        opslag.schoon_audit_op(90, bevestigd=True, nu=nu)
    assert tel_audit(opslag) == 1


def test_backup_en_herstel(opslag: Opslag, tmp_path: Path) -> None:
    with opslag.transactie() as verbinding:
        registreer_auditgebeurtenis(verbinding, maak_gebeurtenis())
    herstelmap = tmp_path / "herstel"
    herstelmap.mkdir(mode=0o700)
    kopie = herstelmap / "backup.sqlite3"
    opslag.maak_backup(kopie)
    assert tel_audit(opslag) == 2
    hersteld = Opslag(kopie)
    assert hersteld.controleer_beschikbaarheid()
    assert tel_audit(hersteld) == 1
    with pytest.raises(FileExistsError):
        opslag.maak_backup(kopie)
    assert tel_audit(hersteld) == 1


def test_audit_volgt_actieve_correlatie() -> None:
    """De audit neemt de bestaande vertrouwde keten-ID automatisch over."""
    keten = uuid4()
    token = correlatie_id.set(keten)
    try:
        assert maak_gebeurtenis().correlatie_id == keten
    finally:
        correlatie_id.reset(token)
