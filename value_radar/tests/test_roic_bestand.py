import copy, json, os, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import roic_bestand as rb
import valuation

MARGE = {2021: -0.20, 2022: 0.10, 2023: 0.12, 2024: 0.11, 2025: 0.13, 2026: 0.12}
KGV = {2021: 40.0, 2022: 10.0, 2023: 12.0, 2024: 14.0, 2025: 16.0, 2026: 18.0}


def zeile(jahre=(2025, 2024, 2023, 2022, 2021), sym='NYSE:A', isin='US0000000001', cur='USD', berichtet='USD', **o):
    m = [MARGE[j] for j in jahre]
    d = valuation.zyklisch_aus_margen(m)
    c = {'method': 'margin_cv_v1', 'margins': m, 'cv': d.get('variationskoeffizient'), 'cyclical': d['zyklisch'], 'years': len(m),
         'history': {'method': 'zyklus_jahresreihe_v1', 'rows': [{'year': j, 'end': None, 'revenue': 100.0 + j, 'ebitda': 20.0, 'ebitda_margin': 0.2, 'net_margin': MARGE[j]} for j in jahre]}}
    kgv = [{'period_type': 'annual', 'period_end_date': f'{j}-12-31', 'fiscal_year': j, 'currency': berichtet, 'average_price_earnings_ratio': KGV[j]} for j in reversed(jahre)]
    h = rb._kgv_median(kgv)
    return {'listing_symbol': sym, 'isin': isin, 'currency': cur, 'cyclicality': copy.deepcopy(c), 'hist_pe_median': h,
            '_ts_input': {'_cyclicality': c, 'hist_pe_median': h, '_roic_raw': {'method': 'roic_raw_blocks_v1', 'symbol': sym,
                          'income': {'data': [{'currency': berichtet}]}, 'multiples': {'data': kgv}}}, **o}


KURZ = (2025, 2024, 2023, 2022)


