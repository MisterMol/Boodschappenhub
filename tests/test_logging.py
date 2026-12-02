"""L01–L05: logcontract, context, redactie en foutgedrag."""

import asyncio
import io
import json
import logging
from datetime import datetime
from pathlib import Path
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

from boodschappenhub.config import Configuratie
from boodschappenhub.logging_config import (
    JsonFormatter,
    configureer_logging,
    correlatie_id,
    verzoek_id,
)
from boodschappenhub.main import maak_app


@pytest.mark.parametrize(
    "tijdstip,offset",
    [
        ("2026-03-29T00:59:59+00:00", "+01:00"),
        ("2026-03-29T01:00:00+00:00", "+02:00"),
        ("2026-10-25T00:59:59+00:00", "+02:00"),
        ("2026-10-25T01:00:00+00:00", "+01:00"),
    ],
)
def test_tijdzone_en_schema(tijdstip: str, offset: str) -> None:
    record = logging.LogRecord("fastapi", logging.INFO, "", 1, "geheim", (), None)
    record.created = datetime.fromisoformat(tijdstip).timestamp()
    regel = JsonFormatter("test").format(record)
    data = json.loads(regel)
    assert set(data) == {
        "schema_versie",
        "tijdstip_utc",
        "tijdstip_nederland",
        "service",
        "omgeving",
        "gebeurtenis_id",
        "gebeurtenis",
        "niveau",
        "onderdeel",
        "bericht",
        "correlatie_id",
        "context",
    }
    assert data["schema_versie"] == 1
    assert data["tijdstip_nederland"].endswith(offset)
    assert datetime.fromisoformat(data["tijdstip_nederland"]) == datetime.fromisoformat(
        data["tijdstip_utc"]
    )
    assert UUID(data["gebeurtenis_id"])
    assert data["correlatie_id"] is None
    assert data["context"] == {}
    assert "geheim" not in regel
    assert "\n" not in regel


def test_geen_dubbele_handlers_en_niveau(tmp_path: Path) -> None:
    stream = io.StringIO()
    lib = logging.getLogger("uvicorn.error")
    oud = io.StringIO()
    lib.addHandler(logging.StreamHandler(oud))
    for _ in range(2):
        configureer_logging(Configuratie(tmp_path, omgeving="test"), stream)
    lib.info("bibliotheekmelding met geheim")
    assert oud.getvalue() == ""
    regels = stream.getvalue().splitlines()
    assert len(regels) == 1
    assert json.loads(regels[0])["onderdeel"] == "uvicorn.error"
    assert len(logging.getLogger().handlers) == 1
    configureer_logging(Configuratie(tmp_path, logniveau="WARNING"), stream)
    lib.info("niet zichtbaar")
    lib.warning("wel zichtbaar")
    assert len(stream.getvalue().splitlines()) == 2


def test_redactie_en_fouttekst(tmp_path: Path) -> None:
    stream = io.StringIO()
    configureer_logging(Configuratie(tmp_path, omgeving="test"), stream)
    logger = logging.getLogger("boodschappenhub.main")
    geheim = "TEST_SECRET_az4Q9"
    try:
        raise ValueError(f"password={geheim}\r\nAuthorization: Bearer {geheim}")
    except ValueError:
        logger.exception(
            "%s",
            geheim,
            extra={
                "gebeurtenis": "http_verzoek",
                "context": {
                    "pagina": f"/healthz/?token={geheim}",
                    "methode": geheim,
                    "statuscode": 500,
                    "verwerkingstijd_ms": 1.1,
                    "foutcode": geheim,
                    "headers": {"Cookie": geheim},
                    "wachtwoord": geheim,
                },
            },
        )
    logger.info(geheim, extra={"gebeurtenis": geheim, "context": {"token": geheim}})
    regels = stream.getvalue().splitlines()
    assert len(regels) == 2
    assert geheim not in stream.getvalue()
    assert json.loads(regels[0])["context"]["pagina"] == "/onbekend"
    assert json.loads(regels[0])["context"]["fouttype"] == "ValueError"
    assert json.loads(regels[1])["gebeurtenis"] == "logbericht"


