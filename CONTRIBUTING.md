# BoodschappenHub | Ontwikkelstandaard

**Versie 1.0 · 2 december 2026 · Voorgestelde projectstandaard**

Zelfstandige AH-dataservice voor Domus op Jelleserver

## 01 | Doel en bindende werkafspraken

BoodschappenHub wordt een zelfstandige Python-service voor het verzamelen, valideren, opslaan en beschikbaar stellen van gegevens van Albert Heijn. Domus blijft de bestaande Django-webapp voor het huishouden. De gebruiker opent Domus; Domus vraagt onze interne API om gegevens. BoodschappenHub heeft geen eigen gebruikersinterface nodig.

**De eerste oplevering is een aantoonbaar werkende basis voor logging en auditing.** Pas wanneer deze basis de acceptatietests doorstaat, volgt inhoudelijke analyse en verwerking van het AH-assortiment. Een groene healthcheck alleen is daarvoor onvoldoende.

### Reikwijdte

| Binnen scope | Buiten de eerste oplevering |
|---|---|
| Eén zelfstandige service op de Raspberry Pi | Supermarktvergelijking en andere ketens |
| Eigen configuratie, API en gegevensopslag | Vervanging of herbouw van Domus |
| Assortiment, categorieën, productdetails, prijzen en Bonus | Persoonlijke kassabonnen, bestellen, accounts en betaalgegevens |
| Herleidbare import, prijshistorie en later achtergrondtaken | Frida, Burp, Android en oude authenticatiesessies in productie |

### Regels die bij iedere wijziging gelden

- MOET: bestaande functionaliteit eerst zoeken en begrijpen. Eén verantwoordelijkheid heeft één centrale implementatie.
- MOET: bestaande werkende code behouden tenzij een gerichte wijziging aantoonbaar nodig is. Geen volledige herschrijving om een kleine toevoeging te doen.
- MOET: nieuwe of hergebruikte code voldoet aan deze standaard, heeft tests en wordt in de functie-inventaris opgenomen.
- MOET: Domus en historische projecten ongewijzigd laten, tenzij een afzonderlijke wijziging aan Domus uitdrukkelijk is afgesproken.
- BEHOORT: de eenvoudigste oplossing kiezen die de eisen en verwachte belasting aankan. Geen extra class, framework of bestand zonder concrete verantwoordelijkheid.

Deze afspraken gelden ook voor door AI geschreven code. De woorden MOET, BEHOORT en MAG duiden respectievelijk een harde eis, een onderbouwde standaardkeuze en een optie aan. Afwijkingen van een harde eis vereisen een expliciet vastgelegde beslissing.

### Leeswijzer

02 Architectuur en repository · 03 Codestandaard · 04 Hergebruik en codekennis · 05 Loggingcontract · 06 Logging in de praktijk · 07 Auditcontract · 08 Auditbetrouwbaarheid · 09 API en beveiliging · 10 AH-gegevens en opslag · 11 Workers en beheer · 12 Bouwvolgorde en acceptatie · 13 Bronnen en beslissingen.

De bestaande persoonlijke CONTRIBUTING.md is niet aangetroffen in de twee beschikbare oude AH-archieven. Deze versie is daarom een voorstel op basis van de wensen en de gedeelde Domus-uitvoer. Bij een bestaande standaard buiten die archieven: eerst vergelijken en samenvoegen, nooit blind overschrijven.

## 02 | Architectuur en repository

### Eén codebase, duidelijke grenzen

Bouw een modulaire monoliet: één repository en één applicatiekern. API en een latere worker kunnen als afzonderlijke processen draaien, maar gebruiken dezelfde functies, modellen, configuratie en opslagregels. Er is geen reden om nu microservices per gegevenssoort te bouwen.

| Onderdeel | Verantwoordelijkheid |
|---|---|
| Domus (Django) | Interface, huishoudelijke gebruikers en presentatie. Leest via de interne API. |
| BoodschappenHub API | Valideert aanvragen, autoriseert, roept applicatiefuncties aan en geeft stabiele responses terug. |
| AH-adapter (later) | Enige grens naar toegestane AH-gegevensbronnen. Transport en bronformaten blijven hier. |
| Applicatiekern (later) | Import, normalisatie, product- en prijsregels, taakorkestratie. Onafhankelijk van HTTP- en Django-details. |
| Opslag | Databaseverbinding, transacties, migraties en queries. Eigen gegevens, niet de Domus-database. |
| Logging en audit | Eén logconfiguratie en één auditregistratie. Beschikbaar vanuit API, CLI en workers. |

**Afhankelijkheidsregel:** API en worker roepen dezelfde applicatiekern aan. De kern gebruikt expliciet meegegeven bron- en opslagcomponenten; de AH-adapter kent Domus niet. Domus importeert geen BoodschappenHub-modules en opent diens database niet. Andersom importeert BoodschappenHub geen Django-modellen van Domus. De koppeling is uitsluitend het API-contract.

### Minimale structuur voor fase 1 (voorstel)

```text
boodschappenhub/
    pyproject.toml
    README.md
    CONTRIBUTING.md
    docs/architectuur.md
    src/boodschappenhub/
        __init__.py
        main.py
        config.py
        logging_config.py
        audit.py
        opslag.py
    tests/
        test_logging.py
        test_audit.py
        test_startup.py
```

De map `docs/architectuur.md` is één groeiend overzicht voor functies, interfaces en ontwerpbeslissingen. De namen hierboven zijn het doel voor de funderingsfase, geen opdracht om lege bestanden aan te maken. Voeg later pas `api.py`, `ah_client.py`, `assortiment.py`, `producten.py` of `worker.py` toe als hun verantwoordelijkheid bestaat. Een module mag pas een subpackage worden als die echt onoverzichtelijk wordt.

