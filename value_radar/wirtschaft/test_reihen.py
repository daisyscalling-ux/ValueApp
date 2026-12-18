import datetime as dt
import io
import json
import sys
import tempfile
import unittest
import urllib.error
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import reihen as R  # noqa: E402

JETZT = dt.datetime(2026, 12, 17, 22, 0, tzinfo=dt.timezone.utc)
HEUTE = JETZT.date()
IP = next(r for r in R.REIHEN if r['id'] == 'ip_eu')
ZINS = next(r for r in R.REIHEN if r['id'] == 'zins_10j')
KREDIT = next(r for r in R.REIHEN if r['id'] == 'kredit_unternehmen')


def monate(bis='2026-10', n=60):
    j, m = (int(x) for x in bis.split('-'))
    aus = []
    for _ in range(n):
        aus.append(f'{j:04d}-{m:02d}')
        m -= 1
        if m == 0:
            j, m = j - 1, 12
    return aus[::-1]


def eurostat_json(r, perioden, werte, **abw):
    dims = {**r['filter'], 'freq': 'M', **abw}
    ids = list(dims) + ['time']
    dimension = {k: {'category': {'index': ({v: 0} if isinstance(v, str) else {x: i for i, x in enumerate(v)})}}
                 for k, v in dims.items()}
    dimension['time'] = {'category': {'index': {p: i for i, p in enumerate(perioden)}}}
    groesse = [1 if isinstance(v, str) else len(v) for v in dims.values()] + [len(perioden)]
    return json.dumps({'id': ids, 'size': groesse, 'dimension': dimension,
                       'value': {str(i): w for i, w in enumerate(werte) if w is not None}}).encode()


def ezb_csv(schluessel, einheit, zeilen):
    kopf = 'KEY,TIME_PERIOD,OBS_VALUE,UNIT\n'
    return (kopf + ''.join(f'{schluessel},{t},{v},{einheit}\n' for t, v in zeilen)).encode()


def eintrag(punkte, takt='monatlich', bereich=(10, 400)):
    return {'takt': takt, 'bereich': bereich, 'punkte': punkte, 'sha256': 'a' * 64}


def sec_datei(jahre=range(2019, 2026), isin_abw=None, abruf='2026-12-11T18:59:12+00:00', fehlt=None):
    stocks = {}
    for i, (sym, isin) in enumerate(R.KI_CAPEX_FIRMEN.items()):
        if sym == fehlt:
            continue
        perioden = [{'end': f'{j}-06-30', 'cashPpe': (i + 1) * 1e10, 'currency': 'USD', 'accession': f'a{j}',
                     'concept': 'PaymentsToAcquirePropertyPlantAndEquipment', 'sourceUrl': 'https://www.sec.gov/x'}
                    for j in jahre if not (sym == 'NYSE:ORCL' and j == 2025 and fehlt == '2025')]
        stocks[sym] = {'inputIdentity': {'listing_symbol': sym, 'isin': (isin_abw or {}).get(sym, isin),
                                         'security_type': 'stock'},
                       'retrievedAt': abruf, 'periods': perioden}
    return {'method': 'sec-cashflow-history-v1', 'stocks': stocks}


def fed_txt(codes=None, bis_jahr=2026, monate_letztes=10):
    """G.17-Datei wie ip_sa.txt: Kennzeile und Jahreszeilen je Code."""
    codes = codes or {r['fed_code']: r['fed_label'] for r in R.REIHEN if r['quelle'] == 'fed'}
    z = []
    for code, label in codes.items():
        z.append(f'"{code}: {label}  NAICS=x"')
        for j in range(2014, bis_jahr + 1):
            n = monate_letztes if j == bis_jahr else 12
            z.append(f'"{code}"        {j}' + ''.join(f'   {100 + i:.4f}' for i in range(n)))
    return ('\n'.join(z) + '\n').encode()


def treasury_csv(tage):
    z = ['Date,"1 Mo","2 Yr","10 Yr"'] + [f'{t[5:7]}/{t[8:10]}/{t[:4]},4.1,{zwei},{zehn}' for t, zwei, zehn in tage]
    return ('\n'.join(z) + '\n').encode()


def bls_json(reihe, monate_werte, status='REQUEST_SUCCEEDED', sid=None):
    data = [{'year': m[:4], 'period': 'M' + m[5:], 'value': v} for m, v in monate_werte]
    return json.dumps({'status': status, 'message': [] if status == 'REQUEST_SUCCEEDED' else ['daily threshold'],
                       'Results': {'series': [{'seriesID': sid or reihe, 'data': data[::-1]}]}}).encode()


def umich_csv(zeilen, kopf='Month,YYYY,ICS_ALL'):
    namen = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October',
             'November', 'December']
    return (kopf + '\n' + ''.join(f'{namen[int(m[5:]) - 1]},{m[:4]},{v}\n' for m, v in zeilen)).encode()


