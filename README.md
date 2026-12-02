# BoodschappenHub 0.1.0 | Fundament (fase 1)

BoodschappenHub is een zelfstandige, modulaire Python-dataservice voor
supermarktgegevens. Elke afnemer kan via dezelfde API integreren, ongeacht
zijn framework. Albert Heijn is de eerste geplande supermarktmodule.
Er zijn nog geen externe bronclients, producttabellen of workers.

De ontwikkelstandaard staat in `CONTRIBUTING.md` (v1.1). Het centrale
functieoverzicht, de ontwerpbesluiten en acceptatiestatus staan in
`docs/architectuur.md`. Lees beide vóór elke uitbreiding.

## Installatie op Linux

1. Clone de repository in een nieuwe werkmap. Vereist: Python 3.13 of 3.14,
   venv, Git, Bash en toegang tot PyPI voor de vastgelegde pakketten.

   ```bash
   git clone https://github.com/MisterMol/Boodschappenhub.git
   cd Boodschappenhub
   bash installeer.sh
   ```

   Het script stopt bij een bestaande `.venv` of `var`. Het laat andere
   projecten en systeemconfiguratie ongemoeid. Tests worden uitgevoerd vóór
   het maken van de eigen SQLite-database. Een onvoltooide installatie blijft
   zichtbaar; er wordt niets automatisch verwijderd. Geen sudo nodig.

2. Start vanuit die werkmap:

   ```bash
   source .venv/bin/activate
   export BH_DATAMAP="$PWD/var"
   export BH_OMGEVING=ontwikkeling BH_LOGNIVEAU=INFO BH_POORT=8765
   boodschappenhub serve
   ```

   Laat de terminal open. Stop met Ctrl+C. Er wordt alleen geluisterd op
   `127.0.0.1:8765`, zonder proxyheaders, externe poort of browserbeheer.
   Als de poort bezet is, wijzig `BH_POORT` en gebruik dezelfde poort in
   alle controles. De poort is standaard 8765.

3. Controleer in een **tweede Bash-venster**:

   ```bash
   curl -fsS http://127.0.0.1:8765/healthz/
   curl -fsS http://127.0.0.1:8765/readyz/
   curl -fsS http://127.0.0.1:8765/openapi.json | python3 -m json.tool
   ```

   Health: `{"status":"ok"}`. Readiness: `{"status":"gereed"}`.
   Readiness controleert het schema en schrijft een auditrecord binnen een
   teruggerolde transactie. Het testrecord wordt **niet** bewaard. Een
   onbeschikbare database/loguitvoer geeft 503 met `application/problem+json`.
   Liveness kan ondertussen 200 blijven. OpenAPI beschrijft de twee routes;
   geen Swagger UI met externe CDN-verzoeken. Een HTTP-request dat door de
   applicatie is geaccepteerd krijgt een servergegenereerde correlatie-ID.

## Configuratie

| Variabele | Standaard | Contract |
|---|---|---|
| `BH_DATAMAP` | huidige werkmap / `var` | Absoluut pad, eigen map 0700, database 0600, eigenaar procesgebruiker |
| `BH_OMGEVING` | `ontwikkeling` | `ontwikkeling`, `test`, `productie` |
| `BH_LOGNIVEAU` | `INFO` | DEBUG, INFO, WARNING, ERROR, CRITICAL; geen DEBUG in productie |
| `BH_POORT` | `8765` | 1024–65535; host blijft 127.0.0.1 |

Er zijn nog geen servicecredentials nodig: alleen niet-gevoelige health- en
schemaroutes. Beschermde bedrijfsroutes worden pas toegevoegd samen met
serviceauthenticatie en autorisatie. De omgeving `productie` instellen is
op zichzelf geen productiegoedkeuring.

## Nieuwe module aansluiten

```python
import logging

logger = logging.getLogger(__name__)
```

Gebruik voor een betekenisvolle nieuwe gebeurtenis eerst het centrale
contract in `logging_config.py`. Voeg één vaste gebeurteniscode, bericht en
specifieke toegestane contextvelden toe, met tests. Vervolgens volstaat
`logger.info("...", extra={"gebeurtenis": "...", "context": {...}})`.
Onbekende gebeurtenissen en librarymeldingen krijgen een veilige vaste
fallback. Vrije meldingstekst, exceptiontekst, headers, bodies en ruwe
URLs worden bewust niet weergegeven. Geef nooit gebruikersinvoer als
loggernaam. Geen lokale handlers of `basicConfig()`. Zie §5–6.

Auditgebruik: maak een getypeerde `AuditGebeurtenis` met een vertrouwde actor;
gebruik `Opslag.transactie()` en roep binnen die transactie
`registreer_auditgebeurtenis(verbinding, gebeurtenis)` aan. Bij `True` mag
hetzelfde transactieblok de bedoelde mutatie uitvoeren. Bij `False` is dit
exact dezelfde gebeurtenis en mag de mutatie niet opnieuw plaatsvinden.
Laat fouten uit het transactieblok propageren; vang ze pas na rollback af.
Gebruik bij een retry dezelfde audit-ID **en** inhoud, inclusief tijdstip.
Mislukte of geweigerde handelingen worden na rollback in een afzonderlijke
transactie geregistreerd. De huidige tests gebruiken hiervoor uitsluitend
fictieve objecten in tijdelijke databases. Zie §7–8.

