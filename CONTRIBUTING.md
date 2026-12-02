# BoodschappenHub | Ontwikkelstandaard

**Versie 1.1 · 2 december 2026 · Projectstandaard**

Zelfstandige, modulaire dataservice voor supermarktgegevens

## 01 | Doel en bindende werkafspraken

BoodschappenHub is een zelfstandige Python-service voor het verzamelen, valideren, opslaan en beschikbaar stellen van supermarktgegevens via een stabiele API. Afnemers bepalen zelf hun gebruikersinterface en framework. Albert Heijn is de eerste geplande integratie; andere supermarktmodules kunnen later naast AH worden toegevoegd. Een supermarktvergelijker is geen vereiste.

**Het fundament voor logging en auditing gaat vóór bronintegraties.** De technische basis is getest; de resterende acceptatiepunten staan in `docs/architectuur.md`. Pas na bron- en contractbeoordeling voegen we supermarktgegevens toe. Een groene healthcheck alleen is onvoldoende.

### Reikwijdte

| Binnen scope | Buiten de eerste oplevering |
|---|---|
| Eén zelfstandige service, ook geschikt voor ARM64/Linux | Supermarktvergelijking en andere ketens vóór de eerste integratie |
| Eigen configuratie, API en gegevensopslag | Afnemers bouwen of wijzigen |
| Assortiment, categorieën, productdetails, prijzen en Bonus | Persoonlijke kassabonnen, bestellen, accounts en betaalgegevens |
| Herleidbare import, prijshistorie en later achtergrondtaken | Frida, Burp, Android en oude authenticatiesessies in productie |

### Regels die bij iedere wijziging gelden

- MOET: bestaande functionaliteit eerst zoeken en begrijpen. Eén verantwoordelijkheid heeft één centrale implementatie.
- MOET: bestaande werkende code behouden tenzij een gerichte wijziging aantoonbaar nodig is. Geen volledige herschrijving om een kleine toevoeging te doen.
- MOET: nieuwe of hergebruikte code voldoet aan deze standaard, heeft tests en wordt in de functie-inventaris opgenomen.
- MOET: andere applicaties, historische projecten en hun gegevens ongewijzigd laten. Integratie met een afnemer is een afzonderlijke wijziging.
- BEHOORT: de eenvoudigste oplossing kiezen die de eisen en verwachte belasting aankan. Geen extra class, framework of bestand zonder concrete verantwoordelijkheid.

Deze afspraken gelden ook voor door AI geschreven code. De woorden MOET, BEHOORT en MAG duiden respectievelijk een harde eis, een onderbouwde standaardkeuze en een optie aan. Afwijkingen van een harde eis vereisen een expliciet vastgelegde beslissing.

### Leeswijzer

02 Architectuur en repository · 03 Codestandaard · 04 Hergebruik en codekennis · 05 Loggingcontract · 06 Logging in de praktijk · 07 Auditcontract · 08 Auditbetrouwbaarheid · 09 API en beveiliging · 10 Supermarktgegevens en opslag · 11 Workers en beheer · 12 Bouwvolgorde en acceptatie · 13 Bronnen en beslissingen.

`CONTRIBUTING.md` is de centrale ontwikkelstandaard. Versie 1.1 maakt de service afnemeronafhankelijk en legt de grens tussen de algemene kern en supermarktmodules vast. Overige kwaliteits-, beveiligings- en auditregels uit v1.0 blijven gelden.

## 02 | Architectuur en repository

### Eén codebase, duidelijke grenzen

Bouw een modulaire monoliet: één repository en één applicatiekern. API en een latere worker kunnen als afzonderlijke processen draaien, maar gebruiken dezelfde functies, modellen, configuratie en opslagregels. Er is geen reden om nu microservices per gegevenssoort te bouwen.

| Onderdeel | Verantwoordelijkheid |
|---|---|
| Afnemers | Eigen gebruikersinterface, gebruikersbeheer en presentatie. Communiceren uitsluitend via de API. |
| BoodschappenHub API | Valideert aanvragen, autoriseert, roept applicatiefuncties aan en geeft stabiele responses terug. |
| Supermarktmodule (later) | Eigen APIRouter, bronadapter, normalisatie en ketenspecifieke bedrijfsregels. |
| Applicatiekern (later) | Import, normalisatie, product- en prijsregels, taakorkestratie. Onafhankelijk van HTTP- en presentatiedetails. |
| Opslag | Databaseverbinding, transacties, migraties en queries. Eigen gegevens, geen directe toegang vanuit afnemers. |
| Logging en audit | Eén logconfiguratie en één auditregistratie. Beschikbaar vanuit API, CLI en workers. |

