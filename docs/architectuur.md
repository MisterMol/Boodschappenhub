# Architectuur en functie-inventaris | 0.1.0

Status: fundament v0.1.0; projectstandaard v1.1, 2 december 2026.
`CONTRIBUTING.md` is de bron van waarheid.

## Afhankelijkheden en grens

Afnemers gebruiken uitsluitend de HTTP API. BoodschappenHub heeft één
codebase en eigen database. `main` gebruikt `config`, `logging_config` en
`opslag`. `opslag` gebruikt `audit`; `audit` gebruikt de centrale
correlatiecontext. Geen imports van afnemers en geen gedeelde database.
API en latere worker gebruiken dezelfde kern. Er is nog geen bronadapter.

### Ontwerpbesluit: zelfstandige supermarktmodules (v1.1)

Aanleiding: de service moet onafhankelijk van een gebruikersinterface door
anderen kunnen worden geïnstalleerd en later per supermarkt groeien.
Keuze: één FastAPI-app en expliciete `APIRouter`-registratie in `main.maak_app`.
`boodschappenhub.supermarkten.ah` wordt de eerste module; routeprefix
`/v1/ah`, OpenAPI-tag `Albert Heijn`. Latere modules krijgen hun eigen
package en prefix. De gedeelde kern blijft op de bestaande plaatsen.
Een retailerpackage bevat alleen de noodzakelijke bron- en domeinfuncties.
Geen imports tussen retailerpackages, geen afzonderlijke ASGI-apps,
microservices of generieke pluginloader. Opslag blijft centraal met
supermarktgebonden gegevensidentiteit; tabellen volgen uit bronanalyse.
Gevolg: geen wijziging aan de bestaande health- en readinessroutes en geen
nieuwe dependency. Router, auth, domeinmodellen en tests worden pas
geïmplementeerd bij de eerste echte capability. Zie CONTRIBUTING §2 en §9.

De algemene installatiescripts zijn afnemer- en werkmaponafhankelijk.
De eenmalige systemd-installatie mag geen bestaande installatie overschrijven,
geen andere applicatie benaderen en geen Git-staging of documentwijzigingen
uitvoeren. Lokale integratieregressies vallen onder de beheerder.

## Functie-inventaris (§2–4)

| Capability | Canonieke module / symbool | Contract | Tests |
|---|---|---|---|
| Configuratie | `config.Configuratie`, `lees_configuratie` | Getypeerd, bevroren, gevalideerd; geen I/O bij import | `test_startup` |
| Logconfiguratie | `logging_config.configureer_logging` | Eén procesroot; dictConfig; retourneert `Logstatus` | `test_logging` |
| JSON-formaat | `logging_config.JsonFormatter.format` | Eén regel, tijdzones, vaste catalogus en contextallowlist | `test_logging` |
| Uitvoer en fallback | `logging_config.VeiligeHandler`, `Logstatus` | Veilige stderr-fallback, readiness gedegradeerd tot herstart | `test_logging`, `test_startup` |
| Ketencontext | `logging_config.correlatie_id`, `verzoek_id` | ContextVar; UUID of null; reset na request | `test_logging` |
| Auditschema | `audit.AuditGebeurtenis`, `AuditDetails` | Gevalideerde bevroren modellen, vaste acties/details | `test_audit` |
| Audit schrijven | `audit.registreer_auditgebeurtenis` | Actieve transactie verplicht; True bij insert, False bij identieke retry | `test_audit` |
| Schema aanmaken | `opslag.Opslag.initialiseer` | Expliciete schema v1; nooit bestaande DB vervangen | `test_startup` |
| Transactie | `opslag.Opslag.transactie` | Korte schrijftransactie, controle schema, commit/rollback | `test_audit` |
| Readiness opslag | `opslag.Opslag.controleer_beschikbaarheid` | Schema plus schrijfprobe met rollback, geen persistent testevent | `test_startup`, `test_audit` |
| Back-up | `opslag.Opslag.maak_backup` | Consistente nieuwe SQLite-kopie, audit, geen overschrijven | `test_audit` |
| Retentie | `opslag.Opslag.schoon_audit_op` | Alleen lokaal, bevestiging, atomair verwijderen en audit | `test_audit` |
| HTTP-context | `main.VerzoekMiddleware` | Correlatie, hostgrens, veilige 500, één samenvatting per geaccepteerd ASGI-verzoek | `test_logging`, `test_startup` |
| API-foutcontract | `main.Probleem`, `maak_probleem` | RFC 9457, foutcode en correlatie-ID | `test_startup` |
| API-factory | `main.maak_app` | Health/readiness en OpenAPI; geen automatische migratie | `test_startup` |
| Start/beheer | `main.main` | Expliciete CLI, alleen loopback | `test_startup`, lokale smoke-test |

