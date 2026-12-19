import datetime as dt, gzip, json, math, sys, tempfile, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kursband_test as kb  # noqa: E402

UTC = dt.timezone.utc
T0 = dt.datetime(2026, 12, 20, 0, 13, tzinfo=UTC)


def stand(t, kurse, schema=2, kohorte='aktuell'):
    return {'schema': schema, 'kohorte': kohorte, 'stand': t.strftime('%Y-%m-%d %H:%M UTC'),
            'kurse': {s: [p, c, isin, 'USA', kind, day] for s, (p, c, isin, kind, day) in kurse.items()}}


def preis(vol=0.3, last='2026-12-19', cur='USD', adj='total_return', **o):
    return {'adjustment': adj, 'currency': cur, 'vol': vol, 'last': last, **o}


def merkmal(t, preise):
    return (t, 'm.json.gz', 'abc', preise)


def lauf(k0, k1, p, tage=31, t_m=None, jetzt=None, schema=2):
    """Ein Titel X: Start T0, Ende T0+tage. k0/k1 = (preis, währung, isin, kind, tag)."""
    t1 = T0 + dt.timedelta(days=tage)
    s = [stand(T0, {'X': k0}, schema=schema), stand(t1, {'X': k1}, schema=schema)]
    m = [merkmal(t_m or T0 - dt.timedelta(hours=10), {'X': p})]
    e = kb.auswerten(s, m, jetzt=jetzt or t1 + dt.timedelta(days=1), splits_von=lambda sym: [])
    return next((z for z in e['ergebnisse'] if z['zeitraum'] == '1M'), None), e


def k(p, cur='USD', isin='US1', kind='schluss', day='2026-12-19'):
    return (p, cur, isin, kind, day)


class Wertung(unittest.TestCase):
    def test_grenzen(self):
        s, t = 0.3, 1 / 12
        b = s * math.sqrt(t)
        self.assertEqual(kb.wertung(0.99 * b, s, t), (True, True, None))
        self.assertEqual(kb.wertung(1.2 * b, s, t), (False, True, None))
        self.assertEqual(kb.wertung(1.7 * b, s, t), (False, False, 'ueber'))
        self.assertEqual(kb.wertung(-1.7 * b, s, t), (False, False, 'unter'))

    def test_konstanten_wie_app(self):
        self.assertEqual((kb.Z68, kb.Z90, kb.VOLA), (1.0, 1.645, (0.05, 2.5)))
        self.assertEqual(kb.HORIZONTE, {'1M': 30, '3M': 91, '6M': 182})


class Sigma(unittest.TestCase):
    tag = dt.date(2026, 12, 19)

    def test_gueltig(self):
        self.assertEqual(kb.sigma(preis(), self.tag, 'USD'), (0.3, False, None))
        self.assertEqual(kb.sigma(preis(shortHistory=True), self.tag, 'USD')[1], True)

    def test_pence_gleich_pfund(self):
        self.assertIsNone(kb.sigma(preis(cur='GBp'), self.tag, 'GBX')[2])
        self.assertIsNone(kb.sigma(preis(cur='GBP'), self.tag, 'GBX')[2])

    def test_negativ(self):
        f = {'Währung der Kurshistorie weicht ab': preis(cur='EUR'),
             'Kurshistorie nicht dividendenbereinigt': preis(adj='raw'),
             'Gemessene Schwankung fehlt': preis(vol=None),
             'Schwankung außerhalb des gültigen Bereichs': preis(vol=3.0),
             'Kurshistorie endet nach dem Starttag (Vorgriff)': preis(last='2026-12-20'),
             'Kurshistorie älter als 7 Tage': preis(last='2026-12-11'),
             'Ende der Kurshistorie fehlt': preis(last=None)}
        for grund, p in f.items():
            self.assertEqual(kb.sigma(p, self.tag, 'USD'), (None, False, grund), grund)
        self.assertEqual(kb.sigma(preis(vol=0.04), self.tag, 'USD')[2], 'Schwankung außerhalb des gültigen Bereichs')
        self.assertEqual(kb.sigma(preis(vol=True), self.tag, 'USD')[2], 'Gemessene Schwankung fehlt')