Gebruik de bestaande map `~/boodschappenhub` op Jelleserver en de eigen `.venv`. Controleer eerst de feitelijke inhoud. Laat andere virtuele omgevingen, oude projecten en Domus intact. Runtimebestanden, databases, secrets en lokale exports horen niet in Git. Historische code blijft buiten de nieuwe package.

## 03 | Codestandaard en leesbaarheid

PEP 8 en PEP 257 vormen de basis [1, 2]. Projectafspraken hieronder concretiseren de stijl. Domeinnamen en toelichtingen zijn bij voorkeur Nederlands, aansluitend op Domus; gevestigde technische termen en library-interfaces behouden hun oorspronkelijke naam. Kies één naam per begrip, bijvoorbeeld `product_id`, niet ook `productnummer` en `pid` voor hetzelfde concept.

| Element | Afspraak | Voorbeeld |
|---|---|---|
| Module en variabele | snake_case, betekenisvol | `logging_config.py`, `laatste_prijs` |
| Functie/methode | Werkwoord, snake_case | `normaliseer_product` |
| Class | PascalCase, zelfstandige verantwoordelijkheid | `AHClient`, `AuditGebeurtenis` |
| Constante | UPPER_SNAKE_CASE | `MAX_PAGINAS` |
| Interne helper | Voorloopunderscore indien niet publiek | `_parseer_prijs` |
| Boolean | Positief leesbare vraag/eigenschap | `prijs_is_gewijzigd` |
| Exception | Duidelijke foutnaam met Error | `BronformaatError` |

Functies die hetzelfde object behandelen maar iets anders doen krijgen herkenbare werkwoorden: `haal_producten_op` benadert een bron, `lees_producten` leest opslag, `normaliseer_product` zet een bronrecord om, `sla_producten_op` schrijft en `synchroniseer_assortiment` coördineert. Vermijd `do_stuff`, `get_data`, `helper2` en namen zonder context.

### Implementatieregels

- Vier spaties, UTF-8, maximaal 88 tekens voor code en bij voorkeur 72 voor toelichtende tekst. De 88-grens is een bewuste projectkeuze boven de gebruikelijke PEP 8-voorkeur. Imports: standaardbibliotheek, externe packages, eigen modules. Geen wildcard-imports.
- Type hints voor alle publieke functies, argumenten, retourwaarden en datacontracten. Gebruik `None` voor ontbrekende gegevens; niet als verborgen foutstatus. Geen onnodig `Any` aan interne grenzen.
- Een functie is de standaard voor een eenvoudige bewerking. Gebruik een class wanneer toestand, afhankelijkheden of een duidelijke levenscyclus samen horen. Geef een client of repository expliciet mee; vermijd diepe overerving, globale veranderlijke toestand en een interface met één triviale implementatie zonder reden.
- Publieke modules, classes en functies krijgen een actuele docstring met doel, contract, relevante bijwerkingen en uitzonderingen. Een private helper krijgt uitleg als het gedrag niet vanzelf spreekt. Comments leggen uit waarom een keuze is gemaakt, niet wat de volgende regel letterlijk doet.

```python
from decimal import Decimal


def prijs_is_gewijzigd(vorige: Decimal | None,
                       huidige: Decimal) -> bool:
    """Bepaal of een nieuwe prijsregistratie nodig is.

    Een ontbrekende vorige prijs geldt als eerste waarneming.
    De bedragen zijn al genormaliseerd naar dezelfde valuta.
    """
    return vorige is None or vorige != huidige
```

Dit is een illustratieve, pure functie, geen volledig prijsmodel. Het echte prijscontract vergelijkt ook relevante commerciële context (hoofdstuk 10). Voeg geen wrapper toe die alleen een andere functie doorgeeft. Importeerbare modules mogen geen netwerkverzoeken, migraties, databaseverbindingen of logconfiguratie uitvoeren bij import.

## 04 | Hergebruik en kennis van de codebase

### Verplichte werkwijze vóór schrijven

1. Lees `CONTRIBUTING.md`, `README.md`, `docs/architectuur.md` en de relevante tests en bronbestanden. Controleer `git status --short` en de werkende baseline. Indien broncode niet beschikbaar is, meld dit; verzin geen bestaand contract.
2. Zoek met `git grep -n -i` op het begrip, alternatieve namen, functies en callers. Lees de implementatie, foutgevallen en aanroepplaatsen; niet alleen de functienaam. Controleer ook bestaande modellen en dependencies.
3. Kies: direct hergebruiken, gericht aanpassen, samenvoegen, of nieuw bouwen. Motiveer nieuwe functionaliteit kort wanneer er al iets vergelijkbaars bestaat. Schrijf eerst een regressietest bij een bug.
4. Test de kleine wijziging, controleer de diff en werk het overzicht bij. Geen ongerelateerde refactor. Laat bestaande wijzigingen van de gebruiker staan. Verwijder verouderde code pas na migratie van alle callers en tests.

### Centrale functie-inventaris

In `docs/architectuur.md` staat per capability één regel: verantwoordelijkheid, canonieke module/symbool, aanroepcontract, tests en status. Voorbeeld (nog te implementeren):

| Capability | Canoniek symbool | Controle |
|---|---|---|
| Logging configureren | `logging_config.configureer_logging` | `test_logging.py` |
| Audit registreren | `audit.registreer_auditgebeurtenis` | `test_audit.py` |
| Bronprijs normaliseren | Nog te bepalen in fase 2 | Parserfixtures |

