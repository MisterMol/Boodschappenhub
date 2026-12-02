"""S01/S02: configuratie, import, startup en HTTP-contract."""

import io
import json
import os
import socket
import sqlite3
import subprocess
import sys
from pathlib import Path
from time import monotonic, sleep
from uuid import UUID

import httpx
import pytest
from fastapi.testclient import TestClient

from boodschappenhub.config import Configuratie, ConfiguratieError, lees_configuratie
from boodschappenhub.logging_config import configureer_logging
from boodschappenhub.main import maak_app
from boodschappenhub.opslag import Opslag, OpslagError


@pytest.mark.parametrize(
    "waarden",
    [
        {"BH_POORT": "abc"},
        {"BH_POORT": "80"},
        {"BH_POORT": "70000"},
        {"BH_DATAMAP": "relatief"},
        {"BH_OMGEVING": "onbekend"},
        {"BH_LOGNIVEAU": "TEST_SECRET"},
        {"BH_OMGEVING": "productie", "BH_LOGNIVEAU": "DEBUG"},
    ],
)
def test_ongeldige_configuratie(waarden: dict[str, str]) -> None:
    with pytest.raises(ConfiguratieError) as fout:
        lees_configuratie(waarden)
    assert "TEST_SECRET" not in str(fout.value)