ZEILE = 'Retail sales, total (excl. motor vehicle and parts dealers)'


def mrts_xlsx(jahre=range(2015, 2027), bis='2026-10', zeile=ZEILE, adjusted=1, falsches_jahr=False):
    import openpyxl
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    abk = ['Jan.', 'Feb.', 'Mar.', 'Apr.', 'May', 'Jun.', 'Jul.', 'Aug.', 'Sep.', 'Oct.', 'Nov.', 'Dec.']
    for j in sorted(jahre, reverse=True):
        ws = wb.create_sheet(str(j))
        n = int(bis[5:]) if j == int(bis[:4]) else 12
        kj = j - 1 if falsches_jahr and j == 2016 else j
        ws.append(['Estimates of Monthly Retail and Food Services Sales by Kind of Business'])
        ws.append([None]); ws.append([None]); ws.append(['NAICS  Code', 'Kind of Business'])
        ws.append(['', ''] + [f'{abk[i]} {kj}' + ('(p)' if j == int(bis[:4]) and i == n - 1 else '') for i in range(n)]
                  + ['TOTAL'])
        ws.append(['', 'NOT ADJUSTED'])
        ws.append(['', zeile] + [300000 + i for i in range(n)])
        for _ in range(adjusted):
            ws.append(['', 'ADJUSTED(2)'])
        ws.append(['', zeile] + [400000 + 1000 * (j - 2015) + i for i in range(n)] + [''])
    puffer = io.BytesIO()
    wb.save(puffer)
    return puffer.getvalue()


H8_LABEL = next(r for r in R.REIHEN if r['id'] == 'kredit_us_rate')['h8_label']


def h8_zip(obs, code='B1023NCBCMG', label=H8_LABEL, sa='SA', doppelt=False, ohne_datei=False):
    def serie():
        o = ''.join(f'<frb:Obs OBS_STATUS="{st}" OBS_VALUE="{v}" TIME_PERIOD="{t}"/>' for t, v, st in obs)
        return (f'<kf:Series FREQ="129" SA="{sa}" SERIES_NAME="{code}"><frb:Annotations><common:Annotation>'
                f'<common:AnnotationType>Short Description</common:AnnotationType><common:AnnotationText>{label}'
                f'</common:AnnotationText></common:Annotation></frb:Annotations>{o}</kf:Series>')
    xml = ('<?xml version="1.0"?><message:MessageGroup xmlns:message="m" xmlns:kf="k" xmlns:frb="f" '
           'xmlns:common="c"><frb:DataSet><kf:Series FREQ="129" SA="SA" SERIES_NAME="B1020NCBCMG"/>'
           + serie() * (2 if doppelt else 1) + '</frb:DataSet></message:MessageGroup>')
    puffer = io.BytesIO()
    with zipfile.ZipFile(puffer, 'w') as z:
        z.writestr('H8_struct.xml' if ohne_datei else 'H8_data.xml', xml)
    return puffer.getvalue()


def monatsende(m):
    import calendar
    return f'{m}-{calendar.monthrange(int(m[:4]), int(m[5:]))[1]:02d}'


def reihe(rid):
    return next(r for r in R.REIHEN if r['id'] == rid)


class Bls(unittest.TestCase):
    def test_zeitraeume_je_zehn_jahre_per_post(self):
        z = R.bls_zeitraeume(reihe('cpi_us'), dt.date(2026, 12, 18))
        self.assertEqual(z, [(2014, 2023), (2024, 2026)])
        self.assertEqual(json.loads(R.bls_koerper(reihe('cpi_us'), 2014, 2023)),
                         {'seriesid': ['CUUR0000SA0'], 'startyear': '2014', 'endyear': '2023'})

    def test_zeitraum_nicht_beachtet(self):
        # Eigener Fehler bis 18.12.2026: Per GET übergeht die API den Zeitraum und liefert die letzten 3 Jahre.
        r = reihe('cpi_us')
        letzte = bls_json(r['bls_reihe'], [(m, 300.0) for m in monate('2026-11', 35)])
        with self.assertRaisesRegex(R.Offen, 'außerhalb des angefragten Zeitraums 2014–2023'):
            R.bls_lesen([letzte, letzte], r, [(2014, 2023), (2024, 2026)])

    def test_zwei_antworten_werden_zusammengefuehrt(self):
        r = reihe('cpi_us')
        a = bls_json(r['bls_reihe'], [('2023-11', 300.0), ('2023-12', 301.0)])
        b = json.loads(bls_json(r['bls_reihe'], [('2024-01', 302.0), ('2025-10', '-'), ('2025-11', 310.0)]))
        b['Results']['series'][0]['data'].append({'year': '2024', 'period': 'M13', 'value': '305'})
        p = R.bls_lesen([a, json.dumps(b).encode()], r)
        self.assertEqual([x[0] for x in p], ['2023-11', '2023-12', '2024-01', '2025-11'],
                         'M13 (Jahresmittel) und „-“ (nicht erhoben) zählen nicht')

    def test_falsche_reihe(self):
        r = reihe('cpi_us')
        with self.assertRaisesRegex(R.Offen, 'eindeutige Reihe'):
            R.bls_lesen([bls_json(r['bls_reihe'], [('2024-01', 1.0)], sid='CUSR0000SA0')], r)

    def test_abfrage_abgelehnt(self):
        r = reihe('cpi_us')
        with self.assertRaisesRegex(R.Offen, 'nicht ausgeführt'):
            R.bls_lesen([bls_json(r['bls_reihe'], [], status='REQUEST_NOT_PROCESSED')], r)

    def test_doppelte_periode(self):
        r = reihe('cpi_us')
        a = bls_json(r['bls_reihe'], [('2024-01', 1.0)])
        with self.assertRaisesRegex(R.Offen, 'doppelter'):
            R.bls_lesen([a, a], r)