Registreer ook belangrijke ontwerpbeslissingen met datum, aanleiding, keuze, alternatieven en gevolgen. Het overzicht verwijst naar de code; kopieer geen implementatie in documentatie. Actualiseer het bij hernoemen of verwijderen. Zo hoeft een volgende ontwikkelsessie niet opnieuw uit te vinden wat al bestaat.

### Bevestigde historische kandidaten (statische inspectie)

| Bron uit oud Windows-archief | Beoordeling voor later |
|---|---|
| `ah_api_app/logging.py` en `reporting/error_loggers.py` | Centrale logger als idee; import-side-effect en apart JSONL-foutbestand herschrijven. Fouttekst en bronpayload niet ongeredigeerd loggen. |
| `core/http.py`, `core/api.py`, `core/client.py` | Architectuur als naslag. Pas na bron- en toestemmingscontrole transport en sessieontwerp beoordelen. |
| `services/assortment.py`, `products.py`, `enrich_products.py` | Paginering en verrijking als kandidaat. Bij uitgeputte retries springt de oude lus voorbij de paginalimietcontrole; dat gedrag niet overnemen. |
| `storage/database.py`, `core/models.py` | Prijsdelta's, snapshots en stabiele productidentiteit behouden als principes; Decimal, transacties en kleiner opslagontwerp opnieuw toetsen. |
| `storage/base.py`, `storage/json.py`, `db_init.py` | `load()` heeft verschillende contracten per backend; initialisatie controleert alleen of tabellen bestaan. Niet één op één kopiëren. |

Het oudere serverarchief bevat daarnaast historische JSON-exports en `Fridaserver/ah_api_login.py`. Die worden later lokaal en statisch beoordeeld. De nieuwere `auth.py`, `config.py` en `receipts.py` ontbreken in de Windows-review. Oude captures, tokens en sessies worden niet geïmporteerd. De broncode van de huidige Domus-logging en audit is nog niet aangeleverd.

## 05 | Logging: vast gebeurteniscontract

Logging beantwoordt de vraag wat het systeem deed en waarom iets goed of fout ging. Het is operationele diagnostiek; het is geen betrouwbare auditregistratie van wijzigingen. Gebruik de standaardbibliotheek `logging`, één centrale configuratie en een logger per module [3, 4].

### JSON-schema versie 1

Iedere operationele logregel is één geldig JSON-object (UTF-8, één fysieke regel). De volgende velden zijn verplicht, ook bij library- en frameworkmeldingen. De formatter vult algemene context in; callers hoeven deze niet te herhalen.

| Veld | Type en betekenis |
|---|---|
| `schema_versie` | int; begin met 1, wijzigingen zijn expliciet. |
| `tijdstip_utc` | RFC 3339 tijdstip met UTC-offset, milliseconden. Canoniek. |
| `tijdstip_nederland` | Hetzelfde tijdstip in Europe/Amsterdam, inclusief zomer-/wintertijd-offset. |
| `service`, `omgeving` | string; `boodschappenhub`, bijvoorbeeld `test` of `productie`. |
| `gebeurtenis_id` | UUID-string; unieke identiteit van de logregel. |
| `gebeurtenis` | Stabiele snake_case-code, geen vrije tekst of variabele IDs. |
| `niveau`, `onderdeel` | Python logniveau en loggernaam (`__name__`). |
| `bericht` | Korte menselijke omschrijving; geen ongeredigeerde brondata. |
| `correlatie_id` | UUID-string voor de keten of null buiten een aanvraag/taak. |
| `context` | Begrensd object met uitsluitend toegestane extra velden. |

Context bevat waar van toepassing `verzoek_id`, `taak_id`, `uitvoering_id`, `statuscode`, `verwerkingstijd_ms`, `aantal_producten`, `poging` en `foutcode`. Definieer per gebeurtenis welke velden en types zijn toegestaan. Nooit onbegrensde dicts, headers of bronresponses. Tijdstippen komen uit één datetime-instant met zoneinfo; duur wordt gemeten met een monotone klok [5].

### Illustratief logrecord (in productie één regel)

```json
{
  "schema_versie": 1,
  "tijdstip_utc": "2026-12-02T10:17:20.711+00:00",
  "tijdstip_nederland": "2026-12-02T11:17:20.711+01:00",
  "service": "boodschappenhub", "omgeving": "test",
  "gebeurtenis_id": "56d3a260-dc96-4f2e-bd47-482b99dc9c0a",
  "gebeurtenis": "http_verzoek", "niveau": "INFO",
  "onderdeel": "boodschappenhub.api",
  "bericht": "HTTP-verzoek verwerkt",
  "correlatie_id": "b6172e1b-5199-40f3-aa66-6dca5c861243",
  "context": {"methode": "GET", "pagina": "/healthz/",
              "statuscode": 200, "verwerkingstijd_ms": 0.249}
}
```

De velden `tijdstip_nederland`, `tijdstip_utc`, `gebeurtenis`, `niveau`, `onderdeel`, `bericht`, `statuscode` en `verwerkingstijd_ms` sluiten bewust aan op de aangeleverde Domus-uitvoer. De geneste context is een voorgestelde uitbreiding voor BoodschappenHub, geen wijziging van Domus.

## 06 | Logging: gebruik, privacy en beheer

### Voor iedere nieuwe module hetzelfde patroon

```python
import logging

logger = logging.getLogger(__name__)


def meld_import_resultaat(aantal: int) -> None:
    """Registreer het aantal verwerkte producten."""
    logger.info(
        "Productimport verwerkt",
        extra={"gebeurtenis": "import_voltooid",
               "context": {"aantal_producten": aantal}},
    )
```

