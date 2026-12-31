"""Tests für yahoo_abschluss_bestaetigt_v1 (Bestätigung des gehaltenen Yahoo-Blocks, seit 17.12.2026, P36)."""
import copy
import datetime as dt
import unittest

import yahoo_bestaetigung as B
from queue_policy import annual_supply_status, timestamp

ABRUF = '2026-12-07T20:27:10.469476+00:00'
HEUTE = '2026-12-17T15:58:46.000000+00:00'


def titel(**aend):
    d = {
        'retrieved_at': HEUTE, 'annual_retrieved_at': ABRUF, 'latest_fiscal_end': '2025-12-31',
        'annual': {'end': '2025-12-31', 'period_type': 'annual', 'currency': 'SEK', 'source': 'Yahoo annual statements',
                   'fields': {'revenue': 236681e6, 'net_income': 28428e6, 'operating_cashflow': 32954e6, 'eps_trailing': 8.5},
                   'field_sources': {'eps_trailing': {'derivation': 'eps_frueherer_abruf_v1', 'retrieved_at': '2026-12-01T00:00:00+00:00'}}},
        'yahoo_abschluss': {'methode': 'yahoo_abschluss_diagnose_v1', 'grund': 'umsatz_fehlt', 'tabellen': {}, 'meldungen': [],
                            'vergleich': {'stichtag': '2025-12-31', 'waehrung': 'SEK',
                                          'werte': {'net_income': 28428e6, 'operating_cashflow': 32954e6}},
                            'scoreContribution': 0},
    }
    for pfad, wert in aend.items():
        ziel = d
        teile = pfad.split('__')
        for t in teile[:-1]:
            ziel = ziel[t]
        if wert is KEIN:
            ziel.pop(teile[-1], None)
        else:
            ziel[teile[-1]] = wert
    return d


KEIN = object()


class GewinnAusBerichtTests(unittest.TestCase):
    """Genmab (P115): Yahoo nennt den Gewinn nur zeitweise; der belegte Gewinn darf die Bestätigung nicht kippen."""
    def titel(self, heute, **quelle):
        d = ohne('net_income'); d['annual']['fields']['net_income'] = 963e6
        d['annual']['field_sources']['net_income'] = {'derivation': 'eps_geschaeftsbericht_v1', 'end': '2025-12-31', 'ersetzter_wert': None, **quelle}
        d['yahoo_abschluss']['vergleich']['werte']['net_income'] = heute
        return d

    def test_mit_und_ohne_anbietergewinn_bestaetigt(self):
        for heute in (None, 963e6):
            d = B.bestaetigen(self.titel(heute))
            self.assertEqual(d['yahoo_abschluss']['bestaetigung'], 'bestaetigt', heute)
            self.assertEqual('net_income' in d['annual_bestaetigung']['verglichen'], heute is not None)
            self.assertIsNotNone(B.gueltig(d))

    def test_abweichender_gewinn_oder_fremde_kennzeichnung(self):
        self.assertEqual(B.pruefen(self.titel(1133e6))[1], 'wert_abweichend')
        self.assertEqual(B.pruefen(self.titel(None, end='2024-12-31'))[1], 'abgeleiteter_wert')
        self.assertEqual(B.pruefen(self.titel(None, ersetzter_wert=900e6))[1], 'abgeleiteter_wert')


class VergleichswerteTests(unittest.TestCase):
    def test_neueste_spalte_und_waehrung(self):
        frames = {'income': {'2024-12-31T00:00:00.000': {'Net Income': 1.0}, '2025-12-31T00:00:00.000': {'Net Income': 2.0, 'Total Revenue': None}},
                  'cashflow': {'2025-12-31T00:00:00.000': {'Operating Cash Flow': 3.0}}}
        v = B.vergleichswerte(frames, {'financialCurrency': 'SEK'})
        self.assertEqual(v, {'stichtag': '2025-12-31', 'waehrung': 'SEK', 'werte': {'net_income': 2.0, 'operating_cashflow': 3.0, 'equity': None, 'total_assets': None,
                                                                                        'operating_cashflow_ersatzname': None}})

    def test_ohne_erfolgsrechnung_none(self):
        self.assertIsNone(B.vergleichswerte({'income': {}}, {}))
        self.assertIsNone(B.vergleichswerte({'income': {'kein-datum': {}}}, {}))


ALIAS = {'derivation': 'reported_alternative_label', 'provider_field': B.CASHFLOW_ERSATZNAME, 'end': '2025-12-31'}