**Afhankelijkheidsregel:** API en worker roepen dezelfde applicatiefuncties aan. Afnemers importeren geen interne modules en openen de database niet; BoodschappenHub importeert geen afnemerspecifieke code. De koppeling is uitsluitend het API-contract.

### Supermarktmodules en gedeelde kern

- Eén FastAPI-app, één OpenAPI-contract en één centrale middleware. `main.maak_app` registreert supermarkt-routers expliciet via `include_router` zodra zij echte functionaliteit aanbieden. Geen dynamische pluginloader of aparte webserver per supermarkt.
- Iedere supermarkt krijgt een eigen package onder `boodschappenhub.supermarkten`, met een stabiele code: `ah` (eerste), later eventueel `jumbo` en `plus`. Het bijbehorende prefix is `/v1/<supermarkt_code>`. OpenAPI-tags groeperen routes per supermarkt.
- Ketenspecifieke transportlogica, bronmodellen, normalisatie en bedrijfsregels blijven binnen die package. Een router valideert HTTP-aanvragen en roept applicatiefuncties aan; geen bronverzoeken, prijsberekeningen of opslaglogica rechtstreeks in een route.
- De gedeelde kern bevat alleen werkelijk gemeenschappelijke functionaliteit. Iedere module gebruikt de bestaande centrale configuratie, logging, audit, foutcontract en opslagtransacties. Supermarktmodules importeren elkaar niet. Geen tweede logger, database-initialisatie of auditimplementatie.
- De toekomstige productidentiteit onderscheidt `supermarkt_code` en `bron_id`; uniciteit geldt binnen de supermarkt. Gebruik een interne identiteit en expliciete broncontext voor prijs, aanbod, audit en import. Geen productmatching tussen ketens in deze fase. De precieze tabellen volgen uit getoetste datacontracten.
- Voeg een gemeenschappelijke transport- of importvoorziening pas toe bij aangetoonde gedeelde behoefte. Geen klassehiërarchie, generieke plugincontracten of lege packages voor niet-bestaande functionaliteit.

Beoogde uitbreiding bij de eerste concrete bronfunctie (nog niet aanwezig):

```text
src/boodschappenhub/
    main.py                 # Centrale app-factory en middleware
    config.py               # Centrale configuratie
    logging_config.py       # Centrale logging
    audit.py                # Centrale auditregistratie
    opslag.py               # Centrale transacties en schema
    supermarkten/
        ah/
            router.py       # Routes onder /v1/ah
            client.py       # Alleen indien een toegestane bronclient nodig is
            assortiment.py  # Eerste concrete domeinfunctie
```

Voeg `__init__.py` toe aan echte packages. Tests volgen dezelfde grens; bestaande platformtests blijven centraal. De eerste router krijgt contracttests voor prefix, OpenAPI-tag, foutcontract, correlatie en autorisatie. Test ook dat de module geen andere supermarkt of gebruikersinterface vereist. Voeg de gerealiseerde capability toe aan de functie-inventaris.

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

De map `docs/architectuur.md` is één groeiend overzicht voor functies, interfaces en ontwerpbeslissingen. De namen hierboven zijn het doel voor de funderingsfase, geen opdracht om lege bestanden aan te maken. Voeg nieuwe bron- of domeinmodules alleen toe bij een concrete verantwoordelijkheid, volgens de supermarktgrenzen hierboven. Een algemene module mag pas worden opgesplitst wanneer die echt onoverzichtelijk wordt.

Gebruik een eigen projectmap en `.venv`; de installatie is niet afhankelijk van een gebruikersnaam, hostnaam, werkmappad of afnemer. Controleer eerst de feitelijke inhoud. Laat andere virtuele omgevingen en projecten intact. Runtimebestanden, databases, secrets en lokale exports horen niet in Git. Historische code blijft buiten de package.

## 03 | Codestandaard en leesbaarheid

PEP 8 en PEP 257 vormen de basis [1, 2]. Projectafspraken hieronder concretiseren de stijl. Domeinnamen en toelichtingen zijn bij voorkeur Nederlands; gevestigde technische termen en library-interfaces behouden hun oorspronkelijke naam. Kies één naam per begrip, bijvoorbeeld `product_id`, niet ook `productnummer` en `pid` voor hetzelfde concept.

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