Dit voorbeeld toont het modulepatroon, geen verplichting om voor iedere logregel een helperfunctie te maken. De uiteindelijke gebeurtenis wordt pas gelogd nadat het bijbehorende resultaat vaststaat. Gebruik `dictConfig` in `configureer_logging`, één keer per startend proces. `disable_existing_loggers=False` als uitgangspunt; configureer propagatie en handlers gericht. Geen lokale `basicConfig`, losse foutbestanden of `print` als diagnostiek. Derdenloggers krijgen dezelfde formatter en veilige fallback-gebeurtenis `logbericht`.

| Niveau | Wanneer gebruiken |
|---|---|
| DEBUG | Tijdelijke ontwikkelinfo, standaard uit in productie. |
| INFO | Start/stop, samenvatting van een verzoek of afgeronde taak. |
| WARNING | Herstelbare afwijking, retry, verouderde data, verwachte 4xx. |
| ERROR | Mislukte operatie, uitgeputte retries of onverwachte 5xx. |
| CRITICAL | Onbruikbare service, onbetrouwbare noodzakelijke auditopslag. |

### Betrouwbare registratie

- Eén samenvattende `http_verzoek` per aanvraag. Een beveiligingsmelding (bijv. geweigerde host) mag daarnaast een eigen gebeurtenis zijn. Log dezelfde stacktrace niet in iedere laag. Succes wordt niet vóór commit gelogd.
- Correlatiecontext per request en taak, bijvoorbeeld met `contextvars`. Reset altijd aan het einde; geef de context expliciet mee naar afzonderlijke workerprocessen. Vertrouw niet blind op externe request-IDs. Beperk lengte en formaat.
- Redactie vóór uitvoer: geen wachtwoorden, cookies, tokens, API-keys, autorisatieheaders, volledige URLs met querystrings, persoonlijke kassabonnen of ruwe bodies. Exceptionteksten kunnen geheimen bevatten; leg een veilige foutcode, type en beperkte gesaneerde foutlocatie vast. Gebruik een allowlist; escape besturingstekens. IP-adressen zijn niet standaard nodig; alleen bij een gemotiveerd beveiligingsdoel, met beperkte bewaartermijn.
- Log naar stdout/stderr onder systemd; journald verzorgt centrale verzameling en rotatie. Geen twee processen die zelf hetzelfde roterende bestand schrijven. Lokale ontwikkeling gebruikt hetzelfde JSON-contract. Beperk DEBUG en lawaaiige dependencylogs, niet de verplichte audit.
- Voorgestelde operationele retentie: 14 dagen en een schijfbudget (startvoorstel 100 MiB voor de service, rekening houdend met gedeeld journal). Controleer dit bij deployment. Bij logstoring: veilige fallback naar stderr, geen recursieve logger, foutsignalering en healthstatus waar detecteerbaar. Beloof geen verliesvrije gewone logs.

De huidige Domus-uitvoer bevat zowel een frameworkmelding voor 405 als een `http_verzoek`. Dat kan legitiem zijn, maar we leggen vast welke laag welke gebeurtenis bezit. Zonder Domus-broncode kunnen we niet vaststellen of de huidige handlerconfiguratie dubbel logt.

## 07 | Auditing: betekenis en datacontract

Auditing beantwoordt een andere vraag: wie of welke service heeft welke betekenisvolle handeling uitgevoerd, op welk object, met welk resultaat en wanneer? Een auditgebeurtenis moet ook na een herstart opvraagbaar zijn. Een DEBUG-log of een losse raw snapshot is geen vervanging.

### Auditcontract versie 1

Gebruik een centrale, getypeerde `AuditGebeurtenis` en één registratiepunt `registreer_auditgebeurtenis`. De auditservice valideert het contract vóór opslag. De onderstaande velden vormen het beoogde minimale schema in de eigen database.

| Veld | Betekenis |
|---|---|
| `schema_versie`, `audit_id` | Versie 1 en unieke UUID. |
| `tijdstip_utc` | Canoniek tijdstip van de gebeurtenis; lokale tijd bij weergave afleiden. |
| `correlatie_id`, `uitvoering_id` | Keten-ID en, indien aanwezig, specifieke import/taak. |
| `actor_type`, `actor_id` | `gebruiker`, `service` of `systeem`; stabiele niet-gevoelige identifier. |
| `actie` | Stabiele gebeurteniscode (zie catalogus). |
| `object_type`, `object_id` | Doel van de handeling, bijvoorbeeld product, importbatch of instelling. |
| `uitkomst` | `geslaagd`, `mislukt` of `geweigerd`; geen onduidelijke tussenstatus. |
| `reden_code` | Veilige, stabiele code bij afwijking; null bij succes indien niet nodig. |
| `details` | Getypeerde, beperkte feiten; bijvoorbeeld aantallen of relevante prijsdelta. |

### Minimale gebeurteniscatalogus

| Actie | Wanneer vastleggen |
|---|---|
| `import_gestart` / `import_afgerond` | Start en definitieve uitkomst per importuitvoering. |
| `prijs_gewijzigd` | Bij een gecommitteerde nieuwe prijsstaat, inclusief oude/nieuwe waarde en broncontext. |
| `configuratie_gewijzigd` | Betekenisvolle operationele wijziging, zonder geheime waarden. |
| `toegang_geweigerd` | Onbevoegde handeling op beschermde functionaliteit, met begrensde context. |
| `audit_bewaard` / `audit_opgeschoond` | Expliciete beheeractie zoals export of goedgekeurde retentieverwijdering. |