def ohne(feld, **werte):
    """Hauptwert fehlt im Block und heute; Eigenkapital und Bilanzsumme liegen vor."""
    d = titel(**{'annual__fields__' + feld: None, 'yahoo_abschluss__vergleich__werte__' + feld: None})
    d['annual']['fields'].update(equity=109535e6, total_assets=292374e6)
    d['yahoo_abschluss']['vergleich']['werte'].update({'equity': 109535e6, 'total_assets': 292374e6, **werte})
    return d


class LueckeP79Tests(unittest.TestCase):
    """26.12.2026: zweiter Anbietername des Cashflows und fehlender Hauptwert auf beiden Seiten."""

    def test_ersatzname_wird_mit_derselben_zeile_verglichen(self):
        d = titel(annual__field_sources__operating_cashflow=ALIAS, yahoo_abschluss__vergleich__werte__operating_cashflow=None,
                  yahoo_abschluss__vergleich__werte__operating_cashflow_ersatzname=32954e6)
        self.assertEqual(B.bestaetigen(d)['yahoo_abschluss']['bestaetigung'], 'bestaetigt')
        self.assertIsNotNone(B.gueltig(d))
        for name, aend, grund in (('abweichend', {'yahoo_abschluss__vergleich__werte__operating_cashflow_ersatzname': 30000e6}, 'wert_abweichend'),
                                  ('heute fehlt', {'yahoo_abschluss__vergleich__werte__operating_cashflow_ersatzname': None}, 'wert_fehlt'),
                                  ('andere Zeile', {'annual__field_sources__operating_cashflow': {**ALIAS, 'provider_field': 'Free Cash Flow'}}, 'abgeleiteter_wert'),
                                  ('anderes Jahr', {'annual__field_sources__operating_cashflow': {**ALIAS, 'end': '2024-12-31'}}, 'abgeleiteter_wert')):
            with self.subTest(name):
                self.assertEqual(B.pruefen(titel(**{'annual__field_sources__operating_cashflow': ALIAS,
                                                    'yahoo_abschluss__vergleich__werte__operating_cashflow_ersatzname': 32954e6, **aend}))[1], grund)

    def test_fehlender_hauptwert_braucht_eigenkapital_und_bilanzsumme(self):
        for feld in ('operating_cashflow', 'net_income'):
            with self.subTest(feld):
                d = B.bestaetigen(ohne(feld))
                self.assertEqual(d['yahoo_abschluss']['bestaetigung'], 'bestaetigt')
                self.assertEqual(len(d['annual_bestaetigung']['verglichen']), 3)
                self.assertNotIn(feld, d['annual_bestaetigung']['verglichen'])
                self.assertIn('Eigenkapital und Bilanzsumme unverändert', d['annual_bestaetigung']['hinweis'])
                self.assertIsNotNone(B.gueltig(d))
                d['annual']['fields']['equity'] = 1e9
                self.assertIsNone(B.gueltig(d))

    def test_fehlender_hauptwert_negativfaelle(self):
        f = 'operating_cashflow'
        self.assertEqual(B.pruefen(ohne(f, equity=100000e6))[1], 'wert_abweichend')
        self.assertEqual(B.pruefen(ohne(f, total_assets=None))[1], 'wert_fehlt')
        self.assertEqual(B.pruefen(ohne(f, operating_cashflow=5e9))[1], 'wert_fehlt')  # heute doch gemeldet
        d = ohne(f)
        d['annual']['fields']['equity'] = None
        self.assertEqual(B.pruefen(d)[1], 'wert_fehlt')
        d = ohne(f)
        d['annual']['field_sources']['equity'] = {'derivation': 'x'}
        self.assertEqual(B.pruefen(d)[1], 'abgeleiteter_wert')
        d = ohne(f)
        d['annual']['fields']['net_income'] = d['yahoo_abschluss']['vergleich']['werte']['net_income'] = None
        self.assertEqual(B.pruefen(d)[1], 'wert_fehlt')  # beide Hauptwerte fehlen

    def test_edinet_gewinn_ohne_vorwert(self):
        q = {'derivation': 'gewinn_edinet_v1', 'end': '2025-12-31', 'docID': 'S100XTBJ', 'ersetzter_wert': None}
        d = ohne('net_income')
        d['annual']['fields']['net_income'] = 434012e6
        d['annual']['field_sources']['net_income'] = q
        self.assertEqual(B.pruefen(d)[1], 'bestaetigt')
        d['annual']['field_sources']['net_income'] = {k: v for k, v in q.items() if k != 'docID'}
        self.assertEqual(B.pruefen(d)[1], 'abgeleiteter_wert')