## Lokaal beheer en kwaliteitscontrole

| Opdracht (geactiveerde venv) | Doel |
|---|---|
| `boodschappenhub init-db` | Maak schema 1 aan of valideer bestaand schema; nooit overschrijven |
| `boodschappenhub serve` | Start loopback-API |
| `python -m pytest -q` | Geïsoleerde tests; geen productiegegevens of externe netwerkrequests |
| `boodschappenhub backup /absoluut/pad/backup.sqlite3` | Nieuwe consistente SQLite-back-up; privé doelmap vereist |
| `boodschappenhub audit-opschonen --dagen 90 --bevestig` | Expliciete lokale beheeractie, **niet nu uitvoeren zonder gekozen retentiebeleid** |

De bevestigingsoptie is een bedieningsbeveiliging, geen authenticatie.
Lokale bestandsrechten begrenzen toegang. Audit is append-only via de
normale schrijfinterface en triggers, niet onveranderbaar voor de lokale
database-eigenaar. Back-ups bevatten het snapshot vóór registratie van de
back-uphandeling. Test herstel in een nieuwe privémap; vervang nooit een
actieve database met een losse bestandskopie. Opschoning is niet gepland.

Ruff en mypy zijn ontwikkelgereedschappen, niet nodig voor de runtime.
Instellingen staan in `pyproject.toml`. Voer op een ontwikkelomgeving uit:

```bash
python -m pip install ruff==0.15.7 mypy==1.19.1
ruff check src tests
ruff format --check src tests
mypy
```

Pas formatting of lint gericht aan na controle van de diff. De kandidaat
wordt niet automatisch bevorderd naar productie. De vastgelegde pakketversies
zijn geen security-audit of cryptografisch gehashte lockfile.

## Supermarktmodules

Eén FastAPI-app met centrale middleware, logging, audit, configuratie en
opslag. Nieuwe supermarktmodules krijgen een eigen package onder
`boodschappenhub.supermarkten` en een expliciet geregistreerde `APIRouter`.
De eerste concrete module wordt `ah` met routes onder `/v1/ah/`.
Andere modules, zoals `jumbo` en `plus`, volgen pas bij een concrete behoefte.
Routes, bronclient en ketenspecifieke verwerking blijven in hun module;
platformfuncties worden niet gekopieerd. De modulegrenzen staan in §2 van
`CONTRIBUTING.md`. Deze structuur is een uitbreidingscontract, geen claim
dat productroutes of supermarktpackages al bestaan.

## Volgende stappen

Beoordeel de eerste toegestane, opgeschoonde gegevensvoorbeelden offline:
betekenis van velden, schema, paginering, prijzen, foutgedrag en herkomst.
Deel of publiceer geen Authorization, Cookie, Set-Cookie, refresh/access
tokens, sessie-ID's, wachtwoorden, persoonlijke klantdata of onbewerkte
exports. Deze versie maakt geen verbinding met een supermarktbron en bevat
geen replay- of beveiligingsbypassfuncties.

## Permanente service op Linux

De deploymentprocedure staat in `deploy/installeer-service.sh`. Dit is een
eenmalige, bewaakte installatie vanuit een geïnitialiseerde ontwikkelmap,
met een apart serviceaccount, geïnstalleerde Python-package en eigen opslag.
Vereist systemd met journalnamespaces (245+), sudo, curl en `ss`.
Installeer Ruff en mypy zoals hierboven beschreven, stop een eventuele
handmatige server en voer uit als gewone gebruiker:

```bash
bash deploy/installeer-service.sh
```

Gebruik deze procedure niet als updateprocedure voor een bestaande service.
Het script verandert geen andere applicatie en wijzigt of publiceert geen
Git-bestanden.

Na geslaagde installatie (geen geactiveerde venv nodig):

```bash
sudo systemctl start boodschappenhub
sudo systemctl stop boodschappenhub
sudo systemctl restart boodschappenhub
systemctl status boodschappenhub --no-pager
sudo journalctl --namespace=boodschappenhub -u boodschappenhub -o cat -f
curl -fsS http://127.0.0.1:8765/healthz/
curl -fsS http://127.0.0.1:8765/readyz/
```

De eigen Git-werkmap blijft de actieve broncode; geen automatische merge.
De ontwikkelmap en geïnstalleerde package zijn gescheiden: een wijziging
in `src/` vereist een nieuwe geteste installatie. Een restart alleen
publiceert geen ontwikkelcode. Start niet tegelijk de handmatige server
op dezelfde poort. De actieve database is `/var/lib/boodschappenhub/boodschappenhub.sqlite3`,
niet de kandidaatdatabase in `var/`. Gebruik de bestaande audit- en
back-upfuncties onder de service-identiteit. De eerste back-up staat in
`~/boodschappenhub-backups/`. Deze consistente snapshot wordt gebruikt voor
de permanente database; de auditregistratie van het maken van de snapshot
staat nog in de oorspronkelijke kandidaatdatabase. Geen periodieke
auditopschoning geactiveerd. Git-commits en publicatie gebeuren uitsluitend handmatig. Controleer
staged bestanden, commit-identiteit en deelbaarheid vóór publicatie.

Bij een deploymentfout stopt het installatiescript de nieuw aangemaakte
service en houdt het bestanden en back-up beschikbaar voor beoordeling.
Geen automatische verwijdering of herstel over bestaande data heen.