De catalogus wordt uitgebreid zodra een capability bestaat. In fase 1 testen we de registratie met fictieve objecten. Er komt nog geen echte productimport of publiek audit-endpoint. Normale product-GETs behoren tot operationele logging; audit niet automatisch ieder product of iedere leesactie. Wel auditen we gevoelige beheerhandelingen en betekenisvolle toestandsovergangen.

Een actor-ID afkomstig van Domus mag pas vertrouwd worden nadat de service is geauthenticeerd en de overdracht is gevalideerd. Voor automatisch uitgevoerde imports is de actor de service, niet de persoon die toevallig Domus open heeft staan. Een request-ID is geen bewijs van identiteit.

## 08 | Auditing: transacties, integriteit en herstel

### Een wijziging en de audit horen bij elkaar

Bij een geaccepteerde product- of configuratiewijziging MOET de wijziging samen met de bijbehorende auditregel in dezelfde databasetransactie worden gecommit. Als de auditinsert mislukt, wordt de wijziging teruggedraaid. Geen losse `logger.info()` als bewijs van een commit. Eén audit-ID of unieke idempotentiesleutel voorkomt dubbele gebeurtenissen bij opnieuw uitvoeren.

```text
1. Valideer opdracht, actor en context.
2. Open transactie in de eigen database.
3. Voer de wijziging uit en registreer de auditregel.
4. Commit samen, of rollback bij een fout.
5. Log het resultaat pas na afloop.
```

Een mislukking of weigering heeft juist geen succesvolle domeintransactie. Registreer deze uitkomst na rollback via een afzonderlijke korte transactie. Als ook dat niet lukt, meld een duidelijke operationele fout en markeer de auditfunctie onbeschikbaar. Verplicht te auditen beheer- of mutatiehandelingen worden niet alsnog uitgevoerd. Niet-gevoelige leesfuncties mogen gedegradeerd beschikbaar blijven. Deze strategie moet onder opslagfouten getest worden.

### Beveiliging en bewaarbeleid

- Audittabel is append-only via de normale applicatie-interface. Geen generieke update- of deletefuncties. Alleen een afzonderlijke beheerhandeling mag retentie uitvoeren; die wordt zelf geauditeerd. Op database- en OS-niveau waar mogelijk afzonderlijke rechten. Auditgegevens zijn niet toegankelijk via de gewone Domus-product-API.
- Voor SQLite beschermen bestandseigendom, beperkte servicegebruiker en back-ups tegen gewone onbevoegde toegang. SQLite biedt niet dezelfde tabelrollen als een databaseserver. De lokale beheerder kan bestanden wijzigen; noem dit dus niet onveranderbaar of forensisch waterdicht. Een apart beveiligd exportsysteem of tamper-evident controle is een latere risicogestuurde uitbreiding.
- Bewaar alleen benodigde feiten. Nooit tokens, persoonsgegevens uit kassabonnen, volledige bronresponses of geheime instellingen. Bewaar geen volledige oude en nieuwe objecten als een beperkte delta volstaat. Auditgegevens, logs en raw snapshots hebben verschillende doelen en retentie.
- Voorstel: audit 90 dagen, operationele logs 14 dagen. Prijshistorie is functionele data en valt niet automatisch onder die termijnen. Leg de retentie en het gewenste herstelpunt vast vóór productie; neem ook back-ups mee. Maak gecontroleerde exports en voer hersteltests uit. Geen stille verwijdering bij een volle schijf.

### Minimale aantoonbare garanties

Tests bewijzen dat audit en domeinwijziging samen slagen of terugrollen, ongeautoriseerde mutaties niet plaatsvinden, duplicaten worden tegengehouden, audit na herstart leesbaar blijft en foutgevallen traceerbaar zijn. Gebruik voor tests een tijdelijke echte database, niet uitsluitend mocks. Test opschoning apart, inclusief grensdatum, bevoegdheden en resultaatregistratie.

Een later workerproces gebruikt precies dezelfde auditregistratie en transactieregels. Er komt geen tweede worker-auditbestand. Pas wanneer de gegevens buiten de database moeten worden afgeleverd, beoordelen we een transactionele outbox met herlevering en deduplicatie. Dat is geen vereiste voor fase 1.

## 09 | Interne API, configuratie en beveiliging

### Het contract tussen Domus en BoodschappenHub

De interne API serveert gevalideerde eigen gegevens uit opslag. Een gewone Domus-aanvraag mag niet onverwacht een live AH-import starten. Domus kent geen ruwe AH-responses, tokens of externe endpoints. Het API-contract wordt beschreven met OpenAPI [6]. Kies een door het framework ondersteunde versie en controleer het gegenereerde schema in tests.

| Voorgestelde route | Doel en fase |
|---|---|
| `GET /healthz/` | Liveness: proces leeft. Fase 1. |
| `GET /readyz/` | Readiness: vereiste configuratie, schema en opslag beschikbaar. Fase 1. |
| `GET /v1/producten` | Gefilterd, gepagineerd overzicht uit eigen opslag. Later. |
| `GET /v1/producten/{product_id}` | Eigen genormaliseerd productrecord, inclusief prijscontext. Later. |
| `GET /v1/producten/{product_id}/prijzen` | Historie en laatste bevestigde observatie. Later. |
| `GET /v1/aanbiedingen` | Geldige aanbiedingen en context. Later. |
| `POST /v1/synchronisaties` | Geautoriseerde opdracht met taak-ID; later eventueel 202 Accepted. |
| `GET /v1/synchronisaties/{taak_id}` | Taakstatus, voortgang en veilige foutcode. Later. |