### Hergebruik van externe en historische code

Beoordeel kandidaten lokaal op correcte contracten, paginering, begrensde retries, idempotentie, Decimal, transactiegedrag, importbijwerkingen, tests en licentierechten. Neem alleen aantoonbaar deelbare onderdelen op. Geen oude sessies, ruwe verkeerscaptures, geheime headers of privéarchieven in de repository. Hergebruik het concept en schrijf gericht opnieuw wanneer de bestaande implementatie niet aan deze standaard voldoet. Leg de keuze vast bij de concrete capability in de functie-inventaris.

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

Het JSON-contract is versie 1. `tijdstip_utc` is canoniek; `tijdstip_nederland` wordt voor lokale leesbaarheid behouden. Wijzig het contract niet impliciet voor een bepaalde afnemer.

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

Een frameworkmelding naast een HTTP-samenvatting kan legitiem zijn bij een aparte beveiligingsgebeurtenis. Leg vast welke laag welke gebeurtenis bezit en voorkom dubbele registratie.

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

Een actor-ID afkomstig van een afnemer mag pas vertrouwd worden nadat de service is geauthenticeerd en de overdracht is gevalideerd. Voor automatisch uitgevoerde imports is de actor de service, niet een toevallig aangemelde gebruiker. Een request-ID is geen bewijs van identiteit.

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

- Audittabel is append-only via de normale applicatie-interface. Geen generieke update- of deletefuncties. Alleen een afzonderlijke beheerhandeling mag retentie uitvoeren; die wordt zelf geauditeerd. Op database- en OS-niveau waar mogelijk afzonderlijke rechten. Auditgegevens zijn niet toegankelijk via de gewone product-API.
- Voor SQLite beschermen bestandseigendom, beperkte servicegebruiker en back-ups tegen gewone onbevoegde toegang. SQLite biedt niet dezelfde tabelrollen als een databaseserver. De lokale beheerder kan bestanden wijzigen; noem dit dus niet onveranderbaar of forensisch waterdicht. Een apart beveiligd exportsysteem of tamper-evident controle is een latere risicogestuurde uitbreiding.
- Bewaar alleen benodigde feiten. Nooit tokens, persoonsgegevens uit kassabonnen, volledige bronresponses of geheime instellingen. Bewaar geen volledige oude en nieuwe objecten als een beperkte delta volstaat. Auditgegevens, logs en raw snapshots hebben verschillende doelen en retentie.
- Voorstel: audit 90 dagen, operationele logs 14 dagen. Prijshistorie is functionele data en valt niet automatisch onder die termijnen. Leg de retentie en het gewenste herstelpunt vast vóór productie; neem ook back-ups mee. Maak gecontroleerde exports en voer hersteltests uit. Geen stille verwijdering bij een volle schijf.

### Minimale aantoonbare garanties

Tests bewijzen dat audit en domeinwijziging samen slagen of terugrollen, ongeautoriseerde mutaties niet plaatsvinden, duplicaten worden tegengehouden, audit na herstart leesbaar blijft en foutgevallen traceerbaar zijn. Gebruik voor tests een tijdelijke echte database, niet uitsluitend mocks. Test opschoning apart, inclusief grensdatum, bevoegdheden en resultaatregistratie.

Een later workerproces gebruikt precies dezelfde auditregistratie en transactieregels. Er komt geen tweede worker-auditbestand. Pas wanneer de gegevens buiten de database moeten worden afgeleverd, beoordelen we een transactionele outbox met herlevering en deduplicatie. Dat is geen vereiste voor fase 1.

## 09 | Interne API, configuratie en beveiliging

### Het contract tussen afnemers en BoodschappenHub

De interne API serveert gevalideerde eigen gegevens uit opslag. Een gewone leesaanvraag mag niet onverwacht een live bronimport starten. Afnemers ontvangen geen ruwe bronresponses, tokens of externe endpoints. Het API-contract wordt beschreven met OpenAPI [6]. Kies een door het framework ondersteunde versie en controleer het gegenereerde schema in tests.

