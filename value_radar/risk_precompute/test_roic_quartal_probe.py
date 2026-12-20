import io, json, sys, unittest, urllib.error
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import roic_quartal_probe as p


def uni(*zeilen):
    return {'kandidaten': list(zeilen)}


ZEILE = {'listing_symbol': 'LSE:ABC', 'isin': 'GB0000000001', 'currency': 'GBP',
         'eps_forward_status': 'Kein geprüftes Prognose-EPS; Gewinnbasis der letzten vier Quartale nicht prüfbar (Quartalszahlen fehlen)'}


class Antwort(io.BytesIO):
    def __init__(self, status, daten):
        super().__init__(daten); self.status = status
    def __enter__(self): return self
    def __exit__(self, *a): return False


def oeffner(regeln, log):
    def f(req, timeout=30):
        log.append(req.full_url)
        assert req.headers['Authorization'] == 'Bearer k'
        assert 'apikey' not in req.full_url, 'Schlüssel nie in der URL'
        for teil, (st, body) in regeln.items():
            if teil in req.full_url:
                if st != 200:
                    raise urllib.error.HTTPError(req.full_url, st, 'x', {}, io.BytesIO(json.dumps({'error': {'code': 'payment_required'}}).encode()))
                return Antwort(200, json.dumps(body).encode())
        raise AssertionError(req.full_url)
    return f


Q = {'data': [{'period_type': 'quarterly', 'period_end_date': f'2026-0{m}-30', 'currency': 'GBP', 'is_eps': 0.5} for m in (3, 6, 9)] +
              [{'period_type': 'quarterly', 'period_end_date': '2025-12-31', 'currency': 'GBP', 'is_eps': 0.4}]}


class Probe(unittest.TestCase):
    def test_auswahl_nur_fehlende_quartalsbasis(self):
        anders = dict(ZEILE, listing_symbol='NYSE:X', eps_forward_status='Weniger als 3 Analysten je Geschäftsjahr')
        kaputt = dict(ZEILE, listing_symbol='ohne doppelpunkt')
        self.assertEqual(p.auswahl(uni(ZEILE, anders, kaputt, ZEILE)), [('LSE:ABC', 'GB0000000001', 'GBP', 'Quartalszahlen fehlen')])

    def test_ursache_belegt_und_titel_gezaehlt(self):
        log = []
        f = oeffner({'AAPL?period_type=quarterly&order=desc&limit=20': (200, Q), 'AAPL?period_type=quarterly&order=desc&limit=24': (402, None),
                     'LSE:ABC': (200, Q)}, log)
        e = p.lauf(uni(ZEILE), 'k', oeffnen=f, schlafen=lambda s: None)
        self.assertEqual([(k['limit'], k['status']) for k in e['kontrolle']], [(20, 200), (24, 402)])
        self.assertEqual(e['kontrolle'][1]['fehler'], 'payment_required')
        self.assertEqual(e['zaehlung']['mit_4_quartalen'], 1)
        self.assertEqual(e['titel'][0]['juengster'], '2026-09-30')
        self.assertEqual(e['titel'][0]['eps_felder'], ['is_eps'])
        self.assertEqual(len(e['titel'][0]['sha256']), 64)
        self.assertEqual(len(log), 3)

    def test_abbruch_wenn_auch_20_abgelehnt(self):
        log = []
        e = p.lauf(uni(ZEILE), 'k', oeffnen=oeffner({'AAPL': (402, None)}, log), schlafen=lambda s: None)
        self.assertIn('nicht verfügbar', e['abbruch'])
        self.assertEqual(e['titel'], [])
        self.assertEqual(len(log), 2, 'keine Titelabrufe nach abgelehnter Kontrolle')

    def test_abbruch_bei_429(self):
        log = []
        e = p.lauf(uni(ZEILE), 'k', oeffnen=oeffner({'AAPL': (429, None)}, log), schlafen=lambda s: None)
        self.assertEqual(e['abbruch'], 'Kontrolle HTTP 429')
        self.assertEqual(len(log), 1)

    def test_jahreszeilen_zaehlen_nicht_als_quartale(self):
        z = p.zusammenfassen(200, json.dumps({'data': [{'period_type': 'annual', 'period_end_date': '2025-12-31', 'is_eps': 1}]}).encode(), 'X:Y')
        self.assertEqual((z['quartale'], z['juengster'], z['eps_felder']), (0, None, []))
        self.assertEqual(p.zusammenfassen(200, b'{"x":1}', 'X:Y')['fehler'], 'unbekanntes_format')


if __name__ == '__main__':
    unittest.main()