def test_import_zonder_bijwerkingen(tmp_path: Path) -> None:
    src = Path(__file__).resolve().parents[1] / "src"
    script = """
import logging, sqlite3, socket
from pathlib import Path
from time import monotonic, sleep

def verboden(*args, **kwargs):
    raise AssertionError('Bijwerking tijdens import')

sqlite3.connect = verboden
socket.create_connection = verboden
logging.config = __import__('logging.config', fromlist=['dictConfig'])
logging.config.dictConfig = verboden
import boodschappenhub.main, boodschappenhub.audit, boodschappenhub.opslag
assert not logging.getLogger().handlers
assert not list(Path.cwd().iterdir())
"""
    resultaat = subprocess.run(
        [sys.executable, "-B", "-c", script],
        cwd=tmp_path,
        env={**os.environ, "PYTHONPATH": str(src)},
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert resultaat.returncode == 0, resultaat.stderr


def test_health_readiness_schema_en_storing(tmp_path: Path) -> None:
    config = Configuratie(tmp_path / "var", omgeving="test")
    status = configureer_logging(config, io.StringIO())
    app = maak_app(config, status)
    opslag = Opslag(config.databasepad)
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        assert client.get("/healthz/").json() == {"status": "ok"}
        fout = client.get("/readyz/")
        assert fout.status_code == 503
        assert fout.headers["content-type"] == "application/problem+json"
        assert fout.json()["foutcode"] == "opslag_onbeschikbaar"
        assert not config.databasepad.exists()
        opslag.initialiseer()
        opslag.initialiseer()
        assert client.get("/readyz/").json() == {"status": "gereed"}
        with opslag.transactie() as verbinding:
            assert (
                verbinding.execute(
                    "SELECT COUNT(*) FROM audit_gebeurtenissen"
                ).fetchone()[0]
                == 0
            )
        with sqlite3.connect(config.databasepad) as verbinding:
            verbinding.execute("DROP TRIGGER audit_geen_update")
        assert client.get("/readyz/").status_code == 503
        with pytest.raises(OpslagError):
            opslag.initialiseer()
        assert client.get("/healthz/").status_code == 200
        status.markeer_storing()
        assert client.get("/readyz/").json()["foutcode"] == "logstoring"


def test_openapi_en_problem(tmp_path: Path) -> None:
    config = Configuratie(tmp_path / "var", omgeving="test")
    app = maak_app(config, configureer_logging(config, io.StringIO()))
    with TestClient(app, base_url="http://localhost:8765") as client:
        schema = client.get("/openapi.json").json()
        assert set(schema["paths"]) == {"/healthz/", "/readyz/"}
        assert schema["openapi"] == "3.1.0"
        response = schema["paths"]["/readyz/"]["get"]["responses"]["503"]
        assert "application/problem+json" in response["content"]
        antwoord = client.post("/healthz/")
        assert antwoord.status_code == 405
        assert antwoord.headers["allow"] == "GET"
        assert UUID(antwoord.json()["correlatie_id"])
        assert antwoord.json()["correlatie_id"] == antwoord.headers["X-Correlation-ID"]
        assert antwoord.json()["foutcode"] == "methode_niet_toegestaan"


def test_onveilige_rechten_worden_niet_aangepast(tmp_path: Path) -> None:
    mapje = tmp_path / "var"
    mapje.mkdir(mode=0o755)
    mapje.chmod(0o755)  # Simuleer onveilige rechten, ongeacht de umask.
    store = Opslag(mapje / "test.sqlite3")
    with pytest.raises(OpslagError):
        store.initialiseer()
    assert not store.databasepad.exists()
    assert mapje.stat().st_mode & 0o777 == 0o755


def test_cli_ongeldige_configuratie(tmp_path: Path) -> None:
    src = Path(__file__).resolve().parents[1] / "src"
    resultaat = subprocess.run(
        [sys.executable, "-m", "boodschappenhub.main", "init-db"],
        cwd=tmp_path,
        env={**os.environ, "PYTHONPATH": str(src), "BH_POORT": "TEST_SECRET"},
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert resultaat.returncode == 2
    assert json.loads(resultaat.stderr)["gebeurtenis"] == "configuratie_ongeldig"
    assert "TEST_SECRET" not in resultaat.stderr
    assert not (tmp_path / "var").exists()


def test_werkelijke_server_en_herstart(tmp_path: Path) -> None:
    """Test twee echte lokale Uvicorn-processen en gecontroleerde shutdown."""
    src = Path(__file__).resolve().parents[1] / "src"
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        poort = sock.getsockname()[1]
    datamap = tmp_path / "var"
    env = {
        **os.environ,
        "PYTHONPATH": str(src),
        "BH_DATAMAP": str(datamap),
        "BH_OMGEVING": "test",
        "BH_LOGNIVEAU": "INFO",
        "BH_POORT": str(poort),
    }
    opdracht = [sys.executable, "-m", "boodschappenhub.main"]
    init = subprocess.run(
        [*opdracht, "init-db"],
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert init.returncode == 0, init.stderr
    alle_ids: set[str] = set()
    for poging in range(2):
        logpad = tmp_path / f"run-{poging}.log"
        with logpad.open("w", encoding="utf-8") as uitvoer:
            proces = subprocess.Popen(
                [*opdracht, "serve"],
                env=env,
                stdout=uitvoer,
                stderr=subprocess.STDOUT,
            )
            try:
                with httpx.Client(
                    base_url=f"http://127.0.0.1:{poort}",
                    trust_env=False,
                    timeout=3,
                ) as client:
                    deadline = monotonic() + 20
                    while True:
                        assert proces.poll() is None, "Server is onverwacht gestopt."
                        try:
                            health = client.get("/healthz/")
                            break
                        except httpx.TransportError:
                            if monotonic() >= deadline:
                                raise
                            sleep(0.05)
                    ready = client.get("/readyz/")
                    fout = client.get("/onbekend?token=TEST_SECRET_SMOKE")
                    assert health.json() == {"status": "ok"}
                    assert ready.json() == {"status": "gereed"}
                    assert fout.status_code == 404
                    assert fout.headers["content-type"] == "application/problem+json"
                    ids = {r.headers["X-Correlation-ID"] for r in (health, ready, fout)}
                    assert len(ids) == 3
                    assert not ids & alle_ids
                    alle_ids.update(ids)
            finally:
                proces.terminate()
                try:
                    proces.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    proces.kill()
                    proces.wait()
                    raise
        raw = logpad.read_text(encoding="utf-8")
        regels = [json.loads(regel) for regel in raw.splitlines()]
        http = [r for r in regels if r["gebeurtenis"] == "http_verzoek"]
        assert len(http) == 3
        assert {r["correlatie_id"] for r in http} == ids
        assert "TEST_SECRET" not in raw
        assert sum(r["gebeurtenis"] == "service_gestopt" for r in regels) == 1
    with sqlite3.connect(datamap / "boodschappenhub.sqlite3") as verbinding:
        assert (
            verbinding.execute("SELECT COUNT(*) FROM audit_gebeurtenissen").fetchone()[
                0
            ]
            == 0
        )