Producten, prijzen, import, normalisatie, brontransport, authenticatie,
workers en afnemerspecifieke integraties zijn **niet geïmplementeerd**. Maak geen lege
modules als reservering. Breid deze inventaris uit bij nieuwe capabilities.

## Ontwerpbeslissingen (2 december 2026)

* FastAPI + Uvicorn, één proces, SQLite uit de standaardbibliotheek. Deze
  combinatie is klein en getest in de aanwezige Python 3.13-omgeving.
  Pydantic Core publiceert een CPython 3.14 ARM64 Linux-wheel (PyPI
  `pydantic_core/2.46.5/`); daadwerkelijke Pi-installatie blijft te testen.
  Django als tweede webservice en PostgreSQL zijn niet nodig gebleken voor
  deze minimale fase. Herbeoordelen bij concrete belasting of beheerwensen.
* Een vaste gebeurteniscatalogus (§5–6) is de redactielaag. Geen vrije
  tekst in JSON, ook niet van dependencies. Alleen eigen statische
  modulenamen en bekende librarynamen worden getoond; onbekende namen
  krijgen `extern`. Nieuwe gebeurtenisvelden vereisen expliciete types en
  redactie. Dat is conservatiever dan alleen regex-redactie. Er is geen
  belofte dat willekeurige gebruikersdata die verkeerd als een toegestane
  identifier wordt doorgegeven veilig is; callers gebruiken vaste codes
  en servergegenereerde UUID's. Een verkeerd logniveau kan INFO-uitvoer
  onderdrukken. De middleware produceert één samenvatting per aanvraag;
  malformed protocolverkeer dat Uvicorn afwijst vóór ASGI valt daarbuiten.
* `tijdstip_utc` en `tijdstip_nederland` worden uit dezelfde log-instant
  berekend, op milliseconden. Audit bewaart UTC met microseconden voor
  stabiele sortering en precieze retentiegrenzen. UUID's zijn de identiteit.
* Audit en domeintransactie zijn één geheel (§8). De caller moet foutmeldingen
  uit het transactieblok laten propageren. Bij identieke retry voorkomt het
  True/False-contract een dubbele mutatie. Mislukte gebeurtenissen worden
  pas na rollback in een nieuwe transactie geschreven; bij uitval blijft
  de mutatie geweigerd. Readiness herprobeert de noodzakelijke auditopslag
  en herstelt zodra de probe slaagt. Er is nog geen echte domeinmutatieroute
  en geen gedeelde storingsstatus tussen onafhankelijke processen. De
  toekomstige worker moet dit contract volgen. Lokale OS-eigenaar is geen
  betrouwbaar individueel gebruikersbewijs; geen claim van forensische
  onveranderbaarheid. SQLite schema/trigger-drift faalt gesloten bij
  transacties. Readiness is een begrensde schrijfprobe, geen garantie
  tegen toekomstige disk-full/commit-fouten. Foutgevallen blijven getest.
* Beheeropdrachten zijn alleen CLI, met privé map/bestand en expliciete
  toestemming voor retentie. Verwijderingen zijn niet automatisch gepland.
  SQLite-back-up is begrensd en gecontroleerd; bij auditinsertfout wordt
  de net gemaakte kopie verwijderd. Bestand en audit kunnen niet atomair
  worden gecommit; herstel na een crash moet apart worden beoordeeld.
* Staging in een aparte werkmap met eigen venv (§2, §12). Geen automatische
  merge/installatie in een bestaand project. Loopbackpoort 8765 blijft
  standaard. Gebruik een afzonderlijk serviceaccount, eigen journalnamespace
  en geen globale journald-instellingen. Geen wijziging aan andere diensten.
* Hergebruik van oudere code: centrale logging blijft importvrij; geen
  aparte GraphQL-foutlogger. Controleer bron- en opslagcontracten en begrens
  retries. Historische bestanden blijven buiten de repository; toets een
  concrete kandidaat pas bij de betreffende capability.
* Afhankelijkheidsversies vastgelegd uit de lokale werkende combinatie;
  geen hashes van distributies of volledige security-review. ARM64 is getest;
  een production lock en dependency-securityreview blijven open.

## Acceptatie volgens §12 (voorlopige status)

| ID | Bewijs in deze levering | Status |
|---|---|---|
| L01 | JSON-velden, UUID, UTC/lokale DST-grenzen | Lokale tests groen |
| L02 | Herconfiguratie, librarylogger, één handler, echte restart | Lokale tests/smoke groen |
| L03 | Parallelle verzoeken, reset na fout, eigen correlatie-ID, één samenvatting | Lokale tests groen |
| L04 | Testgeheimen in vrije tekst, headers, query, exception, CR/LF en fallback | Lokale tests groen |
| L05 | Logniveau, gesimuleerde logstoring/fallback en restart | Gesimuleerde logstoring en echte journalrotatie getest; langdurige retentie en schijfgrens open |
| A01 | Atomair fictieve mutatie en audit; auditfout rollback; retry | Lokale SQLite-tests groen |
| A02 | Weigering en mislukking, opslagfout en rollback | Lokale tests groen; toekomstige autorisatie van bedrijfsroutes apart |
| A03 | Identieke retry, opnieuw openen, append-only, retentiegrens, back-up en herstel | Lokale tests groen; werkelijk bewaarbeleid open |
| S01 | Import zonder I/O, configvalidatie, OpenAPI/HTTP-fouten, schema-uitval | Lokale tests groen |
| S02 | Linux/ARM64/Python 3.14, lokale integratieregressie | 33 tests en HTTP-smoke geslaagd op ARM64 |