class Auswerten(unittest.TestCase):
    def test_treffer_und_ausreisser(self):
        z, e = lauf(k(100), k(102, day='2027-01-19'), preis())
        self.assertEqual((z['n'], z['anteil_68'], z['anteil_90'], z['kohorte']), (1, 1.0, 1.0, 'laufend'))
        self.assertEqual(e['scoreContribution'], 0)
        self.assertEqual(e['method'], 'kursband_treffer_v1')
        z, _ = lauf(k(100), k(140, day='2027-01-19'), preis())      # ln 1,4 = 0,34 > 1,645·0,3·√(31/365,25)=0,14
        self.assertEqual((z['anteil_90'], z['ueber_90'], z['unter_90']), (0.0, 1, 0))
        z, _ = lauf(k(100), k(70, day='2027-01-19'), preis())
        self.assertEqual((z['ueber_90'], z['unter_90']), (0, 1))

    def test_kohorte_archiv_vor_start(self):
        global T0
        alt, T0 = T0, dt.datetime(2026, 11, 19, 0, 13, tzinfo=UTC)
        try:
            z, _ = lauf(k(100, day='2026-11-18'), k(101, day='2026-12-19'), preis(last='2026-11-18'))
        finally:
            T0 = alt
        self.assertEqual(z['kohorte'], 'archiv')

    def offen(self, *a, **o):
        z, _ = lauf(*a, **o)
        self.assertEqual(z['n'], 0)
        return z['offen']

    def test_negativfaelle(self):
        ende = '2027-01-19'
        self.assertEqual(self.offen(k(100), k(101, isin='US2', day=ende), preis()), {'ISIN verschieden': 1})
        self.assertEqual(self.offen(k(100, kind='handel'), k(101, day=ende), preis()), {'Kein Schlusskurs': 1})
        self.assertEqual(self.offen(k(100), k(101, cur='EUR', day=ende), preis()), {'Waehrung verschieden': 1})
        self.assertEqual(self.offen(k(100), k(250, day=ende), preis()), {'Kurssprung ohne Splitnachweis': 1})
        self.assertEqual(self.offen(k(0), k(101, day=ende), preis()), {'Kurs fehlt oder ungültig': 1})
        self.assertEqual(self.offen(k(100), k(101, day=ende), preis(vol=9)), {'Schwankung außerhalb des gültigen Bereichs': 1})
        self.assertEqual(self.offen(k(100), k(101, day=ende), preis(last='2026-12-21')),
                         {'Kurshistorie endet nach dem Starttag (Vorgriff)': 1})
        # Merkmalsarchiv erst nach dem Stand beobachtet: wird nicht genutzt (kein Vorgriff)
        z, e = lauf(k(100), k(101, day=ende), preis(), t_m=T0 + dt.timedelta(hours=1))
        self.assertEqual(z['offen'], {'Kein Merkmalsarchiv vor dem Stand': 1})
        self.assertIsNone(e['quellen'][0]['merkmale'])

    def test_split_belegt(self):
        t1 = T0 + dt.timedelta(days=31)
        s = [stand(T0, {'X': k(100)}), stand(t1, {'X': k(34, day='2027-01-19')})]
        e = kb.auswerten(s, [merkmal(T0 - dt.timedelta(hours=1), {'X': preis()})], jetzt=t1,
                         splits_von=lambda sym: [{'date': '2027-01-05', 'ratio': 3}])
        self.assertEqual(e['ergebnisse'][0]['n'], 1)

    def test_vorversion_und_warten(self):
        _, e = lauf(k(100), k(101, day='2027-01-19'), preis(), schema=1)
        self.assertEqual((e['staende'], e['ergebnisse']), (0, []))
        # Ziel erreicht, aber noch kein späterer Stand und Toleranz läuft: nichts gezählt
        s = [stand(T0, {'X': k(100)})]
        e = kb.auswerten(s, [merkmal(T0, {'X': preis()})], jetzt=T0 + dt.timedelta(days=35), splits_von=lambda x: [])
        self.assertEqual(e['ergebnisse'], [])
        e = kb.auswerten(s, [merkmal(T0, {'X': preis()})], jetzt=T0 + dt.timedelta(days=45), splits_von=lambda x: [])
        self.assertEqual(e['ergebnisse'][0]['offen'], {'Kein späterer Stand im Toleranzfenster': 1})

    def test_merkmale_laden_prueft_methode(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            ok = {'method': 'risk-feature-snapshot-v1', 'observedAt': '2026-12-19T09:00:00+00:00',
                  'records': [{'symbol': 'X', 'price': preis()}, {'symbol': 'Y'}]}
            (p / 'a.json.gz').write_bytes(gzip.compress(json.dumps(ok).encode()))
            (p / 'b.json.gz').write_bytes(gzip.compress(json.dumps({**ok, 'method': 'anders'}).encode()))
            (p / 'c.json.gz').write_bytes(gzip.compress(json.dumps({**ok, 'observedAt': '2026-12-19'}).encode()))
            (p / 'd.json.gz').write_bytes(b'kaputt')
            m = kb.merkmale_laden(p)
            self.assertEqual([(x[1], sorted(x[3])) for x in m], [('a.json.gz', ['X'])])
            self.assertEqual(len(m[0][2]), 64)


if __name__ == '__main__':
    unittest.main()
