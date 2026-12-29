"""SEC-Jahre für die Kennzahlen je Aktie (sec_annual_per_share_v1, seit 27.11.2026)."""
import datetime as dt
import unittest
from export_fundamentals import echter_split, sec_jahre_je_aktie, per_share_archivieren, SEC_PER_SHARE_METHOD, PER_SHARE_METHOD

HEUTE = dt.date(2026, 11, 27)
INFO = {'financialCurrency': 'USD', 'currency': 'USD'}


def fakt(val, end, filed, accn, start=None):
    f = {'val': val, 'end': end, 'filed': filed, 'accn': accn, 'form': '10-K', 'fy': int(filed[:4]), 'fp': 'FY'}
    if start:
        f['start'] = start
    return f


def facts(eps, ni=(), eq=(), sh=()):
    u = lambda xs, unit: {'units': {unit: list(xs)}}
    return {'cik': 1045810, 'facts': {'us-gaap': {'EarningsPerShareDiluted': u(eps, 'USD/shares'), 'NetIncomeLoss': u(ni, 'USD'),
                                                  'StockholdersEquity': u(eq, 'USD'), 'CommonStockSharesOutstanding': u(sh, 'shares')}}}


A20, A23, A25 = '0001045810-20-000010', '0001045810-23-000017', '0001045810-25-000023'
# Wie NVDA: Split 10:1 am 10.06.2024. GJ 2020 nur im Original (vor dem Split eingereicht), GJ 2023 im Original und
# im 10-K 2025 angepasst (0,174). Yahoo liefert GJ 2023 (31.01.) mit 0,174.
EPS = [fakt(6.90, '2020-01-26', '2020-02-20', A20, '2019-01-28'), fakt(1.74, '2023-01-29', '2023-02-24', A23, '2022-01-31'),
       fakt(0.174, '2023-01-29', '2025-02-26', A25, '2022-01-31')]
NI = [fakt(2.796e9, '2020-01-26', '2020-02-20', A20, '2019-01-28')]
EQ = [fakt(12.204e9, '2020-01-26', '2020-02-20', A20)]
SH = [fakt(612e6, '2020-01-26', '2020-02-20', A20)]
SPLITS = [{'date': '2021-07-20', 'ratio': 4.0}, {'date': '2024-06-10', 'ratio': 10.0}]
KURSE = [('2019-01-25', 3.6, 0.0), ('2019-06-01', 4.0, 0.004), ('2019-12-01', 5.0, 0.004), ('2020-01-24', 6.1, 0.0),
         ('2023-01-31', 19.54, 0.0)]
YAHOO = [{'end': '2023-01-31', 'fields': {'eps_diluted': 0.174}}]


def lauf(daten=None, yahoo=YAHOO, info=INFO, splits=SPLITS, cik='1045810'):
    return sec_jahre_je_aktie(daten or facts(EPS, NI, EQ, SH), cik, KURSE, splits, yahoo, info, 'abc', '2026-11-27T05:00:00Z', HEUTE)