class Bestand(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.d = Path(self.t.name) / 'roic_bestand.json'
        rb.anwenden([zeile()], self.d, '2026-12-31')

    def tearDown(self):
        self.t.cleanup()

    def lauf(self, r, heute='2027-01-01'):
        return rb.anwenden([r], self.d, heute), r

    def jahre(self, r):
        return [z['year'] for z in r['cyclicality']['history']['rows']]

    def test_jahreswechsel_ergaenzt_und_kennzeichnet(self):
        voll, (z, r) = zeile(), self.lauf(zeile(KURZ))
        self.assertEqual((z['zyklus_ergaenzt'], z['kgv_ergaenzt']), (1, 1))
        c = r['cyclicality']
        self.assertEqual(self.jahre(r), [2025, 2024, 2023, 2022, 2021])
        for k in ('margins', 'cv', 'cyclical', 'years'):
            self.assertEqual(c[k], voll['cyclicality'][k], k)
        self.assertEqual(c['history']['rows'], voll['cyclicality']['history']['rows'], 'Werte unveraendert uebernommen')
        self.assertEqual((c['history']['bestand_methode'], c['history']['bestand_jahre'], c['history']['bestand_zuletzt']), ('roic_jahr_bestand_v1', [2021], '2026-12-31'))
        self.assertEqual(r['_ts_input']['_cyclicality'], c, 'App-Feld und Rechenweg gleich')
        kgv = r['_ts_input']['_roic_raw']['multiples']['data']
        self.assertEqual([(k['fiscal_year'], k.get('bestand')) for k in kgv if k.get('bestand')], [(2021, 'roic_jahr_bestand_v1')])
        self.assertEqual((r['hist_pe_median'], r['_ts_input']['hist_pe_median']), (14.0, 14.0))

    def test_durchschnittsmarge_nahe_null_behaelt_die_reihe(self):
        """P125: Ford 2022-2025 im Schnitt 0,006 %. Die Reihe fiel weg, der Bestand konnte 2021 nicht ergaenzen."""
        import ts_bewertung
        ford = {2021: 0.13156, 2022: -0.012533, 2023: 0.024672, 2024: 0.03178, 2025: -0.043692}
        alt = dict(MARGE)
        try:
            MARGE.update(ford); self.d.unlink(); rb.anwenden([zeile()], self.d, '2026-12-31')
            diag = {**valuation.zyklisch_aus_margen([ford[j] for j in KURZ]),
                    'jahresreihe': zeile(KURZ)['cyclicality']['history']['rows']}
            self.assertEqual((diag['zyklisch'], diag['variationskoeffizient'], diag['jahre'], diag['grund']), (False, None, 4, 'Durchschnittsmarge nahe null'))
            r = zeile(KURZ); r['cyclicality'] = r['_ts_input']['_cyclicality'] = ts_bewertung.zyklik(diag)
            self.assertEqual(len(r['cyclicality']['history']['rows']), 4)
            z, r = self.lauf(r)
            voll = valuation.zyklisch_aus_margen([ford[j] for j in (*KURZ, 2021)])
            self.assertEqual((z['zyklus_ergaenzt'], self.jahre(r)[-1], r['cyclicality']['cv'], r['cyclicality']['cyclical']), (1, 2021, voll['variationskoeffizient'], voll['zyklisch']))
            # Umgekehrt: erst das behaltene Jahr bringt den Schnitt nahe null -> Reihe bleibt, Merkmal nicht gesetzt.
            MARGE.update({2021: -0.0005, 2022: 0.0005, 2023: -0.0005, 2024: 0.0005, 2025: 0.0045}); self.d.unlink()
            rb.anwenden([zeile()], self.d, '2026-12-31')
            z, r = self.lauf(zeile(KURZ))
            self.assertEqual((z['zyklus_ergaenzt'], r['cyclicality']['cv'], r['cyclicality']['cyclical'], len(self.jahre(r))), (1, None, False, 5))
        finally:
            MARGE.clear(); MARGE.update(alt)
        self.assertNotIn('margen', valuation.zyklisch_aus_margen([0.01, -0.01, 0.0]), 'unter vier Jahren weiter ohne Reihe')

    def test_neues_geschaeftsjahr_verdraengt_das_alte_aus_der_rechnung(self):
        z, r = self.lauf(zeile((2026, 2025, 2024, 2023, 2022)), '2027-02-15')
        self.assertEqual((z['zyklus_ergaenzt'], z['kgv_ergaenzt'], self.jahre(r)[-1]), (0, 0, 2022))
        self.assertNotIn('bestand_jahre', r['cyclicality']['history'])
        self.assertIn('2021', json.loads(self.d.read_text())['titel']['NYSE:A']['zyklus'], 'im Bestand bleibt 2021')

    def test_geliefertes_jahr_gilt_vor_dem_bestand(self):
        r = zeile(KURZ); r['_ts_input']['_cyclicality']['history']['rows'][0]['revenue'] = 999.0
        self.lauf(r)
        self.assertEqual(r['cyclicality']['history']['rows'][0]['revenue'], 999.0)
        t = json.loads(self.d.read_text())['titel']['NYSE:A']['zyklus']
        self.assertEqual((t['2025']['zeile']['revenue'], t['2025']['zuletzt'], t['2021']['zuletzt']), (999.0, '2027-01-01', '2026-12-31'))

    def test_wirkt_an_mehreren_tagen_gleich(self):
        _, a = self.lauf(zeile(KURZ)); _, b = self.lauf(zeile(KURZ), '2027-01-02')
        self.assertEqual(a['cyclicality'], b['cyclicality'])

    def test_falsche_identitaet_bleibt_offen(self):
        for o in ({'isin': 'US0000000002'}, {'cur': 'EUR'}, {'isin': None}):
            z, r = self.lauf(zeile(KURZ, **o))
            self.assertEqual((z['identitaet_abweichend'], z['zyklus_ergaenzt'], len(self.jahre(r))), (1, 0, 4), o)
        z, r = self.lauf(zeile(KURZ, sym='NYSE:B'))
        self.assertEqual((z['zyklus_ergaenzt'], len(self.jahre(r))), (0, 4), 'andere Notierung')
        self.assertEqual(json.loads(self.d.read_text())['titel']['NYSE:A']['inputIdentity']['isin'], 'US0000000001')

    def test_andere_berichtswaehrung_bleibt_offen(self):
        z, _ = self.lauf(zeile(KURZ, berichtet='EUR'))
        self.assertEqual((z['zyklus_ergaenzt'], z['kgv_ergaenzt']), (0, 0))

    def test_zu_alt_luecke_und_ausfall_bleiben_offen(self):
        self.assertEqual(self.lauf(zeile(KURZ), '2028-08-01')[0]['zyklus_ergaenzt'], 0, 'aelter als 550 Tage')
        self.assertEqual(rb.fehlende({j: ({}, 'USD') for j in (2025, 2024, 2023)}, {'2021': {'waehrung': 'USD', 'zuletzt': '2026-12-31'}}, '2027-01-01'), [], 'Luecke 2022')
        self.assertEqual(rb.fehlende({j: ({}, 'USD') for j in (2025, 2024)}, {'2023': {'waehrung': 'USD', 'zuletzt': '2026-12-31'}}, '2027-01-01'), [], 'zu wenige gelieferte Jahre')
        self.assertEqual(rb.fehlende({j: ({}, 'USD') for j in (2025, 2024, 2023, 2022)}, {'2021': {'waehrung': 'USD', 'zuletzt': '2027-02-01'}}, '2027-01-01'), [], 'Datum in der Zukunft')

    def test_kgv_aus_anderer_quelle_bleibt(self):
        r = zeile(KURZ); r['hist_pe_median'] = r['_ts_input']['hist_pe_median'] = 77.7
        self.lauf(r)
        self.assertEqual((r['hist_pe_median'], r['_ts_input']['hist_pe_median']), (77.7, 77.7))

    def test_kgv_rueckfall_bei_drei_werten(self):
        for bisher in (None, 16.0, 14.0):   # ganz offen, juengstes Jahr, Median ab drei Werten (pe_history)
            self.d.unlink(); rb.anwenden([zeile()], self.d, '2026-12-31')
            r = zeile(KURZ); data = r['_ts_input']['_roic_raw']['multiples']['data']
            del data[0]['average_price_earnings_ratio']   # 2022 Verlust
            r['hist_pe_median'] = r['_ts_input']['hist_pe_median'] = bisher
            self.lauf(r)
            self.assertEqual(r['hist_pe_median'], 15.0, bisher)

    def test_unlesbarer_bestand_wird_nicht_ueberschrieben(self):
        for text in ('kaputt', '{"schema":2}'):
            self.d.write_text(text)
            with self.assertRaises(ValueError):
                self.lauf(zeile(KURZ))
            self.assertEqual(self.d.read_text(), text)

    def test_mitgelieferter_bestand(self):
        d = json.loads(rb.DATEI.read_text(encoding='utf-8'))
        self.assertEqual((d['schema'], d['method']), (1, rb.METHODE))
        self.assertGreater(len(d['titel']), 1300)
        self.assertEqual(d['titel']['NYSE:WMB']['zyklus']['2021']['zeile']['net_margin'], 0.14275)


if __name__ == '__main__':
    unittest.main()
