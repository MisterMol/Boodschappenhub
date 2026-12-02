"""Expliciete startup, basis-API en lokaal beheer (CONTRIBUTING §9/12)."""

import argparse
import logging
import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from http import HTTPStatus
from pathlib import Path
from time import perf_counter
from types import TracebackType
from typing import Literal
from uuid import uuid4

import uvicorn
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.datastructures import Headers, MutableHeaders
from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .config import HOST, Configuratie, ConfiguratieError, lees_configuratie
from .logging_config import Logstatus, configureer_logging, correlatie_id, verzoek_id
from .opslag import Opslag

logger = logging.getLogger(
    "boodschappenhub.main" if __name__ == "__main__" else __name__
)


class Gezondheid(BaseModel):
    """Minimale gezondheidsresponse, zonder interne paden of versies."""

    status: Literal["ok", "gereed"]


class Probleem(BaseModel):
    """Veilig RFC 9457-contract met stabiele foutcode en correlatie-ID."""

    type: str = "about:blank"
    title: str
    status: int
    foutcode: str
    correlatie_id: str | None


def maak_probleem(statuscode: int, foutcode: str) -> JSONResponse:
    """Maak één machineleesbaar foutantwoord zonder exception- of invoertekst."""
    keten = correlatie_id.get()
    try:
        titel = HTTPStatus(statuscode).phrase
    except ValueError:
        titel = "HTTP error"
    probleem = Probleem(
        title=titel,
        status=statuscode,
        foutcode=foutcode,
        correlatie_id=str(keten) if keten else None,
    )
    return JSONResponse(
        probleem.model_dump(),
        status_code=statuscode,
        media_type="application/problem+json",
    )