class SecJeAktie(unittest.TestCase):
    def test_split_umrechnung_und_kennzeichnung(self):
        jahre, block, grund = lauf()
        self.assertIsNone(grund)
        self.assertEqual([j['end'] for j in jahre], ['2020-01-26'], 'nur Jahre vor dem ältesten Yahoo-Jahr')
        j = jahre[0]
        self.assertAlmostEqual(j['fields']['eps_diluted'], 6.90 / 40, msg='beide Splits nach der Einreichung 2020')
        self.assertAlmostEqual(j['fields']['shares'], 612e6 * 40)
        self.assertEqual(j['fields']['net_income'], 2.796e9, 'Gewinn bleibt unverändert')
        self.assertEqual((j['herkunft'], j['sec']['accession'], j['sec']['split_faktor']), ('sec', A20, 40.0))
        self.assertIn('/1045810/000104581020000010/', j['sec']['source_url'])
        self.assertEqual((j['kurs']['datum'], j['kurs']['schluss']), ('2020-01-24', 6.1))
        self.assertAlmostEqual(j['kurs']['dividende_je_aktie'], 0.008)
        self.assertEqual((block['method'], block['sha256'], block['abgleich']['jahre'], block['abgleich']['max_abweichung']), (SEC_PER_SHARE_METHOD, 'abc', 1, 0.0))

    def test_angepasste_zahl_gilt_und_wird_nicht_doppelt_umgerechnet(self):
        _, block, _ = lauf()
        self.assertEqual(block['abgleich']['max_abweichung'], 0.0, '0,174 aus dem 10-K 2025, nach dem Split eingereicht: Faktor 1')

    def test_abweichung_verwirft_den_ganzen_block(self):
        jahre, block, grund = lauf(yahoo=[{'end': '2023-01-31', 'fields': {'eps_diluted': 0.35}}])
        self.assertEqual((jahre, block), ([], None))
        self.assertIn('GJ 2023 weicht ab', grund)

    def test_falsches_yahoo_jahr_blockiert_nicht_wenn_gewinn_den_sec_wert_belegt(self):
        # FirstEnergy: Yahoo nennt in allen Jahren ein Viertel des Gewinns je Aktie.
        y = lambda eps, ni=1.74e9, sh=1e10: [{'end': '2023-01-31', 'fields': {'eps_diluted': eps, 'net_income': ni, 'shares': sh}}]
        jahre, block, grund = lauf(yahoo=y(0.0435))
        self.assertIsNone(grund); self.assertEqual(len(jahre), 1)
        a = block['abgleich']
        self.assertEqual((a['jahre'], a['gewinn_belegt'], a['je_jahr'], a['method']), (0, 1, {}, 'jahr_stimmig_v1'))
        self.assertEqual(a['abweichend'], {'2023-01-31': {'wert': 0.174, 'yahoo': 0.0435, 'grund': 'gewinn'}})
        self.assertIn('weicht ab', lauf(yahoo=y(0.348, sh=5e9))[2], 'Honeywell: Yahoo in sich stimmig, andere Aktienbasis')
        self.assertIn('weicht ab', lauf(yahoo=y(0.0435, sh=5e9))[2], 'SEC-Wert trifft Gewinn ÷ Aktien auch nicht')
        self.assertIn('weicht ab', lauf(yahoo=y(0.0435, ni=None))[2], 'ohne Gewinn kein Beleg')

    def test_kleine_abweichung_braucht_ein_gleiches_jahr(self):
        eps = EPS + [fakt(0.385, '2022-01-30', '2025-02-26', A25, '2021-02-01')]
        nah = {'end': '2023-01-31', 'fields': {'eps_diluted': 0.19}}
        self.assertIn('GJ 2023 weicht ab', lauf(facts(eps, NI, EQ, SH), yahoo=[nah])[2])
        _, block, grund = lauf(facts(eps, NI, EQ, SH), yahoo=[nah, {'end': '2022-01-31', 'fields': {'eps_diluted': 0.385}}])
        self.assertIsNone(grund)
        a = block['abgleich']
        self.assertEqual((a['jahre'], a['max_abweichung'], a['je_jahr'], a['gewinn_belegt']), (1, 0.0, {'2022-01-31': 0.385}, 0))
        self.assertEqual(a['abweichend']['2023-01-31']['grund'], 'klein')

    def test_abspaltung_gilt_ab_stichtag_echter_split_ab_einreichung(self):
        # eBay 2013: PayPal-Abspaltung 2,376 am 20.07.2015. EPS im 10-K vom Februar 2016 nicht zurückgerechnet, Aktienzahl von 2014.
        self.assertTrue(all(map(echter_split, (2.0, 0.142857, 0.125, 1.5, 0.75, 0.333333, 70.0, 1.1))))
        self.assertFalse(any(map(echter_split, (2.376, 2.545, 1.061, 1.327, 2.39, 0.9535, 1.589, 2.499))))
        alt, neu = '0001045810-14-000010', '0001045810-16-000010'
        d = facts(EPS + [fakt(2.18, '2013-12-31', '2016-02-01', neu, '2013-01-01')], [fakt(2.856e9, '2013-12-31', '2016-02-01', neu, '2013-01-01')],
                  EQ, [fakt(1.294e9, '2013-12-31', '2014-01-31', alt)])
        jahre, _, _ = lauf(d, splits=[{'date': '2015-07-20', 'ratio': 2.376}])
        j = [x for x in jahre if x['end'] == '2013-12-31'][0]
        self.assertAlmostEqual(j['fields']['eps_diluted'], 2.18 / 2.376, 5); self.assertAlmostEqual(j['fields']['shares'], 1.294e9 * 2.376)
        self.assertEqual((j['sec']['split_faktor'], j['sec']['abspaltung']), (2.376, 'abspaltung_stichtag_v1'))
        jahre, _, _ = lauf(d, splits=[{'date': '2015-07-20', 'ratio': 2.0}])
        self.assertEqual([x for x in jahre if x['end'] == '2013-12-31'][0]['fields']['eps_diluted'], 2.18, 'echter Split: der 10-K hat ihn schon eingerechnet')

    def abspaltung(self, yahoo, eps, splits):
        A = '0001045810-23-000099'
        y = [{'end': e, 'fields': dict(zip(('eps_diluted', 'net_income', 'shares'), w))} for e, w in yahoo.items()]
        d = facts([fakt(6.0, '2020-12-31', '2021-02-20', A, '2020-01-01')] + [fakt(v, e, f'{int(e[:4]) + 1}-02-20', A, f'{e[:4]}-01-01') for e, v in eps.items()], NI, EQ, SH)
        return y, lauf(d, yahoo=y, splits=[{'date': a, 'ratio': r} for a, r in splits])

    def test_yahoo_jahre_vor_abspaltung_bekommen_belegten_faktor(self):
        # Becton Dickinson: 1,272 am 10.02.2026; Yahoo-EPS 5,88 unbereinigt, Kurs bereinigt.
        y, (jahre, block, grund) = self.abspaltung({'2022-12-31': (5.88, 1.78e9, 2.84e8), '2023-12-31': (4.94, 1.48e9, 2.9e8)}, {'2022-12-31': 5.88, '2023-12-31': 4.5}, [('2026-02-10', 1.272)])
        self.assertIsNone(grund)
        m = y[0]['abspaltung']
        self.assertEqual((m['method'], m['faktor'], m['zusammenlegung'], m['beleg']['ende'], m['beleg']['art']), ('abspaltung_yahoo_v1', 1.272, 1, '2022-12-31', 'eps'))
        self.assertEqual(y[1]['abspaltung']['beleg']['ende'], '2022-12-31', 'Beleg aus dem Nachbarjahr')
        self.assertEqual(y[0]['fields']['eps_diluted'], 5.88, 'Rohwert bleibt')
        self.assertEqual(block['abgleich']['je_jahr'], {'2022-12-31': 5.88}, 'Abgleich auf Yahoo-Basis')
        self.assertAlmostEqual(jahre[-1]['fields']['eps_diluted'], 6.0 / 1.272, 5, 'ältere SEC-Jahre auf Kursbasis')

    def test_ohne_beleg_kein_faktor(self):
        y, _ = self.abspaltung({'2022-12-31': (4.6226, 1.78e9, 2.84e8)}, {'2022-12-31': 5.88}, [('2026-02-10', 1.272)])
        self.assertNotIn('abspaltung', y[0], 'Yahoo schon umgerechnet')
        y, _ = self.abspaltung({'2022-12-31': (5.88, 1.78e9, 2.84e8)}, {'2022-12-31': 5.88}, [('2026-02-10', 2.0)])
        self.assertNotIn('abspaltung', y[0], 'echter Split')
        y, _ = self.abspaltung({'2022-12-31': (5.8, 1.78e9, 2.84e8)}, {'2022-12-31': 5.88}, [('2026-02-10', 1.0133)])
        self.assertNotIn('abspaltung', y[0], 'kleiner Faktor, Yahoo schon umgerechnet')
        y, _ = self.abspaltung({'2022-12-31': (5.88, 1.78e9, 2.84e8), '2025-12-31': (5.0, 1e9, 2e8)}, {'2022-12-31': 9.0, '2025-12-31': 5.0}, [('2024-02-10', 1.272), ('2026-02-10', 1.1)])
        self.assertNotIn('abspaltung', y[0], 'Beleg des späteren Jahres deckt die ältere Abspaltung nicht')

    def test_zusammenlegung_im_selben_schritt_braucht_zwei_belege(self):
        # Honeywell: Yahoo nennt 0,9535 = 1,907 ÷ 2; das Yahoo-EPS ist um die Zusammenlegung 2:1 umgerechnet.
        sp = [('2025-10-30', 1.061), ('2026-06-29', 0.9535)]
        y, (_, block, grund) = self.abspaltung({'2022-12-31': (14.54, 4.97e9, 3.34e8), '2023-12-31': (16.94, 5.66e9, 3.26e8)}, {'2022-12-31': 7.27, '2023-12-31': 8.47}, sp)
        self.assertIsNone(grund); self.assertAlmostEqual(y[0]['abspaltung']['faktor'], 1.061 * 0.9535 * 2, 5); self.assertEqual(y[0]['abspaltung']['zusammenlegung'], 2)
        self.assertEqual(block['abgleich']['jahre'], 2)
        y, (_, _, grund) = self.abspaltung({'2022-12-31': (14.54, 4.97e9, 3.34e8)}, {'2022-12-31': 7.27}, sp)
        self.assertNotIn('abspaltung', y[0]); self.assertIn('weicht ab', grund)

    def test_fehlendes_yahoo_eps_belegt_der_gewinn(self):
        y, _ = self.abspaltung({'2022-12-31': (None, 1.5e9, 3.5e8)}, {'2022-12-31': 4.1}, [('2026-12-07', 1.118)])
        self.assertEqual((y[0]['abspaltung']['faktor'], y[0]['abspaltung']['beleg']['art']), (1.118, 'gewinn'))

    def test_krummes_verhaeltnis_entscheiden_die_berichte(self):
        # Willis Towers Watson: Zusammenlegung 0,3775 am 05.01.2016, im 10-K danach zurückgerechnet. Abspaltung: gleicher Wert vorher und nachher.
        alt, neu = '0001045810-15-000010', '0001045810-17-000010'
        def eps_2014(nachher):
            d = facts(EPS + [fakt(2.0, '2014-12-31', '2015-02-20', alt, '2014-01-01'), fakt(nachher, '2014-12-31', '2017-02-20', neu, '2014-01-01')], NI, EQ, SH)
            return [x for x in lauf(d, splits=[{'date': '2016-01-05', 'ratio': 0.3775}])[0] if x['end'] == '2014-12-31'][0]
        j = eps_2014(5.298)
        self.assertEqual((j['fields']['eps_diluted'], j['sec']['split_faktor']), (5.298, 1.0))
        self.assertAlmostEqual(eps_2014(2.0)['fields']['eps_diluted'], 2.0 / 0.3775, 4)

    def test_ohne_abgleichsjahr_keine_sec_jahre(self):
        self.assertEqual(lauf(yahoo=[])[2], 'Kein Geschäftsjahr zum Abgleich mit Yahoo')

    def test_fehlender_split_faellt_im_abgleich_auf(self):
        # Grenze: Fehlt die Split-Historie, bleibt ein Jahr ohne angepasste 10-K-Zahl auf alter Aktienbasis, während der
        # Yahoo-Kurs split-bereinigt ist; das KGV wäre dann um den Split-Faktor zu klein. Der Abgleich fängt das nur, wenn ein
        # Abgleichsjahr selbst betroffen ist. Deshalb kommen Splits und Kurse immer aus derselben Yahoo-Antwort.
        jahre, _, _ = lauf(splits=[])
        self.assertAlmostEqual(jahre[0]['fields']['eps_diluted'], 6.90, msg='ohne Splits keine Umrechnung')

    def test_identitaet_und_waehrung(self):
        self.assertEqual(lauf(cik='999')[2], 'SEC-Identität (CIK) abweichend')
        self.assertEqual(lauf(info={'financialCurrency': 'EUR', 'currency': 'USD'})[2], 'Abschluss oder Notierung nicht in USD')

    def test_nur_10k_mit_jahresdauer_und_gueltiger_accession(self):
        quartal = fakt(1.5, '2019-10-27', '2019-11-21', '0001045810-19-000099', '2019-07-29')
        q = {**fakt(9.9, '2018-01-28', '2018-03-01', '0001045810-18-000010', '2017-01-30'), 'form': '10-Q'}
        kaputt = fakt(5.0, '2017-01-29', '2017-03-01', 'xyz', '2016-02-01')
        jahre, _, _ = lauf(facts(EPS + [quartal, q, kaputt], NI, EQ, SH))
        self.assertEqual([j['end'] for j in jahre], ['2020-01-26'])

    def test_fehlende_bilanz_bleibt_offen_und_alte_dividende_ohne_kurshistorie(self):
        jahre, _, _ = lauf(facts(EPS + [fakt(1.0, '2010-01-31', '2010-03-18', '0001045810-10-000012', '2009-02-02')], NI, EQ, SH))
        alt = jahre[0]
        self.assertEqual(alt['end'], '2010-01-31')
        self.assertIsNone(alt['fields']['equity']); self.assertIsNone(alt['fields']['shares'])
        self.assertIsNone(alt['kurs']['schluss']); self.assertIsNone(alt['kurs']['dividende_je_aktie'], 'Kurshistorie beginnt später: keine Dividende 0')