De exacte routes zijn ontwerpvoorstellen, geen bestaande of geïmplementeerde endpoints. Gebruik begrensde paginering, stabiele sortering en expliciete null-waarden. Een response bevat waar relevant bron, `waargenomen_op`, actualiteitsstatus en prijscontext. Fouten volgen HTTP-semantiek en één veilig `application/problem+json`-contract (RFC 9457) [7, 8], met onder meer `type`, `title`, `status`, een stabiele `foutcode` en correlatie-ID. Geen stacktrace of intern pad in een clientresponse.

### Grenzen en configuratie

- Begin met een service die alleen op loopback bereikbaar is, aangezien beide diensten op dezelfde Pi draaien. Gebruik authenticatie en autorisatie voor beschermde routes; scheid lezen van beheer. Domus bewaart servicecredentials server-side. Geen browser-toegang tot een beheer-API of externe portforward. Bij later verkeer over het netwerk: TLS en expliciete toegangsregels.
- Eén getypeerde configuratie met validatie bij startup. Omgevingsvariabelen of een beveiligde credentialbron voor secrets; alleen voorbeeldwaarden in repository. Gebruik een eigen serviceaccount en minimale bestandstoegang. Geen hardcoded wachtwoorden, tokens, IP-adressen of productie-URLs verspreid over modules.
- Geen automatische overname van historische app-headers, aanmeldcodes of sessies. Een AH-bron wordt pas live gekoppeld als het gebruik is toegestaan, het contract bekend is en fout- en limietgedrag zijn vastgelegd. Persoonlijke aanmelding is een afzonderlijke latere capability. De eerste producttests werken offline met opgeschoonde fixtures.

Frameworkkeuze is nog niet bindend. FastAPI is een kandidaat voor een zelfstandige Python-API met OpenAPI; Domus blijft Django. Pas na inventarisatie van bestaande tooling en ARM64/Python-compatibiliteit wordt een framework gekozen. Geen tweede webframework uitsluitend voor logging.

## 10 | AH-gegevens, import en opslag

**Doel voor later:** het AH-assortiment herleidbaar in kaart brengen, niet alleen een lijst met titels en actuele prijzen. Begin klein met echte datacontracten uit de historische exports. Onderzoek eerst welke velden betrouwbaar en relevant zijn, en pas daarna het model.

| Gegevensgroep | Eerste eisen voor het ontwerp |
|---|---|
| Productidentiteit | Stabiel intern ID; AH-bron-ID uniek binnen de bron. GTIN/EAN als tekst (voorloopnullen), niet verplicht of zomaar uniek veronderstellen. |
| Categorieën | Eigen taxonomie-ID, parent-relatie, meerdere productkoppelingen indien bron dat ondersteunt. Detecteer cycli en ontbrekende parents. |
| Productinhoud | Titel, merk, verpakking, hoeveelheid en eenheid. Extra eigenschappen alleen toevoegen bij aantoonbaar gebruik. |
| Prijs | Decimal, valuta EUR waar bekend, eenheidsprijs en eenheidsbasis, winkel-/kanaalcontext, actievoorwaarden en waarnemingstijd. |
| Beschikbaarheid | Onderscheid onbekend, zichtbaar, bestelbaar en niet beschikbaar. Een ontbrekend record is niet automatisch uit assortiment. |
| Aanbiedingen | Geldigheid, gekoppelde producten, mechanisme, minimumaantal, voorwaarden en toepasselijke context. Geen korting raden. |
| Herkomst | Bron, import-ID, waarnemingstijd, parser-/schemaversie en verwijzing naar eventueel bewaard bronrecord. |

### Verwerking in één centrale keten

Bronadapter haalt op of leest een export. Parser valideert het schema. Normalisatie maakt één intern contract. Applicatiekern beslist over updates en audit. Opslag schrijft in korte transacties. De API leest genormaliseerde data. Geen dubbele parser in de API, worker en Domus.

Prijzen zijn geen floats. Parseer decimale waarden zonder tussenstap via binaire floats. Geldbedragen en eenheidsprijzen krijgen een vastgelegde precisie; bij SQLite bijvoorbeeld exacte gehele eenheden met expliciete schaal, bij een geschikte database NUMERIC/DECIMAL. JSON geeft geldbedragen als decimale strings door. Rond alleen volgens een vastgelegde bedrijfsregel. Bewaar broncontext en onderscheid `gewijzigd_op` van `laatst_waargenomen_op`. Registreer een nieuwe prijsstaat alleen als relevante velden veranderen; vernieuw de laatste waarneming ook als de prijs gelijk blijft. Beschikbaarheid volgt een eigen contract.

Import is idempotent. Dezelfde bronbatch opnieuw verwerken geeft geen dubbele producten, prijzen of auditregels. Valideer unieke sleutels, foreign keys en tijdsvolgorde; een oudere export mag de actuele prijs niet stil terugzetten. Houd onvolledige imports zichtbaar. Pas de afwezigheid van producten pas toe na een bewezen volledige en geldige bronwaarneming.

Bewaar indien nuttig een begrensde, opgeschoonde bronmomentopname met hash en bronversie voor reproduceerbare parser-tests. Geen persoonlijke HTTP-captures. Historische bestanden `products_6401.json`, `taxonomies.json`, `stores.json`, `bonus_promotions.json` en de GraphQL-schemaexports zijn bevestigd aanwezig in het oude serverarchief. De actuele geldigheid van die bronstructuren is nog niet bevestigd.

## 11 | Workers, deployment en Raspberry Pi

### Achtergrondtaken zonder overengineering

