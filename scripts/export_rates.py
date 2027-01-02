"""Rendite 10-jaehriger Staatsanleihen je Waehrung aus amtlichen Quellen (seit 17.11.2026, Entscheidung des Nutzers).
DKK und PLN seit 19.11.2026 als EZB-Monatswert (frequency monthly, Hoechstalter 75 Tage), HKD seit 02.01.2027 aus der HKMA.

Grundlage fuer den risikolosen Zins der Kapitalkosten (valuation.ts riskFree). Je Waehrung eine amtliche Tagesquelle;
gespeichert werden Wert (Anteil, 0.0512 = 5,12 %), Stichtag, Quelle, Quell-URL, sha256 der Antwort und Abrufzeit.
Fehlt eine Quelle oder ist sie veraltet, steht die Waehrung mit Grund unter `issues`; nichts wird geschaetzt.
CHF, DKK und PLN haben keine aktuelle amtliche Tagesreihe (SNB-Reihe endet 31.07.2025; DK/PL nur monatlich bei der EZB).
"""
import csv, datetime as dt, hashlib, io, json, os, re, time, urllib.request
from pathlib import Path

METHOD = 'gov_10y_v1'
MAX_AGE_DAYS = 7
UA = 'ValueRadar-Rates/1.0 (public statistics reader)'
OUT = Path(os.environ.get('RATES_OUTPUT', 'value_radar/daten/cf_rates.json'))


