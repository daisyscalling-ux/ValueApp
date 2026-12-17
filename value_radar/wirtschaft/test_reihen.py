import datetime as dt
import io
import json
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import reihen as R  # noqa: E402

JETZT = dt.datetime(2026, 12, 17, 22, 0, tzinfo=dt.timezone.utc)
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

    def holer(self, aufrufe, fred_fehler=True):
        def holen(url):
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
            if 'fred' in url and fred_fehler:
                raise urllib.error.URLError('stream reset')
            if 'worldbank' in url:
                raise urllib.error.HTTPError(url, 403, 'Forbidden', {}, None)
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
        self.assertEqual(sum('fred' in u for u in aufrufe), 1)
        self.assertEqual(sum('worldbank' in u for u in aufrufe), 1)
        self.assertEqual(reihen['zins_10j_us']['grund'], 'Abruf fehlgeschlagen: URLError')
        self.assertEqual(erg['anzahl']['ok'] + erg['anzahl']['offen'], len(R.REIHEN))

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
        def holen(url):
            if 'SR_2Y' in url:
                raise urllib.error.HTTPError(url, 500, 'x', {}, None)
            return self.holer([])(url)
        erg = R.bauen(self.daten, holer=holen, now=JETZT, ohne={'fred'})['reihen']
        self.assertEqual(erg['zinskurve']['status'], 'offen')
        self.assertIn('zins_2j', erg['zinskurve']['grund'])


if __name__ == '__main__':
    unittest.main()
