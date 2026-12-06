"""EPS-Plausibilität (eps_pruefung.py, eps_plausibel_v1, seit 06.12.2026)."""
import unittest
import eps_pruefung as P


def daten(eps, ni=2.511e9, sh=623e6, source='Yahoo annual statements', sym='NASDAQ:ABNB', end='2025-12-31', **k):
    d = {'symbol': sym, 'annual': {'end': end, 'source': source, 'missing_fields': [], 'fields': {'eps_trailing': eps, 'net_income': ni, 'weighted_shares': sh}}}
    d.update(k)
    return d


def ps(je_jahr=None, max_ab=0.0, jahre=1, eps=1.03):
    ab = {'jahre': jahre, 'max_abweichung': max_ab}
    if je_jahr is not None:
        ab['je_jahr'] = je_jahr
    return {'per_share': {'sec': {'method': 'sec_annual_per_share_v1', 'abgleich': ab},
                          'jahre': [{'end': '2025-12-31', 'herkunft': 'yahoo', 'fields': {'eps_diluted': eps}}]}}


EDINET = {'stocks': {'TSE:8630': {'inputIdentity': {'listing_symbol': 'TSE:8630'}, 'berichte': [
    {'docID': 'S1', 'submitDateTime': '2026-06-20', 'jahre': [{'end': '2026-03-31', 'fields': {'eps_diluted': 701.03, 'net_income': 640086e6}}]}]}}}


class Regel(unittest.TestCase):
    def test_plausibel_und_nicht_pruefbar(self):
        d = P.pruefen(daten(4.03))
        self.assertEqual(d['annual']['eps_pruefung']['status'], 'plausibel'); self.assertEqual(d['annual']['fields']['eps_trailing'], 4.03)
        d = P.pruefen(daten(4.03, sh=None))
        self.assertEqual(d['annual']['eps_pruefung']['status'], 'nicht_pruefbar'); self.assertEqual(d['annual']['fields']['eps_trailing'], 4.03)

    def test_ausreisser_ohne_bestaetigung_offen(self):
        for eps in (1.03, 40.3, -4.03):
            d = P.pruefen(daten(eps))
            p = d['annual']['eps_pruefung']
            self.assertEqual((p['status'], p['verworfener_wert']), ('offen', eps), eps)
            self.assertIsNone(d['annual']['fields']['eps_trailing']); self.assertIn('eps_trailing', d['annual']['missing_fields'])
            self.assertIn('keine Zweitquelle', d['issues'][0])
        d = P.pruefen(P.pruefen(daten(1.03)))
        self.assertEqual(len(d['issues']), 1, 'zweiter Lauf ändert nichts')

    def test_sec_bestaetigt(self):
        p = P.pruefen(daten(-0.04, ni=57e6, sh=1.32e9, source='SEC companyfacts / US-GAAP', sym='NYSE:HPE'))['annual']['eps_pruefung']
        self.assertEqual(p['status'], 'bestaetigt'); self.assertIn('SEC 10-K', p['bestaetigt_durch'])
        self.assertEqual(P.pruefen(daten(1.03, **ps({'2025-12-31': 1.03})))['annual']['eps_pruefung']['status'], 'bestaetigt', 'je_jahr')
        self.assertEqual(P.pruefen(daten(1.03, **ps()))['annual']['eps_pruefung']['status'], 'bestaetigt', 'alle Jahre abgeglichen')

    def test_sec_negativ(self):
        self.assertEqual(P.pruefen(daten(1.03, **ps({'2025-12-31': 4.03})))['annual']['eps_pruefung']['status'], 'offen', 'SEC-Wert anders')
        self.assertEqual(P.pruefen(daten(1.03, **ps(max_ab=0.02)))['annual']['eps_pruefung']['status'], 'offen', 'Abgleich über 1 %')
        self.assertEqual(P.pruefen(daten(1.03, **ps(jahre=0)))['annual']['eps_pruefung']['status'], 'offen', 'nicht alle Jahre abgeglichen')
        x = daten(1.03, **ps()); x['per_share']['sec']['method'] = 'x'
        self.assertEqual(P.pruefen(x)['annual']['eps_pruefung']['status'], 'offen', 'falsche Methode')
        x = daten(-0.04, ni=57e6, sh=1.32e9, source='SEC companyfacts / US-GAAP'); x['annual']['field_sources'] = {'eps_trailing': {'derivation': 'eps_frueherer_abruf_v1'}}
        self.assertEqual(P.pruefen(x)['annual']['eps_pruefung']['status'], 'offen', 'EPS nicht aus dem 10-K')

    def test_edinet(self):
        d = daten(701.03, ni=266e9, sh=1e9, sym='TSE:8630', end='2026-03-31')
        self.assertEqual(P.pruefen(d, EDINET)['annual']['eps_pruefung']['status'], 'bestaetigt')
        self.assertEqual(P.pruefen(daten(701.03, ni=266e9, sh=1e9, sym='TSE:8630', end='2025-03-31'), EDINET)['annual']['eps_pruefung']['status'], 'offen', 'anderes Jahr')
        self.assertEqual(P.pruefen(daten(160.58, ni=16.58e9, sh=1e9, sym='TSE:7272'), EDINET)['annual']['eps_pruefung']['status'], 'offen', 'nicht erfasst (Yamaha)')

    def test_roic_freigabe(self):
        fr = {'method': 'roic_eps_freigabe_v1', 'review_expires': '2099-12-31', 'titel': {'XETR:PAH3': {'end': '2025-12-31', 'roic': 8.65}}}
        d = daten(8.65, ni=2.65e9, sh=153e6, sym='XETR:PAH3')
        self.assertEqual(P.pruefen(d, None, fr)['annual']['eps_pruefung']['status'], 'bestaetigt')
        self.assertEqual(P.pruefen(daten(8.65, ni=2.65e9, sh=153e6, sym='XETR:PAH3'), None, {**fr, 'review_expires': '2020-01-01'})['annual']['eps_pruefung']['status'], 'offen', 'Freigabe abgelaufen')
        fr2 = {**fr, 'titel': {'XETR:PAH3': {'end': '2025-12-31', 'roic': 17.3}}}
        self.assertEqual(P.pruefen(daten(8.65, ni=2.65e9, sh=153e6, sym='XETR:PAH3'), None, fr2)['annual']['eps_pruefung']['status'], 'offen', 'ROIC anderer Wert')


if __name__ == '__main__':
    unittest.main()