class PruefenTests(unittest.TestCase):
    def test_bestaetigt(self):
        d = B.bestaetigen(titel())
        b = d['annual_bestaetigung']
        self.assertEqual((b['methode'], b['bestaetigt_am'], b['abgerufen_am'], b['stichtag']), (B.METHODE, HEUTE, ABRUF, '2025-12-31'))
        self.assertEqual(d['yahoo_abschluss']['bestaetigung'], 'bestaetigt')
        self.assertIn('2026-12-07', b['hinweis'])
        self.assertEqual(d['annual_retrieved_at'], ABRUF)  # Abrufdatum der Werte bleibt

    def test_rundung_innerhalb_toleranz(self):
        self.assertEqual(B.pruefen(titel(yahoo_abschluss__vergleich__werte__net_income=28428e6 * 1.004))[1], 'bestaetigt')

    def test_negativfaelle(self):
        faelle = {
            'kein_umsatzausfall': titel(yahoo_abschluss__grund='geliefert'),
            'kein_umsatzausfall ': titel(yahoo_abschluss__methode='andere'),
            'keine_yahoo_quelle': titel(annual__source='SEC companyfacts / US-GAAP'),
            'keine_yahoo_quelle ': titel(annual__period_type='quarterly'),
            'nicht_gehalten': titel(annual_retrieved_at=HEUTE),
            'stichtag_abweichend': titel(yahoo_abschluss__vergleich__stichtag='2026-12-31'),
            'neueres_gj': titel(latest_fiscal_end='2026-06-30'),
            'waehrung_abweichend': titel(yahoo_abschluss__vergleich__waehrung='USD'),
            'abgeleiteter_wert': titel(annual__field_sources__net_income={'derivation': 'gewinn_edinet_v1'}),
            'wert_fehlt': titel(yahoo_abschluss__vergleich__werte__operating_cashflow=None),
            'wert_fehlt ': titel(annual__fields__net_income=KEIN),
            'wert_abweichend': titel(yahoo_abschluss__vergleich__werte__net_income=28428e6 * 1.006),
            'wert_abweichend ': titel(yahoo_abschluss__vergleich__werte__operating_cashflow=-32954e6),
        }
        for erwartet, d in faelle.items():
            with self.subTest(erwartet):
                eintrag, grund = B.pruefen(d)
                self.assertIsNone(eintrag)
                self.assertEqual(grund, erwartet.strip())

    def test_alte_bestaetigung_wird_entfernt(self):
        d = B.bestaetigen(titel())
        d['yahoo_abschluss']['grund'] = 'geliefert'
        self.assertNotIn('annual_bestaetigung', B.bestaetigen(d))


class GueltigTests(unittest.TestCase):
    def test_gueltig_und_manipulation(self):
        d = B.bestaetigen(titel())
        self.assertEqual(B.gueltig(d), dt.datetime.fromisoformat(HEUTE))
        for aend in (lambda x: x['annual'].update(end='2026-12-31'),
                     lambda x: x.update(annual_retrieved_at='2026-12-01T00:00:00+00:00'),
                     lambda x: x['annual']['fields'].update(net_income=1.0),
                     lambda x: x['annual'].update(source='SEC companyfacts / US-GAAP'),
                     lambda x: x['annual_bestaetigung'].update(methode='x'),
                     lambda x: x['annual_bestaetigung'].update(bestaetigt_am='2026-12-17T15:58:46'),
                     lambda x: x['annual_bestaetigung']['verglichen']['operating_cashflow'].update(heute=1.0)):
            k = copy.deepcopy(d)
            aend(k)
            self.assertIsNone(B.gueltig(k))


class VersorgungTests(unittest.TestCase):
    def test_bestaetigt_gilt_sieben_tage_ab_bestaetigung(self):
        d = B.bestaetigen(titel())
        s = annual_supply_status(d, timestamp(HEUTE) + 3600)
        self.assertEqual((s['state'], s['retained'], s['freshAnnualReturned'], s['annualObservedAt']), ('current', True, False, ABRUF))
        self.assertEqual(s['confirmedAt'], dt.datetime.fromisoformat(HEUTE).isoformat())
        self.assertEqual(annual_supply_status(d, timestamp(HEUTE) + 8 * 86400)['state'], 'retained_stale')

    def test_ohne_bestaetigung_veraltet(self):
        s = annual_supply_status(titel(), timestamp(HEUTE) + 3600)
        self.assertEqual((s['state'], s['confirmedAt']), ('retained_stale', None))


if __name__ == '__main__':
    unittest.main()