| Voorgestelde route | Doel en fase |
|---|---|
| `GET /healthz/` | Liveness: proces leeft. Fase 1. |
| `GET /readyz/` | Readiness: vereiste configuratie, schema en opslag beschikbaar. Fase 1. |
| `GET /v1/ah/producten` | Gefilterd, gepagineerd overzicht uit eigen opslag. Later. |
| `GET /v1/ah/producten/{product_id}` | Eigen genormaliseerd productrecord, inclusief prijscontext. Later. |
| `GET /v1/ah/producten/{product_id}/prijzen` | Historie en laatste bevestigde observatie. Later. |
| `GET /v1/ah/aanbiedingen` | Geldige aanbiedingen en context. Later. |
| `POST /v1/ah/synchronisaties` | Geautoriseerde opdracht met taak-ID; later eventueel 202 Accepted. |
| `GET /v1/ah/synchronisaties/{taak_id}` | Taakstatus, voortgang en veilige foutcode. Later. |

De exacte routes zijn ontwerpvoorstellen, geen bestaande of geïmplementeerde endpoints. Gebruik begrensde paginering, stabiele sortering en expliciete null-waarden. Een response bevat waar relevant bron, `waargenomen_op`, actualiteitsstatus en prijscontext. Fouten volgen HTTP-semantiek en één veilig `application/problem+json`-contract (RFC 9457) [7, 8], met onder meer `type`, `title`, `status`, een stabiele `foutcode` en correlatie-ID. Geen stacktrace of intern pad in een clientresponse.

### Grenzen en configuratie

- De service luistert standaard alleen op loopback. Gebruik authenticatie en autorisatie voor beschermde routes; scheid lezen van beheer. Afnemers bewaren servicecredentials server-side. Geen browser-toegang tot een beheer-API of externe portforward. Bij later verkeer over het netwerk: TLS en expliciete toegangsregels.
- Eén getypeerde configuratie met validatie bij startup. Omgevingsvariabelen of een beveiligde credentialbron voor secrets; alleen voorbeeldwaarden in repository. Gebruik een eigen serviceaccount en minimale bestandstoegang. Geen hardcoded wachtwoorden, tokens, IP-adressen of productie-URLs verspreid over modules.
- Geen automatische overname van historische app-headers, aanmeldcodes of sessies. Een supermarktbron wordt pas live gekoppeld als het gebruik is toegestaan, het contract bekend is en fout- en limietgedrag zijn vastgelegd. Persoonlijke aanmelding is een afzonderlijke latere capability. De eerste producttests werken offline met opgeschoonde fixtures.

FastAPI met Uvicorn en SQLite vormen het geteste fundament. Afnemers zijn vrij in hun frameworkkeuze. Geen tweede webframework uitsluitend voor logging.

## 10 | Supermarktgegevens, import en opslag

**Doel:** het assortiment per supermarkt herleidbaar in kaart brengen, niet alleen een lijst met titels en actuele prijzen. Begin met AH en kleine, toegestane gegevensvoorbeelden. Onderzoek eerst welke velden betrouwbaar en relevant zijn, en pas daarna het model.

| Gegevensgroep | Eerste eisen voor het ontwerp |
|---|---|
| Productidentiteit | Stabiel intern ID; combinatie van supermarktcode en bron-ID uniek binnen de afgesproken broncontext. GTIN/EAN als tekst (voorloopnullen), niet verplicht of zomaar uniek veronderstellen. |
| Categorieën | Eigen taxonomie-ID, parent-relatie, meerdere productkoppelingen indien bron dat ondersteunt. Detecteer cycli en ontbrekende parents. |
| Productinhoud | Titel, merk, verpakking, hoeveelheid en eenheid. Extra eigenschappen alleen toevoegen bij aantoonbaar gebruik. |
| Prijs | Decimal, valuta EUR waar bekend, eenheidsprijs en eenheidsbasis, winkel-/kanaalcontext, actievoorwaarden en waarnemingstijd. |
| Beschikbaarheid | Onderscheid onbekend, zichtbaar, bestelbaar en niet beschikbaar. Een ontbrekend record is niet automatisch uit assortiment. |
| Aanbiedingen | Geldigheid, gekoppelde producten, mechanisme, minimumaantal, voorwaarden en toepasselijke context. Geen korting raden. |
| Herkomst | Bron, import-ID, waarnemingstijd, parser-/schemaversie en verwijzing naar eventueel bewaard bronrecord. |

### Verwerking in één centrale keten

Bronadapter haalt op of leest een export. Parser valideert het schema. Normalisatie maakt één intern contract. Applicatiekern beslist over updates en audit. Opslag schrijft in korte transacties. De API leest genormaliseerde data. Geen dubbele parser in de API, worker of afnemers.