def fetch(url, timeout=25):
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': '*/*'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(2_000_001)


def num(x):
    try:
        v = float(str(x).strip())
    except (TypeError, ValueError):
        return None
    return v if -5 < v < 30 else None


def parse_usd(raw):
    """U.S. Treasury daily par yield curve (CSV, neueste Zeile zuerst), Spalte '10 Yr', Datum MM/DD/YYYY."""
    rows = list(csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))))
    for r in rows:
        v = num(r.get('10 Yr'))
        if v is not None:
            return dt.datetime.strptime(r['Date'], '%m/%d/%Y').date(), v
    return None


def parse_ecb(raw):
    """EZB Data API csvdata: TIME_PERIOD (YYYY-MM-DD), OBS_VALUE; juengste Beobachtung."""
    rows = [r for r in csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))) if num(r.get('OBS_VALUE')) is not None]
    if not rows:
        return None
    r = max(rows, key=lambda x: x['TIME_PERIOD'])
    return dt.date.fromisoformat(r['TIME_PERIOD']), num(r['OBS_VALUE'])


def parse_jpy(raw):
    """Japanisches Finanzministerium jgbcme.csv (laufender Monat): Kopfzeile mit Date,...,10Y; Datum YYYY/M/D."""
    lines = raw.decode('utf-8', 'replace').splitlines()
    head = next((i for i, l in enumerate(lines) if l.startswith('Date,')), None)
    if head is None:
        return None
    rows = list(csv.DictReader(lines[head:]))
    best = None
    for r in rows:
        v = num(r.get('10Y'))
        try:
            d = dt.datetime.strptime((r.get('Date') or '').strip(), '%Y/%m/%d').date()
        except ValueError:
            continue
        if v is not None and (best is None or d > best[0]):
            best = (d, v)
    return best


def parse_gbp(raw):
    """Bank of England IADB CSV, Serie IUDMNZC (10 Jahre nominal, Nullkupon): DATE (DD Mon YYYY), Wert."""
    rows = list(csv.reader(io.StringIO(raw.decode('utf-8-sig'))))
    best = None
    for r in rows[1:]:
        if len(r) < 2:
            continue
        try:
            d = dt.datetime.strptime(r[0].strip(), '%d %b %Y').date()
        except ValueError:
            continue
        v = num(r[1])
        if v is not None and (best is None or d > best[0]):
            best = (d, v)
    return best


def parse_sek(raw):
    """Riksbank SWEA API Latest: {"date": "YYYY-MM-DD", "value": 3.11}."""
    d = json.loads(raw.decode('utf-8'))
    v = num(d.get('value'))
    return (dt.date.fromisoformat(d['date']), v) if v is not None and d.get('date') else None


def parse_nok(raw):
    """Norges Bank SDMX CSV (Semikolon): TIME_PERIOD, OBS_VALUE."""
    rows = [r for r in csv.DictReader(io.StringIO(raw.decode('utf-8-sig')), delimiter=';') if num(r.get('OBS_VALUE')) is not None]
    if not rows:
        return None
    r = max(rows, key=lambda x: x['TIME_PERIOD'])
    return dt.date.fromisoformat(r['TIME_PERIOD']), num(r['OBS_VALUE'])


def sources(today):
    y = today.year
    gb_from = (today - dt.timedelta(days=MAX_AGE_BY_CURRENCY['GBP'] + 10)).strftime('%d/%b/%Y')
    return {
        'USD': ('U.S. Treasury, Daily Treasury Par Yield Curve, 10 Yr',
                f'https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/{y}/all?type=daily_treasury_yield_curve&field_tdr_date_value={y}', parse_usd),
        'EUR': ('EZB, Zinsstrukturkurve Euroraum AAA, 10 Jahre (YC)',
                'https://data-api.ecb.europa.eu/service/data/YC/B.U2.EUR.4F.G_N_A.SV_C_YM.SR_10Y?lastNObservations=3&format=csvdata', parse_ecb),
        'JPY': ('Japanisches Finanzministerium, JGB Interest Rate, 10Y',
                'https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/jgbcme.csv', parse_jpy),
        'GBP': ('Bank of England, IUDMNZC (10 Jahre nominal, Nullkupon)',
                f'https://www.bankofengland.co.uk/boeapps/database/_iadb-fromshowcolumns.asp?csv.x=yes&Datefrom={gb_from}&Dateto=now&SeriesCodes=IUDMNZC&CSVF=TN&UsingCodes=Y', parse_gbp),
        'SEK': ('Sveriges Riksbank, SEGVB10YC (Staatsanleihe 10 Jahre)',
                'https://api.riksbank.se/swea/v1/Observations/Latest/SEGVB10YC', parse_sek),
        'NOK': ('Norges Bank, GOVT_GENERIC_RATES 10Y (Staatsanleihe)',
                'https://data.norges-bank.no/api/data/GOVT_GENERIC_RATES/B.10Y.GBON?format=csv&lastNObservations=3&locale=en', parse_nok),
    }


NO_SOURCE = {
    'CHF': 'Keine aktuelle amtliche Tagesreihe (SNB rendoblid endet am 31.07.2025)',
}

# Seit 19.11.2026 (Entscheidung des Nutzers): DKK und PLN aus der EZB-Reihe "Langfristige Zinssaetze" (Konvergenzkriterium,
# Rendite 10-jaehriger Staatsanleihen), nur Monatswerte. Stichtag = letzter Tag des Monats; Hoechstalter 75 Tage
# (Monatswert erscheint Anfang des Folgemonats), gekennzeichnet als frequency "monthly".
MONTHLY_MAX_AGE_DAYS = 75


def monthly_sources():
    return {
        'DKK': ('EZB, Langfristige Zinssaetze Daenemark (IRS, Monatswert)',
                'https://data-api.ecb.europa.eu/service/data/IRS/M.DK.L.L40.CI.0000.DKK.N.Z?lastNObservations=3&format=csvdata', parse_ecb_monthly),
        'PLN': ('EZB, Langfristige Zinssaetze Polen (IRS, Monatswert)',
                'https://data-api.ecb.europa.eu/service/data/IRS/M.PL.L.L40.CI.0000.PLN.N.Z?lastNObservations=3&format=csvdata', parse_ecb_monthly),
        'HKD': ('HKMA, Staatsanleihen Hongkong, auf 10 Jahre Restlaufzeit interpoliert',
                'https://api.hkma.gov.hk/public/market-data-and-statistics/monthly-statistical-bulletin/gov-bond/instit-bond-price-yield-daily?segment=OutstandYields&pagesize=5', parse_hkd),
    }


def parse_ecb_monthly(raw):
    """EZB csvdata mit TIME_PERIOD YYYY-MM: juengster Monat, Stichtag = Monatsletzter."""
    rows = [r for r in csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))) if num(r.get('OBS_VALUE')) is not None]
    if not rows:
        return None
    r = max(rows, key=lambda x: x['TIME_PERIOD'])
    y, m = (int(x) for x in r['TIME_PERIOD'][:7].split('-'))
    end = (dt.date(y + (m == 12), m % 12 + 1, 1) - dt.timedelta(days=1))
    return end, num(r['OBS_VALUE'])


# Seit 02.01.2027 (hkd_10y_interpoliert_v1, P132): Die HKMA nennt seit dem 15.01.2025 keine 10-Jahres-Marke mehr, aber weiter die
# Rendite jeder umlaufenden institutionellen Staatsanleihe. Genommen werden die beiden Anleihen mit der naechsten Restlaufzeit
# unter und ueber 10 Jahren, dazwischen linear. Gegen die amtliche Marke an 1.517 Tagen (11/2018 bis 01/2025): Abweichung im
# Median 0,02, in 95 % der Faelle hoechstens 0,07, groesste 0,11 Prozentpunkte. Tageswerte erscheinen monatlich gesammelt,
# deshalb frequency "monthly" mit deren Hoechstalter. Nie ueber den laengsten oder kuerzesten Titel hinaus fortgeschrieben.
HKD_MAX_ABSTAND_JAHRE = 5


def parse_hkd(raw):
    """HKMA-API, Segment OutstandYields: juengster Tag mit Anleihen beiderseits von 10 Jahren. Kennung 15gb3603 = faellig 03/2036."""
    d = json.loads(raw.decode('utf-8'))
    if (d.get('header') or {}).get('success') is not True:
        return None
    for r in sorted((d.get('result') or {}).get('records') or [], key=lambda x: str(x.get('end_of_day')), reverse=True):
        try:
            tag = dt.date.fromisoformat(str(r.get('end_of_day')))
        except ValueError:
            continue
        punkte = []
        for k, v in r.items():
            m, w = re.fullmatch(r'closing_ref_rate_\d{2}gb(\d{2})(0[1-9]|1[0-2])', k), num(v)
            if m and w is not None:
                punkte.append(((dt.date(2000 + int(m[1]), int(m[2]), 15) - tag).days / 365.25, w))
        unten, oben = [p for p in punkte if p[0] <= 10], [p for p in punkte if p[0] > 10]
        if unten and oben:
            a, b = max(unten), min(oben)
            if b[0] - a[0] <= HKD_MAX_ABSTAND_JAHRE:
                return tag, a[1] + (b[1] - a[1]) * (10 - a[0]) / (b[0] - a[0])
    return None


# Seit 24.12.2026 (zins_letzter_wert_v1, P65): Ein gescheiterter Abruf verwarf den noch gueltigen Vortageswert; 302 EUR-Titel
# rechneten am 24.12. mit der US-Konstante. Jetzt: Wiederholung bei Zeitueberschreitung, Netzfehler und HTTP 5xx (nie bei
# Ablehnung, HTTP 4xx); danach gilt der letzte geprueft gespeicherte Wert derselben Quelle bis zu seinem Hoechstalter weiter.
VERSUCHE = 3
PAUSEN_S = (5, 15)
WIEDERHOL_BUDGET_S = 180      # danach keine Wiederholung mehr (Workflow bricht nach 10 Minuten ab)
# GBP 30 Tage (01.01.2027, P90; vorher 14 und 10): Die Bank of England pausiert ueber Weihnachten bis ins neue Jahr; der Wert vom
# 17.12.2026 war am 01.01. noch der juengste, auch in ihrer Kurvendatei. Seit 2016 bewegte sich der Zins in 30 Tagen in 95 % der
# Faelle um hoechstens 0,48 Prozentpunkte; der US-Ersatz lag 0,84 daneben.
# JPY 14 Tage (Entscheidung des Nutzers, 02.01.2027, P136): Das japanische Finanzministerium pausiert ueber Neujahr; der Wert vom
# 25.12.2026 war am 02.01. noch der juengste. Der US-Ersatz lag 1,44 Prozentpunkte daneben.
MAX_AGE_BY_CURRENCY = {'GBP': 30, 'JPY': 14}


def _wiederholbar(exc):
    code = getattr(exc, 'code', None)
    return code >= 500 if isinstance(code, int) else isinstance(exc, OSError)   # TimeoutError und URLError sind OSError


def abrufen(url, fetcher, schlaf, uhr, ende):
    for i in range(VERSUCHE):
        try:
            return fetcher(url)
        except Exception as exc:
            if i == VERSUCHE - 1 or not _wiederholbar(exc) or uhr() + PAUSEN_S[i] >= ende:
                raise
            schlaf(PAUSEN_S[i])


def uebernehmen(vorher, cur, name, heute, hoechst, grund, jetzt):
    """Letzter gespeicherter Wert derselben Quelle, gekennzeichnet; None, wenn er fehlt, ungueltig oder zu alt ist."""
    if not isinstance(vorher, dict) or vorher.get('schema') != 1 or vorher.get('method') != METHOD:
        return None
    r = (vorher.get('rates') or {}).get(cur)
    if not isinstance(r, dict) or r.get('source') != name or not r.get('sha256'):
        return None
    v = r.get('value')
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not -0.01 < v < 0.15:
        return None
    try:
        alter = (heute - dt.date.fromisoformat(str(r.get('as_of')))).days
    except ValueError:
        return None
    if not 0 <= alter <= hoechst:
        return None
    return {**r, 'uebernommen': {'methode': 'zins_letzter_wert_v1', 'grund': grund, 'geprueft_am': jetzt.isoformat()}}


def collect(now=None, fetcher=fetch, vorher=None, schlaf=time.sleep, uhr=time.monotonic):
    now = now or dt.datetime.now(dt.timezone.utc)
    rates, issues = {}, dict(NO_SOURCE)
    ende = uhr() + WIEDERHOL_BUDGET_S
    aufgaben = [(cur, name, url, parser, MAX_AGE_BY_CURRENCY.get(cur, MAX_AGE_DAYS), {}) for cur, (name, url, parser) in sources(now.date()).items()]
    aufgaben += [(cur, name, url, parser, MONTHLY_MAX_AGE_DAYS, {'frequency': 'monthly'}) for cur, (name, url, parser) in monthly_sources().items()]
    for cur, name, url, parser, hoechst, extra in aufgaben:
        monat = bool(extra)
        grund = None
        try:
            raw = abrufen(url, fetcher, schlaf, uhr, ende)
            got = parser(raw)
        except Exception as exc:  # nur Typ/Status, nie Antworttext
            grund = 'Abruf fehlgeschlagen: ' + (('HTTP ' + str(exc.code)) if hasattr(exc, 'code') else type(exc).__name__)
        else:
            if not got:
                grund = 'Antwort ohne gueltigen ' + ('Monatswert' if monat else '10-Jahres-Wert')
            elif not 0 <= (now.date() - got[0]).days <= hoechst:
                grund = (f'Juengster Monatswert ({got[0].isoformat()})' if monat else f'Juengster Wert vom {got[0].isoformat()}') + f' ausserhalb von {hoechst} Tagen'
        if grund:
            alt = uebernehmen(vorher, cur, name, now.date(), hoechst, grund, now)
            if alt:
                rates[cur] = alt
            else:
                issues[cur] = grund
            continue
        d, v = got
        rates[cur] = {'value': round(v / 100, 6), 'as_of': d.isoformat(), **extra, 'max_age_days': hoechst, 'source': name, 'source_url': url,
                      'sha256': hashlib.sha256(raw).hexdigest(), 'retrieved_at': now.isoformat()}
    return {'schema': 1, 'method': METHOD, 'generated_at': now.isoformat(), 'max_age_days': MAX_AGE_DAYS,
            'rates': rates, 'issues': issues}


def vorstand(pfad=None):
    try:
        return json.loads(Path(pfad or OUT).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None


def main():
    doc = collect(vorher=vorstand())
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    for cur, r in sorted(doc['rates'].items()):
        print(f"{cur} {r['value']*100:.3f} % Stand {r['as_of']}" + (f" (letzter gueltiger Wert; {r['uebernommen']['grund']})" if r.get('uebernommen') else ''))
    for cur, why in sorted(doc['issues'].items()):
        print(f'{cur} offen: {why}')
    if not doc['rates']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