class ArchivMitSec(unittest.TestCase):
    def datei(self, jahre, stand):
        return {'symbol': 'NASDAQ:NVDA', 'yahoo_symbol': 'NVDA', 'retrieved_at': stand, 'issues': [], 'per_share': {'method': PER_SHARE_METHOD, 'jahre': jahre}}

    def test_archivjahr_hat_vorrang_vor_sec_und_sec_bleibt_sec(self):
        alt = self.datei([{'end': '2022-01-30', 'fields': {'eps_diluted': 0.39}, 'herkunft': 'yahoo'},
                          {'end': '2020-01-26', 'fields': {'eps_diluted': 0.17}, 'herkunft': 'sec', 'sec': {'accession': A20}}], '2026-01-10T00:00:00Z')
        neu = self.datei([{'end': '2022-01-30', 'fields': {'eps_diluted': 0.38}, 'herkunft': 'sec', 'sec': {'accession': A23}},
                          {'end': '2023-01-31', 'fields': {'eps_diluted': 0.174}}], '2026-11-27T00:00:00Z')
        j = {x['end']: x for x in per_share_archivieren(neu, alt)['per_share']['jahre']}
        self.assertEqual((j['2022-01-30']['herkunft'], j['2022-01-30']['fields']['eps_diluted']), ('archiv', 0.39), 'eigene frühere Lieferung schlägt SEC')
        self.assertEqual(j['2020-01-26']['herkunft'], 'sec', 'SEC-Jahr aus dem Vorlauf bleibt SEC')
        self.assertEqual(j['2023-01-31']['herkunft'], 'yahoo')

    def test_abspaltungsfaktor_bleibt_ohne_sec_abruf_nur_bei_gleichen_rohwerten(self):
        j = {'end': '2022-12-31', 'fields': {'eps_diluted': 5.88, 'net_income': 1, 'shares': 2}}
        alt = self.datei([{**j, 'herkunft': 'yahoo', 'abspaltung': {'faktor': 1.272}}], '2026-12-29T00:00:00Z')
        lauf_neu = lambda f=j, **o: per_share_archivieren({**self.datei([dict(f)], '2026-12-30T00:00:00Z'), **o}, alt)['per_share']['jahre'][0].get('abspaltung')
        self.assertEqual(lauf_neu(), {'faktor': 1.272})
        self.assertIsNone(lauf_neu({**j, 'fields': {**j['fields'], 'eps_diluted': 4.62}}))
        self.assertIsNone(lauf_neu(splits=[{'date': '2026-12-30', 'ratio': 2.0}]))

    def test_sec_block_wandert_mit_wenn_sec_heute_fehlt(self):
        alt = self.datei([{'end': '2020-01-26', 'fields': {'eps_diluted': 0.17}, 'herkunft': 'sec', 'sec': {'accession': A20}}], '2026-01-10T00:00:00Z')
        alt['per_share']['sec'] = {'method': SEC_PER_SHARE_METHOD, 'sha256': 'abc'}
        neu = per_share_archivieren(self.datei([{'end': '2023-01-31', 'fields': {'eps_diluted': 0.174}}], '2026-11-27T00:00:00Z'), alt)
        self.assertEqual(neu['per_share']['sec']['sha256'], 'abc')
        self.assertEqual([x['herkunft'] for x in neu['per_share']['jahre']], ['sec', 'yahoo'])


if __name__ == '__main__':
    unittest.main()
