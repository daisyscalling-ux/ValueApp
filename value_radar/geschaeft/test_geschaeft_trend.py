import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import geschaeft_trend as G

HEUTE = dt.date(2026, 12, 9)


def zeile(**o):
    r = {'listing_symbol': 'NASDAQ:XYZ', 'isin': 'US0000000001', 'currency': 'USD', 'playbook': 'quality',
         'cyclicality': {'cyclical': False}}
    r.update(o)
    return r


def archiv(umsatz, ebitda=None, isin='US0000000001', waehrung='USD', start=2022, erstmals='2026-11-22'):
    j = {}
    for i, u in enumerate(umsatz):
        w = {'ttm_net_sales': u}
        if ebitda:
            w['ttm_ebitda'] = ebitda[i]
        j[f'{start + i}-12-31'] = {'fiscal_year': start + i, 'waehrung': waehrung, 'werte': w, 'erstmals': erstmals}
    return {'method': 'roic_annual_archive_v1', 'inputIdentity': {'listing_symbol': 'NASDAQ:XYZ', 'isin': isin}, 'jahre': j}


def serie(metric, werte, isin='US0000000001', start=2022, quelle='ROIC v3 annual statements'):
    p = {f'{start + i}-12-31': {'firstObservedAt': '2026-10-31T00:00:00+00:00',
                                'revisions': [{'value': v, 'evidence': {'sourceUrl': 'https://example.org/q'}}]} for i, v in enumerate(werte)}
    return {'identity': {'listing_symbol': 'NASDAQ:XYZ', 'isin': isin}, 'metric': metric, 'frequency': 'annual',
            'method': {'sources': {'a': quelle}}, 'periods': p}


def lauf(r=None, a=None, fh=()):
    r = r or zeile()
    out = G.berechne([r], {r['listing_symbol']: a} if a else {}, list(fh), HEUTE, '2026-12-09T00:00:00+00:00')
    return out['titel'][r['listing_symbol']]['kennzahlen'], out


class Regeln(unittest.TestCase):
    def test_umsatz(self):
        self.assertTrue(G.signal('umsatz', [100, 100, 95, 89]))
        self.assertTrue(G.signal('umsatz', [100, 100, 95, 90]), 'genau −10 % zählt')
        self.assertFalse(G.signal('umsatz', [100, 100, 95, 91]), 'nur −9 %')
        self.assertFalse(G.signal('umsatz', [100, 90, 95, 80]), 'nicht zweimal in Folge')
        self.assertIsNone(G.signal('umsatz', [100, 0, 95, 80]))

    def test_marge(self):
        self.assertTrue(G.signal('marge', [0.30, 0.30, 0.30, 0.24]))
        self.assertFalse(G.signal('marge', [0.30, 0.30, 0.30, 0.26]), 'nur 4 Pp')
        self.assertFalse(G.signal('marge', [0.10, 0.10, 0.10, 0.06]), '40 % relativ, aber nur 4 Pp')
        self.assertIsNone(G.signal('marge', [-0.1, -0.1, 0.0, -0.2]))

    def test_roa_schulden(self):
        self.assertTrue(G.signal('roa', [0.10, 0.10, 0.10, 0.06]))
        self.assertFalse(G.signal('roa', [0.10, 0.10, 0.10, 0.075]), '−25 %')
        self.assertTrue(G.signal('schulden', [0.10, 0.10, 0.12, 0.27]))
        self.assertFalse(G.signal('schulden', [0.10, 0.10, 0.12, 0.24]))
        self.assertTrue(G.signal('schulden', [0.10, 0.10, 0.12, 0.27]))
        self.assertTrue(G.signal('schulden', [0.1, 0.1, 0.1, 0.25]), 'genau 15 Pp zählt')

    def test_unvollstaendig(self):
        self.assertIsNone(G.signal('umsatz', [100, 90, 80]))
        self.assertIsNone(G.signal('umsatz', [100, 90, float('nan'), 80]))


class Daten(unittest.TestCase):
    def test_gesamtlauf(self):
        k, out = lauf(a=archiv([100, 100, 95, 85], [30, 30, 28, 17]), fh=[serie('netIncomeEndingAssets', [0.1, 0.1, 0.1, 0.05]),
                                                                         serie('netDebtAssets', [0.1, 0.1, 0.1, 0.3])])
        self.assertEqual([k[x]['signal'] for x in ('umsatz', 'marge', 'roa', 'schulden')], [True, True, True, True])
        self.assertEqual(out['scoreContribution'], 0)
        self.assertEqual(k['umsatz']['waehrung'], 'USD')
        self.assertEqual(k['roa']['quelle_url'], 'https://example.org/q')
        self.assertEqual(k['umsatz']['jahre'][-1], {'ende': '2025-12-31', 'wert': 85, 'erstmals': '2026-11-22'})

    def test_falsche_isin(self):
        k, out = lauf(a=archiv([100, 100, 95, 85], isin='US9999999999'), fh=[serie('netIncomeEndingAssets', [0.1] * 4, isin='US9999999999')])
        self.assertIsNone(k['umsatz']['signal'])
        self.assertIn('ISIN', k['umsatz']['grund'])
        self.assertIsNone(k['roa']['signal'])
        self.assertEqual(out['verworfen'], {'identitaet_roic': 1, 'identitaet_historie': 1})

    def test_luecke_und_alter(self):
        a = archiv([100, 100, 95, 85])
        del a['jahre']['2023-12-31']
        k, _ = lauf(a=a)
        self.assertIn('aufeinanderfolgende', k['umsatz']['grund'])
        k, _ = lauf(a=archiv([100, 100, 95, 85], start=2020))
        self.assertIn('älter als', k['umsatz']['grund'])

    def test_waehrungswechsel(self):
        a = archiv([100, 100, 95, 85])
        a['jahre']['2025-12-31']['waehrung'] = 'EUR'
        k, _ = lauf(a=a)
        self.assertIn('Berichtswährung', k['umsatz']['grund'])

    def test_finanzwert(self):
        k, _ = lauf(r=zeile(playbook='financial'), a=archiv([100] * 4, [30] * 4), fh=[serie('netDebtAssets', [0.1, 0.1, 0.1, 0.5])])
        self.assertIsNone(k['marge']['signal'])
        self.assertIsNone(k['schulden']['signal'])
        self.assertIn('Finanzwert', k['schulden']['grund'])

    def test_keine_mischung_der_quellen(self):
        kurz = serie('netIncomeEndingAssets', [0.5], start=2025, quelle='SEC companyfacts / US-GAAP')
        lang = serie('netIncomeEndingAssets', [0.1, 0.1, 0.1, 0.11])
        k, _ = lauf(a=archiv([100] * 4), fh=[kurz, lang])
        self.assertFalse(k['roa']['signal'])
        self.assertEqual(k['roa']['quelle'], 'ROIC v3 annual statements')

    def test_zyklisch_markiert(self):
        r = zeile(cyclicality={'cyclical': True})
        out = G.berechne([r], {}, [], HEUTE, 'x')
        self.assertTrue(out['titel']['NASDAQ:XYZ']['zyklisch'])


if __name__ == '__main__':
    unittest.main()