class Umich(unittest.TestCase):
    R_ = reihe('vertrauen_us')

    def test_liest_monate(self):
        p = R.umich_lesen(umich_csv([('2014-12', 90.0), ('2015-01', 98.1), ('2026-11', 51.5)]), self.R_, HEUTE)
        self.assertEqual(p, [['2015-01', 98.1], ['2026-11', 51.5]])

    def test_laufender_monat_faellt_weg(self):
        # Eigener Fehler bis 18.12.2026: der vorläufige Dezemberwert machte die ganze Reihe offen.
        p = R.umich_lesen(umich_csv([('2026-11', 51.5), ('2026-12', 53.3)]), self.R_, HEUTE)
        self.assertEqual(p, [['2026-11', 51.5]])

    def test_falscher_kopf(self):
        with self.assertRaisesRegex(R.Offen, 'Kopf'):
            R.umich_lesen(umich_csv([('2015-01', 98.1)], kopf='Month,YYYY,ICC'), self.R_, HEUTE)

    def test_unbekannter_monat(self):
        with self.assertRaisesRegex(R.Offen, 'Zeile'):
            R.umich_lesen(b'Month,YYYY,ICS_ALL\nJanuar,2015,98\n', self.R_, HEUTE)

    def test_doppelt(self):
        with self.assertRaisesRegex(R.Offen, 'doppelter'):
            R.umich_lesen(umich_csv([('2015-01', 98.1), ('2015-01', 97.0)]), self.R_, HEUTE)


class CensusMrts(unittest.TestCase):
    R_ = reihe('einzelhandel_us_nominal')

    def test_bereinigte_zeile(self):
        p = R.census_mrts_lesen(mrts_xlsx(), self.R_)
        self.assertEqual(p[0], ['2015-01', 400000.0], 'Abschnitt ADJUSTED, nicht NOT ADJUSTED')
        self.assertEqual(p[-1][0], '2026-10', 'vorläufiger Monat „(p)“ zählt')
        self.assertEqual(len(p), 12 * 11 + 10)

    def test_monat_aus_anderem_jahr(self):
        with self.assertRaisesRegex(R.Offen, 'Monat aus'):
            R.census_mrts_lesen(mrts_xlsx(falsches_jahr=True), self.R_)

    def test_zeile_fehlt(self):
        with self.assertRaisesRegex(R.Offen, 'nicht eindeutig'):
            R.census_mrts_lesen(mrts_xlsx(zeile='Retail sales, total'), self.R_)

    def test_adjusted_doppelt(self):
        with self.assertRaisesRegex(R.Offen, 'ADJUSTED nicht eindeutig'):
            R.census_mrts_lesen(mrts_xlsx(adjusted=2), self.R_)


class FedH8(unittest.TestCase):
    R_ = reihe('kredit_us_rate')

    def obs(self, bis='2026-11', n=30):
        return [(monatsende(m), 5.0, 'A') for m in monate(bis, n)]

    def test_liest_reihe(self):
        o = self.obs() + [('2026-12-31', 9.9, 'ND')]
        p = R.fed_h8_lesen(h8_zip(o), self.R_)
        self.assertEqual(p[-1], ['2026-11', 5.0], 'nur Status A')
        self.assertEqual(len(p), 30)

    def test_beschreibung_weicht_ab(self):
        with self.assertRaisesRegex(R.Offen, 'Beschreibung'):
            R.fed_h8_lesen(h8_zip(self.obs(), label='Loans and leases in bank credit'), self.R_)

    def test_nicht_saisonbereinigt(self):
        with self.assertRaisesRegex(R.Offen, 'saisonbereinigt'):
            R.fed_h8_lesen(h8_zip(self.obs(), sa='NSA'), self.R_)

    def test_doppelte_reihe(self):
        with self.assertRaisesRegex(R.Offen, 'nicht eindeutig'):
            R.fed_h8_lesen(h8_zip(self.obs(), doppelt=True), self.R_)

    def test_ohne_datei(self):
        with self.assertRaisesRegex(R.Offen, 'ohne H8_data'):
            R.fed_h8_lesen(h8_zip(self.obs(), ohne_datei=True), self.R_)