Prijzen zijn geen floats. Parseer decimale waarden zonder tussenstap via binaire floats. Geldbedragen en eenheidsprijzen krijgen een vastgelegde precisie; bij SQLite bijvoorbeeld exacte gehele eenheden met expliciete schaal, bij een geschikte database NUMERIC/DECIMAL. JSON geeft geldbedragen als decimale strings door. Rond alleen volgens een vastgelegde bedrijfsregel. Bewaar broncontext en onderscheid `gewijzigd_op` van `laatst_waargenomen_op`. Registreer een nieuwe prijsstaat alleen als relevante velden veranderen; vernieuw de laatste waarneming ook als de prijs gelijk blijft. Beschikbaarheid volgt een eigen contract.

Import is idempotent. Dezelfde bronbatch opnieuw verwerken geeft geen dubbele producten, prijzen of auditregels. Valideer unieke sleutels, foreign keys en tijdsvolgorde; een oudere export mag de actuele prijs niet stil terugzetten. Houd onvolledige imports zichtbaar. Pas de afwezigheid van producten pas toe na een bewezen volledige en geldige bronwaarneming.

Bewaar indien nuttig een begrensde, opgeschoonde bronmomentopname met hash en bronversie voor reproduceerbare parser-tests. Geen persoonlijke HTTP-captures. Publiceer alleen zelfgemaakte of aantoonbaar deelbare, opgeschoonde fixtures. Een historische bronstructuur is geen bewijs van actuele geldigheid of toestemming.

## 11 | Workers, deployment en Raspberry Pi

### Achtergrondtaken zonder overengineering

Start met handmatig uitvoerbare, herbruikbare applicatiefuncties. Pas bij werkende import en concrete behoefte aan planning komt een worker. Eén begrensde taak tegelijk is een verstandig startpunt op een Raspberry Pi. Voor periodieke taken kan een systemd timer voldoende zijn. Kies een duurzame queue pas bij aantoonbare behoefte aan wachtrijen, prioriteiten of meerdere workers. Geen Redis/Celery uitsluitend omdat het later misschien handig is.

Een taak krijgt een `taak_id`, `uitvoering_id`, correlatie-ID, type, status, begin/eindtijd, poging, voortgang en veilige laatste foutcode. De toestanden zijn `gepland`, `bezig`, `geslaagd`, `mislukt` en indien nodig `geannuleerd`. Een time-out of procescrash moet als onderbreking herkenbaar zijn; geen stilzwijgend succes. Bij hervatten wordt een nieuwe poging herleidbaar vastgelegd. Parallelle taken mogen niet onbedoeld dezelfde synchronisatie starten. Gebruik een unieke taak-/batchsleutel of transactieve claim met herstelbeleid.

- Alle uitgaande verbindingen krijgen connect- en read-timeouts, begrensde retries en een totale tijdslimiet. Bij tijdelijke fouten: backoff met jitter; respecteer bronlimieten en `Retry-After`. Bij 401/403, structurele schemafouten of aanhoudende 429 niet blind doorgaan. Stop, registreer en meld de oorzaak. Geen onbeperkte paginalussen; detecteer herhaalde cursors en maximum pagina's.
- Verwerk batches met beperkte geheugendruk; geen onbeperkte `.all()`-queries, volledige assortimenten in RAM of N+1-queries in loops. Meet database-indexen en verwerkingstijd met representatieve fixtures. Eerst meten, daarna optimaliseren.
- De API levert laatst bekende gegevens met actualiteit; afnemers kunnen een duidelijke melding tonen als de bron of service niet beschikbaar is. Geen automatische live fetch bij iedere paginaweergave en geen oude prijs als actueel presenteren.

### Beheer op Linux

| Onderwerp | Startvoorstel |
|---|---|
| Runtime | Eigen venv, afhankelijkheden reproduceerbaar vastleggen. Python 3.13 en 3.14; toets compatibiliteit op de doelarchitectuur. |
| Opslag | SQLite is kandidaat voor één kleine lokale service; korte transacties, foreign keys aan, busy-timeout en geteste backups. Bij reële schrijfconcurrentie PostgreSQL beoordelen. |
| Processen | systemd-service, later eventueel worker/timer. Afzonderlijke servicegebruiker, beperkte rechten en restartbeleid. |
| Beheer | `journalctl`, service-status en eigen healthchecks. Geen extra dashboard voordat de informatie nodig is. |
| Back-ups | Consistente databaseback-up (bij SQLite via backup-API of gestopte service, niet alleen een live .db kopiëren), relevante configuratie en versie; test herstel apart. |

