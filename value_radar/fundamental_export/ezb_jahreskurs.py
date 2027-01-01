"""Umrechnungskurs je Geschäftsjahr (ezb_jahreskurs_v1, seit 01.01.2027, P127, Entscheidung des Nutzers).

Befund: 82 Titel bilanzieren in einer anderen Währung, als die Aktie handelt (Novartis USD/CHF, Maersk USD/DKK). KGV, KBV und
Graham-Zahl je Geschäftsjahr blieben leer. Jedes Jahr der Reihe per_share bekommt deshalb den amtlichen EZB-Referenzkurs vom Tag
des Aktienkurses am Geschäftsjahresende (an Feiertagen den letzten davor, höchstens TAGE_MAX Tage).

- Nur der Kurs wird angehängt (`umrechnung`), kein Wert wird umgerechnet oder überschrieben. Die App prüft und rechnet selbst.
- Kurse aus eurofxref-hist.zip, mit SHA-256 der CSV. Jeder Kurstag wird einmal geholt und in ezb_jahreskurse.json behalten;
  ohne neuen Kurstag gibt es keinen Abruf. Schlägt er fehl, bleibt das Jahr offen.
- Währungen ohne EZB-Kurs (georgischer Lari) bleiben offen. GBp und GBX zählen als GBP; die Pence rechnet die App.
"""
import csv
import datetime as dt
import hashlib
import io
import json
import math
import pathlib
import urllib.request
import zipfile

METHODE = 'ezb_jahreskurs_v1'
QUELLE = 'https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist.zip'
DATEI = 'ezb_jahreskurse.json'
TAGE_MAX = 7


def basis(w):
    return 'GBP' if w in ('GBp', 'GBX') else w if isinstance(w, str) and len(w) == 3 and w.isupper() else None


def _tag(s):
    try:
        return dt.date.fromisoformat(str(s))
    except ValueError:
        return None


def _bedarf(j):
    """(von, nach, Kurstag) eines Jahres mit zwei Währungen, sonst None."""
    k = j.get('kurs') or {}
    von, nach, tag = basis(j.get('currency')), basis(k.get('waehrung')), k.get('datum')
    return (von, nach, tag) if von and nach and von != nach and k.get('schluss') and _tag(tag) else None


def hole_zip():
    with urllib.request.urlopen(QUELLE, timeout=30) as r:
        return r.read()


def csv_lesen(roh):
    """(Kurse je Tag, SHA-256 der CSV); unlesbare Kurse fehlen."""
    with zipfile.ZipFile(io.BytesIO(roh)) as z:
        namen = [n for n in z.namelist() if n.endswith('.csv')]
        if len(namen) != 1:
            raise ValueError('EZB-Archiv ohne eindeutige CSV')
        inhalt = z.read(namen[0])
    tage = {}
    for zeile in csv.DictReader(io.StringIO(inhalt.decode('utf-8'))):
        kurse = {'EUR': 1.0}
        for w, v in zeile.items():
            try:
                v = float(v)
            except (TypeError, ValueError):
                continue
            if w and len(w) == 3 and math.isfinite(v) and v > 0:
                kurse[w] = v
        if _tag(zeile.get('Date')) and len(kurse) > 1:
            tage[zeile['Date']] = kurse
    if not tage:
        raise ValueError('EZB-Archiv ohne Kurse')
    return tage, hashlib.sha256(inhalt).hexdigest()


def archiv_laden(pfad):
    try:
        d = json.loads(pathlib.Path(pfad).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        d = {}
    return d['kurstage'] if d.get('method') == METHODE and isinstance(d.get('kurstage'), dict) else {}


def ergaenzen(archiv, kurstage, jetzt, holen=hole_zip):
    """Fehlende Kurstage nachtragen; holt nur, wenn etwas fehlt. Tage nach dem jüngsten EZB-Kurs bleiben offen."""
    fehlt = sorted(t for t in kurstage if t not in archiv)
    if not fehlt:
        return archiv
    tage, sha = csv_lesen(holen())
    folge, neu = sorted(tage), dict(archiv)
    for t in fehlt:
        davor = [x for x in folge if x <= t]
        if t <= folge[-1] and davor and (_tag(t) - _tag(davor[-1])).days <= TAGE_MAX:
            neu[t] = {'tag': davor[-1], 'kurse': tage[davor[-1]], 'sha256': sha, 'importiert': jetzt}
    return neu


def einsetzen(data, archiv):
    """`umrechnung` je Jahr setzen oder entfernen; Kopie, Werte bleiben unberührt."""
    ps = data.get('per_share') or {}
    if not isinstance(ps.get('jahre'), list):
        return data
    jahre = []
    for j in ps['jahre']:
        b, j = _bedarf(j), {k: v for k, v in j.items() if k != 'umrechnung'}
        e = archiv.get(b[2]) if b else None
        if e and b[0] in e['kurse'] and b[1] in e['kurse']:
            a, n = e['kurse'][b[0]], e['kurse'][b[1]]
            j['umrechnung'] = {'method': METHODE, 'von': b[0], 'nach': b[1], 'datum': e['tag'], 'eur_von': a, 'eur_nach': n,
                               'faktor': round(n / a, 8), 'source_url': QUELLE, 'sha256': e['sha256'], 'importiert': e['importiert']}
        jahre.append(j)
    return {**data, 'per_share': {**ps, 'jahre': jahre}}


def nachtragen(ordner, dateien, speichern, jetzt, holen=hole_zip):
    """Alle gespeicherten Dateien am Laufende. Liefert die Zahl geänderter Dateien."""
    ordner, daten = pathlib.Path(ordner), {}
    for fn in sorted(set(dateien)):
        try:
            d = json.loads((ordner / fn).read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        if any(_bedarf(j) or 'umrechnung' in j for j in (d.get('per_share') or {}).get('jahre') or []):
            daten[fn] = d
    archiv = archiv_laden(ordner / DATEI)
    bedarf = {b[2] for d in daten.values() for j in d['per_share']['jahre'] if (b := _bedarf(j))}
    try:
        neu = ergaenzen(archiv, bedarf, jetzt, holen)
    except Exception as exc:
        print(f'EZB-Jahreskurse nicht abrufbar ({type(exc).__name__}); fehlende Jahre bleiben offen')
        neu = archiv
    if neu != archiv:
        speichern(ordner / DATEI, {'schema': 1, 'method': METHODE, 'source_url': QUELLE, 'kurstage': neu})
    n = 0
    for fn, d in daten.items():
        e = einsetzen(d, neu)
        if e != d:
            speichern(ordner / fn, e)
            n += 1
    print(f'EZB-Kurs je Geschäftsjahr: {len(daten)} Dateien mit zwei Währungen, {n} geändert, {len(neu) - len(archiv)} Kurstage neu')
    return n