class Ableiten(unittest.TestCase):
    def ok(self, punkte):
        return {'status': 'ok', 'sha256': 'a' * 64, 'punkte': punkte}

    def test_vorjahr_mit_luecke(self):
        cpi = [[m, 100.0 + i] for i, m in enumerate(monate('2026-11', 36)) if m != '2025-10']
        p, teile, text = R.ableiten(reihe('inflation_us'), {'cpi_us': self.ok(cpi)})
        perioden = [x[0] for x in p]
        self.assertNotIn('2025-10', perioden)
        self.assertNotIn('2026-10', perioden, 'Vorjahresmonat fehlt: Lücke statt Schätzung')
        self.assertIn('2026-11', perioden)
        self.assertEqual(teile, ['cpi_us'])
        self.assertIn('Vorjahresmonat', text)

    def test_quotient(self):
        nom = [[m, 500000.0] for m in monate('2026-10', 24)]
        cpi = [[m, 250.0] for m in monate('2026-11', 24)]
        p, _, _ = R.ableiten(reihe('einzelhandel_us'), {'einzelhandel_us_nominal': self.ok(nom),
                                                         'cpi_us_sa': self.ok(cpi)})
        self.assertEqual(p[-1], ['2026-10', 200000.0])

    def test_mittel12_braucht_vollen_monatsblock(self):
        rate = [[m, 12.0 if m >= '2026-01' else 0.0] for m in monate('2026-11', 30) if m != '2025-06']
        p, _, _ = R.ableiten(reihe('kredit_us'), {'kredit_us_rate': self.ok(rate)})
        perioden = [x[0] for x in p]
        self.assertEqual(perioden[0], '2025-05')
        self.assertNotIn('2026-05', perioden, 'Fenster mit Lücke zählt nicht')
        self.assertEqual(perioden[perioden.index('2025-05') + 1], '2026-06', 'erst 12 Monate nach der Lücke')
        self.assertEqual(p[-1], ['2026-11', 11.0])

    def test_baustein_offen(self):
        with self.assertRaisesRegex(R.Offen, 'cpi_us_sa'):
            R.ableiten(reihe('einzelhandel_us'), {'einzelhandel_us_nominal': self.ok([['2026-01', 1.0]]),
                                                  'cpi_us_sa': {'status': 'offen'}})


class Fed(unittest.TestCase):
    def r(self, code='B50001'):
        return next(x for x in R.REIHEN if x.get('fed_code') == code)

    def test_liest_reihe_mit_bezeichnung(self):
        p = R.fed_lesen(fed_txt(), self.r())
        self.assertEqual(p[0], ['2015-01', 100.0])
        self.assertEqual(p[-1], ['2026-10', 109.0])
        self.assertEqual(len(p), 11 * 12 + 10)

    def test_falsche_bezeichnung_bleibt_offen(self):
        with self.assertRaisesRegex(R.Offen, 'Bezeichnung'):
            R.fed_lesen(fed_txt({'B50001': 'Consumer goods'}), self.r())

    def test_fehlende_oder_doppelte_kennzeile(self):
        with self.assertRaisesRegex(R.Offen, 'nicht eindeutig'):
            R.fed_lesen(fed_txt({'G325': 'Chemical'}), self.r())
        doppelt = fed_txt({'B50001': 'Total index'}) + b'"B50001: Total index"\n'
        with self.assertRaisesRegex(R.Offen, 'nicht eindeutig'):
            R.fed_lesen(doppelt, self.r())

    def test_wert_keine_zahl(self):
        roh = fed_txt({'B50001': 'Total index'}).replace(b'105.0000', b'NA', 1)
        with self.assertRaisesRegex(R.Offen, 'keine Zahl'):
            R.fed_lesen(roh, self.r())

    def test_doppeltes_jahr(self):
        roh = fed_txt({'B50001': 'Total index'}) + b'"B50001"        2020   1.0\n'
        with self.assertRaisesRegex(R.Offen, 'doppelter'):
            R.fed_lesen(roh, self.r())


