import datetime as dt
import logging
import unittest

import yahoo_diagnose as Y

NOW = dt.date(2026, 12, 17)
TS = lambda d: int(dt.datetime.fromisoformat(d + 'T00:00:00+00:00').timestamp())
INFO = {'lastFiscalYearEnd': TS('2025-12-31')}
REV = {'Total Revenue': 1000.0}


class Frame:
    """Ersatz für ein pandas-DataFrame: shape und Rückgabe für to_json."""

    def __init__(self, daten, shape):
        self.daten, self.shape = daten, shape


class Ticker:
    def __init__(self, tabellen, fehler=None, log=None):
        self.tabellen, self.fehler, self.log = tabellen, fehler, log

    def _hole(self, key):
        if self.log:
            logging.getLogger('yfinance').error(self.log)
        if self.fehler == key:
            raise RuntimeError('Too Many Requests')
        return self.tabellen[key]

    income_stmt = property(lambda s: s._hole('income'))
    balance_sheet = property(lambda s: s._hole('balance'))
    cashflow = property(lambda s: s._hole('cashflow'))


class GrundTests(unittest.TestCase):
    def test_geliefert(self):
        self.assertEqual(Y.grund({'income': {'2025-12-31T00:00:00.000': REV}}, INFO, NOW), 'geliefert')

    def test_tabellen_leer(self):
        self.assertEqual(Y.grund({'income': {}}, INFO, NOW), 'tabellen_leer')
        self.assertEqual(Y.grund({}, INFO, NOW), 'tabellen_leer')

    def test_kein_jahr_im_fenster(self):
        # 2025-09-01 ist 472 Tage alt (> 460), ein Datum in der Zukunft zählt auch nicht.
        self.assertEqual(Y.grund({'income': {'2025-09-01': REV, '2027-01-31': REV}}, INFO, NOW), 'kein_jahr_im_fenster')

    def test_neueres_gj_fehlt(self):
        info = {'lastFiscalYearEnd': TS('2026-09-30')}
        self.assertEqual(Y.grund({'income': {'2025-12-31': REV}}, info, NOW), 'neueres_gj_fehlt')
        # Grenze 35 Tage: 52/53-Wochen-Jahr mit Monatsende gilt.
        info = {'lastFiscalYearEnd': TS('2026-02-04')}
        self.assertEqual(Y.grund({'income': {'2025-12-31': REV}}, info, NOW), 'geliefert')

    def test_umsatz_fehlt(self):
        self.assertEqual(Y.grund({'income': {'2025-12-31': {'Total Revenue': None}}}, INFO, NOW), 'umsatz_fehlt')
        self.assertEqual(Y.grund({'income': {'2025-12-31': {'Total Revenue': 0}}}, INFO, NOW), 'umsatz_fehlt')

    def test_gleiche_regel_wie_yahoo_annual(self):
        import export_fundamentals as E
        info = {**INFO, 'symbol': 'X', 'financialCurrency': 'USD'}
        faelle = [{'income': {'2025-12-31': REV}}, {'income': {}}, {'income': {'2025-09-01': REV}},
                  {'income': {'2025-12-31': {'Total Revenue': None}}}]
        for frames in faelle:
            geliefert = E.yahoo_annual({**frames, 'balance': {}, 'cashflow': {}}, info, NOW) is not None
            self.assertEqual(Y.grund(frames, info, NOW) == 'geliefert', geliefert, frames)


class AbrufTests(unittest.TestCase):
    def tabellen(self, zeilen=3):
        return {k: Frame({'2025-12-31': REV} if zeilen else {}, (zeilen, 4 if zeilen else 0)) for k in ('income', 'balance', 'cashflow')}

    def test_groesse_und_frames_unveraendert(self):
        frames, tab, meld = Y.tabellen_abrufen(Ticker(self.tabellen()), lambda f: f.daten)
        self.assertEqual(frames['income'], {'2025-12-31': REV})
        self.assertEqual(tab['income'], {'zeilen': 3, 'spalten': 4, 'fehler': None})
        self.assertEqual(meld, [])

    def test_leere_tabellen_mit_lognachricht(self):
        frames, tab, meld = Y.tabellen_abrufen(Ticker(self.tabellen(0), log='YFRateLimitError: Too Many Requests'), lambda f: f.daten)
        self.assertEqual(tab['income']['zeilen'], 0)
        self.assertEqual(meld[0], 'ERROR: YFRateLimitError: Too Many Requests')
        self.assertEqual(len(meld), 3)
        d = Y.diagnose(frames, tab, meld, INFO, NOW)
        self.assertEqual((d['grund'], d['methode'], d['scoreContribution']), ('tabellen_leer', Y.METHODE, 0))
        # Der Sammler hängt danach nicht mehr am Logger.
        self.assertFalse(any(isinstance(h, Y._Sammler) for h in logging.getLogger('yfinance').handlers))

    def test_meldungen_begrenzt(self):
        _, _, meld = Y.tabellen_abrufen(Ticker(self.tabellen(), log='x' * 500), lambda f: f.daten)
        self.assertTrue(all(len(m) <= Y.MAX_MELDUNG_ZEICHEN for m in meld))

    def test_ausnahme_wird_weitergereicht(self):
        with self.assertRaises(RuntimeError):
            Y.tabellen_abrufen(Ticker(self.tabellen(), fehler='balance'), lambda f: f.daten)
        self.assertFalse(any(isinstance(h, Y._Sammler) for h in logging.getLogger('yfinance').handlers))
        self.assertEqual(Y.diagnose({}, {}, [], INFO, NOW, abruf_fehler=True)['grund'], 'abruf_fehler')


class BerichtTests(unittest.TestCase):
    def eintrag(self, g, meldungen=()):
        return {'yahoo_abschluss': {'methode': Y.METHODE, 'grund': g, 'meldungen': list(meldungen)}}

    def test_zaehlung_und_warnung(self):
        dateien = [self.eintrag('tabellen_leer', ['ERROR: Too Many Requests'])] * 3 + [self.eintrag('geliefert'), {'yahoo_abschluss': None}]
        versorgung = {f's{i}': {'state': 'retained_stale'} for i in range(10)} | {f'c{i}': {'state': 'current'} for i in range(90)}
        e, w = Y.bericht(dateien, versorgung)
        self.assertEqual(e['gruende'], {'geliefert': 1, 'tabellen_leer': 3})
        self.assertEqual(e['ohne_diagnose'], 1)
        self.assertEqual(e['anteil_veraltet'], 0.1)
        self.assertEqual(e['haeufigste_meldungen'][0], {'text': 'ERROR: Too Many Requests', 'anzahl': 3})
        self.assertIn('10 von 100', w)
        self.assertIn('tabellen_leer 3', w)

    def test_keine_warnung_bis_schwelle(self):
        versorgung = {f's{i}': {'state': 'retained_stale'} for i in range(5)} | {f'c{i}': {'state': 'current'} for i in range(95)}
        self.assertIsNone(Y.bericht([], versorgung)[1])
        self.assertIsNone(Y.bericht([], {})[1])

    def test_fremde_methode_zaehlt_nicht(self):
        e, _ = Y.bericht([{'yahoo_abschluss': {'methode': 'anders', 'grund': 'geliefert'}}], {})
        self.assertEqual((e['gruende'], e['ohne_diagnose']), ({}, 1))


if __name__ == '__main__':
    unittest.main()
