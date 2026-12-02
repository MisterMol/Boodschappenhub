#!/usr/bin/env bash
# Fase 1: bouw uitsluitend een verse werkmap. Geen sudo of wijzigingen aan Domus.
set -Eeuo pipefail
umask 077
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"

if [[ $(id -u) -eq 0 ]]; then
    echo 'Start als gewone gebruiker, niet met sudo.' >&2
    exit 1
fi
if [[ ! -f pyproject.toml || ! -f CONTRIBUTING.md || ! -d src/boodschappenhub ]]; then
    echo 'Voer dit uit vanuit de uitgepakte projectmap.' >&2
    exit 1
fi
if [[ $(pwd -P) == "$(realpath -m "$HOME/boodschappenhub")" ]]; then
    echo 'Gebruik eerst een afzonderlijke werkmap; de bestaande map blijft intact.' >&2
    exit 1
fi
for pad in .venv var; do
    if [[ -e $pad || -L $pad ]]; then
        echo "Stop: $pad bestaat al. Niets overschreven." >&2
        exit 1
    fi
done

echo '=== 1. Runtime en bestaande werkmap controleren ==='
python3 - <<'PY'
import platform
import sqlite3
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

if not (3, 13) <= sys.version_info[:2] < (3, 15):
    raise SystemExit('Python 3.13 of 3.14 is vereist.')
if sys.platform != 'linux':
    raise SystemExit('Dit installatiescript is bedoeld voor Ubuntu/Linux.')
ZoneInfo('Europe/Amsterdam')
print('Python:', platform.python_version())
print('Architectuur:', platform.machine())
print('SQLite:', sqlite3.sqlite_version)
bestaand = Path.home() / 'boodschappenhub'
if bestaand.is_dir():
    print('Bestaande projectmap blijft onaangeroerd; inventaris:')
    for pad in sorted(bestaand.iterdir()):
        print(' ', pad.name, '(map)' if pad.is_dir() else '(bestand)')
else:
    print('Geen bestaande projectmap aangetroffen.')
PY

echo '=== 2. Eigen virtuele omgeving maken ==='
unset PYTHONPATH PYTHONHOME
python3 -m venv .venv
export PIP_REQUIRE_VIRTUALENV=1
.venv/bin/python -m pip install --disable-pip-version-check \
    --retries 1 --timeout 20 --only-binary=:all: -r requirements-test.txt
.venv/bin/python -m pip install --no-build-isolation --no-deps -e .
.venv/bin/python -m pip check

echo '=== 3. Tests uitvoeren voordat de database wordt gemaakt ==='
export BH_DATAMAP="$PWD/var"
export BH_OMGEVING=ontwikkeling BH_LOGNIVEAU=INFO BH_POORT=8765
.venv/bin/python -m pytest -q

echo '=== 4. Eigen database expliciet initialiseren ==='
.venv/bin/boodschappenhub init-db
.venv/bin/python - <<'PY'
from boodschappenhub.config import lees_configuratie
from boodschappenhub.opslag import Opslag

if not Opslag(lees_configuratie().databasepad).controleer_beschikbaarheid():
    raise SystemExit('Readiness van de nieuwe database mislukt.')
print('Nieuwe auditopslag is bereikbaar.')
PY

echo '=== Klaar: kandidaat-fundament gebouwd en getest ==='
echo 'Start de server handmatig met de instructies in README.md.'
echo 'Er is geen systemd-service geinstalleerd en Domus is niet gewijzigd.'
echo 'Ruff, mypy, journalretentie en Domus-smoketest blijven aparte acceptatiechecks.'
