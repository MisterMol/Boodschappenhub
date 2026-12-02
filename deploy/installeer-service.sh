#!/usr/bin/env bash
# Eenmalige, gecontroleerde promotie van de geteste fase 1 naar systemd.
# CONTRIBUTING.md §2, §4, §6, §8, §9, §11 en §12.
set -Eeuo pipefail
umask 077

stop() { printf 'STOP: %s\n' "$*" >&2; exit 1; }
[[ $(id -u) -ne 0 ]] || stop 'Start als gewone gebruiker, niet met sudo.'
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
project=$(pwd -P)
naam=boodschappenhub
runtime=/opt/boodschappenhub
state=/var/lib/boodschappenhub
unit=/etc/systemd/system/boodschappenhub.service
journalmap=/etc/systemd/journald@boodschappenhub.conf.d
bron_db="$project/var/boodschappenhub.sqlite3"
python="$project/.venv/bin/python"
venv="$project/.venv/bin"

for opdracht in git curl ss sudo systemctl journalctl systemd-analyze; do
    command -v "$opdracht" >/dev/null || stop "Ontbrekend commando: $opdracht"
done
[[ "$project" == "$(realpath -m "$HOME/boodschappenhub-fase1-v0.1.0")" ]] ||
    stop 'Dit script is uitsluitend bedoeld voor de geteste fase-1-werkmap.'
[[ -f CONTRIBUTING.md && -f docs/architectuur.md && -f README.md &&
   -f pyproject.toml && -f requirements.txt && -f deploy/boodschappenhub.service &&
   -f deploy/journald.conf && -x "$python" && -f "$bron_db" ]] ||
    stop 'Broncode, venv, deploymentbestanden of bestaande database ontbreken.'
[[ ! -L "$bron_db" && ! -L "$project/var" ]] || stop 'Onverwachte symlink in opslag.'
if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    stop 'Er bestaat al een Git-werkmap. Eerst de huidige Git-status beoordelen.'
fi
[[ -z $(ss -H -ltn 'sport = :8765') ]] ||
    stop 'Poort 8765 is bezet. Stop de handmatige API eerst met Ctrl+C.'
versie=$(systemctl --version | awk 'NR==1 {print $2}')
[[ "$versie" =~ ^[0-9]+$ && "$versie" -ge 245 ]] ||
    stop 'Deze installatie vereist systemd met journalnamespaces (245 of hoger).'

