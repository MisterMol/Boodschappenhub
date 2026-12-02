"""Eén JSON-logcontract en redactiepunt voor alle processen (standaard §5–6)."""

import json
import logging
import logging.config
import math
import re
import sqlite3
import sys
import threading
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Final, TextIO
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from .config import SERVICE, Configuratie

correlatie_id: ContextVar[UUID | None] = ContextVar("correlatie_id", default=None)
verzoek_id: ContextVar[UUID | None] = ContextVar("verzoek_id", default=None)

# Vrije teksten worden nooit uitgevoerd. Nieuwe gebeurtenissen krijgen eerst een
# expliciet contract in deze catalogus; ook onbetrouwbare librarylogs zijn veilig.
_GEBEURTENISSEN: Final[dict[str, tuple[str, tuple[str, ...]]]] = {
    "logbericht": ("Logmelding ontvangen.", ()),
    "service_start": ("Start serviceproces.", ()),
    "service_gestart": ("Applicatielevenscyclus gestart.", ()),
    "configuratie_ongeldig": ("Ongeldige procesconfiguratie.", ()),
    "service_gestopt": ("Service gestopt.", ()),
    "opslag_geinitialiseerd": ("Opslag gereed.", ()),
    "opslag_onbeschikbaar": ("Opslag niet beschikbaar.", ("foutcode",)),
    "beheer_mislukt": ("Beheeropdracht mislukt.", ("foutcode",)),
    "audit_opslag_mislukt": ("Verplichte auditopslag mislukt.", ("foutcode",)),
    "audit_opgeschoond": ("Auditopschoning afgerond.", ("aantal_regels",)),
    "http_verzoek": (
        "HTTP-verzoek verwerkt.",
        ("methode", "pagina", "statuscode", "verwerkingstijd_ms", "foutcode"),
    ),
    "logstoring": ("Operationele loguitvoer mislukt.", ()),
}
_METHODEN: Final = {"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"}
# Alleen bekende routetemplates, nooit de URL of query uit een verzoek.
_PAGINAS: Final = {"/healthz/", "/readyz/", "/openapi.json", "/onbekend"}
_FOUTCODES: Final = {
    "opslag_onbeschikbaar",
    "audit_opslag_mislukt",
    "interne_fout",
    "host_geweigerd",
    "ongeldige_aanvraag",
    "niet_gevonden",
    "methode_niet_toegestaan",
    "http_fout",
    "logstoring",
}
_EXTERNE_ONDERDELEN: Final = {
    "uvicorn",
    "uvicorn.error",
    "uvicorn.access",
    "fastapi",
    "starlette",
    "root",
}
_PROJECTMODULE: Final = re.compile(r"boodschappenhub(?:\.[a-z][a-z0-9_]*){1,5}")


def _is_projectmodule(naam: object) -> bool:
    return (
        isinstance(naam, str)
        and len(naam) <= 100
        and _PROJECTMODULE.fullmatch(naam) is not None
    )


def _veilige_context(
    record: logging.LogRecord, velden: tuple[str, ...]
) -> dict[str, object]:
    bron = getattr(record, "context", None)
    context: dict[str, object] = {}
    if isinstance(bron, dict):
        for veld in velden:
            waarde = bron.get(veld)
            if veld == "methode" and isinstance(waarde, str):
                context[veld] = waarde if waarde in _METHODEN else "ONBEKEND"
            elif veld == "pagina" and isinstance(waarde, str):
                context[veld] = waarde if waarde in _PAGINAS else "/onbekend"
            elif veld == "statuscode" and type(waarde) is int and 100 <= waarde <= 599:
                context[veld] = waarde
            elif veld == "aantal_regels" and type(waarde) is int:
                if 0 <= waarde < 2**63:
                    context[veld] = waarde
            elif veld == "verwerkingstijd_ms" and (
                type(waarde) is int or type(waarde) is float
            ):
                if 0 <= waarde <= 86_400_000 and math.isfinite(waarde):
                    context[veld] = round(waarde, 3)
            elif veld == "foutcode" and isinstance(waarde, str):
                if waarde in _FOUTCODES:
                    context[veld] = waarde
    huidig_verzoek = verzoek_id.get()
    if huidig_verzoek is not None:
        context["verzoek_id"] = str(huidig_verzoek)
    if record.exc_info and record.exc_info[0] is not None:
        soort = record.exc_info[0]
        # Geen exceptiontekst, locals, absoluut pad of onbegrensde stacktrace.
        veilige_typen = {
            ValueError,
            TypeError,
            RuntimeError,
            OSError,
            sqlite3.Error,
            sqlite3.OperationalError,
            sqlite3.IntegrityError,
        }
        context["fouttype"] = soort.__name__ if soort in veilige_typen else "Exception"
        locaties: list[dict[str, str | int]] = []
        trace = record.exc_info[2]
        while trace is not None:
            onderdeel = trace.tb_frame.f_globals.get("__name__", "")
            if isinstance(onderdeel, str) and _is_projectmodule(onderdeel):
                locaties.append({"module": onderdeel, "regel": trace.tb_lineno})
            trace = trace.tb_next
        if locaties:
            context["foutlocaties"] = locaties[-4:]
    return context