Start met handmatig uitvoerbare, herbruikbare applicatiefuncties. Pas bij werkende import en concrete behoefte aan planning komt een worker. Eén begrensde taak tegelijk is een verstandig startpunt op een Raspberry Pi. Voor periodieke taken kan een systemd timer voldoende zijn. Kies een duurzame queue pas bij aantoonbare behoefte aan wachtrijen, prioriteiten of meerdere workers. Geen Redis/Celery uitsluitend omdat het later misschien handig is.

Een taak krijgt een `taak_id`, `uitvoering_id`, correlatie-ID, type, status, begin/eindtijd, poging, voortgang en veilige laatste foutcode. De toestanden zijn `gepland`, `bezig`, `geslaagd`, `mislukt` en indien nodig `geannuleerd`. Een time-out of procescrash moet als onderbreking herkenbaar zijn; geen stilzwijgend succes. Bij hervatten wordt een nieuwe poging herleidbaar vastgelegd. Parallelle taken mogen niet onbedoeld dezelfde synchronisatie starten. Gebruik een unieke taak-/batchsleutel of transactieve claim met herstelbeleid.

- Alle uitgaande verbindingen krijgen connect- en read-timeouts, begrensde retries en een totale tijdslimiet. Bij tijdelijke fouten: backoff met jitter; respecteer bronlimieten en `Retry-After`. Bij 401/403, structurele schemafouten of aanhoudende 429 niet blind doorgaan. Stop, registreer en meld de oorzaak. Geen onbeperkte paginalussen; detecteer herhaalde cursors en maximum pagina's.
- Verwerk batches met beperkte geheugendruk; geen onbeperkte `.all()`-queries, volledige assortimenten in RAM of N+1-queries in loops. Meet database-indexen en verwerkingstijd met representatieve fixtures. Eerst meten, daarna optimaliseren.
- Domus toont laatst bekende gegevens met actualiteit en een duidelijke melding als de bron of service niet beschikbaar is. Geen automatische live fetch bij iedere paginaweergave en geen oude prijs als actueel presenteren.

### Beheer op Jelleserver

| Onderwerp | Startvoorstel |
|---|---|
| Runtime | Eigen venv, afhankelijkheden reproduceerbaar vastleggen. Python 3.14 is eerder aangetroffen; compatibiliteit op ARM64 eerst opnieuw toetsen. |
| Opslag | SQLite is kandidaat voor één kleine lokale service; korte transacties, foreign keys aan, busy-timeout en geteste backups. Bij reële schrijfconcurrentie PostgreSQL beoordelen. |
| Processen | systemd-service, later eventueel worker/timer. Afzonderlijke servicegebruiker, beperkte rechten en restartbeleid. |
| Beheer | `journalctl`, service-status en eigen healthchecks. Geen extra dashboard voordat de informatie nodig is. |
| Back-ups | Consistente databaseback-up (bij SQLite via backup-API of gestopte service, niet alleen een live .db kopiëren), relevante configuratie en versie; test herstel apart. |

Geen wijzigingen aan Domus tijdens het bouwen van de AH-service. Deploy pas na tests, maak vóór migratie een herstelbare back-up, voer een smoke-test uit en controleer bestaande Domus-routes. Houd de vorige werkende versie beschikbaar. De hersteluitvoer van Domus is hiervoor een bruikbaar procesvoorbeeld.

## 12 | Bouwvolgorde, tests en acceptatie

### Fases met expliciete beslismomenten

| Fase | Oplevering | Voorwaarde voor doorgaan |
|---|---|---|
| 0. Inventarisatie | Nieuwe repo-inhoud, Domus log- en auditbroncode, bestaande CONTRIBUTING, runtime en dependencycheck | Feiten, grenzen en te hergebruiken onderdelen beschreven |
| 1. Fundament | Configuratie, JSON-logging, auditopslag, minimale startup/healthcheck en tests | Alle acceptatiecriteria hieronder slagen; geen AH-verkeer |
| 2. AH-analyse | Bron-/veldenregister, hergebruikbeoordeling, opgeschoonde fixtures en gegevenscontract | Toegestane bron, parsercontract en prijsbetekenis duidelijk |
| 3. Import en opslag | Categorieën, producten, prijzen en historie, eerst offline | Idempotentie, validatie en onvolledige imports bewezen |
| 4. API | Stabiele lees-API en contracttests | Domus kan onafhankelijk van externe bron lezen |
| 5. Workers | Geplande imports, status, retries en herstel | Geen dubbele taken, begrensde belasting |
| 6. Domus-integratie | Boodschappenpagina in bestaand platform | Afzonderlijke review, smoke-test en rollbackplan |

### Fase 1: Definition of Done

| ID | Verplichte acceptatietest |
|---|---|
| L01 | Iedere logregel is parseerbare JSON, verplichte velden/types kloppen; UTC en lokale tijd zijn hetzelfde instant, inclusief DST-grenzen. |
| L02 | Meerdere modules en herhaalde startup leveren geen dubbele handlers. Librarymeldingen krijgen veilig hetzelfde formaat. |
| L03 | Parallelle aanvragen hebben eigen correlatiecontext; geen contextlek na een exception of naar een volgende aanvraag. Eén HTTP-samenvatting per verzoek. |
| L04 | Testtokens, wachtwoorden, headers, querystrings, exceptiontekst en CR/LF-invoer lekken niet in logs of fallback. |
| L05 | Logniveau, procesherstart, rotatie/schijfgrens en gesimuleerde logstoring zijn gecontroleerd. Geen oneindige logginglus. |
| A01 | Geautoriseerde voorbeeldmutatie en audit committen atomair; auditinsertfout rolt de mutatie terug. |
| A02 | Geweigerde/mislukte actie wordt correct vastgelegd zonder geslaagde wijziging. Uitval van auditopslag verhindert verplichte mutaties. |
| A03 | Herhaling is idempotent, audit blijft leesbaar na herstart; opschoning en herstel zijn gecontroleerd met een tijdelijke database. |
| S01 | Imports hebben geen bijwerkingen. Ongeldige configuratie faalt duidelijk. Healthchecks en schema-checks kloppen, ook bij opslaguitval. |
| S02 | Tests op Pi/ARM64 slagen; geen onverwachte wijziging aan Domus, oude bestanden of productiegegevens. |