# Verwijder mogelijke Python-omgeving van andere projecten uit dit proces.
unset PYTHONPATH PYTHONHOME
base_python=$("$python" -c 'import sys; print(sys._base_executable)')
case "$(realpath "$base_python")" in
    /usr/*|/opt/*) ;;
    *) stop 'Python-runtime is niet buiten de homedirectory beschikbaar.' ;;
esac
export BH_DATAMAP="$project/var" BH_OMGEVING=ontwikkeling BH_LOGNIVEAU=INFO BH_POORT=8765
export PIP_REQUIRE_VIRTUALENV=1

controleer_domus() {
    local route code
    for route in /healthz/ /; do
        code=$(curl --noproxy '*' -fsS --max-time 10 -o /dev/null \
            -w '%{http_code}' "http://domus.home.arpa$route")
        [[ "$code" == 200 ]] || stop "Domus $route gaf HTTP $code."
        printf 'Domus %s: HTTP %s\n' "$route" "$code"
    done
}

printf '\n=== 1. Kwaliteit en bestaande Domus controleren ===\n'
"$python" -m pip check
"$venv/ruff" check src tests
"$venv/ruff" format --check src tests
"$venv/mypy"
"$python" -m pytest -q
controleer_domus

printf '\n=== 2. Bestaande systeeminstallatie controleren ===\n'
sudo -v
for pad in "$runtime" "$state" "$unit" "$unit.d" "$journalmap" \
    /etc/systemd/journald@boodschappenhub.conf; do
    if sudo test -e "$pad" || sudo test -L "$pad"; then
        stop "Bestaat al: $pad. Niets wordt overschreven."
    fi
done
if getent passwd "$naam" >/dev/null || getent group "$naam" >/dev/null; then
    stop 'Servicegebruiker of groep bestaat al; eerst inventariseren.'
fi
if systemctl cat "$naam.service" >/dev/null 2>&1; then
    stop 'Er bestaat al een systemd-unit met deze naam.'
fi
if systemctl is-active --quiet "systemd-journald@$naam.service"; then
    stop 'De bedoelde journalnamespace is al actief; eerst inventariseren.'
fi

# Alleen zelfgemaakte tijdelijke bestanden worden opgeruimd.
werkmap=$(mktemp -d "$HOME/.boodschappenhub-deploy.XXXXXXXX")
unit_geplaatst=0
voltooid=0
opruimen() {
    local resultaat=$?
    trap - EXIT
    if (( voltooid == 0 && unit_geplaatst == 1 )); then
        sudo systemctl disable --now "$naam.service" || true
    fi
    rm -rf -- "$werkmap"
    if (( resultaat != 0 )); then
        echo 'Installatie niet voltooid. Broncode en databaseback-up blijven behouden.' >&2
        echo 'Overschrijf of verwijder geen bestaande installatie; beoordeel de fout.' >&2
    fi
    exit "$resultaat"
}
trap opruimen EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

printf '\n=== 3. Bouw een runtime-wheel en verzamel vastgelegde afhankelijkheden ===\n'
"$python" -m pip wheel --no-build-isolation --no-deps --wheel-dir "$werkmap" .
"$python" -m pip download --only-binary=:all: --retries 1 --timeout 20 \
    --dest "$werkmap" -r requirements.txt
wheel=("$werkmap"/boodschappenhub-*.whl)
[[ ${#wheel[@]} -eq 1 && -f "${wheel[0]}" ]] || stop 'Geen eenduidige project-wheel.'

printf '\n=== 4. Bereid de lokale Git-baseline voor ===\n'
cat >> docs/architectuur.md <<'DOC'

## Acceptatie op Jelleserver en beheerbesluit (fase 1)

- Python 3.14.4/ARM64: 33 tests geslaagd vóór beheerinstallatie;
  de umask-fixture is gecorrigeerd.
- Logging: expliciete getaltypecontrole en LogRecord-contextregistratie
  gecorrigeerd; Ruff-opmaak en de te lange SQL-teststring aangepast.
- Ruff, Ruff-format, mypy en pytest opnieuw groen vóór deployment.
- Domus health en hoofdpagina HTTP 200 vóór deployment. Geen Domus-code
  of configuratie gewijzigd. Domus-broncode nog niet inhoudelijk beoordeeld.
- Een afzonderlijke, niet-editable installatie onder /opt/boodschappenhub
  wordt beheerd door systemd; de ontwikkelwerkmap blijft de enige broncode.
  De oudere ~/boodschappenhub blijft onaangeroerd. Runtime-identiteit is
  de systeemgebruiker boodschappenhub; eigen SQLite-opslag onder /var/lib.
- LogNamespace=boodschappenhub: eigen persistente journald-opslag, 14 dagen
  tijdretentie en 100 MiB schijfbudget. Geen globale journald-wijziging.
  Rotatie en limieten gelden op journalbestandsniveau, niet exact per regel.
- Auditretentie: 90 dagen blijft het voorstel; geen automatische verwijdering
  totdat auditbewaarbeleid en externe back-upstrategie zijn vastgesteld.
- Deployment: deploy/installeer-service.sh, deploy/boodschappenhub.service en
  deploy/journald.conf. De scriptchecks leveren acceptatiebewijs; een
  configuratie alleen bewijst nog geen langdurige retentie of reboot.
DOC
cat >> README.md <<'DOC'

## Permanente service op Jelleserver (fase 1)

De nieuwe deploymentprocedure staat in `deploy/installeer-service.sh`.
Dit is een eenmalige, bewaakte installatie vanuit de geteste werkmap,
met een apart serviceaccount, geïnstalleerde Python-package en eigen opslag.
Gebruik deze procedure niet als updateprocedure voor een bestaande service.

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

De geteste fase-1-map blijft de enige actieve broncode. De bestaande
`~/boodschappenhub` blijft vooralsnog ongemoeid; geen automatische merge.
De ontwikkelmap en geïnstalleerde package zijn gescheiden: een wijziging
in `src/` vereist een nieuwe geteste installatie. Een restart alleen
publiceert geen ontwikkelcode. Start niet tegelijk de handmatige server
op dezelfde poort. De actieve database is `/var/lib/boodschappenhub/boodschappenhub.sqlite3`,
niet de kandidaatdatabase in `var/`. Gebruik de bestaande audit- en
back-upfuncties onder de service-identiteit. De eerste back-up staat in
`~/boodschappenhub-backups/`. Deze consistente snapshot wordt gebruikt voor
de permanente database; de auditregistratie van het maken van de snapshot
staat nog in de oorspronkelijke kandidaatdatabase. Geen periodieke
auditopschoning geactiveerd. Git wordt lokaal voorbereid; nooit automatisch
pushen. Controleer staged bestanden en commit-identiteit vóór publicatie.

Bij een deploymentfout stopt het installatiescript de nieuw aangemaakte
service en houdt het bestanden en back-up beschikbaar voor beoordeling.
Geen automatische verwijdering of herstel over bestaande data heen.
DOC

# Houd Git-publicatie los van installatie. Geen globale Git-instellingen.
cat >> .gitignore <<'IGNORE'

# Lokale onderzoeks- en runtimebestanden nooit publiceren.
*.db
*.db-*
*.sqlite
*.sqlite-*
*.pem
*.key
*.p12
*.pfx
*.keystore
*.zip
*.burp
*.pcap
*.pcapng
.envrc
logs/
onderzoek/
backups/
data/
IGNORE
git init -b main
git add -- .gitignore pyproject.toml README.md CONTRIBUTING.md \
    requirements.txt requirements-test.txt installeer.sh docs/architectuur.md \
    src/boodschappenhub/__init__.py src/boodschappenhub/audit.py \
    src/boodschappenhub/config.py src/boodschappenhub/logging_config.py \
    src/boodschappenhub/main.py src/boodschappenhub/opslag.py \
    tests/test_audit.py tests/test_logging.py tests/test_startup.py \
    deploy/installeer-service.sh deploy/boodschappenhub.service deploy/journald.conf
# Controleer expliciet dat alleen de genoemde 20 bestanden zijn opgenomen.
[[ $(git diff --cached --name-only | wc -l) -eq 20 ]] || stop 'Onverwachte Git-staging.'
git diff --cached --check
git diff --cached --stat
echo 'De baseline staat klaar voor beoordeling; commit en push gebeuren handmatig.'

printf '\n=== 5. Consistente back-up van de geteste database ===\n'
backupbasis="$HOME/boodschappenhub-backups"
if [[ ! -e "$backupbasis" && ! -L "$backupbasis" ]]; then
    mkdir -m 700 -- "$backupbasis"
fi
[[ -d "$backupbasis" && ! -L "$backupbasis" && -O "$backupbasis" &&
   $(stat -c '%a' "$backupbasis") == 700 ]] || stop 'Back-upmap moet prive zijn.'
backupmap=$(mktemp -d "$backupbasis/fase1-$(date +%Y%m%d-%H%M%S)-XXXXXXXX")
"$venv/boodschappenhub" backup "$backupmap/boodschappenhub.sqlite3"
printf 'Back-up: %s\n' "$backupmap"
# De canonieke backupfunctie maakt een consistente snapshot. Gebruik die
# voor de runtime; de bron en het later geschreven backup-auditrecord
# blijven in de kandidaatdatabase beschikbaar. Geen live .db kopiëren.
[[ -z $(ss -H -ltn 'sport = :8765') ]] || stop 'Handmatige API draait opnieuw.'
[[ -f "$backupmap/boodschappenhub.sqlite3" ]] || stop 'Back-up ontbreekt.'

printf '\n=== 6. Afzonderlijke servicegebruiker en runtime installeren ===\n'
sudo useradd --system --user-group --home-dir "$state" \
    --no-create-home --shell /usr/sbin/nologin "$naam"
# Installeer als gewone gebruiker, daarna wordt de runtime root-eigendom.
# De servicegebruiker heeft alleen schrijfrechten in zijn eigen datamap.
sudo install -d -m 0755 -o "$(id -un)" -g "$(id -gn)" "$runtime"
(
    umask 022
    "$python" -m venv "$runtime/.venv"
    "$runtime/.venv/bin/python" -m pip install --no-index \
        --find-links "$werkmap" -r requirements.txt "${wheel[0]}"
    "$runtime/.venv/bin/python" -m pip check
)
sudo chown -hR root:root "$runtime"
sudo install -d -m 0700 -o "$naam" -g "$naam" "$state"
sudo install -m 0600 -o "$naam" -g "$naam" \
    "$backupmap/boodschappenhub.sqlite3" "$state/boodschappenhub.sqlite3"
sudo cmp -- "$backupmap/boodschappenhub.sqlite3" "$state/boodschappenhub.sqlite3"
# Bestaand schema valideren onder de echte service-identiteit.
sudo -u "$naam" env BH_DATAMAP="$state" BH_OMGEVING=productie \
    BH_LOGNIVEAU=INFO BH_POORT=8765 \
    "$runtime/.venv/bin/python" -m boodschappenhub.main init-db

printf '\n=== 7. Systemd en eigen journald-namespace ===\n'
sudo install -d -m 0755 "$journalmap"
sudo install -m 0644 deploy/journald.conf "$journalmap/10-retentie.conf"
sudo install -m 0644 deploy/boodschappenhub.service "$unit"
unit_geplaatst=1
sudo systemd-analyze verify "$unit"
sudo systemctl daemon-reload
sudo systemctl start "$naam.service"

wacht_gereed() {
    local poging health ready
    for poging in {1..20}; do
        health=$(curl --noproxy '*' -fsS --max-time 2 \
            http://127.0.0.1:8765/healthz/ 2>/dev/null) || health=''
        ready=$(curl --noproxy '*' -fsS --max-time 3 \
            http://127.0.0.1:8765/readyz/ 2>/dev/null) || ready=''
        if [[ "$health" == '{"status":"ok"}' && "$ready" == '{"status":"gereed"}' ]]; then
            printf 'Health: %s\nReadiness: %s\n' "$health" "$ready"
            return 0
        fi
        sleep 1
    done
    sudo systemctl status "$naam.service" --no-pager || true
    sudo journalctl --namespace="$naam" -u "$naam" -n 30 -o cat --no-pager || true
    stop 'API werd niet gereed binnen de controleperiode.'
}

printf '\n=== 8. Start, herstart, logs en Domus testen ===\n'
wacht_gereed
sudo systemctl restart "$naam.service"
wacht_gereed
sudo systemctl is-active --quiet "$naam.service"
# Alleen deze namespace roteren en op integriteit controleren.
sudo journalctl --namespace="$naam" --sync
sudo journalctl --namespace="$naam" --rotate
sudo journalctl --namespace="$naam" --verify
sudo journalctl --namespace="$naam" --disk-usage
sudo systemd-analyze cat-config "systemd/journald@$naam.conf"
sudo journalctl --namespace="$naam" -u "$naam" -n 200 -o cat --no-pager > "$werkmap/logs.txt"
"$python" - "$werkmap/logs.txt" <<'PY'
import json
import sys
from pathlib import Path

regels = Path(sys.argv[1]).read_text().splitlines()
records = [json.loads(regel) for regel in regels if regel.startswith('{')]
records = [r for r in records if r.get('service') == 'boodschappenhub']
assert records, 'Geen JSON-servicelogs gevonden.'
assert all(r.get('schema_versie') == 1 for r in records)
acties = {r.get('gebeurtenis') for r in records}
assert {'service_gestart', 'service_gestopt', 'http_verzoek'} <= acties, acties
routes = {
    r['context'].get('pagina') for r in records
    if r.get('gebeurtenis') == 'http_verzoek'
    and r['context'].get('statuscode') == 200
}
assert {'/healthz/', '/readyz/'} <= routes, routes
print('JSON-logging, start, stop en succesvolle API-verzoeken bevestigd.')
PY
controleer_domus
sudo systemctl enable "$naam.service"
sudo systemctl is-enabled "$naam.service"

printf '\n=== 9. Verificatieresultaat vastleggen ===\n'
cat >> docs/architectuur.md <<'DOC'

### Beheer-smoketest op Jelleserver

De installatiestappen zijn geslaagd: service gestart en herstart; health
en readiness beide HTTP 200; JSON-logs met lifecycle en HTTP-gebeurtenissen
in eigen namespace; journalrotatie en integriteitscontrole; Domus health
en hoofdpagina HTTP 200; systemd autostart ingeschakeld. Langdurig gedrag
van retentie, daadwerkelijk rebootbewijs, dependency-securityreview,
Domus-broninspectie en extern back-up/herstelbeleid blijven openstaan.
DOC
git add -- docs/architectuur.md
git diff --cached --check
git status --short
echo 'Git-baseline is gestaged. Controleer en commit de broncode als gewone gebruiker.'
voltooid=1
printf '\n=== Klaar: BoodschappenHub draait als afzonderlijke service ===\n'
printf 'API: http://127.0.0.1:8765/\nBack-up: %s\n' "$backupmap"
systemctl status "$naam.service" --no-pager