class Treasury(unittest.TestCase):
    r10 = next(x for x in R.REIHEN if x['id'] == 'zins_10j_us')

    def test_monatsletzter_wert_ohne_laufenden_monat(self):
        roh = treasury_csv([('2026-12-16', 4.7, 4.9), ('2026-11-28', 4.5, 4.6), ('2026-11-03', 4.4, 4.5),
                            ('2026-10-31', 4.2, 4.3)])
        self.assertEqual(R.treasury_lesen(roh, self.r10, JETZT.date()), [['2026-10', 4.3], ['2026-11', 4.6]])

    def test_spalte_fehlt(self):
        with self.assertRaisesRegex(R.Offen, 'Spalte'):
            R.treasury_lesen(b'Date,"1 Mo"\n11/28/2026,4.1\n', self.r10, JETZT.date())

    def test_datum_unerwartet(self):
        with self.assertRaisesRegex(R.Offen, 'Datum'):
            R.treasury_lesen(b'Date,"10 Yr"\n2026-11-28,4.1\n', self.r10, JETZT.date())

    def test_leerer_wert_zaehlt_nicht(self):
        roh = b'Date,"10 Yr"\n11/28/2026,\n11/27/2026,4.6\n'
        self.assertEqual(R.treasury_lesen(roh, self.r10, JETZT.date()), [['2026-11', 4.6]])


class Eurostat(unittest.TestCase):
    def test_liest_eindeutige_reihe(self):
        p = monate()
        roh = eurostat_json(IP, p, [100.0] * 59 + [None])
        punkte = R.eurostat_lesen(roh, IP)
        self.assertEqual(len(punkte), 59)
        self.assertEqual(punkte[-1], ['2026-09', 100.0])

    def test_falsche_einheit_bleibt_offen(self):
        roh = eurostat_json(IP, monate(), [100.0] * 60, unit='I15')
        with self.assertRaisesRegex(R.Offen, 'unit'):
            R.eurostat_lesen(roh, IP)

    def test_mehrere_reihen_bleiben_offen(self):
        roh = eurostat_json(IP, monate(), [100.0] * 60, geo=['EU27_2020', 'DE'])
        with self.assertRaisesRegex(R.Offen, 'geo'):
            R.eurostat_lesen(roh, IP)

    def test_kein_json(self):
        with self.assertRaises(R.Offen):
            R.eurostat_lesen(b'<html>', IP)


class Ezb(unittest.TestCase):
    def test_tagesreihe_wird_monatsletzter_wert_ohne_laufenden_monat(self):
        s = ZINS['schluessel'].replace('/', '.')
        roh = ezb_csv(s, 'PCPA', [('2026-10-30', 2.9), ('2026-10-31', 3.0), ('2026-11-28', 3.3),
                                  ('2026-12-16', 3.5)])
        self.assertEqual(R.ezb_lesen(roh, ZINS, JETZT.date()), [['2026-10', 3.0], ['2026-11', 3.3]])

    def test_falscher_schluessel(self):
        roh = ezb_csv('YC.B.U2.EUR.4F.G_N_A.SV_C_YM.SR_5Y', 'PCPA', [('2026-11-28', 3.3)])
        with self.assertRaisesRegex(R.Offen, 'Schlüssel'):
            R.ezb_lesen(roh, ZINS, JETZT.date())

    def test_falsche_einheit(self):
        s = KREDIT['schluessel'].replace('/', '.')
        roh = ezb_csv(s, 'EUR', [('2026-10', 4.4)])
        with self.assertRaisesRegex(R.Offen, 'Einheit'):
            R.ezb_lesen(roh, KREDIT, JETZT.date())

    def test_doppelte_monatsperiode(self):
        s = KREDIT['schluessel'].replace('/', '.')
        roh = ezb_csv(s, 'PCCH', [('2026-10', 4.4), ('2026-10', 4.5)])
        with self.assertRaisesRegex(R.Offen, 'doppelt'):
            R.ezb_lesen(roh, KREDIT, JETZT.date())