class KapotteStream(io.StringIO):
    """Simuleer een volle schijf zonder werkelijk schijfruimte te vullen."""

    def write(self, tekst: str) -> int:
        raise OSError("TEST_SECRET_az4Q9")


def test_logstoring_en_fallback(tmp_path: Path) -> None:
    fallback = io.StringIO()
    status = configureer_logging(Configuratie(tmp_path), KapotteStream(), fallback)
    logging.getLogger("fastapi").error("TEST_SECRET_az4Q9")
    assert not status.beschikbaar
    assert json.loads(fallback.getvalue())["gebeurtenis"] == "logstoring"
    assert "TEST_SECRET" not in fallback.getvalue()
    status = configureer_logging(
        Configuratie(tmp_path), KapotteStream(), KapotteStream()
    )
    logging.getLogger("fastapi").error("ook fallback faalt")
    assert not status.beschikbaar


def test_parallelle_context_en_exception(tmp_path: Path) -> None:
    stream = io.StringIO()
    config = Configuratie(tmp_path / "var", omgeving="test")
    status = configureer_logging(config, stream)
    app = maak_app(config, status)
    start = asyncio.Event()
    gezien: list[str] = []

    @app.get("/test-parallel")
    async def parallel() -> dict[str, str]:
        eerste = str(correlatie_id.get())
        gezien.append(eerste)
        if len(gezien) == 2:
            start.set()
        await asyncio.wait_for(start.wait(), timeout=2)
        assert str(correlatie_id.get()) == eerste
        return {"id": eerste}

    @app.get("/test-fout")
    async def fout() -> None:
        raise RuntimeError("TEST_SECRET_az4Q9")

    async def voer_uit() -> None:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://127.0.0.1:8765",
        ) as client:
            vals = str(uuid4())
            antwoorden = await asyncio.gather(
                *[
                    client.get("/test-parallel", headers={"X-Correlation-ID": vals})
                    for _ in range(2)
                ]
            )
            for antwoord in antwoorden:
                assert antwoord.json()["id"] == antwoord.headers["X-Correlation-ID"]
                assert antwoord.json()["id"] != vals
            assert len(set(gezien)) == 2
            foutantwoord = await client.get("/test-fout?token=TEST_SECRET_az4Q9")
            assert foutantwoord.status_code == 500
            assert foutantwoord.json()["foutcode"] == "interne_fout"
            assert correlatie_id.get() is None
            assert verzoek_id.get() is None
            await client.get("/healthz/")

    asyncio.run(voer_uit())
    regels = [json.loads(regel) for regel in stream.getvalue().splitlines()]
    http = [r for r in regels if r["gebeurtenis"] == "http_verzoek"]
    assert len(http) == 4
    assert len({r["correlatie_id"] for r in http}) == 4
    assert len({r["context"]["verzoek_id"] for r in http}) == 4
    assert "TEST_SECRET" not in stream.getvalue()


def test_http_samenvatting_per_aanvraag(tmp_path: Path) -> None:
    stream = io.StringIO()
    config = Configuratie(tmp_path / "var", omgeving="test")
    app = maak_app(config, configureer_logging(config, stream))
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        antwoorden = [
            client.get("/healthz/"),
            client.get("/geheim"),
            client.post("/healthz/"),
            client.get("/healthz/", headers={"Host": "vreemd"}),
        ]
    regels = [json.loads(regel) for regel in stream.getvalue().splitlines()]
    http = [r for r in regels if r["gebeurtenis"] == "http_verzoek"]
    assert len(http) == len(antwoorden) == 4
    for regel, antwoord in zip(http, antwoorden, strict=True):
        assert regel["correlatie_id"] == antwoord.headers["X-Correlation-ID"]
        assert regel["context"]["statuscode"] == antwoord.status_code
    assert [a.status_code for a in antwoorden] == [200, 404, 405, 400]
    assert "/geheim" not in stream.getvalue()
