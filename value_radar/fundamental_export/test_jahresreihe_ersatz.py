"""Tests für eigenkapital_jahresreihe_v1 und eps_jahresreihe_v1 (P103): Beleg, Ablehnungen, Rücknahme, Abgleich mit dem Vorstand."""
import copy
import unittest

import jahresreihe_ersatz as J
from export_fundamentals import preserve_annual

HEUTE = '2026-12-30'


def titel(**o):
    d = {'symbol': 'NYSE:T', 'yahoo_symbol': 'T', 'retrieved_at': '2026-12-30T11:00:00+00:00', 'issues': [], 'splits': [],
         'annual': {'end': '2025-12-31', 'period_type': 'annual', 'currency': 'USD', 'source': 'SEC companyfacts / US-GAAP',
                    'fields': {'revenue': 125e9, 'net_income': 21.95e9, 'eps_trailing': 3.04, 'total_assets': 420e9}, 'field_sources': {}},
         'per_share': {'jahre': [{'end': '2025-12-31', 'currency': 'USD', 'herkunft': 'yahoo', 'zuletzt_geliefert': '2026-12-30T11:05:00+00:00',
                                  'fields': {'eps_diluted': 3.04, 'net_income': 21.95e9, 'equity': 110.5e9, 'shares': 6.9e9}}]}}
    d.update(o)
    return d


def caixa():
    d = titel(symbol='BME:CABK', yahoo_symbol='CABK.MC')
    d['annual'].update(currency='EUR', source='Yahoo annual statements')
    d['annual']['fields'] = {'revenue': 16.8e9, 'net_income': 5.891e9, 'eps_trailing': None, 'equity': 38.5e9, 'total_assets': 664e9}
    d['per_share']['jahre'][0].update(currency='EUR', fields={'eps_diluted': 0.83, 'net_income': 5.891e9, 'equity': 38.5e9, 'shares': 7.008e9})
    return d


def lauf(d, isin='US00206R1023', heute=HEUTE):
    return J.einsetzen(d, isin, heute)


class Eigenkapital(unittest.TestCase):
    def test_belegt_und_gekennzeichnet(self):
        d = titel()
        r = lauf(d)
        q = r['annual']['field_sources']['equity']
        self.assertEqual(r['annual']['fields']['equity'], 110.5e9)
        self.assertEqual((q['derivation'], q['wert'], q['gewinn_quelle'], len(q['sha256'])), (J.EK_METHODE, 110.5e9, 21.95e9, 64))
        self.assertNotIn('equity', d['annual']['fields'], 'Eingabe bleibt unverändert')

    def test_stichtag_52_53_wochen_und_negativ(self):
        d = titel()
        d['per_share']['jahre'][0]['end'] = '2025-12-28'
        d['per_share']['jahre'][0]['fields']['equity'] = -7e9
        self.assertEqual(lauf(d)['annual']['fields']['equity'], -7e9)

    def test_sec_wert_wird_nie_ueberschrieben(self):
        d = titel()
        d['annual']['fields']['equity'] = 90e9
        r = lauf(d)
        self.assertEqual(r['annual']['fields']['equity'], 90e9)
        self.assertNotIn('equity', r['annual']['field_sources'])

    def test_ablehnungen(self):
        jahr = lambda **o: lambda d: d['per_share']['jahre'][0].update(o)
        feld = lambda **o: lambda d: d['per_share']['jahre'][0]['fields'].update(o)
        faelle = {'Stichtag': jahr(end='2025-12-20'), 'Vorjahr': jahr(end='2024-12-31'), 'Währung': jahr(currency='EUR'),
                  'Herkunft': jahr(herkunft='sec'), 'alt': jahr(zuletzt_geliefert='2026-11-20T00:00:00+00:00'), 'ohne Abruf': jahr(zuletzt_geliefert=None),
                  'Zukunft': jahr(zuletzt_geliefert='2027-01-05T00:00:00+00:00'), 'Gewinn': feld(net_income=22.1e9), 'kein Gewinn': feld(net_income=None),
                  'null': feld(equity=0), 'fehlt': feld(equity=None), 'über Bilanzsumme': feld(equity=421e9),
                  'doppelt': lambda d: d['per_share']['jahre'].append(copy.deepcopy(d['per_share']['jahre'][0])),
                  'kein SEC-Abschluss': lambda d: d['annual'].update(source='Yahoo annual statements'),
                  'ohne Bilanzsumme': lambda d: d['annual']['fields'].pop('total_assets'), 'ohne Reihe': lambda d: d.pop('per_share')}
        for name, tun in faelle.items():
            d = titel()
            tun(d)
            with self.subTest(name):
                self.assertIsNone(lauf(d)['annual']['fields'].get('equity'))
        self.assertIsNone(lauf(titel(), isin=None)['annual']['fields'].get('equity'))

    def test_ruecknahme_vor_dem_abgleich(self):
        alt = J.ohne_ersatz(lauf(titel()))
        self.assertEqual(alt, titel())
        neu = titel(annual=None)
        r = preserve_annual(neu, alt)
        self.assertNotIn('equity', r['annual']['fields'])
        self.assertEqual(lauf(r)['annual']['fields']['equity'], 110.5e9)
        ohne = lauf(titel())
        ohne['per_share']['jahre'][0]['currency'] = 'EUR'
        self.assertNotIn('equity', lauf(ohne)['annual']['fields'], 'ohne neuen Beleg wieder offen')


class GewinnJeAktie(unittest.TestCase):
    ISIN = 'ES0140609019'

    def test_nur_gepruefte_liste(self):
        r = lauf(caixa(), self.ISIN)
        q = r['annual']['field_sources']['eps_trailing']
        self.assertEqual((r['annual']['fields']['eps_trailing'], q['derivation'], q['review_expires']), (0.83, J.EPS_METHODE, '2027-12-30'))
        self.assertIsNone(J.ohne_ersatz(r)['annual']['fields'].get('eps_trailing'))
        d = titel()
        d['annual']['fields']['eps_trailing'] = None
        self.assertIsNone(lauf(d)['annual']['fields']['eps_trailing'], 'nicht in der Liste')

    def test_ablehnungen(self):
        def lehnt_ab(tun=lambda d: None, isin=self.ISIN, heute=HEUTE):
            d = caixa()
            tun(d)
            d['per_share']['jahre'][0]['zuletzt_geliefert'] = heute
            self.assertNotEqual((lauf(d, isin, heute)['annual'].get('field_sources') or {}).get('eps_trailing', {}).get('derivation'), J.EPS_METHODE)
        lehnt_ab(isin='ES0000000000')
        lehnt_ab(heute='2027-12-31')
        lehnt_ab(lambda d: d.update(splits=[{'date': '2026-06-01', 'ratio': 2.0}]))
        lehnt_ab(lambda d: d['annual']['fields'].update(eps_trailing=0.8))
        lehnt_ab(lambda d: d['per_share']['jahre'][0]['fields'].update(shares=3.5e9))
        lehnt_ab(lambda d: d['per_share']['jahre'][0]['fields'].update(shares=None))
        lehnt_ab(lambda d: (d['annual'].update(end='2026-12-31'), d['per_share']['jahre'][0].update(end='2026-12-31')))


if __name__ == '__main__':
    unittest.main()