class JsonFormatter(logging.Formatter):
    """Formatteer uitsluitend begrensde, vooraf toegestane loggegevens."""

    def __init__(self, omgeving: str) -> None:
        """Bewaar procescontext en de Nederlandse tijdzone."""
        super().__init__()
        self.omgeving = omgeving
        self.tijdzone = ZoneInfo("Europe/Amsterdam")

    def format(self, record: logging.LogRecord) -> str:
        """Maak één JSON-regel zonder vrije melding of exceptiontekst."""
        code = getattr(record, "gebeurtenis", "logbericht")
        if not isinstance(code, str) or code not in _GEBEURTENISSEN:
            code = "logbericht"
        bericht, velden = _GEBEURTENISSEN[code]
        utc = datetime.fromtimestamp(record.created, UTC)
        keten = correlatie_id.get()
        gegevens = {
            "schema_versie": 1,
            "tijdstip_utc": utc.isoformat(timespec="milliseconds"),
            "tijdstip_nederland": utc.astimezone(self.tijdzone).isoformat(
                timespec="milliseconds"
            ),
            "service": SERVICE,
            "omgeving": self.omgeving,
            "gebeurtenis_id": str(uuid4()),
            "gebeurtenis": code,
            "niveau": logging.getLevelName(record.levelno)
            if record.levelno in {10, 20, 30, 40, 50}
            else "WARNING",
            "onderdeel": record.name
            if _is_projectmodule(record.name) or record.name in _EXTERNE_ONDERDELEN
            else "extern",
            "bericht": bericht,
            "correlatie_id": str(keten) if keten else None,
            "context": _veilige_context(record, velden),
        }
        return json.dumps(
            gegevens, ensure_ascii=True, allow_nan=False, separators=(",", ":")
        )


class Logstatus:
    """Proceslokale storingsstatus, gedeeld door handler en readiness."""

    def __init__(self) -> None:
        """Begin zonder aangetroffen logstoring."""
        self._storing = threading.Event()

    @property
    def beschikbaar(self) -> bool:
        """Blijf gedegradeerd na een gedetecteerde storing tot een procesherstart."""
        return not self._storing.is_set()

    def markeer_storing(self) -> None:
        """Signaleer een uitvoerfout zonder via logging te recursen."""
        self._storing.set()


class VeiligeHandler(logging.StreamHandler[TextIO]):
    """Schrijf JSON naar stdout; gebruik veilige stderr-fallback bij fouten."""

    def __init__(self, stream: TextIO, fallback: TextIO, status: Logstatus) -> None:
        """Gebruik de centrale formatter en gedeelde status."""
        super().__init__(stream)
        self.fallback = fallback
        self.status = status

    def handleError(self, record: logging.LogRecord) -> None:
        """Vervang standaard logging-traceback door een veilige storingsregel."""
        self.status.markeer_storing()
        try:
            noodrecord = logging.LogRecord(
                "boodschappenhub.logging_config", logging.ERROR, "", 0, "", (), None
            )
            noodrecord.__dict__["gebeurtenis"] = "logstoring"
            self.fallback.write(self.format(noodrecord) + "\n")
            self.fallback.flush()
        except Exception:
            # Ook stderr kan falen; readiness blijft gedegradeerd.
            pass


def configureer_logging(
    configuratie: Configuratie | None,
    stream: TextIO | None = None,
    fallback: TextIO | None = None,
) -> Logstatus:
    """Configureer één root-handler per proces, zonder dubbele libraryhandlers."""
    status = Logstatus()
    omgeving = configuratie.omgeving if configuratie else "onbekend"
    niveau = configuratie.logniveau if configuratie else "ERROR"
    uitvoer = sys.stdout if configuratie else sys.stderr
    logging.config.dictConfig(
        {
            "version": 1,
            "disable_existing_loggers": False,
            "formatters": {
                "json": {"()": JsonFormatter, "omgeving": omgeving},
            },
            "handlers": {
                "centraal": {
                    "()": VeiligeHandler,
                    "formatter": "json",
                    "status": status,
                    "stream": uitvoer if stream is None else stream,
                    "fallback": sys.stderr if fallback is None else fallback,
                },
            },
            "root": {"handlers": ["centraal"], "level": niveau},
            "loggers": {
                naam: {"handlers": [], "propagate": True, "level": "NOTSET"}
                for naam in set(logging.root.manager.loggerDict)
                | {
                    "uvicorn",
                    "uvicorn.error",
                    "uvicorn.access",
                    "fastapi",
                    "starlette",
                }
            },
        }
    )
    return status