class Pruefen(unittest.TestCase):
    def test_gueltig(self):
        self.assertIsNone(R.reihe_pruefen(eintrag([[p, 100.0] for p in monate()]), JETZT))

    def test_zu_alte_periode(self):
        grund = R.reihe_pruefen(eintrag([[p, 100.0] for p in monate('2026-08')]), JETZT)
        self.assertIn('Tage alt', grund)

    def test_eigene_grenze_der_bauproduktion(self):
        bau = next(r for r in R.REIHEN if r['id'] == 'bau_eu')
        self.assertEqual(bau['max_alter_tage'], 110)
        e = eintrag([[p, 100.0] for p in monate('2026-09')])
        self.assertIn('höchstens 75', R.reihe_pruefen(e, JETZT))
        e['max_alter_tage'] = 110
        self.assertIsNone(R.reihe_pruefen(e, JETZT))
        e['punkte'] = [[p, 100.0] for p in monate('2026-07')]
        self.assertIn('höchstens 110', R.reihe_pruefen(e, JETZT))

    def test_periode_in_der_zukunft(self):
        self.assertIn('Zukunft', R.reihe_pruefen(eintrag([[p, 100.0] for p in monate('2027-01')]), JETZT))

    def test_wert_ausserhalb_des_bereichs(self):
        punkte = [[p, 100.0] for p in monate()]
        punkte[10][1] = 4000.0
        self.assertIn('außerhalb', R.reihe_pruefen(eintrag(punkte), JETZT))

    def test_zu_wenige_werte(self):
        self.assertIn('mindestens', R.reihe_pruefen(eintrag([[p, 100.0] for p in monate(n=20)]), JETZT))

    def test_ohne_pruefsumme(self):
        e = eintrag([[p, 100.0] for p in monate()])
        e['sha256'] = ''
        self.assertIn('Prüfsumme', R.reihe_pruefen(e, JETZT))

    def test_doppelte_periode(self):
        p = monate()
        self.assertIn('doppelt', R.reihe_pruefen(eintrag([[x, 100.0] for x in p] + [[p[-1], 1.0]]), JETZT))

    def test_jahresreihe(self):
        e = eintrag([[str(j), 100.0] for j in range(2019, 2026)], takt='jaehrlich')
        self.assertIsNone(R.reihe_pruefen(e, JETZT))
        e['punkte'] = [[str(j), 100.0] for j in range(2018, 2024)]
        self.assertIn('Tage alt', R.reihe_pruefen(e, JETZT))


class KiCapex(unittest.TestCase):
    def test_summe_je_jahr(self):
        punkte, teile = R.ki_capex_lesen(sec_datei(), JETZT)
        self.assertEqual(punkte[0], ['2019', 150.0])
        self.assertEqual(len(punkte), 7)
        self.assertEqual(len(teile), 35)

    def test_falsche_isin(self):
        with self.assertRaisesRegex(R.Offen, 'Identität'):
            R.ki_capex_lesen(sec_datei(isin_abw={'NASDAQ:META': 'US0000000000'}), JETZT)

    def test_fehlende_firma(self):
        with self.assertRaisesRegex(R.Offen, 'fehlt'):
            R.ki_capex_lesen(sec_datei(fehlt='NYSE:ORCL'), JETZT)

    def test_unvollstaendiges_jahr_zaehlt_nicht(self):
        punkte, _ = R.ki_capex_lesen(sec_datei(fehlt='2025'), JETZT)
        self.assertNotIn('2025', [p[0] for p in punkte])

    def test_alter_abruf(self):
        with self.assertRaisesRegex(R.Offen, 'älter'):
            R.ki_capex_lesen(sec_datei(abruf='2026-10-01T00:00:00+00:00'), JETZT)


def weltbank_xlsx(stand='Updated on December 02, 2026', einheit='($/bbl)', spalte='Crude oil, Brent'):
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Monthly Prices'
    ws.append(['World Bank Commodity Price Data (The Pink Sheet)'])
    ws.append(['monthly prices'])
    ws.append([''])
    ws.append([stand])
    ws.append([None, spalte])
    ws.append([None, einheit])
    for p in monate('2026-11'):
        ws.append([p.replace('-', 'M'), 80.0])
    puffer = io.BytesIO()
    wb.save(puffer)
    return puffer.getvalue()


OEL = next(r for r in R.REIHEN if r['id'] == 'oel')


class Weltbank(unittest.TestCase):
    def test_liest_spalte_ueber_namen(self):
        erg, stand = R.weltbank_lesen(weltbank_xlsx(), [OEL])
        self.assertEqual(stand, '2026-12-02')
        self.assertEqual(erg['oel'][-1], ['2026-11', 80.0])

    def test_falsche_einheit(self):
        erg, _ = R.weltbank_lesen(weltbank_xlsx(einheit='($/mt)'), [OEL])
        self.assertIsInstance(erg['oel'], R.Offen)

    def test_fehlende_spalte(self):
        erg, _ = R.weltbank_lesen(weltbank_xlsx(spalte='Crude oil, WTI'), [OEL])
        self.assertIn('nicht eindeutig', str(erg['oel']))

    def test_ohne_stand(self):
        with self.assertRaisesRegex(R.Offen, 'Stand'):
            R.weltbank_lesen(weltbank_xlsx(stand='Stand unbekannt'), [OEL])


