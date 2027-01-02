import datetime as dt
import math
import io
import unittest
import urllib.error
import zipfile
from unittest import mock

import portfolio_risiko as P

NOW = dt.datetime(2026, 12, 24, 5, tzinfo=dt.timezone.utc)
MON = [P.monat_plus('2022-02', i) for i in range(58)]


def fx(aendern=None, name='eurofxref-hist.csv'):
    zeilen = ['Date,' + ','.join(P.WAEHRUNGEN)]
    for i, m in enumerate(['2022-01'] + MON):
        for tag, v in ((P.monatsende(m), 1 + 0.01 * i), (P.monatsende(m) - dt.timedelta(days=1), 9)):
            zeilen.append(f'{tag},' + ','.join([str(v)] * len(P.WAEHRUNGEN)))
    b = io.BytesIO()
    with zipfile.ZipFile(b, 'w') as z:
        z.writestr(name, '\n'.join(aendern(zeilen) if aendern else zeilen))
    return b.getvalue()


def reihe(w='EUR', f=1.0, monate=MON):
    return {'currency': w, 'renditen': [[m, f * 0.05 * math.sin(i * 1.7) + 0.001 * i] for i, m in enumerate(monate)]}


def uni(s, w='EUR', **x):
    return {'listing_symbol': s, 'isin': 'DE0000000001', 'currency': w, 'sector': 'S', 'industry': 'I', **x}


def lauf(reihen, u, roh=None, now=NOW, **x):
    voll = {**{f'X:F{i}': reihe() for i in range(30)}, **reihen}
    a = {'schema': 1, 'methode': P.ARCHIV_METHODE, 'generatedAt': '2026-12-24T04:30:00+00:00', 'reihen': voll, **x}
    return P.erzeuge(a, u, roh or fx(), 'u', now)