Deploy pas na tests, maak vóór migratie een herstelbare back-up en voer eigen health- en readinesschecks uit. Houd de vorige werkende versie beschikbaar. Afnemerspecifieke regressietests worden afzonderlijk uitgevoerd door de beheerder. Het algemene installatiescript mag geen andere applicatie vereisen, wijzigen of benaderen en wijzigt geen Git-historie of documentatie.

## 12 | Bouwvolgorde, tests en acceptatie

### Fases met expliciete beslismomenten

| Fase | Oplevering | Voorwaarde voor doorgaan |
|---|---|---|
| 0. Inventarisatie | Repo-inhoud, bestaande log- en auditcode, CONTRIBUTING, runtime en dependencycheck | Feiten, grenzen en te hergebruiken onderdelen beschreven |
| 1. Fundament | Configuratie, JSON-logging, auditopslag, minimale startup/healthcheck en tests | Alle acceptatiecriteria hieronder slagen; geen extern bronverkeer |
| 2. Bronanalyse (AH eerst) | Bron-/veldenregister, hergebruikbeoordeling, opgeschoonde fixtures en gegevenscontract | Toegestane bron, parsercontract en prijsbetekenis duidelijk |
| 3. Import en opslag | Categorieën, producten, prijzen en historie, eerst offline | Idempotentie, validatie en onvolledige imports bewezen |
| 4. API | Stabiele lees-API en contracttests | Afnemers kunnen onafhankelijk van externe bron lezen |
| 5. Workers | Geplande imports, status, retries en herstel | Geen dubbele taken, begrensde belasting |
| 6. Integratie door afnemers | Afzonderlijke clientintegratie | Afzonderlijke review, smoke-test en rollbackplan |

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
| S02 | Tests op Pi/ARM64 slagen; geen onverwachte wijziging aan andere applicaties, oude bestanden of productiegegevens. |

Gebruik `pytest` of het bestaande gekozen testframework, niet twee tegelijk zonder noodzaak. Gebruik Ruff voor format/lint en mypy voor typecontrole; leg toolinstellingen centraal in `pyproject.toml` vast [9]. Unit-tests voor pure functies, integratietests voor opslag en transacties, contracttests voor API/bronfixtures. Netwerk standaard gemockt; live tests apart en expliciet toegestaan. Geen willekeurige sleeps, volgorde-afhankelijkheid of echte accounts in tests.

Iedere wijziging is pas gereed met relevante tests, geslaagde regressies, code-review/diff, bijgewerkt functieoverzicht, gedocumenteerde keuzes en herstelplan indien nodig. Geen claims als 'alles werkt' op basis van één test of statische analyse.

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

### Vastgelegde en open ontwerpkeuzes

| Onderwerp | Standpunt v1.1 |
|---|---|
| Scope en scheiding | AH eerst, afnemeronafhankelijke service; later uitbreidbaar per supermarkt. |
| Architectuur | Eén codebase, expliciete routers per supermarkt, centrale logging/audit, worker later. |
| Framework / database | FastAPI/Uvicorn en SQLite, getest op Linux/ARM64. |
| Logschema / retentie | Schema 1; journalretentie 14 dagen en 100 MiB geconfigureerd. Auditretentie 90 dagen is voorstel; geen automatische opschoning. |
| Hergebruik | Oude projecten alleen lezen; gerichte overname na tests en broncontrole. |

### Bronnen en verificatie

- Officiële bronnen (geraadpleegd 2 december 2026): [1] https://peps.python.org/pep-0008/ · [2] https://peps.python.org/pep-0257/ · [3] https://docs.python.org/3.14/howto/logging-cookbook.html · [4] https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html · [5] https://www.rfc-editor.org/info/rfc3339/ · [6] https://spec.openapis.org/oas/latest.html · [7] https://www.rfc-editor.org/rfc/rfc9457.html · [8] https://www.rfc-editor.org/info/rfc9110/ · [9] https://packaging.python.org/en/latest/guides/writing-pyproject-toml/ · [10] https://www.iso.org/standard/78176.html · [11] https://www.iso.org/standard/27001 · [12] https://www.iso.org/standard/75652.html

**Eerstvolgende actie:** beoordeel de eerste toegestane brongegevens voor AH offline. Maak de eerste echte supermarktmodule pas wanneer de benodigde capability en tests duidelijk zijn. Bewaar `CONTRIBUTING.md` als bron van waarheid; de architectuurinventaris bevat de actuele implementatie- en acceptatiestatus.