class Bauen(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.daten = Path(self.tmp.name)
        (self.daten / 'cf_sec_cashflow_history.json').write_text(json.dumps(sec_datei()))

    def tearDown(self):
        self.tmp.cleanup()

    def holer(self, aufrufe, fed_fehler=True, bls_status='REQUEST_SUCCEEDED'):
        def holen(url, daten=None):
            aufrufe.append(url)
            if 'eurostat' in url:
                r = next(x for x in R.REIHEN if x['quelle'] == 'eurostat' and R.eurostat_url(x) == url)
                return eurostat_json(r, monate(), [100.0 if 'inpr' in url or 'copr' in url or 'trtu' in url
                                                   else (-10.0 if 'bsco' in url else 2.0)] * 60)
            if 'ecb' in url:
                r = next(x for x in R.REIHEN if x['quelle'] == 'ezb' and R.ezb_url(x) == url)
                s = r['schluessel'].replace('/', '.')
                if r.get('aggregation'):
                    return ezb_csv(s, r['ezb_einheit'], [(p + '-28', 3.0 if 'SR_10Y' in s else 2.5)
                                                         for p in monate('2026-11')])
                return ezb_csv(s, r['ezb_einheit'], [(p, 1.1) for p in monate()])
            if 'rel=H8' in url:
                return h8_zip([(monatsende(m), 6.0, 'A') for m in monate('2026-11', 160)])
            if 'federalreserve' in url:
                if fed_fehler:
                    raise urllib.error.URLError('stream reset')
                return fed_txt()
            if 'treasury' in url:
                return treasury_csv([(p + '-28', 4.0, 4.5) for p in monate('2026-11')])
            if 'worldbank' in url:
                raise urllib.error.HTTPError(url, 403, 'Forbidden', {}, None)
            if 'api.bls.gov' in url:
                self.assertIsNotNone(daten, 'BLS nur per POST')
                k = json.loads(daten)
                sid, von, bis = k['seriesid'][0], int(k['startyear']), int(k['endyear'])
                alle = monate('2026-11', 156)
                return bls_json(sid, [(m, 250.0 + alle.index(m) * 0.5) for m in alle if von <= int(m[:4]) <= bis],
                                status=bls_status)
            if 'umich' in url:
                return umich_csv([(m, 70.0) for m in monate('2026-12', 150)])
            if 'census' in url:
                return mrts_xlsx()
            raise AssertionError(url)
        return holen

    def test_ganzer_lauf(self):
        aufrufe = []
        erg = R.bauen(self.daten, holer=self.holer(aufrufe), now=JETZT)
        reihen = erg['reihen']
        self.assertEqual(erg['scoreContribution'], 0)
        self.assertEqual(reihen['ip_eu']['status'], 'ok')
        self.assertEqual(reihen['zinskurve']['status'], 'ok')
        self.assertAlmostEqual(reihen['zinskurve']['punkte'][-1][1], 0.5)
        self.assertEqual(reihen['zinskurve']['abgeleitet_aus'], ['zins_10j', 'zins_2j'])
        self.assertEqual(reihen['ki_capex']['status'], 'ok')
        self.assertEqual(reihen['oel']['grund'], 'Abruf abgelehnt: HTTP 403')
        self.assertEqual(reihen['zellstoff']['status'], 'offen')
        # Ein abgelehnter Host wird im selben Lauf nicht erneut angefragt.
        self.assertEqual(sum('federalreserve' in u and 'rel=H8' not in u for u in aufrufe), 1)
        self.assertEqual(sum('worldbank' in u for u in aufrufe), 1)
        self.assertEqual(reihen['ip_us_kfz']['grund'], 'Abruf fehlgeschlagen: URLError')
        self.assertEqual(reihen['ip_us_kfz']['us_zwilling_fuer'], 'ip_eu_kfz')
        self.assertEqual(reihen['zinskurve_us']['status'], 'ok')
        self.assertAlmostEqual(reihen['zinskurve_us']['punkte'][-1][1], 0.5)
        self.assertEqual(reihen['zinskurve_us']['us_zwilling_fuer'], 'zinskurve')
        self.assertEqual(sum('treasury' in u for u in aufrufe), 1, 'eine Datei für beide Laufzeiten')
        self.assertEqual(erg['anzahl']['ok'] + erg['anzahl']['offen'], len(R.REIHEN))

    def test_us_reihen_aus_der_fed(self):
        erg = R.bauen(self.daten, holer=self.holer([], fed_fehler=False), now=JETZT)['reihen']
        for rid in ('ip_us', 'ip_us_elektronik', 'ip_us_kfz', 'ip_us_chemie', 'ip_us_maschinen', 'ip_us_luftfahrt'):
            self.assertEqual(erg[rid]['status'], 'ok', rid)
            self.assertEqual(erg[rid]['quelle'], 'fed')
        self.assertEqual(erg['ip_us']['quelle_code'], 'B50001')
        self.assertEqual(erg['ip_us']['letzte_periode'], '2026-10')

    def test_zweite_stufe_us_zwillinge(self):
        aufrufe = []
        erg = R.bauen(self.daten, holer=self.holer(aufrufe, fed_fehler=False), now=JETZT)['reihen']
        for rid, eu in [('bau_us', 'bau_eu'), ('vertrauen_us', 'vertrauen_eu'), ('kredit_us', 'kredit_unternehmen')]:
            self.assertEqual(erg[rid]['status'], 'ok', (rid, erg[rid].get('grund')))
            self.assertEqual(erg[rid]['us_zwilling_fuer'], eu)
            self.assertIsNone(erg[rid]['treiber'])
        for rid, eu in [('inflation_us', 'inflation_eu'), ('einzelhandel_us', 'einzelhandel_eu')]:
            self.assertEqual(erg[rid]['status'], 'ok', (rid, erg[rid].get('grund')))
            self.assertNotIn('us_zwilling_fuer', erg[rid], 'noch kein Zwilling')
            self.assertEqual(erg[rid]['zwilling_spaeter_fuer'], eu)
        self.assertIn('Baumaterial statt Bauleistung', erg['bau_us']['hinweis'])
        self.assertEqual(erg['vertrauen_us']['letzte_periode'], '2026-11', 'laufender Monat (vorläufig) fällt weg')
        self.assertEqual(erg['einzelhandel_us']['abgeleitet_aus'], ['einzelhandel_us_nominal', 'cpi_us_sa'])
        self.assertEqual(erg['inflation_us']['abgeleitet_aus'], ['cpi_us'])
        self.assertEqual(erg['inflation_us']['erste_periode'], '2015-01', 'Vorjahr aus dem Baustein ab 2014')
        self.assertAlmostEqual(erg['kredit_us']['punkte'][-1][1], 6.0)
        self.assertEqual(erg['cpi_us']['abfragen'], 2)
        self.assertEqual(sum('api.bls.gov' in u for u in aufrufe), 4, 'zwei Reihen je zwei Zeiträume')
        self.assertEqual(sum('rel=H8' in u for u in aufrufe), 1)
        # erdgas_us hängt an der Weltbank, die in diesem Lauf ablehnt.
        self.assertEqual(erg['erdgas_us']['grund'], 'Abruf abgelehnt: HTTP 403')

    def test_bls_tagesgrenze_sperrt_host(self):
        aufrufe = []
        erg = R.bauen(self.daten, holer=self.holer(aufrufe, bls_status='REQUEST_NOT_PROCESSED'), now=JETZT)['reihen']
        self.assertEqual(sum('api.bls.gov' in u for u in aufrufe), 2, 'zweite Reihe fragt nicht erneut an')
        for rid in ('cpi_us', 'cpi_us_sa', 'inflation_us', 'einzelhandel_us'):
            self.assertEqual(erg[rid]['status'], 'offen', rid)
        self.assertIn('nicht ausgeführt', erg['cpi_us_sa']['grund'])

    def test_alter_stand_bleibt_datiert_und_zaehlt_nur_frisch(self):
        frisch = {'takt': 'monatlich', 'bereich': [0.01, 1e6], 'sha256': 'b' * 64,
                  'punkte': [[p, 80.0] for p in monate('2026-11')], 'letzte_periode': '2026-11'}
        alt = dict(frisch, punkte=[[p, 80.0] for p in monate('2026-06')], letzte_periode='2026-06')
        vorher = {'reihen': {'oel': frisch, 'gold': alt}}
        erg = R.bauen(self.daten, holer=self.holer([]), now=JETZT, vorher=vorher)['reihen']
        self.assertEqual(erg['oel']['status'], 'ok')
        self.assertEqual(erg['oel']['abruf_fehler'], 'Abruf abgelehnt: HTTP 403')
        self.assertEqual(erg['gold']['status'], 'offen')
        self.assertIn('Tage alt', erg['gold']['grund'])

    def test_baustein_offen_haelt_ableitung_offen(self):
        def holen(url, daten=None):
            if 'SR_2Y' in url:
                raise urllib.error.HTTPError(url, 500, 'x', {}, None)
            return self.holer([])(url, daten)
        erg = R.bauen(self.daten, holer=holen, now=JETZT, ohne={'fed'})['reihen']
        self.assertEqual(erg['zinskurve']['status'], 'offen')
        self.assertIn('zins_2j', erg['zinskurve']['grund'])


class Zwillingsliste(unittest.TestCase):
    def test_reihen_und_messung_stimmen_ueberein(self):
        import treiber_messung as T
        self.assertEqual({r['id']: r['us_zwilling_fuer'] for r in R.REIHEN if r.get('us_zwilling_fuer')},
                         {us: eu for eu, us in T.US_ZWILLING.items()})
        self.assertEqual({r['id']: r['zwilling_spaeter_fuer'] for r in R.REIHEN if r.get('zwilling_spaeter_fuer')},
                         {us: eu for eu, us in T.US_ZWILLING_SPAETER.items()})
        for r in R.REIHEN:
            if r.get('us_zwilling_fuer'):
                self.assertIsNone(r['treiber'], r['id'])


if __name__ == '__main__':
    unittest.main()