class PortfolioRisiko(unittest.TestCase):
    def test_euro_titel_unveraendert_und_fremdwaehrung_umgerechnet(self):
        d = lauf({'X:A': reihe(), 'X:B': reihe('USD'), 'LSE:C': reihe('GBp')},
                 [uni('X:A'), uni('X:B', 'USD'), uni('LSE:C', 'GBP')])
        self.assertEqual(d['monate'], MON)
        self.assertEqual(d['scoreContribution'], 0)
        v = reihe()['renditen'][3][1]
        self.assertAlmostEqual(d['titel']['X:A']['r'][3], math.expm1(v), 4)
        # Kurs steigt von 1,03 auf 1,04 Dollar je Euro: Der Dollar verliert, die Euro-Rendite ist kleiner.
        self.assertAlmostEqual(d['titel']['X:B']['r'][3], math.exp(v) * 1.03 / 1.04 - 1, 4)
        self.assertEqual(d['titel']['LSE:C']['r'], d['titel']['X:B']['r'])

    def test_offen_mit_grund(self):
        kaputt, flach, doppelt = reihe(), reihe(), reihe()
        kaputt['renditen'][5][1] = 4.0
        flach['renditen'] = [[m, 0.0] for m in MON]
        doppelt['renditen'].append([MON[-1], 0.1])
        luecke = reihe()
        del luecke['renditen'][20]
        d = lauf({'X:JUNG': reihe(monate=MON[-31:]), 'X:ALT': reihe(monate=MON[:-1]), 'X:W': reihe('USD'), 'X:SEL': reihe('TRY'),
                  'X:K': kaputt, 'X:FL': flach, 'X:D': doppelt, 'X:L': luecke},
                 [uni('X:JUNG'), uni('X:ALT'), uni('X:W'), uni('X:SEL', 'TRY'), uni('X:K'), uni('X:FL'), uni('X:D'),
                  uni('X:L'), uni('X:FEHLT'), uni(None), uni('X:F1'), uni('X:F1')])['titel']
        for s, grund in {'X:JUNG': 'Erst 31 von 58', 'X:ALT': 'Letzter Monat', 'X:W': 'Währung', 'X:SEL': 'Kein Wechselkurs',
                         'X:K': 'unplausibel', 'X:FL': 'kaum', 'X:D': 'widersprüchlich', 'X:L': 'Erst 57 von 58',
                         'X:FEHLT': 'Keine Kurshistorie', 'X:F1': 'doppelt'}.items():
            self.assertIn(grund, d[s]['offen'], s)
            self.assertNotIn('r', d[s], s)
        self.assertEqual(len(d), 10)

    def test_fenster_haengt_nicht_an_jungen_titeln(self):
        d = lauf({'X:J1': reihe(monate=MON[-20:]), 'X:J2': reihe(monate=MON[-20:])}, [])
        self.assertEqual(len(d['monate']), 58)
        lang = [P.monat_plus('2021-01', i) for i in range(71)]
        self.assertEqual(len(P.fenster({'a': reihe(monate=lang)}, NOW.date())), 60)

    def test_laufender_monat_zaehlt_nicht(self):
        m = MON + ['2026-12']
        self.assertEqual(P.fenster({'a': reihe(monate=m)}, NOW.date())[-1], '2026-11')

    def test_abbruch_statt_falscher_ausgabe(self):
        with self.assertRaisesRegex(ValueError, 'Nur 40'):
            P.fenster({'a': reihe(monate=MON[-40:])}, NOW.date())
        with self.assertRaisesRegex(ValueError, 'veraltet'):
            P.fenster({'a': reihe()}, dt.date(2027, 2, 9))
        for x in ({'methode': 'x'}, {'schema': 2}, {'generatedAt': '2026-12-10T00:00:00+00:00'}):
            with self.assertRaises(ValueError):
                lauf({}, [], **x)

    def test_wechselkurse_pruefen(self):
        for f in (lambda z: [z[0].replace('JPY', 'XXX')] + z[1:], lambda z: z + [z[1]], lambda z: z[:1] + [z[1].rsplit(',', 1)[0] + ',0'] + z[2:],
                  lambda z: z[:1] + [z[1].rsplit(',', 1)[0] + ',nan'] + z[2:]):
            with self.assertRaises(ValueError):
                P.fx_lesen(fx(f), NOW.date())
        with self.assertRaises(ValueError):
            P.fx_lesen(fx(name='x.csv'), NOW.date())
        for f in (lambda z: [x for x in z if not x.startswith('2024-05')], lambda z: [x.rsplit(',', 1)[0] + ',N/A' if x.startswith('2024-05') else x for x in z],
                  lambda z: [x for x in z if not x.startswith('2024-05')] + ['2024-05-20' + ',1' * 8]):
            d = lauf({'X:B': reihe('USD')}, [uni('X:B', 'USD')], fx(f))
            self.assertIn('lückenhaft', d['titel']['X:B']['offen'])
        self.assertNotIn('2026-12', P.fx_lesen(fx(lambda z: z + ['2026-12-23' + ',1' * 8]), NOW.date())['USD'], 'laufender Monat')

    def test_abruf_wiederholt_nur_voruebergehende_fehler(self):
        weg, pause = TimeoutError(), []
        with mock.patch('urllib.request.urlopen', side_effect=[weg, weg, io.BytesIO(b'ok')]):
            self.assertEqual(P.holen('https://x.test', pause.append), b'ok')
        self.assertEqual(pause, [5, 10])
        with mock.patch('urllib.request.urlopen', side_effect=weg) as u, self.assertRaises(TimeoutError):
            P.holen('https://x.test', pause.append)
        self.assertEqual(u.call_count, 3)
        nein = urllib.error.HTTPError('u', 403, 'x', {}, None)
        with mock.patch('urllib.request.urlopen', side_effect=nein) as u, self.assertRaises(urllib.error.HTTPError):
            P.holen('https://x.test', pause.append)
        self.assertEqual(u.call_count, 1)

    def test_gruppen(self):
        a, b = {'sektor': 'S', 'branche': 'I'}, {'sektor': 'S', 'branche': 'J'}
        self.assertEqual(P.klasse(a, a, True, True), 'branche_us')
        self.assertEqual(P.klasse(a, b, True, False), 'sektor')
        self.assertEqual(P.klasse(a, {'sektor': 'T', 'branche': 'I'}, False, False), 'andere')
        self.assertEqual(P.klasse({'sektor': None, 'branche': None}, {'sektor': None, 'branche': None}, True, True), 'andere_us')
        t = {f'NYSE:{i}': {'sektor': 'S', 'branche': 'I', 'r': [0.01, -0.02, 0.03 + i / 1e6]} for i in range(21)}
        g = P.gruppen({**t, 'X:O': {'sektor': 'S', 'branche': 'I', 'offen': 'x'}})
        self.assertEqual(g, {'branche_us': {'r': 1.0, 'paare': 210}})


if __name__ == '__main__':
    unittest.main()