Gebruik `pytest` of het bestaande gekozen testframework, niet twee tegelijk zonder noodzaak. Kies Ruff voor format/lint en één typechecker als voorstel; leg toolinstellingen centraal in `pyproject.toml` vast [9]. Unit-tests voor pure functies, integratietests voor opslag en transacties, contracttests voor API/bronfixtures. Netwerk standaard gemockt; live tests apart en expliciet toegestaan. Geen willekeurige sleeps, volgorde-afhankelijkheid of echte accounts in tests.

Iedere wijziging is pas gereed met relevante tests, geslaagde regressies, code-review/diff, bijgewerkt functieoverzicht, gedocumenteerde keuzes en herstelplan indien nodig. Geen claims als 'alles werkt' op basis van één test of statische analyse. De gedeelde Domus-uitvoer meldt 15 en later 16 geslaagde tests, maar dat is geen bewijs dat nieuwe BoodschappenHub-tests al bestaan.

## 13 | Referenties, besluiten en uitgangspositie

### Normen en richtlijnen

De onderstaande bronnen bepalen onze richting. PEP's zijn Python-conventies; ISO/IEC-normen worden als kwaliteits- en risicokader gebruikt. We baseren ons op publieke officiële samenvattingen en documentatie, niet op een volledige normcontrole. Dit document claimt geen ISO-certificering of volledige conformiteit.

| Referentie | Toepassing |
|---|---|
| [1] PEP 8 | Python-stijl, naamgeving, imports, consistentie. |
| [2] PEP 257 | Docstrings en beschrijving van publieke contracten. |
| [3] Python Logging Cookbook | Centrale configuratie, context, threads en processen. |
| [4] OWASP Logging Cheat Sheet | Veilige logvelden, redactie, eventcontext en fouttests. |
| [5] RFC 3339 | ISO 8601-gebaseerde tijdstempels met offset. |
| [6] OpenAPI Specification | Versiebeheerd HTTP-interfacecontract. |
| [7] RFC 9457 | Veilige, machineleesbare HTTP-fouten. |
| [8] RFC 9110 | HTTP-semantiek en Retry-After. |
| [9] Python Packaging User Guide | Centrale `pyproject.toml`. |
| [10] ISO/IEC 25010:2023 | Kwaliteitscriteria: onderhoudbaarheid, betrouwbaarheid, beveiliging en efficiëntie. |
| [11] ISO/IEC 27001:2022 | Risicogestuurd beheer van informatiebeveiliging. |
| [12] ISO/IEC 27002:2022 | Richtlijnen voor passende beveiligingsmaatregelen. |

### Ontwerpkeuzes die nog vastgesteld moeten worden

| Onderwerp | Standpunt v1.0 |
|---|---|
| Scope en scheiding | AH eerst, zelfstandige service naast Domus. Gebruikerswens. |
| Architectuur | Eén codebase, centrale logging/audit, worker later. Voorgesteld ontwerp. |
| Framework / database | FastAPI en SQLite zijn kandidaten, geen installatiebesluit. |
| Logschema / retentie | Versie 1, 14 dagen logs, 90 dagen audit. Voorstel te toetsen op Pi en privacy. |
| Hergebruik | Oude projecten alleen lezen; gerichte overname na tests en broncontrole. |

### Bronnen en verificatie

- Eigen materiaal: `AH_Review_20261201_221215.zip` en `ah_project_review_small.zip` (statisch geopend, relevante Python-modules en bestandsinventaris gecontroleerd). De gedeelde Domus terminaluitvoer van 2 december 2026 is gelezen; Domus-broncode, actieve serverconfiguratie en auditimplementatie zijn niet geïnspecteerd.
- Officiële bronnen (geraadpleegd 2 december 2026): [1] https://peps.python.org/pep-0008/ · [2] https://peps.python.org/pep-0257/ · [3] https://docs.python.org/3.14/howto/logging-cookbook.html · [4] https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html · [5] https://www.rfc-editor.org/info/rfc3339/ · [6] https://spec.openapis.org/oas/latest.html · [7] https://www.rfc-editor.org/rfc/rfc9457.html · [8] https://www.rfc-editor.org/info/rfc9110/ · [9] https://packaging.python.org/en/latest/guides/writing-pyproject-toml/ · [10] https://www.iso.org/standard/78176.html · [11] https://www.iso.org/standard/27001 · [12] https://www.iso.org/standard/75652.html

**Eerstvolgende actie:** inventariseer de huidige `~/boodschappenhub` en lees de relevante Domus-configuratie, logging, audit en tests. Pas daarna implementeren we fase 1, in een aparte branch of werkmap. Dit document is de ontwerp- en kwaliteitsbasis; er is nog geen nieuwe servicecode geïnstalleerd of uitgevoerd. Bewaar `CONTRIBUTING.md` in de repository als bron van waarheid. De Word-versie is een leesbare afgeleide van dezelfde tekst.