Lokale omgeving: CPython 3.13.5 op Linux x86_64. Ruff en mypy zijn niet
beschikbaar in deze omgeving; de poging tot installatie mislukte wegens
onbeschikbare pakketten. De toolconfiguratie staat in `pyproject.toml`.
De latere ARM64-check is geslaagd, zie de acceptatie hieronder. Testresultaten zijn geen volledige
ISO-conformiteitsclaim. Langdurig beheerbewijs blijft een aparte controle.

## Lokale verificatie bij oplevering

- 33 pytest-tests geslaagd, inclusief twee echte Uvicorn-starts op een
  tijdelijke loopbackpoort en gecontroleerde SIGTERM-shutdowns. Health 200,
  readiness 200, onbekende route 404; één JSON-samenvatting per verzoek.
- Bij de eerste echte shutdown-test ontbrak de afsluitmelding doordat
  Uvicorn SIGTERM opnieuw aflevert. De start/stopregistratie staat daarom
  in de FastAPI-lifespan. De regressietest slaagt nu bij beide starts.
- Alle negen Python-bestanden geparseerd; maximaal 88 tekens per regel.
  Bash-syntax van `installeer.sh` gecontroleerd. De Python-package kan
  lokaal als wheel worden gebouwd. Volledige verse venv-installatie en
  formele lint/typecheck zijn niet uitgevoerd: de package-index is in de
  leveromgeving niet toegankelijk. Zie de open acceptatiechecks hierboven.

## Correctie 2 december 2026

De test voor onveilige maprechten hield geen rekening met umask 077.
De testfixture stelt nu expliciet rechten 0755 in via chmod.
De beveiliging van de opslagmodule blijft ongewijzigd.
Lokaal zijn alle 33 tests geslaagd onder umask 077 en 022.

## Acceptatie op Linux/ARM64 en beheerbesluit (fase 1)

- Python 3.14.4/ARM64: 33 tests geslaagd vóór beheerinstallatie;
  de umask-fixture is gecorrigeerd.
- Logging: expliciete getaltypecontrole en LogRecord-contextregistratie
  gecorrigeerd; Ruff-opmaak en de te lange SQL-teststring aangepast.
- Ruff, Ruff-format, mypy en pytest opnieuw groen vóór deployment.
- Lokale integratieregressies vóór deployment: beide gecontroleerde
  routes HTTP 200. Geen andere applicatiecode of configuratie gewijzigd.
- Een afzonderlijke, niet-editable installatie onder /opt/boodschappenhub
  wordt beheerd door systemd; de ontwikkelwerkmap blijft de enige broncode.
  Runtime-identiteit is de systeemgebruiker boodschappenhub; eigen
  SQLite-opslag onder /var/lib. Andere projecten blijven ongemoeid.
- LogNamespace=boodschappenhub: eigen persistente journald-opslag, 14 dagen
  tijdretentie en 100 MiB schijfbudget. Geen globale journald-wijziging.
  Rotatie en limieten gelden op journalbestandsniveau, niet exact per regel.
- Auditretentie: 90 dagen blijft het voorstel; geen automatische verwijdering
  totdat auditbewaarbeleid en externe back-upstrategie zijn vastgesteld.
- Deployment: deploy/installeer-service.sh, deploy/boodschappenhub.service en
  deploy/journald.conf. De scriptchecks leveren acceptatiebewijs; een
  configuratie alleen bewijst nog geen langdurige retentie of reboot.

### Beheer-smoketest op Linux/ARM64

De installatiestappen zijn geslaagd: service gestart en herstart; health
en readiness beide HTTP 200; JSON-logs met lifecycle en HTTP-gebeurtenissen
in eigen namespace; journalrotatie en integriteitscontrole; lokale
integratieroutes HTTP 200; systemd autostart ingeschakeld. Langdurig gedrag
van retentie, daadwerkelijk rebootbewijs, dependency-securityreview en
extern back-up/herstelbeleid blijven openstaan.

Deze resultaten gelden voor de eerste geïnstalleerde versie. De algemene
installatieprocedure uit v1.1 vereist nog een verse deploymenttest; deze
wijziging verandert de reeds draaiende service niet.