class VerzoekMiddleware:
    """Bezitten van correlatiecontext en één samenvatting per HTTP-verzoek."""

    def __init__(self, app: ASGIApp, poort: int) -> None:
        """Gebruik alleen lokale hosts; vertrouw geen doorgestuurde headers."""
        self.app = app
        self.hosts = {HOST, "localhost", f"{HOST}:{poort}", f"localhost:{poort}"}

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Verwerk het verzoek en reset context ook bij exceptions en annulering."""
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        keten = uuid4()
        keten_token = correlatie_id.set(keten)
        verzoek_token = verzoek_id.set(uuid4())
        start = perf_counter()
        statuscode = 500
        begonnen = False
        foutcode: str | None = None
        foutinfo: (
            tuple[type[BaseException], BaseException, TracebackType | None] | None
        ) = None

        async def stuur(bericht: Message) -> None:
            nonlocal statuscode, begonnen
            if bericht["type"] == "http.response.start":
                statuscode = bericht["status"]
                begonnen = True
                headers = MutableHeaders(scope=bericht)
                headers["X-Correlation-ID"] = str(keten)
                headers["Cache-Control"] = "no-store"
            await send(bericht)

        try:
            if Headers(scope=scope).get("host", "") not in self.hosts:
                foutcode = "host_geweigerd"
                await maak_probleem(400, foutcode)(scope, receive, stuur)
            else:
                await self.app(scope, receive, stuur)
        except Exception as fout:
            foutcode = "interne_fout"
            foutinfo = (type(fout), fout, fout.__traceback__)
            if begonnen:
                raise
            await maak_probleem(500, foutcode)(scope, receive, stuur)
        finally:
            try:
                route = getattr(scope.get("route"), "path", "/onbekend")
                niveau = logging.INFO
                if statuscode >= 500 or foutinfo is not None:
                    niveau = logging.ERROR
                elif statuscode >= 400:
                    niveau = logging.WARNING
                context = {
                    "methode": scope.get("method"),
                    "pagina": route,
                    "statuscode": statuscode,
                    "verwerkingstijd_ms": (perf_counter() - start) * 1000,
                }
                if foutcode:
                    context["foutcode"] = foutcode
                logger.log(
                    niveau,
                    "HTTP-verzoek verwerkt",
                    extra={"gebeurtenis": "http_verzoek", "context": context},
                    exc_info=foutinfo,
                )
            finally:
                verzoek_id.reset(verzoek_token)
                correlatie_id.reset(keten_token)


def maak_app(configuratie: Configuratie, logstatus: Logstatus) -> FastAPI:
    """Maak de interne API; geen netwerk, migraties of domeinmutaties bij import."""
    opslag = Opslag(configuratie.databasepad)

    @asynccontextmanager
    async def levenscyclus(app: FastAPI) -> AsyncIterator[None]:
        logger.info("Applicatie gestart", extra={"gebeurtenis": "service_gestart"})
        try:
            yield
        finally:
            logger.info("Applicatie gestopt", extra={"gebeurtenis": "service_gestopt"})

    app = FastAPI(
        title="BoodschappenHub",
        version="0.1.0",
        docs_url=None,
        redoc_url=None,
        redirect_slashes=False,
        lifespan=levenscyclus,
    )
    app.add_middleware(VerzoekMiddleware, poort=configuratie.poort)

    @app.exception_handler(HTTPException)
    async def behandel_http_fout(request: Request, fout: HTTPException) -> JSONResponse:
        code = {404: "niet_gevonden", 405: "methode_niet_toegestaan"}.get(
            fout.status_code, "http_fout"
        )
        antwoord = maak_probleem(fout.status_code, code)
        if fout.status_code == 405 and fout.headers and "Allow" in fout.headers:
            antwoord.headers["Allow"] = fout.headers["Allow"]
        return antwoord

    @app.exception_handler(RequestValidationError)
    async def behandel_validatiefout(
        request: Request, fout: RequestValidationError
    ) -> JSONResponse:
        return maak_probleem(422, "ongeldige_aanvraag")

    foutcontract = {
        "content": {
            "application/problem+json": {"schema": Probleem.model_json_schema()},
        }
    }

    @app.get("/healthz/", response_model=Gezondheid, responses={500: foutcontract})
    async def healthz() -> Gezondheid:
        """Liveness: het proces reageert, onafhankelijk van de database."""
        return Gezondheid(status="ok")

    @app.get(
        "/readyz/",
        response_model=Gezondheid,
        responses={503: foutcontract, 500: foutcontract},
    )
    def readyz() -> Gezondheid | JSONResponse:
        """Readiness: logging, schema en een teruggerolde auditinsert werken."""
        if not logstatus.beschikbaar:
            return maak_probleem(503, "logstoring")
        if not opslag.controleer_beschikbaarheid():
            return maak_probleem(503, "opslag_onbeschikbaar")
        return Gezondheid(status="gereed")

    return app


def main() -> int:
    """Start een lokale server of expliciete beheeractie met veilige loguitvoer."""
    parser = argparse.ArgumentParser(description="BoodschappenHub fundament")
    sub = parser.add_subparsers(dest="opdracht", required=True)
    sub.add_parser("init-db", help="Initialiseer of valideer uitsluitend schema v1")
    sub.add_parser("serve", help="Start uitsluitend op loopback")
    backup = sub.add_parser("backup", help="Maak een consistente, nieuwe back-up")
    backup.add_argument("bestemming", type=Path)
    schoon = sub.add_parser("audit-opschonen", help="Expliciete lokale auditretentie")
    schoon.add_argument("--dagen", type=int, required=True)
    schoon.add_argument("--bevestig", action="store_true")
    args = parser.parse_args()
    try:
        configuratie = lees_configuratie()
    except ConfiguratieError:
        configureer_logging(None)
        logger.error(
            "Ongeldige configuratie",
            extra={
                "gebeurtenis": "configuratie_ongeldig",
            },
        )
        return 2
    logstatus = configureer_logging(configuratie)
    opslag = Opslag(configuratie.databasepad)
    try:
        if args.opdracht == "init-db":
            opslag.initialiseer()
        elif args.opdracht == "serve":
            logger.info("Start serviceproces", extra={"gebeurtenis": "service_start"})
            uvicorn.run(
                maak_app(configuratie, logstatus),
                host=HOST,
                port=configuratie.poort,
                workers=1,
                log_config=None,
                access_log=False,
                proxy_headers=False,
                server_header=False,
                timeout_keep_alive=5,
            )
        elif args.opdracht == "backup":
            opslag.maak_backup(args.bestemming.absolute())
        elif args.opdracht == "audit-opschonen":
            opslag.schoon_audit_op(args.dagen, bevestigd=args.bevestig)
    except (OSError, sqlite3.Error, ValueError, RuntimeError):
        logger.error(
            "Beheeropdracht mislukt",
            extra={
                "gebeurtenis": "beheer_mislukt",
                "context": {"foutcode": "interne_fout"},
            },
            exc_info=True,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
